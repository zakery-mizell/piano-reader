"""Pure symbolic inference package.

Inference code in this package must operate only on note events:
`pitch`, `onset_s`, `offset_s`, and `velocity`.
"""

from .chords import detect_chords, identify_chord
from .engine import analyze_notes
from .events import NoteEvent, clip_notes, normalize_notes, transpose_notes
from .form import analyze_form, detect_blues_form, detect_cycle
from .keys import estimate_key
from .scales import rank_scales, top_scale
from .segments import detect_sections

__all__ = [
    "NoteEvent",
    "analyze_form",
    "analyze_notes",
    "clip_notes",
    "detect_blues_form",
    "detect_chords",
    "detect_cycle",
    "detect_sections",
    "estimate_key",
    "identify_chord",
    "normalize_notes",
    "rank_scales",
    "top_scale",
    "transpose_notes",
]
