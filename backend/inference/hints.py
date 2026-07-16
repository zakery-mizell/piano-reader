"""Analysis hints: prior knowledge supplied with an upload.

Two sources, merged with free text taking precedence:

- Free text, e.g. "12-bar blues in E minor, progression i bVI bVI bVI bVI i biii
  biii bVII IV IV i". Parsed for a tonic/mode, a bars-per-chorus count, and a
  roman-numeral progression (lowercase = minor, uppercase = major, with optional
  maj/min/dim/7 suffixes).
- A reference analysis (a previously corrected take of the same tune): its key,
  bar count, and per-bar progression template are recovered from the corrected
  chord segments of its first full chorus.

The hints steer the chorus detector — fixing bars-per-chorus and, when a
progression is given, replacing the cross-chorus consensus with the declared
template at the best-matching rotation. Boundaries always come from the audio.
"""

from __future__ import annotations

import re

from .theory import NOTE_NAME_TO_PC

DEGREE_SEMITONES = {
    "I": 0,
    "II": 2,
    "III": 4,
    "IV": 5,
    "V": 7,
    "VI": 9,
    "VII": 11,
}

_KEY_PATTERN = re.compile(
    r"\b(?:in\s+|key\s*(?:of|:)?\s*)([A-G][b#]?)\s*"
    r"(minor|major|dorian|mixolydian|min|maj|m\b)?",
    re.IGNORECASE,
)
_BARS_PATTERN = re.compile(r"\b(\d{1,2})\s*[- ]?\s*bar\b", re.IGNORECASE)
_ROMAN_PATTERN = re.compile(r"\b(b?#?)([ivIV]{1,3})(maj7|maj|min|m7b5|dim|aug|m|7)?\b")

_MODE_NORMALIZE = {
    "minor": "minor",
    "min": "minor",
    "m": "minor",
    "major": "major",
    "maj": "major",
    "dorian": "dorian",
    "mixolydian": "mixolydian",
}


def parse_hint_text(text: str) -> dict:
    """Extract structured priors from a free-text hint; absent parts are omitted."""

    hints: dict = {}
    if not text or not text.strip():
        return hints
    key_match = _KEY_PATTERN.search(text)
    if key_match:
        root = key_match.group(1)
        root = root[0].upper() + root[1:]
        if root in NOTE_NAME_TO_PC:
            hints["tonic_pc"] = NOTE_NAME_TO_PC[root]
            mode = (key_match.group(2) or "").lower()
            hints["mode"] = _MODE_NORMALIZE.get(mode, "minor" if "blues" in text.lower() else "major")
    bars_match = _BARS_PATTERN.search(text)
    if bars_match:
        bars = int(bars_match.group(1))
        if 4 <= bars <= 32:
            hints["bars_per_chorus"] = bars
    progression = _parse_progression(text)
    if progression:
        hints["progression"] = progression
    if text.strip():
        hints["text"] = text.strip()
    return hints


def _parse_progression(text: str) -> list[dict]:
    """Roman-numeral bars, in order. Needs at least four to count as a progression."""

    slots: list[dict] = []
    for accidental, numeral, quality in _ROMAN_PATTERN.findall(text):
        upper = numeral.upper()
        if upper not in DEGREE_SEMITONES:
            continue
        semitone = DEGREE_SEMITONES[upper]
        if "b" in accidental:
            semitone -= 1
        if "#" in accidental:
            semitone += 1
        if quality in ("maj", "maj7"):
            resolved_quality = "maj" if quality == "maj" else "maj7"
        elif quality in ("m", "min"):
            resolved_quality = "min"
        elif quality:
            resolved_quality = {"m7b5": "m7b5", "dim": "dim", "aug": "aug", "7": "7"}.get(quality, "maj")
        else:
            resolved_quality = "min" if numeral == numeral.lower() else "maj"
        slots.append({"degree": semitone % 12, "quality": resolved_quality})
    return slots if len(slots) >= 4 else []


def hints_from_reference(result: dict) -> dict:
    """Recover tonic, bar count, and per-bar template from a corrected analysis."""

    hints: dict = {}
    overall_key = str(result.get("overall_key") or "")
    key_match = re.match(r"\s*([A-G][b#]?)\b", overall_key)
    tonic_pc = NOTE_NAME_TO_PC.get(key_match.group(1)) if key_match else None
    if tonic_pc is not None:
        hints["tonic_pc"] = tonic_pc
        hints["mode"] = "minor" if re.search(r"minor|dorian|blues", overall_key, re.IGNORECASE) else "major"

    form_text = str(result.get("form") or "")
    bars_match = _BARS_PATTERN.search(form_text)
    bars = int(bars_match.group(1)) if bars_match else None
    if bars and 4 <= bars <= 32:
        hints["bars_per_chorus"] = bars

    sections = [s for s in result.get("form_sections", []) if str(s.get("label", "")).lower().startswith("chorus")]
    chords = result.get("chord_track", [])
    if tonic_pc is None or not sections or not chords or not bars:
        return hints
    first = sections[0]
    span = float(first["end_s"]) - float(first["start_s"])
    if span <= 0:
        return hints
    bar_s = span / bars
    slots: list[dict] = []
    for slot in range(bars):
        midpoint = float(first["start_s"]) + (slot + 0.5) * bar_s
        covering = next(
            (c for c in chords if float(c["start_s"]) <= midpoint < float(c["end_s"])),
            None,
        )
        if covering is None:
            return hints  # template must be gapless to be trustworthy
        parsed = _parse_chord_label(str(covering["label"]))
        if parsed is None:
            return hints
        root_pc, quality = parsed
        slots.append({"degree": (root_pc - tonic_pc) % 12, "quality": quality})
    hints["progression"] = slots
    return hints


def _parse_chord_label(label: str) -> tuple[int, str] | None:
    match = re.match(r"\s*([A-G][b#]?)(.*)", label)
    if not match or match.group(1) not in NOTE_NAME_TO_PC:
        return None
    root_pc = NOTE_NAME_TO_PC[match.group(1)]
    suffix = match.group(2).strip().lower()
    if suffix in ("m", "min", "m7", "min7", "m6"):
        quality = "min"
    elif suffix in ("", "maj", "maj7", "6"):
        quality = "maj"
    elif suffix in ("7",):
        quality = "7"
    elif suffix.startswith("dim"):
        quality = "dim"
    elif suffix.startswith("aug"):
        quality = "aug"
    elif suffix in ("m7b5",):
        quality = "m7b5"
    else:
        quality = "maj"
    return root_pc, quality


def merge_hints(text_hints: dict, reference_hints: dict) -> dict:
    """Reference fills in what the text does not specify; text wins on conflict."""

    merged = dict(reference_hints)
    merged.update({key: value for key, value in text_hints.items() if value is not None})
    return merged
