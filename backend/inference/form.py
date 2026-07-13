"""Form, modulation, and overall-key heuristics."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable

from .chords import HARMONIC_WINDOW_S, detect_chords
from .events import RawNote, normalize_notes
from .theory import pc_name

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


def analyze_form(notes: Iterable[RawNote], sections: list[dict]) -> dict:
    normalized = normalize_notes(notes)
    blues = detect_blues_form(normalized)
    modulations = _modulations(sections)
    overall = _overall_key(sections, blues)

    if blues is not None:
        # Blues detection is the authoritative form: keep its label and align choruses to
        # its fixed 12-bar grid rather than to the fuzzy chord-slot cycle.
        form = blues
        form_sections = _blues_choruses(blues)
    else:
        # A repeating chorus implies one tonal home, so we only claim a cycle when the piece
        # does not modulate between sections; a modulating piece reports its sections instead
        # (its vamp may repeat locally but the form is not a single cycle).
        chord_track = detect_chords(normalized, merge_repeats=True)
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
            form_sections = _section_fallback(sections)

    return {
        "form": form,
        "form_sections": form_sections,
        "overall_key": overall,
        "modulations": modulations,
        "local_keys": [
            {"start_s": section["start_s"], "end_s": section["end_s"], "label": section["key"]}
            for section in sections
        ],
    }
