"""Chorus detection: find a repeating harmonic period in real time, then a bar grid.

The fixed-window chord detector assumes the fixture tempo (2 s bars). Real takes have
arbitrary tempos and may start mid-file, so form detection on recordings works in two
steps: (1) find the chorus period by chroma self-similarity — how long until the
harmony repeats — and (2) find the bar grid inside that period by testing musically
common bar counts and keeping the one whose per-bar chords agree across choruses.
Nothing here quantizes the notes themselves; the grid only labels time ranges.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from .chords import identify_chord
from .events import RawNote, normalize_notes, note_span
from .profiles import pitch_class_histogram
from .theory import chord_label

# One-second chroma frames on a half-second hop localize the repeat to within a beat at
# slow-blues tempos while smoothing over individual eighth notes.
CHROMA_WINDOW_S = 1.0
CHROMA_HOP_S = 0.5

# A chorus shorter than 8 s would mean an 8-bar form above 240 bpm; longer than 48 s
# exceeds what a take can establish twice. Outside this range a repeat is either a
# figure-level vamp or unverifiable.
MIN_PERIOD_S = 8.0
MAX_PERIOD_S = 48.0

# Mean cosine similarity between each frame and its counterpart one period later.
# 0.55 tolerates melodic variation between choruses while rejecting through-composed
# material, whose lagged self-similarity hovers near the chance level.
MIN_PERIOD_SIMILARITY = 0.55

# Periods scoring within this of the best are considered ties; the smallest such period
# wins because a true period P also scores high at its multiples 2P, 3P, ...
PERIOD_TIE_TOLERANCE = 0.04

# The take must contain (almost) two full choruses; 1.9 admits a final chorus whose
# last bar is cut short by the recording ending.
MIN_CYCLES = 1.9

# Blues and song forms overwhelmingly use 8, 12, or 16 bars per chorus.
BAR_COUNT_CANDIDATES = (8, 12, 16)

# Share of bar slots whose detected root agrees across choruses for a grid to count as
# the actual meter; below this the subdivision is misaligned or the harmony is unstable.
MIN_BAR_AGREEMENT = 0.6

# The grid phase is searched forward from the first onset by up to one full bar in
# eighth-of-a-bar steps: a take often opens with a short anacrusis, so the first full
# bar (the chorus downbeat) can begin up to a bar after the first sounding note.
PHASE_STEPS = 8

# Bar counts are compared on agreement + harmonic purity (mean per-bar chord score):
# a too-fine grid keeps purity but subdivides needlessly, a too-coarse grid mixes two
# chords in one window and loses purity. Within this tie band of the best combined
# score, the coarsest grid wins (minimum-description preference).
BAR_COUNT_TIE_TOLERANCE = 0.02


def _chroma_frames(notes: list, start_s: float, end_s: float) -> list[list[float]]:
    frames: list[list[float]] = []
    cursor = start_s
    while cursor < end_s - CHROMA_WINDOW_S * 0.5:
        frames.append(pitch_class_histogram(notes, cursor, cursor + CHROMA_WINDOW_S))
        cursor += CHROMA_HOP_S
    return frames


def _cosine(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm <= 0.0 or right_norm <= 0.0:
        return 0.0
    return dot / (left_norm * right_norm)


def detect_period(notes: Iterable[RawNote]) -> dict | None:
    """Find the repeating chorus period (in seconds) by chroma self-similarity."""

    normalized = normalize_notes(notes)
    if not normalized:
        return None
    start_s, end_s = note_span(normalized)
    span = end_s - start_s
    if span < MIN_PERIOD_S * MIN_CYCLES:
        return None
    frames = _chroma_frames(normalized, start_s, end_s)
    if not frames:
        return None
    min_lag = max(1, int(MIN_PERIOD_S / CHROMA_HOP_S))
    max_lag = min(len(frames) - 1, int(min(MAX_PERIOD_S, span / MIN_CYCLES) / CHROMA_HOP_S))
    scored: list[tuple[float, int]] = []
    for lag in range(min_lag, max_lag + 1):
        comparisons = len(frames) - lag
        if comparisons < 4:
            continue
        similarity = sum(_cosine(frames[i], frames[i + lag]) for i in range(comparisons)) / comparisons
        scored.append((similarity, lag))
    if not scored:
        return None
    best_similarity = max(similarity for similarity, _ in scored)
    if best_similarity < MIN_PERIOD_SIMILARITY:
        return None
    # Smallest period within the tie band of the best, to avoid reporting a multiple.
    candidates = [lag for similarity, lag in scored if similarity >= best_similarity - PERIOD_TIE_TOLERANCE]
    lag = min(candidates)
    similarity = max(s for s, l in scored if l == lag)
    return {
        "period_s": round(lag * CHROMA_HOP_S, 4),
        "similarity": round(similarity, 4),
        "start_s": start_s,
        "end_s": end_s,
    }


def _bar_chords(notes: list, grid_start: float, bar_s: float, end_s: float) -> list[dict | None]:
    chords: list[dict | None] = []
    cursor = grid_start
    while cursor < end_s - bar_s * 0.25:
        chord = identify_chord(notes, cursor, min(cursor + bar_s, end_s))
        if chord is not None:
            chord = {**chord, "start_s": round(cursor, 4), "end_s": round(min(cursor + bar_s, end_s), 4)}
        chords.append(chord)
        cursor += bar_s
    return chords


def _grid_agreement(bars: list[dict | None], bars_per_chorus: int) -> tuple[float, float, int]:
    """Cross-chorus root agreement: consecutive cycles, and first versus last.

    Consecutive agreement measures grid alignment. First-versus-last agreement is the
    structural test that the take is one repeating form: a piece that modulates halfway
    keeps high consecutive agreement inside each key area but its first and last
    choruses disagree, so it must not be labeled a chorus form.
    """

    cycles = len(bars) // bars_per_chorus
    if cycles < 2:
        return 0.0, 0.0, cycles
    agreements = 0
    comparisons = 0
    first_last_agreements = 0
    first_last_comparisons = 0
    for slot in range(bars_per_chorus):
        roots = [
            bars[cycle * bars_per_chorus + slot]["root_pc"]
            for cycle in range(cycles)
            if bars[cycle * bars_per_chorus + slot] is not None
        ]
        if len(roots) < 2:
            continue
        comparisons += len(roots) - 1
        agreements += sum(1 for left, right in zip(roots, roots[1:], strict=False) if left == right)
        first = bars[slot]
        last = bars[(cycles - 1) * bars_per_chorus + slot]
        if first is not None and last is not None:
            first_last_comparisons += 1
            first_last_agreements += 1 if first["root_pc"] == last["root_pc"] else 0
    if comparisons == 0 or first_last_comparisons < bars_per_chorus // 2:
        return 0.0, 0.0, cycles
    return agreements / comparisons, first_last_agreements / first_last_comparisons, cycles


# A player's per-bar voicings vary (maj one chorus, maj7 or 6 the next) while the
# chord CLASS stays put. The consensus reports the class: major/minor families reduce
# to the plain triad; dominant sevenths and diminished colors are functional and kept.
QUALITY_FAMILY: dict[str, str] = {
    "maj": "maj",
    "maj7": "maj",
    "6": "maj",
    "min": "min",
    "m7": "min",
    "m6": "min",
    "7": "7",
    "dim": "dim",
    "aug": "aug",
    "m7b5": "m7b5",
}


def _consensus_slots(bars: list[dict | None], bars_per_chorus: int, cycles: int) -> list[dict | None]:
    consensus: list[dict | None] = []
    for slot in range(bars_per_chorus):
        root_votes: dict[int, float] = {}
        for cycle in range(cycles):
            chord = bars[cycle * bars_per_chorus + slot]
            if chord is None:
                continue
            weight = 1.0 + max(0.0, chord["score"])
            root_votes[chord["root_pc"]] = root_votes.get(chord["root_pc"], 0.0) + weight
        if not root_votes:
            consensus.append(None)
            continue
        root_pc = max(root_votes, key=lambda key: root_votes[key])
        family_votes: dict[str, float] = {}
        for cycle in range(cycles):
            chord = bars[cycle * bars_per_chorus + slot]
            if chord is None or chord["root_pc"] != root_pc:
                continue
            family = QUALITY_FAMILY.get(chord["quality"], chord["quality"])
            family_votes[family] = family_votes.get(family, 0.0) + 1.0 + max(0.0, chord["score"])
        consensus.append({"root_pc": root_pc, "family_votes": family_votes})

    # Adjacent slots with the same root are one held chord musically, so their quality
    # is decided by the pooled vote across the whole run (a single odd voicing in one
    # bar of one chorus cannot rename the chord).
    index = 0
    while index < len(consensus):
        slot = consensus[index]
        if slot is None:
            index += 1
            continue
        run_end = index
        while run_end + 1 < len(consensus) and consensus[run_end + 1] is not None and consensus[run_end + 1]["root_pc"] == slot["root_pc"]:
            run_end += 1
        pooled: dict[str, float] = {}
        for run_index in range(index, run_end + 1):
            for family, weight in consensus[run_index]["family_votes"].items():
                pooled[family] = pooled.get(family, 0.0) + weight
        quality = max(pooled, key=lambda key: pooled[key])
        for run_index in range(index, run_end + 1):
            root_pc = consensus[run_index]["root_pc"]
            consensus[run_index] = {"root_pc": root_pc, "quality": quality, "label": chord_label(root_pc, quality)}
        index = run_end + 1
    return consensus


def _apply_progression_hint(consensus: list[dict | None], hints: dict | None, bars_per_chorus: int) -> list[dict | None]:
    """Replace the consensus with a user-declared progression at its best rotation.

    The rotation with the highest root agreement against the detected consensus
    aligns the declared bar 1 to the grid; if even the best rotation agrees poorly,
    the hint is ignored (it likely describes a different tune).
    """

    progression = (hints or {}).get("progression")
    tonic_pc = (hints or {}).get("tonic_pc")
    if not progression or tonic_pc is None or len(progression) != bars_per_chorus:
        return consensus
    best_rotation = None
    best_agreement = -1.0
    for rotation in range(bars_per_chorus):
        agreements = comparisons = 0
        for slot in range(bars_per_chorus):
            detected = consensus[slot]
            if detected is None:
                continue
            expected_root = (tonic_pc + progression[(slot + rotation) % bars_per_chorus]["degree"]) % 12
            comparisons += 1
            agreements += 1 if detected["root_pc"] == expected_root else 0
        agreement = agreements / comparisons if comparisons else 0.0
        if agreement > best_agreement:
            best_agreement = agreement
            best_rotation = rotation
    if best_rotation is None or best_agreement < HINT_MIN_AGREEMENT:
        return consensus
    hinted: list[dict | None] = []
    for slot in range(bars_per_chorus):
        template = progression[(slot + best_rotation) % bars_per_chorus]
        root_pc = (tonic_pc + template["degree"]) % 12
        hinted.append({"root_pc": root_pc, "quality": template["quality"], "label": chord_label(root_pc, template["quality"])})
    return hinted


def _nearest_onset(onsets: list[float], time: float, tolerance_s: float) -> float:
    """Snap a grid time to the closest note onset within tolerance (else keep it)."""

    if not onsets:
        return time
    low, high = 0, len(onsets) - 1
    while low < high:
        mid = (low + high) // 2
        if onsets[mid] < time:
            low = mid + 1
        else:
            high = mid
    best = onsets[low]
    if low > 0 and abs(onsets[low - 1] - time) < abs(best - time):
        best = onsets[low - 1]
    return best if abs(best - time) <= tolerance_s else time


# A hinted progression replaces the consensus only when it actually matches the
# detected roots at some rotation; below this it is more likely the wrong tune.
HINT_MIN_AGREEMENT = 0.5


def detect_chorus(notes: Iterable[RawNote], hints: dict | None = None) -> dict | None:
    """Detect a repeating chorus and its bar grid; None when no period is trustworthy."""

    normalized = normalize_notes(notes)
    period = detect_period(normalized)
    if period is None:
        return None
    start_s = period["start_s"]
    end_s = period["end_s"]
    period_s = period["period_s"]

    hinted_bars = (hints or {}).get("bars_per_chorus")
    bar_count_candidates = (hinted_bars,) if hinted_bars else BAR_COUNT_CANDIDATES
    candidates: list[dict] = []
    for bars_per_chorus in bar_count_candidates:
        bar_s = period_s / bars_per_chorus
        best_for_count: dict | None = None
        for step in range(0, PHASE_STEPS + 1):
            grid_start = start_s + step * (bar_s / PHASE_STEPS)
            if grid_start < 0:
                continue
            bars = _bar_chords(normalized, grid_start, bar_s, end_s)
            agreement, first_last, cycles = _grid_agreement(bars, bars_per_chorus)
            detected = sum(1 for chord in bars if chord is not None)
            if cycles < 2 or agreement < MIN_BAR_AGREEMENT or first_last < MIN_BAR_AGREEMENT:
                continue
            if detected / max(1, len(bars)) < 0.75:
                continue
            detected_bars = [chord for chord in bars if chord is not None]
            purity = sum(chord["score"] for chord in detected_bars) / len(detected_bars)
            score = agreement + purity
            if best_for_count is None or score > best_for_count["score"]:
                best_for_count = {
                    "score": score,
                    "agreement": round(agreement, 4),
                    "purity": round(purity, 4),
                    "bars_per_chorus": bars_per_chorus,
                    "bar_s": round(bar_s, 4),
                    "grid_start_s": round(grid_start, 4),
                    "cycles": cycles,
                    "bars": bars,
                }
        if best_for_count is not None:
            candidates.append(best_for_count)
    if not candidates:
        return None
    top_score = max(candidate["score"] for candidate in candidates)
    best = min(
        (candidate for candidate in candidates if candidate["score"] >= top_score - BAR_COUNT_TIE_TOLERANCE),
        key=lambda candidate: candidate["bars_per_chorus"],
    )

    cycles = best["cycles"]
    bars_per_chorus = best["bars_per_chorus"]
    consensus = _consensus_slots(best["bars"], bars_per_chorus, cycles)
    consensus = _apply_progression_hint(consensus, hints, bars_per_chorus)
    onsets = sorted(note.onset_s for note in normalized)
    first_onset = onsets[0] if onsets else start_s
    last_offset = max(note.offset_s for note in normalized) if normalized else end_s
    snap_tolerance = best["bar_s"] * 0.4
    corrected = sum(
        1
        for index, chord in enumerate(best["bars"][: cycles * bars_per_chorus])
        if consensus[index % bars_per_chorus] is not None
        and (chord is None or chord["root_pc"] != consensus[index % bars_per_chorus]["root_pc"])
    )

    # Consensus label per bar (pattern completion), merged into segments, boundaries
    # snapped to real note onsets: rigid grid in, played phrasing out.
    chord_track: list[dict] = []
    for index in range(cycles * bars_per_chorus):
        slot = index % bars_per_chorus
        resolved = consensus[slot]
        if resolved is None:
            continue
        bar_start = best["grid_start_s"] + index * best["bar_s"]
        bar_end = min(end_s, bar_start + best["bar_s"])
        # Merge repeated bars within a chorus, but never across the chorus boundary:
        # the form's final tonic and the next chorus's opening tonic are two events.
        if (
            slot != 0
            and chord_track
            and chord_track[-1]["root_pc"] == resolved["root_pc"]
            and chord_track[-1]["quality"] == resolved["quality"]
        ):
            chord_track[-1]["end_s"] = round(bar_end, 4)
            continue
        chord_track.append(
            {
                "start_s": round(bar_start, 4),
                "end_s": round(bar_end, 4),
                "root_pc": resolved["root_pc"],
                "quality": resolved["quality"],
                "label": resolved["label"],
                "score": 0.0,
            }
        )
    for left, right in zip(chord_track, chord_track[1:], strict=False):
        snapped = round(_nearest_onset(onsets, right["start_s"], snap_tolerance), 4)
        left["end_s"] = snapped
        right["start_s"] = snapped
    if chord_track:
        # The first segment absorbs the pickup and the last rings out to the final note.
        chord_track[0]["start_s"] = round(min(chord_track[0]["start_s"], first_onset), 4)
        chord_track[-1]["end_s"] = round(max(chord_track[-1]["end_s"], last_offset), 4)

    choruses = []
    for cycle in range(cycles):
        grid_start = best["grid_start_s"] + cycle * bars_per_chorus * best["bar_s"]
        grid_end = best["grid_start_s"] + (cycle + 1) * bars_per_chorus * best["bar_s"]
        start = first_onset if cycle == 0 else round(_nearest_onset(onsets, grid_start, snap_tolerance), 4)
        end = last_offset if cycle == cycles - 1 else round(_nearest_onset(onsets, grid_end, snap_tolerance), 4)
        if choruses:
            choruses[-1]["end_s"] = start
        choruses.append({"start_s": round(start, 4), "end_s": round(min(end, last_offset), 4), "label": f"Chorus {cycle + 1}"})

    return {
        "period_s": period_s,
        "similarity": period["similarity"],
        "bars_per_chorus": bars_per_chorus,
        "bar_s": best["bar_s"],
        "grid_start_s": best["grid_start_s"],
        "cycles": cycles,
        "agreement": best["agreement"],
        "corrected_bars": corrected,
        "chord_track": chord_track,
        "choruses": choruses,
    }
