from __future__ import annotations

import contextlib
import io
import tempfile
import urllib.request
import warnings
from dataclasses import dataclass
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from typing import Protocol

import numpy as np
import soundfile as sf

from backend.pipeline.decode import DecodedAudio, PipelineError

DEFAULT_ENGINE = "piano_transcription_inference"
BASIC_PITCH_ONNX_MODEL = (
    Path(__file__).resolve().parents[2]
    / "backend/.venv/lib/python3.11/site-packages/basic_pitch/saved_models/icassp_2022/nmp.onnx"
)
PTI_CHECKPOINT_PATH = Path.home() / "piano_transcription_inference_data/note_F1=0.9677_pedal_F1=0.9186.pth"
PTI_CHECKPOINT_URL = (
    "https://zenodo.org/record/4034264/files/"
    "CRNN_note_F1%3D0.9677_pedal_F1%3D0.9186.pth?download=1"
)


class TranscriptionError(PipelineError):
    """Raised when the selected transcription engine cannot produce note events."""


@dataclass(frozen=True)
class EngineInfo:
    name: str
    version: str | None


class Transcriber(Protocol):
    info: EngineInfo

    def ensure_weights(self) -> None:
        ...

    def transcribe(self, audio: DecodedAudio) -> list[dict]:
        ...


def _package_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def _clean_events(events: list[dict], duration_s: float) -> list[dict]:
    cleaned = []
    for event in events:
        onset = float(event["onset_s"])
        offset = float(event["offset_s"])
        if onset < 0.0 or onset > duration_s + 0.05:
            continue
        offset = min(max(offset, onset + 0.01), duration_s)
        if offset <= onset:
            continue
        cleaned.append(
            {
                "pitch": max(0, min(127, int(event["pitch"]))),
                "onset_s": round(onset, 6),
                "offset_s": round(offset, 6),
                "velocity": max(1, min(127, int(event.get("velocity", 64)))),
            }
        )
    return sorted(cleaned, key=lambda note: (note["onset_s"], note["pitch"], note["offset_s"]))


class BasicPitchTranscriber:
    """Basic Pitch ONNX adapter retained as an alternate engine."""

    info = EngineInfo(name="basic-pitch-onnx", version=_package_version("basic-pitch"))

    def __init__(self, model_path: Path = BASIC_PITCH_ONNX_MODEL) -> None:
        self.model_path = model_path
        self._model = None
        self._predict = None

    def ensure_weights(self) -> None:
        # The ONNX model ships inside the basic-pitch package; nothing to download.
        if not self.model_path.exists():
            raise TranscriptionError(f"Basic Pitch ONNX model not found: {self.model_path}")

    def _load(self) -> None:
        if self._model is not None and self._predict is not None:
            return
        if not self.model_path.exists():
            raise TranscriptionError(f"Basic Pitch ONNX model not found: {self.model_path}")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                from basic_pitch.inference import Model, predict

                self._model = Model(self.model_path)
                self._predict = predict

    def transcribe(self, audio: DecodedAudio) -> list[dict]:
        self._load()
        assert self._model is not None
        assert self._predict is not None

        with tempfile.NamedTemporaryFile(suffix=".wav") as handle:
            sf.write(handle.name, audio.samples, audio.sample_rate, subtype="PCM_16")
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    with contextlib.redirect_stdout(io.StringIO()):
                        _, _, note_events = self._predict(handle.name, model_or_model_path=self._model)
            except Exception as exc:
                raise TranscriptionError(f"Basic Pitch failed: {exc}") from exc

        events = [
            {
                "pitch": int(pitch),
                "onset_s": float(start),
                "offset_s": float(end),
                "velocity": int(round(127 * float(amplitude))),
            }
            for start, end, pitch, amplitude, _pitch_bend in note_events
        ]
        return _clean_events(events, audio.duration_s)


class PianoTranscriptionInferenceTranscriber:
    """PyTorch adapter used by default because it scored best on degraded fixtures."""

    info = EngineInfo(
        name="piano_transcription_inference",
        version=_package_version("piano-transcription-inference"),
    )

    def __init__(self, checkpoint_path: Path = PTI_CHECKPOINT_PATH) -> None:
        self.checkpoint_path = checkpoint_path
        self._transcriptor = None
        self._sample_rate = None

    def ensure_weights(self) -> None:
        self._ensure_checkpoint()

    def _ensure_checkpoint(self) -> None:
        if self.checkpoint_path.exists() and self.checkpoint_path.stat().st_size >= 160_000_000:
            return
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(PTI_CHECKPOINT_URL, self.checkpoint_path)

    def _load(self) -> None:
        if self._transcriptor is not None:
            return
        self._ensure_checkpoint()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                import torch
                from piano_transcription_inference import PianoTranscription, sample_rate

                self._sample_rate = int(sample_rate)
                self._transcriptor = PianoTranscription(
                    checkpoint_path=str(self.checkpoint_path),
                    device=torch.device("cpu"),
                )

    def transcribe(self, audio: DecodedAudio) -> list[dict]:
        self._load()
        assert self._transcriptor is not None
        assert self._sample_rate is not None

        samples = audio.samples
        if audio.sample_rate != self._sample_rate:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                import librosa

                samples = librosa.resample(
                    np.asarray(audio.samples, dtype=np.float32),
                    orig_sr=audio.sample_rate,
                    target_sr=self._sample_rate,
                )
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                result = self._transcriptor.transcribe(samples, None)
        except Exception as exc:
            raise TranscriptionError(f"piano_transcription_inference failed: {exc}") from exc

        events = [
            {
                "pitch": int(note["midi_note"]),
                "onset_s": float(note["onset_time"]),
                "offset_s": float(note["offset_time"]),
                "velocity": int(round(float(note["velocity"]))),
            }
            for note in result["est_note_events"]
        ]
        return _clean_events(events, audio.duration_s)


@lru_cache(maxsize=None)
def get_transcriber(engine: str = DEFAULT_ENGINE) -> Transcriber:
    normalized = engine.strip().lower()
    if normalized in {"basic-pitch", "basic_pitch", "basic-pitch-onnx", "basic_pitch_onnx"}:
        return BasicPitchTranscriber()
    if normalized in {"piano_transcription_inference", "piano-transcription-inference", "pti"}:
        return PianoTranscriptionInferenceTranscriber()
    raise TranscriptionError(f"unknown transcription engine '{engine}'")


def engine_info_json(transcriber: Transcriber) -> dict:
    return {"name": transcriber.info.name, "version": transcriber.info.version}


def prewarm(engine: str = DEFAULT_ENGINE) -> None:
    """Ensure the engine's model weights are cached locally.

    Invoked once during setup (run.sh) so that the analysis path is a pure cache
    hit and never performs an outbound download while serving a request.
    """
    get_transcriber(engine).ensure_weights()


if __name__ == "__main__":  # pragma: no cover - setup helper for run.sh
    import sys

    prewarm(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ENGINE)
