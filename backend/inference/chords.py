"""Chord detection for block and arpeggiated symbolic note events."""

from __future__ import annotations

from collections.abc import Iterable

from .events import NoteEvent, RawNote, normalize_notes, note_span
from .profiles import BASS_CUTOFF_MIDI, pitch_class_histogram
from .theory import CHORD_INTERVALS, chord_label, pc_name

# 6th chords are scored via bass disambiguation, not template competition, because their
# pitch-class sets are identical to a relative m7/m7b5 (maj6 rooted X == m7 rooted X+9;
# m6 rooted X == m7b5 rooted X+9). The base vocabulary therefore excludes 6/m6; a chord
# is only re-spelled as a 6th when the sounding bass points at the 6th root.
BASE_QUALITIES: tuple[str, ...] = ("maj", "min", "dim", "aug", "7", "maj7", "m7", "m7b5")

# Reinterpretation map: a base seventh whose bass sits a minor third below its root is the
# same pitch set as a 6th chord rooted on that bass note.
SIXTH_REINTERPRET: dict[str, str] = {"m7": "6", "m7b5": "m6"}

# A two-second harmonic window corresponds to one 4/4 bar at the fixture tempo and is
# long enough to gather a complete eighth-note arpeggio while still preserving blues bars.
HARMONIC_WINDOW_S = 2.0

# Pitch classes with less than this share are treated as ornament/noise for chord quality
# matching; this protects block chords from tiny melodic passing tones.
PRESENCE_SHARE = 0.045

# Missing chord tones are expensive because the target vocabulary is small and complete
# triad/seventh spellings are expected in the symbolic fixtures.
MISSING_TONE_PENALTY = 0.42

# Extra tones are allowed enough to collapse extensions/alterations to plain sevenths,
# but not enough to beat the intended compact quality.
EXTRA_TONE_PENALTY = 0.62

# Low-register root evidence is central to piano chord spelling and helps distinguish
# inversions or arpeggios with the same upper pitch classes.
BASS_ROOT_BONUS = 0.55

# Adjacent identical bar-level labels are merged for chord-track presentation, producing
# one event for a repeated two-bar block/arpeggio chord.
MERGE_GAP_TOLERANCE_S = 0.05


