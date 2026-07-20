from __future__ import annotations

import asyncio
import time
import wave
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend import app as api

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures"


def _write_silence_wav(path: Path, *, seconds: float = 1.0, sample_rate: int = 44_100) -> None:
    frame_count = int(seconds * sample_rate)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(b"\x00\x00" * frame_count)


def _schema_shape_ok(result: dict[str, Any]) -> None:
    for key in [
        "analysis_id",
        "status",
        "tuning_offset_cents",
        "notes",
        "note_events",
        "sections",
        "overall_key",
        "form",
        "confidence",
        "no_piano",
    ]:
        assert key in result
    assert result["status"] == "complete"
    assert isinstance(result["tuning_offset_cents"], int | float)
    assert result["notes"] == result["note_events"]
    for section in result["sections"]:
        assert {"start_s", "end_s", "key", "chords", "scales", "evidence"} <= set(section)
        assert len(section["evidence"]["pitch_class_histogram"]) == 12
        assert "bass_notes" in section["evidence"]


def _fake_result(audio_path: Path, *, no_piano: bool = False) -> dict[str, Any]:
    notes = [] if no_piano else [{"pitch": 60, "onset_s": 0.0, "offset_s": 1.0, "velocity": 80}]
    sections = [] if no_piano else [
        {
            "start_s": 0.0,
            "end_s": 1.0,
            "key": "C major",
            "chords": [{"label": "Cmaj", "start_s": 0.0, "end_s": 1.0}],
            "scales": [{"label": "C major"}],
            "evidence": {"pitch_class_histogram": [1.0] + [0.0] * 11, "bass_notes": []},
        }
    ]
    return {
        "analysis_id": audio_path.stem,
        "status": "complete",
        "error": None,
        "tuning_offset_cents": 0.0,
        "transcription_engine": {"name": "test", "version": None},
        "notes": notes,
        "note_events": notes,
        "sections": sections,
        "overall_key": None if no_piano else "C major",
        "form": None,
        "form_details": {},
        "modulations": [],
        "local_keys": [],
        "chords": [] if no_piano else [{"label": "Cmaj", "start_s": 0.0, "end_s": 1.0}],
        "chord_track": [] if no_piano else [{"label": "Cmaj", "start_s": 0.0, "end_s": 1.0}],
        "form_sections": [] if no_piano else [{"label": "Section 1", "start_s": 0.0, "end_s": 1.0}],
        "confidence": 0.0 if no_piano else 0.9,
        "no_piano": no_piano,
    }


def _client() -> httpx.AsyncClient:
    api._reset_state_for_tests()
    transport = httpx.ASGITransport(app=api.app)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


async def _post_audio(
    client: httpx.AsyncClient,
    path: Path,
    *,
    filename: str | None = None,
    engine: str | None = None,
) -> dict[str, Any]:
    response = await _post_raw_audio(client, path, filename=filename, engine=engine)
    assert response.status_code == 202, response.text
    payload = response.json()
    assert payload["status"] in {"pending", "processing"}
    assert payload["progress"] < 1.0
    return payload


async def _post_raw_audio(
    client: httpx.AsyncClient,
    path: Path,
    *,
    filename: str | None = None,
    engine: str | None = None,
) -> httpx.Response:
    with path.open("rb") as handle:
        return await client.post(
            "/api/analyses",
            data={"engine": engine} if engine else None,
            files={"file": (filename or path.name, handle, "application/octet-stream")},
        )


async def _wait_for_status(
    client: httpx.AsyncClient,
    analysis_id: str,
    *,
    wanted: set[str] = {"completed"},
    timeout_s: float = 60.0,
) -> list[dict[str, Any]]:
    deadline = time.monotonic() + timeout_s
    polls: list[dict[str, Any]] = []
    while time.monotonic() < deadline:
        response = await client.get(f"/api/analyses/{analysis_id}")
        assert response.status_code == 200, response.text
        payload = response.json()
        polls.append(payload)
        if payload["status"] in wanted:
            return polls
        if payload["status"] == "failed":
            raise AssertionError(payload)
        await asyncio.sleep(0.05)
    raise AssertionError(f"timed out waiting for {analysis_id}: {polls[-3:]}")


