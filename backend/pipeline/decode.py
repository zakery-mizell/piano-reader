from __future__ import annotations

import math
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np

FFMPEG = Path("/opt/homebrew/bin/ffmpeg")
FFPROBE = Path("/opt/homebrew/bin/ffprobe")
SUPPORTED_EXTENSIONS = {".wav", ".mp3", ".m4a"}
DEFAULT_SAMPLE_RATE = 44_100
MIN_DECODED_DURATION_S = 0.05
WAV_SIZE_TOLERANCE_BYTES = 8


class PipelineError(RuntimeError):
    """Base class for user-facing pipeline failures."""


class DecodeError(PipelineError):
    """Raised when audio cannot be decoded into mono PCM."""


@dataclass(frozen=True)
class DecodedAudio:
    samples: np.ndarray
    sample_rate: int
    source_path: Path

    @property
    def duration_s(self) -> float:
        return float(len(self.samples) / self.sample_rate) if self.sample_rate else 0.0


def ffmpeg_path() -> str:
    if FFMPEG.exists():
        return str(FFMPEG)
    tool = shutil.which("ffmpeg")
    if not tool:
        raise DecodeError("ffmpeg is required but was not found")
    return tool


def probe_duration_s(path: Path | str) -> float:
    """Container-declared duration of an audio file in seconds; 0.0 when unknown.

    A cheap header probe (no PCM decode) for callers that only need the length,
    e.g. validating that annotations stay within the recording.
    """
    audio_path = Path(path)
    if not audio_path.is_file():
        return 0.0
    tool = str(FFPROBE) if FFPROBE.exists() else shutil.which("ffprobe")
    if not tool:
        return 0.0
    command = [
        tool,
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    try:
        result = subprocess.run(command, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        value = float(result.stdout.strip())
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return 0.0
    return value if math.isfinite(value) and value > 0 else 0.0


def _clean_ffmpeg_error(stderr: bytes) -> str:
    text = stderr.decode("utf-8", errors="replace")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return "ffmpeg exited without decoding audio"
    for line in reversed(lines):
        lower = line.lower()
        if "error" in lower or "invalid" in lower or "could not" in lower or "moov atom" in lower:
            return line
    return lines[-1]


def _validate_wav_container(audio_path: Path) -> None:
    if audio_path.suffix.lower() != ".wav":
        return

    file_size = audio_path.stat().st_size
    if file_size < 12:
        return

    with audio_path.open("rb") as handle:
        header = handle.read(12)
        if len(header) < 12 or header[:4] != b"RIFF":
            return
        if header[8:12] != b"WAVE":
            raise DecodeError("could not decode audio: invalid WAV container")

        declared_riff_end = int.from_bytes(header[4:8], "little") + 8
        if declared_riff_end > file_size + WAV_SIZE_TOLERANCE_BYTES:
            raise DecodeError("could not decode audio: WAV container is truncated")

        offset = 12
        found_data = False
        while offset + 8 <= file_size:
            handle.seek(offset)
            chunk_header = handle.read(8)
            if len(chunk_header) < 8:
                break
            chunk_id = chunk_header[:4]
            chunk_size = int.from_bytes(chunk_header[4:8], "little")
            chunk_data_start = offset + 8
            chunk_data_end = chunk_data_start + chunk_size
            if chunk_data_end > file_size + WAV_SIZE_TOLERANCE_BYTES:
                label = chunk_id.decode("ascii", errors="replace").strip() or "unknown"
                raise DecodeError(f"could not decode audio: WAV {label} chunk is truncated")
            if chunk_id == b"data":
                found_data = True
                break
            offset = chunk_data_end + (chunk_size % 2)

        if not found_data:
            raise DecodeError("could not decode audio: WAV data chunk is missing")


def decode_audio(path: Path | str, sample_rate: int = DEFAULT_SAMPLE_RATE) -> DecodedAudio:
    audio_path = Path(path)
    suffix = audio_path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise DecodeError(f"unsupported audio extension '{audio_path.suffix or '<none>'}'; supported: {supported}")
    if not audio_path.exists():
        raise DecodeError(f"input file does not exist: {audio_path}")
    if not audio_path.is_file():
        raise DecodeError(f"input path is not a file: {audio_path}")
    _validate_wav_container(audio_path)

    command = [
        ffmpeg_path(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(audio_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(sample_rate),
        "-f",
        "f32le",
        "-acodec",
        "pcm_f32le",
        "pipe:1",
    ]
    try:
        result = subprocess.run(command, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        raise DecodeError(f"could not run ffmpeg: {exc}") from exc

    if result.returncode != 0:
        raise DecodeError(f"could not decode audio: {_clean_ffmpeg_error(result.stderr)}")
    if result.stderr.strip():
        raise DecodeError(f"could not decode audio: {_clean_ffmpeg_error(result.stderr)}")
    if not result.stdout:
        raise DecodeError("could not decode audio: no PCM samples were produced")
    if len(result.stdout) % np.dtype(np.float32).itemsize:
        raise DecodeError("could not decode audio: incomplete PCM sample data was produced")

    samples = np.frombuffer(result.stdout, dtype=np.float32).copy()
    if samples.size == 0 or not np.any(np.isfinite(samples)):
        raise DecodeError("could not decode audio: no finite PCM samples were produced")
    if samples.size < int(sample_rate * MIN_DECODED_DURATION_S):
        raise DecodeError("could not decode audio: decoded audio is too short")
    samples = np.nan_to_num(samples, copy=False)
    return DecodedAudio(samples=samples, sample_rate=sample_rate, source_path=audio_path)
