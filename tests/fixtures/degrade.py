from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from scipy.signal import butter, fftconvolve, sosfiltfilt

ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "manifest.json"
FFMPEG = Path("/opt/homebrew/bin/ffmpeg")

NOISE_SNR_DB = 19.0
BANDPASS_LOW_HZ = 150.0
BANDPASS_HIGH_HZ = 8000.0
DETUNE_CENTS_MIN = 20.0
DETUNE_CENTS_MAX = 40.0
IR_DECAY_SECONDS = 0.18
REVERB_WET = 0.22
BASE_SEED = 20260709


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        raise SystemExit("Missing manifest.json. Run tests/fixtures/generate_fixtures.py first.")
    return json.loads(MANIFEST_PATH.read_text())


def stable_seed(fixture_id: str) -> int:
    digest = hashlib.sha256(f"{BASE_SEED}:{fixture_id}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def draw_detune_cents(fixture_id: str) -> float:
    rng = np.random.default_rng(stable_seed(fixture_id))
    return float(rng.uniform(DETUNE_CENTS_MIN, DETUNE_CENTS_MAX))


def small_room_ir(sample_rate: int) -> np.ndarray:
    length = int(IR_DECAY_SECONDS * sample_rate)
    rng = np.random.default_rng(BASE_SEED)
    ir = np.zeros(length, dtype=np.float64)
    ir[0] = 1.0
    for delay_ms, gain in [(11, 0.42), (23, 0.28), (41, 0.18), (67, 0.11), (103, 0.07)]:
        index = int(delay_ms * sample_rate / 1000.0)
        if index < length:
            ir[index] += gain
    tail = rng.normal(0.0, 1.0, length) * np.exp(-np.arange(length) / (0.045 * sample_rate)) * 0.025
    ir += tail
    ir /= max(np.sqrt(np.sum(ir * ir)), 1e-12)
    return ir


def band_limit(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    high = min(BANDPASS_HIGH_HZ, sample_rate / 2 - 100.0)
    sos = butter(4, [BANDPASS_LOW_HZ, high], btype="bandpass", fs=sample_rate, output="sos")
    return sosfiltfilt(sos, audio)


def apply_degradation(audio: np.ndarray, sample_rate: int, fixture_id: str) -> tuple[np.ndarray, dict]:
    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)
    audio = audio.astype(np.float64, copy=False)

    detune_cents = draw_detune_cents(fixture_id)
    shifted = librosa.effects.pitch_shift(audio, sr=sample_rate, n_steps=detune_cents / 100.0)
    shifted = shifted[: len(audio)]
    if len(shifted) < len(audio):
        shifted = np.pad(shifted, (0, len(audio) - len(shifted)))

    filtered = band_limit(shifted, sample_rate)
    ir = small_room_ir(sample_rate)
    wet = fftconvolve(filtered, ir, mode="full")[: len(filtered)]
    reverbed = (1.0 - REVERB_WET) * filtered + REVERB_WET * wet

    rng = np.random.default_rng(stable_seed(f"{fixture_id}:noise"))
    signal_power = float(np.mean(reverbed * reverbed))
    noise_power = signal_power / (10 ** (NOISE_SNR_DB / 10.0))
    noise = rng.normal(0.0, np.sqrt(noise_power), len(reverbed))
    degraded = reverbed + noise
    measured_snr = 10.0 * np.log10(signal_power / max(float(np.mean(noise * noise)), 1e-18))

    peak = float(np.max(np.abs(degraded)))
    if peak > 0.98:
        degraded = degraded * (0.98 / peak)

    metadata = {
        "fixture_id": fixture_id,
        "noise_snr_db": round(float(measured_snr), 4),
        "target_noise_snr_db": NOISE_SNR_DB,
        "bandpass_low_hz": BANDPASS_LOW_HZ,
        "bandpass_high_hz": BANDPASS_HIGH_HZ,
        "detune_cents": round(detune_cents, 4),
        "detune_cents_range": [DETUNE_CENTS_MIN, DETUNE_CENTS_MAX],
        "small_room_ir": {
            "decay_seconds": IR_DECAY_SECONDS,
            "wet_mix": REVERB_WET,
            "early_reflection_ms": [11, 23, 41, 67, 103],
        },
        "base_seed": BASE_SEED,
    }
    return degraded.astype(np.float32), metadata


def ffmpeg_path() -> str:
    if FFMPEG.exists():
        return str(FFMPEG)
    tool = shutil.which("ffmpeg")
    if not tool:
        raise SystemExit("Missing ffmpeg")
    return tool


def encode_audio(input_path: Path, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    codec_args = ["-codec:a", "libmp3lame", "-q:a", "2"] if output_path.suffix == ".mp3" else ["-codec:a", "aac", "-b:a", "192k"]
    command = [ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(input_path), *codec_args, str(output_path)]
    subprocess.run(command, check=True)
    print(f"encoded {output_path.relative_to(ROOT)}")


def degrade_fixture(entry: dict) -> None:
    input_path = ROOT / entry["clean_audio_path"]
    output_path = ROOT / entry["degraded_audio_path"]
    metadata_path = output_path.with_suffix(".degradation.json")
    if not input_path.exists():
        raise SystemExit(f"Missing clean render: {input_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    audio, sample_rate = sf.read(input_path, always_2d=False)
    degraded, metadata = apply_degradation(audio, sample_rate, entry["id"])
    sf.write(output_path, degraded, sample_rate, subtype="PCM_16")
    metadata_path.write_text(json.dumps(metadata, indent=2) + "\n")
    print(f"degraded {output_path.relative_to(ROOT)} snr={metadata['noise_snr_db']}dB detune={metadata['detune_cents']}c")


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply pinned phone-like degradation to fixture renders.")
    parser.add_argument("--fixture", help="Degrade only one fixture id.")
    parser.add_argument("--skip-encode", action="store_true")
    args = parser.parse_args()

    manifest = load_manifest()
    entries = [entry for entry in manifest["fixtures"] if not args.fixture or entry["id"] == args.fixture]
    if not entries:
        raise SystemExit(f"No fixture matched: {args.fixture}")

    for entry in entries:
        degrade_fixture(entry)

    if not args.skip_encode:
        for entry in entries:
            for encoded_path in entry.get("degraded_encoded_paths", []):
                encode_audio(ROOT / entry["degraded_audio_path"], ROOT / encoded_path)


if __name__ == "__main__":
    main()

