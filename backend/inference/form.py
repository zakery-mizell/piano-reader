"""Form, modulation, and overall-key heuristics."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from .chords import HARMONIC_WINDOW_S, detect_chords
from .chorus import detect_chorus
from .events import RawNote, normalize_notes
from .novelty import novelty_sections
from .theory import pc_name

# A false start is a brief opening gesture that is abandoned before the take restarts:
# a few notes, then a silence far longer than a phrase breath, then the actual
# performance. The fragment must be short and the remainder must dominate the take,
# otherwise an expressive pause inside a real performance would be mislabeled.
FALSE_START_MAX_S = 15.0
FALSE_START_MIN_GAP_S = 1.5
FALSE_START_MIN_NOTES = 2
FALSE_START_MIN_REMAINDER_RATIO = 3.0


def detect_false_start(notes: Iterable[RawNote]) -> dict | None:
    normalized = normalize_notes(notes)
    if len(normalized) < FALSE_START_MIN_NOTES + 4:
        return None
    ordered = sorted(normalized, key=lambda note: note.onset_s)
    total_end = max(note.offset_s for note in ordered)
    fragment_end = ordered[0].offset_s
    for index in range(1, len(ordered)):
        note = ordered[index]
        gap = note.onset_s - fragment_end
        if fragment_end - ordered[0].onset_s > FALSE_START_MAX_S:
            return None
        if gap >= FALSE_START_MIN_GAP_S and index >= FALSE_START_MIN_NOTES:
            fragment_span = fragment_end - ordered[0].onset_s
            remainder_span = total_end - note.onset_s
            if remainder_span >= FALSE_START_MIN_REMAINDER_RATIO * max(fragment_span, 1.0):
                return {
                    "start_s": round(ordered[0].onset_s, 4),
                    "end_s": round(fragment_end, 4),
                    "restart_s": round(note.onset_s, 4),
                }
            return None
        fragment_end = max(fragment_end, note.offset_s)
    return None

# The validated blues pattern is the common 12-bar dominant blues: I7-IV7-I7-I7 /
# IV7-IV7-I7-I7 / V7-IV7-I7-V7.
BLUES_PATTERN_DEGREES = (0, 5, 0, 0, 5, 5, 0, 0, 7, 5, 0, 7)

# A complete fixture chorus must contain all 12 bars; shorter or partial matches abstain
# rather than emitting a confident but wrong form.
BLUES_BARS_PER_CHORUS = 12

# A degraded transcription may miss or mis-spell an attack in an otherwise clear chorus.
# Allowing one miss per chorus keeps the detector useful without accepting partial forms.
BLUES_ALLOWED_MISSES_PER_CHORUS = 1


def detect_blues_form(notes: Iterable[RawNote]) -> dict | None:
    normalized = normalize_notes(notes)
    bar_chords = detect_chords(normalized, window_s=HARMONIC_WINDOW_S, merge_repeats=False)
    if len(bar_chords) < BLUES_BARS_PER_CHORUS:
        return None
    usable_bars = len(bar_chords) - (len(bar_chords) % BLUES_BARS_PER_CHORUS)
    if usable_bars == 0:
        return None
    choruses = usable_bars // BLUES_BARS_PER_CHORUS
    allowed_misses = choruses * BLUES_ALLOWED_MISSES_PER_CHORUS
    best: dict | None = None
    for tonic_pc in range(12):
        matches = 0
        for index, chord in enumerate(bar_chords[:usable_bars]):
            expected_pc = (tonic_pc + BLUES_PATTERN_DEGREES[index % BLUES_BARS_PER_CHORUS]) % 12
            if chord["root_pc"] == expected_pc and chord["quality"] == "7":
                matches += 1
        misses = usable_bars - matches
        if misses <= allowed_misses and (best is None or matches > best["matches"]):
            root = pc_name(tonic_pc)
            best = {
                "label": f"12-bar blues in {root}",
                "kind": "12-bar blues",
                "key": f"{root} blues",
                "root_pc": tonic_pc,
                "root": root,
                "choruses": choruses,
                "matches": matches,
                "usable_bars": usable_bars,
            }
    if best is not None:
        return best
    return None


# Cycle (chorus) detection works in chord-slot space, not bars: transcribed chords are
# noisy, so we look for a repeating root sequence rather than counting beats. A period is
# accepted only when consecutive cycles agree on at least this share of root slots. 0.6 is
# permissive enough to tolerate a couple of mis-spelled/merged slots per cycle while still
# rejecting through-composed material (the modulating fixture agrees far below this).
CYCLE_MIN_AGREEMENT = 0.6

# Search periods from a 4-chord turnaround up to a long 24-chord form; shorter than 4 is a
# vamp, longer than 24 is beyond what this heuristic claims to structure.
CYCLE_MIN_PERIOD = 4
CYCLE_MAX_PERIOD = 24

# The detected cycle must repeat at least twice and cover most of the recording before we
# label it a form, so a brief incidental repeat inside a longer piece does not win.
CYCLE_MIN_CYCLES = 2
CYCLE_MIN_COVERAGE = 0.6


def detect_cycle(roots: list[int]) -> dict | None:
    """Find the fundamental repeating period in a chord-root sequence.

    Uses root-sequence autocorrelation: for each candidate period P, measure the share of
    slots whose root equals the root P slots later. The smallest period meeting the
    agreement, repeat-count, and coverage floors is the fundamental cycle (a true period P
    also scores high at 2P, 3P, ..., so preferring the smallest avoids reporting a multiple).
    """

    n = len(roots)
    if n < CYCLE_MIN_PERIOD * CYCLE_MIN_CYCLES:
        return None
    for period in range(CYCLE_MIN_PERIOD, min(CYCLE_MAX_PERIOD, n // CYCLE_MIN_CYCLES) + 1):
        comparisons = n - period
        if comparisons <= 0:
            continue
        matches = sum(1 for i in range(comparisons) if roots[i] == roots[i + period])
        agreement = matches / comparisons
        cycles = n // period
        coverage = (cycles * period) / n
        if agreement >= CYCLE_MIN_AGREEMENT and cycles >= CYCLE_MIN_CYCLES and coverage >= CYCLE_MIN_COVERAGE:
            return {"period": period, "cycles": cycles, "agreement": round(agreement, 3)}
    return None


def _cycle_choruses(chord_track: list[dict], period: int) -> list[dict]:
    if not chord_track or period <= 0:
        return []
    total = len(chord_track)
    full = total // period
    sections: list[dict] = []
    for index in range(full):
        start_slot = index * period
        # The final chorus absorbs any trailing remainder slots so coverage stays gapless.
        end_slot = (index + 1) * period - 1 if index < full - 1 else total - 1
        sections.append(
            {
                "start_s": chord_track[start_slot]["start_s"],
                "end_s": chord_track[end_slot]["end_s"],
                "label": f"Chorus {index + 1}",
            }
        )
    return sections


def _blues_choruses(blues: dict) -> list[dict]:
    choruses = int(blues.get("choruses", 0))
    span = BLUES_BARS_PER_CHORUS * HARMONIC_WINDOW_S
    return [
        {"start_s": round(index * span, 4), "end_s": round((index + 1) * span, 4), "label": f"Chorus {index + 1}"}
        for index in range(choruses)
    ]


def _section_fallback(sections: list[dict]) -> list[dict]:
    return [
        {"start_s": section["start_s"], "end_s": section["end_s"], "label": f"Section {index + 1}"}
        for index, section in enumerate(sections)
    ]


def _modulations(sections: list[dict]) -> list[dict]:
    changes: list[dict] = []
    previous: dict | None = None
    for section in sections:
        if previous is not None and section["key"] != previous["key"]:
            changes.append(
                {
                    "from": previous["key"],
                    "to": section["key"],
                    "change_s": section["start_s"],
                }
            )
        previous = section
    return changes


def _overall_key(sections: list[dict], blues: dict | None) -> str | None:
    if blues is not None:
        return blues["key"]
    if not sections:
        return None
    durations: dict[str, float] = defaultdict(float)
    first_seen: dict[str, float] = {}
    for section in sections:
        key = section["key"]
        durations[key] += section["end_s"] - section["start_s"]
        first_seen.setdefault(key, section["start_s"])
    return max(durations, key=lambda key: (durations[key], -first_seen[key]))


def analyze_form(notes: Iterable[RawNote], sections: list[dict], hints: dict | None = None) -> dict:
    normalized = normalize_notes(notes)
    false_start = detect_false_start(normalized)
    main_notes = (
        [note for note in normalized if note.onset_s >= false_start["restart_s"]]
        if false_start is not None
        else normalized
    )
    # The fixed-grid dominant-blues detector assumes bars start at 0, so it only runs on
    # takes without a false start (its fixture domain); offset takes use the chorus path.
    blues = detect_blues_form(normalized) if false_start is None else None
    modulations = _modulations(sections)
    overall = _overall_key(sections, blues)
    chord_track_override: list[dict] | None = None
    chorus = None

    if blues is not None:
        # Blues detection is the authoritative form: keep its label and align choruses to
        # its fixed 12-bar grid rather than to the fuzzy chord-slot cycle.
        form = blues
        form_sections = _blues_choruses(blues)
    else:
        chorus = detect_chorus(main_notes, hints)
        if chorus is not None:
            form = {
                "label": f"repeating {chorus['bars_per_chorus']}-bar form",
                "kind": f"{chorus['bars_per_chorus']}-bar chorus",
                "period_s": chorus["period_s"],
                "bars_per_chorus": chorus["bars_per_chorus"],
                "bar_s": chorus["bar_s"],
                "cycles": chorus["cycles"],
                "agreement": chorus["agreement"],
                "similarity": chorus["similarity"],
            }
            form_sections = chorus["choruses"]
            chord_track_override = chorus["chord_track"]
        else:
            # A repeating chorus implies one tonal home, so we only claim a cycle when the
            # piece does not modulate between sections; a modulating piece reports its
            # sections instead (its vamp may repeat locally but the form is not a cycle).
            chord_track = detect_chords(main_notes, merge_repeats=True)
            cycle = None if modulations else detect_cycle([chord["root_pc"] for chord in chord_track])
            if cycle is not None:
                form = {
                    "label": f"repeating {cycle['period']}-chord cycle",
                    "kind": "cycle",
                    "period": cycle["period"],
                    "cycles": cycle["cycles"],
                    "agreement": cycle["agreement"],
                }
                form_sections = _cycle_choruses(chord_track, cycle["period"])
            else:
                form = {"label": "unknown form", "kind": "unknown"}
                # No repeating structure: fall back to texture-novelty sections, which
                # segment through-formed pieces the way a listener does (register,
                # density, and pitch-content shifts), before the key-window fallback.
                texture_sections = novelty_sections(main_notes)
                form_sections = texture_sections if len(texture_sections) >= 2 else _section_fallback(sections)

    if false_start is not None:
        form_sections = [
            {"start_s": false_start["start_s"], "end_s": false_start["end_s"], "label": "False start"},
            *[section for section in form_sections if section["end_s"] > false_start["restart_s"]],
        ]

    return {
        "form": form,
        "form_sections": form_sections,
        "overall_key": overall,
        "modulations": modulations,
        "false_start": false_start,
        "chorus": chorus,
        "chord_track_override": chord_track_override,
        "local_keys": [
            {"start_s": section["start_s"], "end_s": section["end_s"], "label": section["key"]}
            for section in sections
        ],
    }
