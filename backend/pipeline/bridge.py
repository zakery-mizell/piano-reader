from __future__ import annotations

from collections.abc import Iterable, Mapping


# PTI and Basic Pitch use different velocity conventions. The analysis schema exposes
# MIDI-style velocities, so bridge all engines onto 1..127 before inference/UI display.
def _scale_velocities(values: list[float]) -> list[int]:
    if not values:
        return []
    max_velocity = max(values)
    if max_velocity <= 1.5:
        scaled = [round(value * 127.0) for value in values]
    elif max_velocity <= 100.0:
        scaled = [round(value * 127.0 / 100.0) for value in values]
    else:
        scaled = [round(value) for value in values]
    return [max(1, min(127, int(value))) for value in scaled]


def prepare_notes_for_inference(
    notes: Iterable[Mapping[str, float | int]],
    *,
    audio_duration_s: float | None = None,
    min_duration_s: float = 0.04,
) -> list[dict]:
    """Normalize transcription note events before symbolic inference.

    Neural transcribers occasionally emit 10-30 ms fragments around attacks/releases.
    Those fragments are not musically meaningful notes for key/chord inference and can
    distort chromatic evidence, especially on degraded phone-like renders.
    """

    raw_notes = list(notes)
    velocities = _scale_velocities([float(note.get("velocity", 64)) for note in raw_notes])
    cleaned: list[dict] = []
    for note, velocity in zip(raw_notes, velocities, strict=True):
        onset = float(note["onset_s"])
        offset = float(note["offset_s"])
        if audio_duration_s is not None:
            if onset > audio_duration_s + 0.05:
                continue
            offset = min(offset, audio_duration_s)
        if offset - onset < min_duration_s:
            continue
        cleaned.append(
            {
                "pitch": max(0, min(127, int(note["pitch"]))),
                "onset_s": round(max(0.0, onset), 6),
                "offset_s": round(offset, 6),
                "velocity": velocity,
            }
        )
    return sorted(cleaned, key=lambda item: (item["onset_s"], item["pitch"], item["offset_s"]))
