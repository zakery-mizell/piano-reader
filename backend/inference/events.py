"""Note-event normalization for the symbolic inference engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence


@dataclass(frozen=True)
class NoteEvent:
    pitch: int
    onset_s: float
    offset_s: float
    velocity: int = 80

    @property
    def duration_s(self) -> float:
        return max(0.0, self.offset_s - self.onset_s)

    @property
    def pc(self) -> int:
        return self.pitch % 12

    def overlap_s(self, start_s: float, end_s: float) -> float:
        return max(0.0, min(self.offset_s, end_s) - max(self.onset_s, start_s))

    def shifted(self, semitones: int) -> "NoteEvent":
        return NoteEvent(
            pitch=self.pitch + semitones,
            onset_s=self.onset_s,
            offset_s=self.offset_s,
            velocity=self.velocity,
        )

    def clipped(self, start_s: float, end_s: float) -> "NoteEvent | None":
        onset = max(self.onset_s, start_s)
        offset = min(self.offset_s, end_s)
        if offset <= onset:
            return None
        return NoteEvent(self.pitch, onset - start_s, offset - start_s, self.velocity)

    def as_dict(self) -> dict:
        return {
            "pitch": self.pitch,
            "onset_s": round(self.onset_s, 4),
            "offset_s": round(self.offset_s, 4),
            "velocity": self.velocity,
        }


RawNote = NoteEvent | Mapping[str, float | int]


def normalize_notes(notes: Iterable[RawNote]) -> list[NoteEvent]:
    normalized: list[NoteEvent] = []
    for raw in notes:
        if isinstance(raw, NoteEvent):
            note = raw
        else:
            note = NoteEvent(
                pitch=int(raw["pitch"]),
                onset_s=float(raw["onset_s"]),
                offset_s=float(raw["offset_s"]),
                velocity=int(raw.get("velocity", 80)),
            )
        if note.offset_s <= note.onset_s:
            continue
        if not 0 <= note.pitch <= 127:
            raise ValueError(f"pitch out of MIDI range: {note.pitch}")
        normalized.append(note)
    return sorted(normalized, key=lambda event: (event.onset_s, event.pitch, event.offset_s))


def transpose_notes(notes: Iterable[RawNote], semitones: int) -> list[NoteEvent]:
    shifted = [note.shifted(semitones) for note in normalize_notes(notes)]
    for note in shifted:
        if not 0 <= note.pitch <= 127:
            raise ValueError(f"transposition moves pitch out of MIDI range: {note.pitch}")
    return shifted


def clip_notes(notes: Sequence[RawNote], start_s: float, end_s: float) -> list[NoteEvent]:
    clipped: list[NoteEvent] = []
    for note in normalize_notes(notes):
        section_note = note.clipped(start_s, end_s)
        if section_note is not None:
            clipped.append(section_note)
    return clipped


def note_span(notes: Iterable[RawNote]) -> tuple[float, float]:
    normalized = normalize_notes(notes)
    if not normalized:
        return (0.0, 0.0)
    return (min(note.onset_s for note in normalized), max(note.offset_s for note in normalized))
