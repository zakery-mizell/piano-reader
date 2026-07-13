"""Bass-aware symbolic key and tonal-center estimation."""

from __future__ import annotations

import math
from collections.abc import Iterable

from .events import RawNote, normalize_notes
from .profiles import bass_histogram, melodic_histogram, normalized, pitch_class_histogram
from .scales import rank_scales
from .theory import KRUMHANSL_MAJOR, KRUMHANSL_MINOR, SCALE_INTERVALS, key_label, pc_name

# Bass-root prior is intentionally strong: the mission's canonical D-bass scenario must
# not be labeled from the right-hand C-pentatonic collection alone.
BASS_ROOT_PRIOR = 1.35

# A non-bass template can still win when there is no sustained low root, so the template
# contribution remains comparable to the bass prior instead of being a tie-breaker only.
TEMPLATE_WEIGHT = 0.82

# Scale-membership evidence makes modal/pentatonic labels possible because the classic
# Krumhansl profiles only distinguish major and minor.
SCALE_WEIGHT = 0.74

# Tonic pitch-class duration is a modest stabilizer for single-key fixtures and avoids
# overreacting to a dominant-heavy progression.
TONIC_DURATION_PRIOR = 0.20

# The bass has to account for roughly one-third of low-register duration before it is
# treated as a decisive tonal-center anchor.
DECISIVE_BASS_SHARE = 0.33

# A major-mode label should have audible major-third support, not just a fleeting blue
# note enharmonically spelling the third; this protects modal minor/dorian vamps.
MAJOR_THIRD_MIN_SHARE = 0.025

# The penalty only resolves close modal ties, leaving genuine major/mixolydian fixtures
# with clear third evidence unaffected.
UNSUPPORTED_MAJOR_THIRD_PENALTY = 0.12

# If a bass-rooted mixolydian candidate only has weak major-third support and a same-root
# minor/modal candidate is close, treat the third as likely blues/chromatic color rather
# than structural harmony. This protects noisy modal vamps without changing true G/C
# major or mixolydian passages, whose major thirds are much stronger.
MIXOLYDIAN_MAJOR_THIRD_MIN_SHARE = 0.10
MIXOLYDIAN_MINOR_TIE_MARGIN = 0.18


def _minor_modal_fallback(best: dict, rankings: list[dict], melody_profile: list[float]) -> dict:
    if best["mode"] != "mixolydian":
        return best
    major_third_share = melody_profile[(best["root_pc"] + 4) % 12]
    if major_third_share >= MIXOLYDIAN_MAJOR_THIRD_MIN_SHARE:
        return best
    candidates = [
        item
        for item in rankings
        if item["root_pc"] == best["root_pc"] and item["mode"] in {"dorian", "natural_minor", "minor_pentatonic"}
    ]
    if not candidates:
        return best
    fallback = candidates[0]
    if best["score"] - fallback["score"] <= MIXOLYDIAN_MINOR_TIE_MARGIN:
        return {**fallback, "mixolydian_third_unsupported": True}
    return best


def _rotate_template(template: tuple[float, ...], root_pc: int) -> list[float]:
    rotated = [0.0] * 12
    for degree, value in enumerate(template):
        rotated[(root_pc + degree) % 12] = value
    return normalized(rotated)


def _cosine(a: list[float], b: list[float]) -> float:
    numerator = sum(left * right for left, right in zip(a, b))
    left_norm = math.sqrt(sum(value * value for value in a))
    right_norm = math.sqrt(sum(value * value for value in b))
    if left_norm <= 0.0 or right_norm <= 0.0:
        return 0.0
    return numerator / (left_norm * right_norm)


def _scale_template(kind: str, root_pc: int) -> list[float]:
    template = [0.0] * 12
    for interval in SCALE_INTERVALS[kind]:
        pc = (root_pc + interval) % 12
        template[pc] = 1.0
    template[root_pc] += 0.45
    template[(root_pc + 7) % 12] += 0.22
    return normalized(template)


def _template_score(profile: list[float], root_pc: int, mode: str) -> float:
    if mode == "major":
        template = _rotate_template(KRUMHANSL_MAJOR, root_pc)
    elif mode == "natural_minor":
        template = _rotate_template(KRUMHANSL_MINOR, root_pc)
    else:
        template = _scale_template(mode, root_pc)
    return _cosine(profile, template)


def estimate_key(
    notes: Iterable[RawNote],
    start_s: float | None = None,
    end_s: float | None = None,
) -> dict:
    normalized_notes = normalize_notes(notes)
    profile = normalized(pitch_class_histogram(normalized_notes, start_s, end_s, bass_weighted=True, grace_tolerant=True))
    if not normalized_notes or sum(profile) <= 0.0:
        return {"root_pc": None, "root": None, "mode": None, "label": None, "score": 0.0, "rankings": []}

    melody_profile = normalized(melodic_histogram(normalized_notes, start_s, end_s))
    low_profile = normalized(bass_histogram(normalized_notes, start_s, end_s))
    scale_rankings = rank_scales(normalized_notes, start_s, end_s)
    scale_lookup = {(item["root_pc"], item["kind"]): item["score"] for item in scale_rankings}
    rankings: list[dict] = []
    for root_pc in range(12):
        for mode in SCALE_INTERVALS:
            score = TEMPLATE_WEIGHT * _template_score(profile, root_pc, mode)
            score += SCALE_WEIGHT * scale_lookup[(root_pc, mode)]
            score += BASS_ROOT_PRIOR * low_profile[root_pc]
            score += TONIC_DURATION_PRIOR * profile[root_pc]
            if mode in {"major", "major_pentatonic", "mixolydian"} and melody_profile[(root_pc + 4) % 12] < MAJOR_THIRD_MIN_SHARE:
                score -= UNSUPPORTED_MAJOR_THIRD_PENALTY
            rankings.append(
                {
                    "root_pc": root_pc,
                    "root": pc_name(root_pc),
                    "mode": mode,
                    "label": key_label(root_pc, mode),
                    "score": round(score, 6),
                }
            )

    rankings.sort(key=lambda item: (-item["score"], item["root_pc"], item["mode"]))
    if sum(low_profile) > 0.0:
        bass_root = max(range(12), key=lambda pc: low_profile[pc])
        if low_profile[bass_root] >= DECISIVE_BASS_SHARE:
            bass_root_rankings = [item for item in rankings if item["root_pc"] == bass_root]
            if bass_root_rankings:
                best_bass_root = _minor_modal_fallback(bass_root_rankings[0], bass_root_rankings, melody_profile)
                best_bass_root = {**best_bass_root, "bass_decisive": True}
                return {**best_bass_root, "rankings": rankings[:8]}

    best = rankings[0]
    return {**best, "bass_decisive": False, "rankings": rankings[:8]}
