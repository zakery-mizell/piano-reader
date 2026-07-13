from __future__ import annotations

import warnings

import numpy as np


def estimate_tuning_offset_cents(samples: np.ndarray, sample_rate: int) -> float:
    """Estimate global tuning offset relative to equal-tempered A440 in cents."""

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        import librosa

    if sample_rate <= 0 or samples.size < sample_rate // 2:
        return 0.0

    audio = np.asarray(samples, dtype=np.float32)
    if not np.any(np.abs(audio) > 1e-6):
        return 0.0

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tuning_bins = librosa.estimate_tuning(y=audio, sr=sample_rate, bins_per_octave=12)
    except Exception:
        return 0.0
    if not np.isfinite(tuning_bins):
        return 0.0
    cents = float(tuning_bins * 100.0)
    return round(cents, 3)


def compensate_tuning(
    samples: np.ndarray,
    sample_rate: int,
    offset_cents: float,
    threshold_cents: float = 12.0,
) -> np.ndarray:
    """Shift clearly detuned audio back toward concert pitch before transcription."""

    if abs(offset_cents) < threshold_cents:
        return np.asarray(samples, dtype=np.float32)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        import librosa

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        shifted = librosa.effects.pitch_shift(
            np.asarray(samples, dtype=np.float32),
            sr=sample_rate,
            n_steps=-offset_cents / 100.0,
        )
    shifted = np.asarray(shifted, dtype=np.float32)
    if len(shifted) > len(samples):
        shifted = shifted[: len(samples)]
    elif len(shifted) < len(samples):
        shifted = np.pad(shifted, (0, len(samples) - len(shifted)))
    return shifted
