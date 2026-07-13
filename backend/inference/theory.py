"""Shared pitch-class theory constants for symbolic inference."""

from __future__ import annotations

# Pitch-class spelling favors common jazz/blues flat names for Eb, Ab, and Bb while
# keeping C# and F# for the remaining black keys; validators accept enharmonic labels.
PC_NAMES: tuple[str, ...] = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")

NOTE_NAME_TO_PC: dict[str, int] = {
    "C": 0,
    "B#": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "Fb": 4,
    "E#": 5,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
    "Cb": 11,
}

# Chord intervals are the validated first-pass vocabulary. maj6/m6 were added on user
# request: their pitch-class sets collide with a relative m7/m7b5 (maj6 rooted X ==
# m7 rooted X+9; m6 rooted X == m7b5 rooted X+9), so they are disambiguated by the
# sounding bass note in chords.identify_chord rather than by template scoring alone.
# Extended alterations (b9, #11, 13) remain out of scope and collapse to plain qualities.
CHORD_INTERVALS: dict[str, tuple[int, ...]] = {
    "maj": (0, 4, 7),
    "min": (0, 3, 7),
    "dim": (0, 3, 6),
    "aug": (0, 4, 8),
    "6": (0, 4, 7, 9),
    "m6": (0, 3, 7, 9),
    "7": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11),
    "m7": (0, 3, 7, 10),
    "m7b5": (0, 3, 6, 10),
}

# Suffixes use compact musician-facing spellings while preserving the machine-readable
# quality field for the contract vocabulary.
CHORD_SUFFIX: dict[str, str] = {
    "maj": "maj",
    "min": "m",
    "dim": "dim",
    "aug": "aug",
    "6": "6",
    "m6": "m6",
    "7": "7",
    "maj7": "maj7",
    "m7": "m7",
    "m7b5": "m7b5",
}

# Scale intervals model the contract's section-scale vocabulary. Natural minor is
# included for key labeling of minor fixtures even though VAL-INFER-004 focuses on the
# jazz/blues scale set.
SCALE_INTERVALS: dict[str, tuple[int, ...]] = {
    "major": (0, 2, 4, 5, 7, 9, 11),
    "natural_minor": (0, 2, 3, 5, 7, 8, 10),
    "major_pentatonic": (0, 2, 4, 7, 9),
    "minor_pentatonic": (0, 3, 5, 7, 10),
    "blues": (0, 3, 5, 6, 7, 10),
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "mixolydian": (0, 2, 4, 5, 7, 9, 10),
}

# Major/minor Krumhansl-Schmuckler profiles give stable tonal-center evidence on
# diatonic material; values are normalized by the scorer, so the original proportions
# are preserved.
KRUMHANSL_MAJOR: tuple[float, ...] = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
KRUMHANSL_MINOR: tuple[float, ...] = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)


def pc_name(pc: int) -> str:
    return PC_NAMES[pc % 12]


def chord_label(root_pc: int, quality: str) -> str:
    return f"{pc_name(root_pc)}{CHORD_SUFFIX[quality]}"


def key_label(root_pc: int, mode: str) -> str:
    display_mode = "minor" if mode == "natural_minor" else mode.replace("_", " ")
    return f"{pc_name(root_pc)} {display_mode}"


def scale_label(root_pc: int, kind: str) -> str:
    return f"{pc_name(root_pc)} {kind.replace('_', ' ')}"
