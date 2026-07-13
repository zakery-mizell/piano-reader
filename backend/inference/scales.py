"""Scale-in-use ranking from melodic symbolic pitch-class profiles."""

from __future__ import annotations

from collections.abc import Iterable

from .events import RawNote, normalize_notes
from .profiles import melodic_histogram, normalized
from .theory import SCALE_INTERVALS, pc_name, scale_label

# Root/fifth weighting mirrors common scale perception: tonic and dominant are stronger
# anchors than passing scale degrees, especially in modal vamps.
ANCHOR_DEGREE_BONUS = {0: 0.22, 7: 0.10}

# Pentatonic and blues scales intentionally omit two diatonic degrees; missing-degree
# penalties must be lighter than for seven-note scales so sparse melodies are not forced
# into major/minor labels.
SPARSE_SCALE_MISSING_PENALTY = 0.035

# Seven-note modes should show broader scalar coverage, so missing degrees carry a
# slightly stronger penalty than for pentatonic/blues material.
DIATONIC_MISSING_PENALTY = 0.055

# Non-scale tones are penalized by duration-weighted salience; grace-note discounting in
# profiles keeps blue notes and chromatic approaches from dominating this term.
OUT_OF_SCALE_PENALTY = 0.92

# A section key/root is real musical evidence for scale root but should not override a
# clearly different melody, so the boost is modest.
KEY_HINT_ROOT_BOOST = 0.18

# Matching a key mode to the scale kind resolves close calls such as dorian versus minor
# pentatonic without hard-coding any fixture pitch collection.
KEY_HINT_KIND_BOOST = 0.12


def _pc_set(root_pc: int, kind: str) -> set[int]:
    return {(root_pc + interval) % 12 for interval in SCALE_INTERVALS[kind]}


def _scale_score(profile: list[float], root_pc: int, kind: str, key_hint: tuple[int, str] | None) -> float:
    pcs = _pc_set(root_pc, kind)
    intervals = SCALE_INTERVALS[kind]
    score = 0.0
    present_count = 0
    for interval in intervals:
        pc = (root_pc + interval) % 12
        if profile[pc] > 0.0:
            present_count += 1
        score += profile[pc] * (1.0 + ANCHOR_DEGREE_BONUS.get(interval, 0.0))
    out_weight = sum(profile[pc] for pc in range(12) if pc not in pcs)
    score -= out_weight * OUT_OF_SCALE_PENALTY

    missing = len(intervals) - present_count
    missing_penalty = SPARSE_SCALE_MISSING_PENALTY if kind in {"major_pentatonic", "minor_pentatonic", "blues"} else DIATONIC_MISSING_PENALTY
    score -= missing * missing_penalty

    if key_hint is not None:
        hint_root, hint_kind = key_hint
        if root_pc == hint_root:
            score += KEY_HINT_ROOT_BOOST
        if root_pc == hint_root and kind == hint_kind:
            score += KEY_HINT_KIND_BOOST
    return score


def rank_scales(
    notes: Iterable[RawNote],
    start_s: float | None = None,
    end_s: float | None = None,
    *,
    key_hint: tuple[int, str] | None = None,
    limit: int | None = None,
) -> list[dict]:
    normalized_notes = normalize_notes(notes)
    profile = normalized(melodic_histogram(normalized_notes, start_s, end_s))
    rankings: list[dict] = []
    for root_pc in range(12):
        for kind in SCALE_INTERVALS:
            score = _scale_score(profile, root_pc, kind, key_hint)
            rankings.append(
                {
                    "root_pc": root_pc,
                    "root": pc_name(root_pc),
                    "kind": kind,
                    "label": scale_label(root_pc, kind),
                    "score": round(score, 6),
                }
            )
    rankings.sort(key=lambda item: (-item["score"], item["root_pc"], item["kind"]))
    if limit is not None:
        return rankings[:limit]
    return rankings


def top_scale(
    notes: Iterable[RawNote],
    start_s: float | None = None,
    end_s: float | None = None,
    *,
    key_hint: tuple[int, str] | None = None,
) -> dict:
    return rank_scales(notes, start_s, end_s, key_hint=key_hint, limit=1)[0]
