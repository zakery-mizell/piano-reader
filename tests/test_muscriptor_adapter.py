from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from backend.pipeline.decode import DecodedAudio
from backend.pipeline.transcribe import (
    MuscriptorTranscriber,
    TranscriptionError,
    canonical_engine_name,
)


def test_muscriptor_adapter_converts_streamed_notes_without_velocity() -> None:
    from muscriptor.events import NoteEndEvent, NoteStartEvent, ProgressEvent

    first = NoteStartEvent(pitch=60, start_time=0.1, index=0, instrument="acoustic_piano")
    second = NoteStartEvent(pitch=64, start_time=0.2, index=1, instrument="acoustic_piano")

    class FakeModel:
        def transcribe(self, *_args, **kwargs):
            assert kwargs["instruments"] == ["acoustic_piano"]
            assert kwargs["batch_size"] == 1
            yield ProgressEvent(completed=0, total=1)
            yield first
            yield second
            yield NoteEndEvent(end_time=0.7, start_event=first)
            yield NoteEndEvent(end_time=0.9, start_event=second)

    transcriber = MuscriptorTranscriber("large")
    transcriber._model = FakeModel()
    audio = DecodedAudio(
        samples=np.zeros(44_100, dtype=np.float32),
        sample_rate=44_100,
        source_path=Path("test.wav"),
    )

    assert transcriber.transcribe(audio) == [
        {"pitch": 60, "onset_s": 0.1, "offset_s": 0.7, "velocity": 64},
        {"pitch": 64, "onset_s": 0.2, "offset_s": 0.9, "velocity": 64},
    ]


def test_muscriptor_requires_pre_downloaded_weights(tmp_path: Path) -> None:
    transcriber = MuscriptorTranscriber("large", weights_path=tmp_path / "missing.safetensors")
    with pytest.raises(TranscriptionError, match="weights are not downloaded"):
        transcriber.ensure_weights()


@pytest.mark.parametrize(
    ("alias", "expected"),
    [
        ("mirelo", "muscriptor-large"),
        ("mirelo-large", "muscriptor-large"),
        ("muscriptor", "muscriptor-large"),
        ("pti", "piano_transcription_inference"),
    ],
)
def test_engine_aliases(alias: str, expected: str) -> None:
    assert canonical_engine_name(alias) == expected
