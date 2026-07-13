from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from backend.analyze import analyze_audio
from backend.inference.theory import NOTE_NAME_TO_PC

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures"

MAJOR_FAMILY = {"major", "major_pentatonic", "mixolydian"}
MINOR_FAMILY = {"minor", "natural_minor", "minor_pentatonic", "dorian", "blues"}


def _manifest() -> dict:
    return json.loads((FIXTURE_ROOT / "manifest.json").read_text())


def _ground_truth(entry: dict) -> dict:
    return json.loads((FIXTURE_ROOT / entry["ground_truth_path"]).read_text())


def _mode_family(mode: str | None) -> str | None:
    if mode is None:
        return None
    normalized = mode.replace(" ", "_")
    if normalized in MAJOR_FAMILY:
        return "major"
    if normalized in MINOR_FAMILY:
        return "minor"
    return normalized


def _expected_root_pc(section: dict) -> int:
    scale = section["scales"][0]
    return NOTE_NAME_TO_PC[scale["root"]]


def _expected_family(section: dict) -> str:
    scale = section["scales"][0]
    return _mode_family(scale["kind"]) or ""


def _overlap(left: dict, right: dict) -> float:
    return max(0.0, min(float(left["end_s"]), float(right["end_s"])) - max(float(left["start_s"]), float(right["start_s"])))


def _matches_expected(produced: dict, expected: dict) -> bool:
    details = produced["key_details"]
    return details["root_pc"] == _expected_root_pc(expected) and _mode_family(details["mode"]) == _expected_family(expected)


@pytest.fixture(scope="session")
def e2e_results(tmp_path_factory: pytest.TempPathFactory) -> dict[tuple[str, str], dict]:
    out_dir = tmp_path_factory.mktemp("e2e-analysis")
    results: dict[tuple[str, str], dict] = {}
    for entry in _manifest()["fixtures"]:
        for kind, path_key in (("clean", "clean_audio_path"), ("degraded", "degraded_audio_path")):
            started = time.monotonic()
            # The manifest accuracy/latency floors are contract-calibrated against the
            # fixed piano_transcription_inference baseline (see the benchmark section of
            # README.md), so this harness pins that engine instead of tracking the
            # app-level default engine.
            result = analyze_audio(FIXTURE_ROOT / entry[path_key], engine="piano_transcription_inference")
            elapsed_s = time.monotonic() - started
            output_path = out_dir / kind / f"{entry['id']}.json"
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(json.dumps(result, indent=2) + "\n")
            results[(kind, entry["id"])] = {
                "result": result,
                "elapsed_s": elapsed_s,
                "output_path": output_path,
            }
    return results


@pytest.mark.slow
def test_full_pipeline_clean_manifest_reproduces_section_tonal_centers(e2e_results: dict) -> None:
    for entry in _manifest()["fixtures"]:
        expected_sections = _ground_truth(entry)["sections"]
        produced_sections = e2e_results[("clean", entry["id"])]["result"]["sections"]
        assert produced_sections, entry["id"]
        for expected in expected_sections:
            overlaps = [section for section in produced_sections if _overlap(section, expected) >= 1.0]
            assert overlaps, entry["id"]
            assert all(_matches_expected(section, expected) for section in overlaps), entry["id"]


@pytest.mark.slow
def test_full_pipeline_degraded_manifest_meets_section_accuracy_floor(e2e_results: dict) -> None:
    total = 0
    correct = 0
    misses: list[str] = []
    for entry in _manifest()["fixtures"]:
        expected_sections = _ground_truth(entry)["sections"]
        produced_sections = e2e_results[("degraded", entry["id"])]["result"]["sections"]
        assert produced_sections, entry["id"]
        for expected in expected_sections:
            total += 1
            best = max(produced_sections, key=lambda section: _overlap(section, expected))
            if _matches_expected(best, expected):
                correct += 1
            else:
                misses.append(f"{entry['id']} {expected['key']} -> {best['key']}")

    assert correct / total >= 0.80, misses


@pytest.mark.slow
def test_canonical_blues_overall_and_modulation_outputs(e2e_results: dict) -> None:
    canonical_clean = e2e_results[("clean", "d_dorian_canonical")]["result"]
    canonical_degraded = e2e_results[("degraded", "d_dorian_canonical")]["result"]
    assert canonical_clean["sections"][0]["key"] == "D dorian"
    assert canonical_degraded["sections"][0]["key"] in {"D dorian", "D minor"}

    blues = e2e_results[("clean", "f_12_bar_blues")]["result"]
    assert blues["form"] == "12-bar blues in F"
    assert blues["overall_key"] == "F blues"

    modulation = e2e_results[("clean", "c_to_g_modulation")]["result"]
    assert [item["label"] for item in modulation["local_keys"]] == ["C major", "G major"]
    assert modulation["modulations"] == [{"from": "C major", "to": "G major", "change_s": 32.0}]

    for fixture_id, expected in {
        "c_major_piece": "C major",
        "a_minor_piece": "A minor",
        "d_dorian_canonical": "D dorian",
        "d_dorian_bass_removed": "C major pentatonic",
        "f_12_bar_blues": "F blues",
        "block_chord_progression": "C major",
        "arpeggiated_chord_progression": "C major",
    }.items():
        assert e2e_results[("clean", fixture_id)]["result"]["overall_key"] == expected


@pytest.mark.slow
def test_long_form_runtime_bound_and_no_prefix_truncation(e2e_results: dict) -> None:
    entry = next(item for item in _manifest()["fixtures"] if item["id"] == "long_form_3min")
    duration_s = float(entry["duration_s"])
    run = e2e_results[("clean", "long_form_3min")]
    result = run["result"]

    assert run["elapsed_s"] <= duration_s * 2.0
    assert result["sections"]
    assert result["notes"]
    assert max(note["offset_s"] for note in result["notes"]) >= duration_s - 2.0
    assert result["sections"][-1]["end_s"] >= duration_s - 2.0
    assert result["status"] == "complete"
    assert result["no_piano"] is False


@pytest.mark.slow
def test_analysis_schema_surface(e2e_results: dict) -> None:
    result = e2e_results[("clean", "c_major_piece")]["result"]
    for key in [
        "tuning_offset_cents",
        "notes",
        "sections",
        "overall_key",
        "form",
        "confidence",
        "no_piano",
    ]:
        assert key in result
    assert result["notes"] == result["note_events"]
    section = result["sections"][0]
    assert {"start_s", "end_s", "key", "chords", "scales", "evidence"} <= set(section)
    assert "pitch_class_histogram" in section["evidence"]
    assert "bass_notes" in section["evidence"]
    assert len(section["evidence"]["pitch_class_histogram"]) == 12
