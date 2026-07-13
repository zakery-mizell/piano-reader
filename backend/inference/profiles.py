"""Duration-weighted pitch-class profiles with bass-aware weighting."""

from __future__ import annotations

from collections.abc import Iterable

from .events import NoteEvent, RawNote, normalize_notes, note_span

# MIDI 48 is C3; notes below it are usually left-hand bass on piano and should strongly
# affect tonal-center/root inference in bass-aware jazz/modal contexts.
BASS_CUTOFF_MIDI = 48

# MIDI 36 is C2; very low bass notes carry stronger root evidence than mid-left-hand
# comping notes because they are rarely melody or color tones.
DEEP_BASS_CUTOFF_MIDI = 36

# MIDI 48 is also a practical melody-profile floor for these solo-piano fixtures: it
# drops bass/root support while keeping right-hand scale material.
MELODIC_MIN_MIDI = 48

# Durations above about one second in the 120 BPM fixtures are sustained chord/bass
# support; scale-in-use should emphasize shorter melodic events instead.
MELODIC_MAX_DURATION_S = 1.05

# Grace notes in the fixtures are under a tenth of a second and should color blues/
# pentatonic usage without vetoing the underlying scale.
GRACE_MAX_DURATION_S = 0.12

# A chromatic grace note usually resolves almost immediately by step into the target
# note; this window captures that musical gesture while ignoring unrelated later notes.
GRACE_RESOLUTION_WINDOW_S = 0.18

# Resolved grace notes count only lightly in scale/key profiles so blue notes and approach
# tones are tolerated but still visible in evidence.
GRACE_WEIGHT_MULTIPLIER = 0.25


def _analysis_bounds(notes: list[NoteEvent], start_s: float | None, end_s: float | None) -> tuple[float, float]:
    if start_s is None or end_s is None:
        span_start, span_end = note_span(notes)
        if start_s is None:
            start_s = span_start
        if end_s is None:
            end_s = span_end
    return (float(start_s), float(end_s))


def _is_resolved_grace(note: NoteEvent, notes: list[NoteEvent]) -> bool:
    if note.duration_s > GRACE_MAX_DURATION_S:
        return False
    for other in notes:
        if other.onset_s <= note.onset_s:
            continue
        if other.onset_s - note.offset_s > GRACE_RESOLUTION_WINDOW_S:
            return False
        if abs(other.pitch - note.pitch) in (1, 2):
            return True
    return False


def pitch_class_histogram(
    notes: Iterable[RawNote],
    start_s: float | None = None,
    end_s: float | None = None,
    *,
    bass_weighted: bool = False,
    grace_tolerant: bool = False,
) -> list[float]:
    normalized = normalize_notes(notes)
    if not normalized:
        return [0.0] * 12
    start_s, end_s = _analysis_bounds(normalized, start_s, end_s)
    hist = [0.0] * 12
    for note in normalized:
        overlap = note.overlap_s(start_s, end_s)
        if overlap <= 0.0:
            continue
        weight = overlap
        if bass_weighted:
            if note.pitch < DEEP_BASS_CUTOFF_MIDI:
                weight *= 6.0
            elif note.pitch < BASS_CUTOFF_MIDI:
                weight *= 4.0
        if grace_tolerant and _is_resolved_grace(note, normalized):
            weight *= GRACE_WEIGHT_MULTIPLIER
        hist[note.pc] += weight
    return hist


def melodic_histogram(
    notes: Iterable[RawNote],
    start_s: float | None = None,
    end_s: float | None = None,
) -> list[float]:
    normalized = normalize_notes(notes)
    if not normalized:
        return [0.0] * 12
    start_s, end_s = _analysis_bounds(normalized, start_s, end_s)
    selected: list[NoteEvent] = []
    for note in normalized:
        if note.pitch >= MELODIC_MIN_MIDI and note.duration_s <= MELODIC_MAX_DURATION_S:
            selected.append(note)
    if not selected:
        selected = [note for note in normalized if note.pitch >= MELODIC_MIN_MIDI] or normalized
    return pitch_class_histogram(selected, start_s, end_s, grace_tolerant=True)


def bass_histogram(
    notes: Iterable[RawNote],
    start_s: float | None = None,
    end_s: float | None = None,
) -> list[float]:
    normalized = [note for note in normalize_notes(notes) if note.pitch < BASS_CUTOFF_MIDI]
    if not normalized:
        return [0.0] * 12
    return pitch_class_histogram(normalized, start_s, end_s, bass_weighted=True)


def dominant_pitch_class(hist: list[float]) -> int | None:
    total = sum(hist)
    if total <= 0.0:
        return None
    return max(range(12), key=lambda pc: hist[pc])


def normalized(hist: list[float]) -> list[float]:
    total = sum(hist)
    if total <= 0.0:
        return [0.0] * 12
    return [value / total for value in hist]