def _window_count(start_s: float, end_s: float, window_s: float) -> int:
    return max(1, int((end_s - start_s + window_s - 1e-9) // window_s))


def _quality_score(hist: list[float], root_pc: int, quality: str, bass_root_share: float) -> float:
    total = sum(hist)
    if total <= 0.0:
        return -999.0
    profile = [value / total for value in hist]
    chord_pcs = {(root_pc + interval) % 12 for interval in CHORD_INTERVALS[quality]}
    score = 0.0
    for interval in CHORD_INTERVALS[quality]:
        pc = (root_pc + interval) % 12
        if profile[pc] >= PRESENCE_SHARE:
            score += profile[pc]
        else:
            score -= MISSING_TONE_PENALTY
    score -= sum(profile[pc] for pc in range(12) if pc not in chord_pcs) * EXTRA_TONE_PENALTY
    score += bass_root_share * BASS_ROOT_BONUS
    return score


def _event_bass_pc(notes: list[NoteEvent], start_s: float, end_s: float) -> int | None:
    """Duration-weighted pitch class of the lowest sounding notes during the event.

    The bass note decides 6th-vs-relative-7th spelling, so we look only at the lowest
    register actually sounding in the window (a minor-third band above the lowest note),
    weighting by how long each note is held so a sustained bass wins over passing tones.
    """

    overlapping = [(note, note.overlap_s(start_s, end_s)) for note in notes]
    overlapping = [(note, overlap) for note, overlap in overlapping if overlap > 0.0]
    if not overlapping:
        return None
    min_pitch = min(note.pitch for note, _ in overlapping)
    weights: dict[int, float] = {}
    for note, overlap in overlapping:
        if note.pitch <= min_pitch + 3:
            weights[note.pc] = weights.get(note.pc, 0.0) + overlap
    if not weights:
        return None
    return max(weights, key=lambda pc: weights[pc])


def _apply_bass_disambiguation(best: dict, bass_pc: int | None) -> dict:
    """Re-spell a relative m7/m7b5 as a 6th chord when the bass names the 6th root.

    When the bass is ambiguous (no clear low-register root, or it already matches the
    seventh's own root) we keep the previous m7/m7b5 spelling, as the vocabulary decision
    prescribes; we only promote to a 6th when the bass unambiguously points at it.
    """

    sixth_quality = SIXTH_REINTERPRET.get(best["quality"])
    if sixth_quality is None or bass_pc is None:
        return best
    sixth_root = (best["root_pc"] + 3) % 12
    if bass_pc != sixth_root:
        return best
    return {
        **best,
        "root_pc": sixth_root,
        "root": pc_name(sixth_root),
        "quality": sixth_quality,
        "label": chord_label(sixth_root, sixth_quality),
    }


def identify_chord(notes: Iterable[RawNote], start_s: float | None = None, end_s: float | None = None) -> dict | None:
    normalized = normalize_notes(notes)
    if not normalized:
        return None
    if start_s is None or end_s is None:
        span_start, span_end = note_span(normalized)
        start_s = span_start if start_s is None else start_s
        end_s = span_end if end_s is None else end_s
    hist = pitch_class_histogram(normalized, start_s, end_s, bass_weighted=True)
    bass_hist = pitch_class_histogram([note for note in normalized if note.pitch < BASS_CUTOFF_MIDI], start_s, end_s)
    bass_total = sum(bass_hist)
    best: dict | None = None
    for root_pc in range(12):
        bass_root_share = bass_hist[root_pc] / bass_total if bass_total > 0.0 else 0.0
        for quality in BASE_QUALITIES:
            score = _quality_score(hist, root_pc, quality, bass_root_share)
            candidate = {
                "root_pc": root_pc,
                "root": pc_name(root_pc),
                "quality": quality,
                "label": chord_label(root_pc, quality),
                "score": round(score, 6),
            }
            if best is None or score > best["score"]:
                best = candidate
    if best is None:
        return None
    return _apply_bass_disambiguation(best, _event_bass_pc(normalized, start_s, end_s))


def _bar_chords(notes: list, window_s: float) -> list[dict]:
    if not notes:
        return []
    start_s, end_s = note_span(notes)
    start_s = 0.0 if start_s > 0.0 else start_s
    count = _window_count(start_s, end_s, window_s)
    chords: list[dict] = []
    for index in range(count):
        window_start = round(start_s + index * window_s, 4)
        window_end = min(end_s, window_start + window_s)
        chord = identify_chord(notes, window_start, window_end)
        if chord is None:
            continue
        chords.append({**chord, "start_s": round(window_start, 4), "end_s": round(window_end, 4)})
    return chords


def _merge_repeated(chords: list[dict]) -> list[dict]:
    merged: list[dict] = []
    for chord in chords:
        if (
            merged
            and merged[-1]["root_pc"] == chord["root_pc"]
            and merged[-1]["quality"] == chord["quality"]
            and chord["start_s"] - merged[-1]["end_s"] <= MERGE_GAP_TOLERANCE_S
        ):
            merged[-1]["end_s"] = chord["end_s"]
            merged[-1]["score"] = round((merged[-1]["score"] + chord["score"]) / 2.0, 6)
        else:
            merged.append(dict(chord))
    return merged


def detect_chords(
    notes: Iterable[RawNote],
    *,
    window_s: float = HARMONIC_WINDOW_S,
    merge_repeats: bool = True,
) -> list[dict]:
    normalized = normalize_notes(notes)
    chords = _bar_chords(normalized, window_s)
    if merge_repeats:
        chords = _merge_repeated(chords)
    return chords