@pytest.mark.slow
def test_api_canonical_upload_status_result_and_range(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        monkeypatch.setenv("PIANO_READER_DATA_DIR", str(tmp_path / "api-data"))
        async with _client() as client:
            fixture = FIXTURE_ROOT / "renders/clean/d_dorian_canonical.wav"
            upload = await _post_audio(client, fixture)
            polls = await _wait_for_status(client, upload["analysis_id"], timeout_s=180.0)
            assert len(polls) >= 1

            result_response = await client.get(f"/api/analyses/{upload['analysis_id']}/result")
            assert result_response.status_code == 200, result_response.text
            result = result_response.json()
            _schema_shape_ok(result)
            assert result["analysis_id"] == upload["analysis_id"]
            assert result["sections"]
            assert result["sections"][0]["key"] in {"D dorian", "D minor"}
            assert result["overall_key"] in {"D dorian", "D minor"}

            audio_response = await client.get(f"/api/analyses/{upload['analysis_id']}/audio")
            assert audio_response.status_code == 200
            assert audio_response.headers["content-type"].startswith("audio/wav")
            assert int(audio_response.headers["content-length"]) == fixture.stat().st_size

            range_response = await client.get(
                f"/api/analyses/{upload['analysis_id']}/audio",
                headers={"Range": "bytes=0-15"},
            )
            assert range_response.status_code == 206
            assert range_response.headers["content-range"] == f"bytes 0-15/{fixture.stat().st_size}"
            assert range_response.headers["content-type"].startswith("audio/wav")
            assert range_response.content == fixture.read_bytes()[:16]

    asyncio.run(scenario())


def test_api_rejects_bad_uploads_and_stays_healthy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        monkeypatch.setenv("PIANO_READER_DATA_DIR", str(tmp_path / "api-data"))
        monkeypatch.setattr(api, "run_analysis", lambda path, **_kwargs: _fake_result(Path(path)))
        valid = tmp_path / "valid.wav"
        _write_silence_wav(valid)
        corrupt = tmp_path / "corrupt.wav"
        corrupt.write_bytes(b"RIFF")
        text = tmp_path / "not-audio.txt"
        text.write_text("not audio\n")

        async with _client() as client:
            with text.open("rb") as handle:
                text_response = await client.post("/api/analyses", files={"file": ("not-audio.txt", handle, "text/plain")})
            assert text_response.status_code == 415
            assert "error" in text_response.json()

            with corrupt.open("rb") as handle:
                corrupt_response = await client.post("/api/analyses", files={"file": ("corrupt.wav", handle, "audio/wav")})
            assert corrupt_response.status_code == 400
            assert "error" in corrupt_response.json()

            health = await client.get("/health")
            assert health.status_code == 200
            assert health.json() == {"status": "ok"}

            upload = await _post_audio(client, valid)
            polls = await _wait_for_status(client, upload["analysis_id"])
            assert polls[-1]["status"] == "completed"

    asyncio.run(scenario())


def test_app_serves_frontend_index_at_root() -> None:
    async def scenario() -> None:
        async with _client() as client:
            response = await client.get("/")
            assert response.status_code == 200
            assert "text/html" in response.headers["content-type"]
            assert "piano-reader" in response.text

    asyncio.run(scenario())


def test_api_engine_catalog_and_explicit_selection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        monkeypatch.setenv("PIANO_READER_DATA_DIR", str(tmp_path / "api-data"))
        selected: list[str] = []

        def fake_analysis(path: Path, *, engine: str, **_kwargs: Any) -> dict[str, Any]:
            selected.append(engine)
            result = _fake_result(Path(path))
            result["transcription_engine"] = {"name": engine, "version": "test"}
            return result

        monkeypatch.setattr(api, "run_analysis", fake_analysis)
        monkeypatch.setattr(
            api,
            "transcription_engine_catalog",
            lambda: [
                {
                    "id": "piano_transcription_inference",
                    "label": "Piano model",
                    "available": True,
                    "description": "baseline",
                },
                {
                    "id": "muscriptor-large",
                    "label": "MuScriptor Large",
                    "available": True,
                    "description": "candidate",
                },
            ],
        )
        audio = tmp_path / "engine-test.wav"
        _write_silence_wav(audio)

        async with _client() as client:
            catalog = await client.get("/api/transcription-engines")
            assert catalog.status_code == 200
            assert catalog.json()["default"] == "muscriptor-large"

            upload = await _post_audio(client, audio, engine="muscriptor-large")
            assert upload["engine"] == "muscriptor-large"
            await _wait_for_status(client, upload["analysis_id"])
            assert selected == ["muscriptor-large"]

            unknown = await _post_raw_audio(client, audio, engine="not-a-model")
            assert unknown.status_code == 422

    asyncio.run(scenario())


def test_api_back_to_back_uploads_complete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        monkeypatch.setenv("PIANO_READER_DATA_DIR", str(tmp_path / "api-data"))

        def fake_analysis(path: Path, **_kwargs: Any) -> dict[str, Any]:
            time.sleep(0.05)
            return _fake_result(Path(path))

        monkeypatch.setattr(api, "run_analysis", fake_analysis)
        first = tmp_path / "first.wav"
        second = tmp_path / "second.wav"
        _write_silence_wav(first)
        _write_silence_wav(second)

        async with _client() as client:
            first_upload, second_upload = await asyncio.gather(_post_audio(client, first), _post_audio(client, second))
            first_polls, second_polls = await asyncio.gather(
                _wait_for_status(client, first_upload["analysis_id"]),
                _wait_for_status(client, second_upload["analysis_id"]),
            )
            assert first_polls[-1]["status"] == "completed"
            assert second_polls[-1]["status"] == "completed"

    asyncio.run(scenario())


def test_saved_analysis_survives_restart_and_persists_annotations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        monkeypatch.setenv("PIANO_READER_DATA_DIR", str(tmp_path / "api-data"))
        monkeypatch.setattr(api, "run_analysis", lambda path, **_kwargs: _fake_result(Path(path)))
        audio = tmp_path / "my-song.wav"
        _write_silence_wav(audio)

        async with _client() as client:
            upload = await _post_audio(client, audio)
            analysis_id = upload["analysis_id"]
            await _wait_for_status(client, analysis_id)

            listing = await client.get("/api/analyses")
            assert listing.status_code == 200
            saved = listing.json()["analyses"]
            assert len(saved) == 1
            assert saved[0]["analysis_id"] == analysis_id
            assert saved[0]["original_filename"] == "my-song.wav"
            assert saved[0]["note_count"] == 1

            annotations = {
                "form_sections": [{"label": "Intro", "start_s": 0.0, "end_s": 1.0}],
                "chord_track": [{"label": "Cmaj7", "start_s": 0.0, "end_s": 1.0}],
            }
            saved_response = await client.put(f"/api/analyses/{analysis_id}/annotations", json=annotations)
            assert saved_response.status_code == 200, saved_response.text
            saved_result = saved_response.json()["result"]
            assert saved_result["form_sections"][0]["label"] == "Intro"
            assert saved_result["chord_track"][0]["label"] == "Cmaj7"
            assert saved_result["notes"] == _fake_result(audio)["notes"]
            assert saved_result["detected_timelines"]["form_sections"][0]["label"] == "Section 1"

            invalid = await client.put(
                f"/api/analyses/{analysis_id}/annotations",
                json={
                    "form_sections": [{"label": "Bad", "start_s": 0.8, "end_s": 0.2}],
                    "chord_track": annotations["chord_track"],
                },
            )
            assert invalid.status_code == 422

            api._reset_state_for_tests()
            recovered_status = await client.get(f"/api/analyses/{analysis_id}")
            assert recovered_status.status_code == 200
            assert recovered_status.json()["status"] == "completed"
            recovered_result = await client.get(f"/api/analyses/{analysis_id}/result")
            assert recovered_result.json()["form_sections"][0]["label"] == "Intro"
            assert recovered_result.json()["chord_track"][0]["label"] == "Cmaj7"
            recovered_audio = await client.get(f"/api/analyses/{analysis_id}/audio")
            assert recovered_audio.status_code == 200
            assert recovered_audio.content == audio.read_bytes()

            edited = await client.put(
                f"/api/analyses/{analysis_id}/annotations",
                json={
                    **annotations,
                    "melody_track": [{"label": "E", "start_s": 0.0, "end_s": 0.5}],
                    "overall_key": "C minor",
                    "form": "AAB",
                    "overall_notes": "Slow minor blues.\nWatch the turnaround voicings in the last chorus.",
                },
            )
            assert edited.status_code == 200, edited.text
            edited_result = edited.json()["result"]
            assert edited_result["melody_track"][0]["label"] == "E"
            assert edited_result["overall_key"] == "C minor"
            assert edited_result["form"] == "AAB"
            assert edited_result["overall_notes"].startswith("Slow minor blues.")
            reread = await client.get(f"/api/analyses/{analysis_id}/result")
            assert reread.json()["melody_track"][0]["label"] == "E"
            assert reread.json()["overall_key"] == "C minor"
            assert reread.json()["overall_notes"].endswith("last chorus.")

            oversized_notes = await client.put(
                f"/api/analyses/{analysis_id}/annotations",
                json={**annotations, "overall_notes": "x" * 4001},
            )
            assert oversized_notes.status_code == 422
            assert "overall_notes" in oversized_notes.json()["error"]

            deleted = await client.delete(f"/api/analyses/{analysis_id}")
            assert deleted.status_code == 200
            assert deleted.json()["status"] == "deleted"
            assert (await client.get(f"/api/analyses/{analysis_id}")).status_code == 404
            assert (await client.delete(f"/api/analyses/{analysis_id}")).status_code == 404
            listing_after = await client.get("/api/analyses")
            assert listing_after.json()["analyses"] == []

    asyncio.run(scenario())


def test_annotations_may_extend_past_last_note_to_audio_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        monkeypatch.setenv("PIANO_READER_DATA_DIR", str(tmp_path / "api-data"))
        monkeypatch.setattr(api, "run_analysis", lambda path, **_kwargs: _fake_result(Path(path)))
        # The fake result's last note ends at 1.0s; the recording runs on to 3.0s.
        audio = tmp_path / "silent-outro.wav"
        _write_silence_wav(audio, seconds=3.0)

        async with _client() as client:
            upload = await _post_audio(client, audio)
            analysis_id = upload["analysis_id"]
            await _wait_for_status(client, analysis_id)

            def sections_to(end_s: float) -> dict[str, Any]:
                return {
                    "chord_track": [],
                    "form_sections": [{"label": "Outro", "start_s": 0.0, "end_s": end_s}],
                }

            within_audio = await client.put(f"/api/analyses/{analysis_id}/annotations", json=sections_to(2.9))
            assert within_audio.status_code == 200, within_audio.text
            assert within_audio.json()["result"]["form_sections"][0]["end_s"] == 2.9

            past_audio = await client.put(f"/api/analyses/{analysis_id}/annotations", json=sections_to(4.0))
            assert past_audio.status_code == 422
            assert "ends after the recording" in past_audio.json()["error"]

    asyncio.run(scenario())


@pytest.mark.slow
def test_api_no_piano_silence_has_no_confident_labels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        monkeypatch.setenv("PIANO_READER_DATA_DIR", str(tmp_path / "api-data"))
        silence = tmp_path / "silence.wav"
        _write_silence_wav(silence, seconds=1.0)

        async with _client() as client:
            upload = await _post_audio(client, silence)
            await _wait_for_status(client, upload["analysis_id"], timeout_s=120.0)
            result_response = await client.get(f"/api/analyses/{upload['analysis_id']}/result")
            assert result_response.status_code == 200, result_response.text
            result = result_response.json()
            _schema_shape_ok(result)
            assert result["no_piano"] is True
            assert result["confidence"] == 0.0
            assert result["notes"] == []
            assert result["sections"] == []
            assert result["overall_key"] is None
            assert result["chords"] == []

    asyncio.run(scenario())
