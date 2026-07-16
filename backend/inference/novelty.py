"""Texture-novelty section detection (symbolic Foote novelty).

Key-window sections catch modulations, and chorus detection catches strict repeats,
but a through-formed piece changes section by texture: register, density, dynamics,
and pitch content shift together even when the key does not. This module scores that
directly: frame the note stream into feature vectors, build a self-similarity matrix,
and slide a checkerboard kernel along its diagonal (Foote 2000, applied to symbolic
features instead of audio). Novelty peaks are section boundaries.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from .events import RawNote, normalize_notes, note_span

# Three-second frames on a one-second hop: long enough to capture texture (several
# notes), short enough to place a boundary within a couple of seconds.
FRAME_WINDOW_S = 3.0
FRAME_HOP_S = 1.0

# Checkerboard kernel half-width in frames: six seconds of context on each side is
# roughly a phrase, which is the scale at which humans hear "a new section".
KERNEL_HALF_WIDTH = 6

# Peaks must rise above mean + 0.5 std of the novelty curve; below that the curve is
# tracking phrase-level motion, not section changes.
PEAK_STD_THRESHOLD = 0.5

# Two section boundaries within eight seconds would imply a section shorter than a
# phrase; the stronger peak wins.
MIN_BOUNDARY_SPACING_S = 8.0

# Feature scaling: register and density are normalized into rough [0, 1] ranges so
# neither dominates the 12 chroma dimensions.
REGISTER_CENTER_MIDI = 60
REGISTER_SPAN = 24.0
DENSITY_NORM_NOTES_PER_S = 8.0


def _frame_features(notes: list, start_s: float, end_s: float) -> list[float] | None:
    inside = [note for note in notes if note.onset_s < end_s and note.offset_s > start_s]
    if not inside:
        return None
    chroma = [0.0] * 12
    for note in inside:
        chroma[note.pitch % 12] += max(0.0, min(note.offset_s, end_s) - max(note.onset_s, start_s))
    total = sum(chroma) or 1.0
    chroma = [value / total for value in chroma]
    pitches = [note.pitch for note in inside]
    onsets = sum(1 for note in inside if start_s <= note.onset_s < end_s)
    register = (sum(pitches) / len(pitches) - REGISTER_CENTER_MIDI) / REGISTER_SPAN
    density = onsets / (end_s - start_s) / DENSITY_NORM_NOTES_PER_S
    velocity = sum(note.velocity for note in inside) / len(inside) / 127.0
    low = (min(pitches) - 36) / 48.0
    return chroma + [register, density, velocity, low]


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm <= 0.0 or right_norm <= 0.0:
        return 0.0
    return dot / (left_norm * right_norm)


def novelty_boundaries(notes: Iterable[RawNote]) -> list[float]:
    """Section-boundary times from texture novelty; empty when nothing stands out."""

    normalized = normalize_notes(notes)
    if not normalized:
        return []
    start_s, end_s = note_span(normalized)
    frames: list[list[float]] = []
    times: list[float] = []
    cursor = start_s
    while cursor + FRAME_WINDOW_S <= end_s:
        features = _frame_features(normalized, cursor, cursor + FRAME_WINDOW_S)
        if features is not None:
            frames.append(features)
            times.append(cursor + FRAME_WINDOW_S / 2)
        cursor += FRAME_HOP_S
    count = len(frames)
    if count < KERNEL_HALF_WIDTH * 3:
        return []

    similarity = [[_cosine(frames[i], frames[j]) for j in range(count)] for i in range(count)]
    novelty: list[float] = []
    for i in range(count):
        within = cross = 0.0
        within_n = cross_n = 0
        for a in range(KERNEL_HALF_WIDTH):
            for b in range(KERNEL_HALF_WIDTH):
                before_a, after_b = i - 1 - a, i + b
                if before_a >= 0 and after_b < count:
                    cross += similarity[before_a][after_b]
                    cross_n += 1
                before_b = i - 1 - b
                if before_a >= 0 and before_b >= 0:
                    within += similarity[before_a][before_b]
                    within_n += 1
                after_a = i + a
                if after_a < count and i + b < count:
                    within += similarity[after_a][i + b]
                    within_n += 1
        novelty.append(within / within_n - cross / cross_n if within_n and cross_n else 0.0)

    mean = sum(novelty) / count
    std = math.sqrt(sum((value - mean) ** 2 for value in novelty) / count)
    threshold = mean + PEAK_STD_THRESHOLD * std
    boundaries: list[float] = []
    for i in range(2, count - 2):
        window = novelty[max(0, i - 4) : i + 5]
        if novelty[i] >= max(window) and novelty[i] > threshold:
            if not boundaries or times[i] - boundaries[-1] >= MIN_BOUNDARY_SPACING_S:
                boundaries.append(round(times[i], 3))
    return boundaries


def novelty_sections(notes: Iterable[RawNote]) -> list[dict]:
    """Gapless labeled sections over the note span from novelty boundaries."""

    normalized = normalize_notes(notes)
    if not normalized:
        return []
    start_s, end_s = note_span(normalized)
    boundaries = [b for b in novelty_boundaries(normalized) if start_s + 4.0 < b < end_s - 4.0]
    if not boundaries:
        return []
    edges = [round(start_s, 3), *boundaries, round(end_s, 3)]
    return [
        {"start_s": a, "end_s": b, "label": f"Section {index + 1}"}
        for index, (a, b) in enumerate(zip(edges, edges[1:], strict=False))
    ]
