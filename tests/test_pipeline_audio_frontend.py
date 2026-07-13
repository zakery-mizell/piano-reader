from __future__ import annotations

import json
import random
import wave
from pathlib import Path

import numpy as np
import pytest

from backend.pipeline.decode import DecodeError, decode_audio
from backend.pipeline.tuning import estimate_tuning_offset_cents

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures"


def _write_silence_wav(path: Path, *, seconds: float = 1.0, sample_rate: int = 44_100) -> None:
    frame_count = int(seconds * sample_rate)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(b"\x00\x00" * frame_count)


def test_decode_accepts_fixture_wav_mp3_and_m4a() -> None:
    for relative_path in [
        "renders/clean/c_major_piece.wav",
        "renders/clean/c_major_piece.mp3",
        "renders/clean/c_major_piece.m4a",
    ]:
        decoded = decode_audio(FIXTURE_ROOT / relative_path)
        assert decoded.sample_rate == 44_100
        assert decoded.samples.ndim == 1
        assert decoded.duration_s > 30.0


def test_decode_rejects_unsupported_extension(tmp_path: Path) -> None:
    text_file = tmp_path / "not-audio.txt"
    text_file.write_text("not audio\n")

    with pytest.raises(DecodeError, match="unsupported audio extension"):
        decode_audio(text_file)


def test_decode_rejects_corrupt_supported_audio(tmp_path: Path) -> None:
    corrupt = tmp_path / "corrupt.wav"
    corrupt.write_bytes(b"RIFF")

    with pytest.raises(DecodeError, match="could not decode audio"):
        decode_audio(corrupt)


def test_decode_rejects_truncated_fixture_wavs(tmp_path: Path) -> None:
    source = FIXTURE_ROOT / "renders/clean/c_major_piece.wav"
    source_bytes = source.read_bytes()

    for byte_count in (16, 64, 4096):
        truncated = tmp_path / f"c_major_piece.truncated{byte_count}.wav"
        truncated.write_bytes(source_bytes[:byte_count])

        with pytest.raises(DecodeError, match="could not decode audio"):
            decode_audio(truncated)


def test_decode_rejects_random_bytes_wav(tmp_path: Path) -> None:
    random_wav = tmp_path / "random.wav"
    random_wav.write_bytes(random.Random(20260709).randbytes(4096))

    with pytest.raises(DecodeError, match="could not decode audio"):
        decode_audio(random_wav)


def test_decode_accepts_valid_silence_wav(tmp_path: Path) -> None:
    silence = tmp_path / "silence.wav"
    _write_silence_wav(silence, seconds=1.0)

    decoded = decode_audio(silence)

    assert decoded.sample_rate == 44_100
    assert decoded.duration_s == pytest.approx(1.0, abs=0.01)
    assert np.max(np.abs(decoded.samples)) == 0.0


def test_tuning_estimate_matches_degraded_fixture_metadata() -> None:
    degraded_path = FIXTURE_ROOT / "renders/degraded/c_major_piece.wav"
    metadata = json.loads(degraded_path.with_suffix(".degradation.json").read_text())
    decoded = decode_audio(degraded_path)

    estimated = estimate_tuning_offset_cents(decoded.samples, decoded.sample_rate)
    assert abs(estimated - metadata["detune_cents"]) <= 10.0
