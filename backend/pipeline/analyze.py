from __future__ import annotations

"""Compatibility wrapper for the integrated analysis orchestrator."""


def analyze_audio(*args, **kwargs):
    from backend.analyze import analyze_audio as integrated_analyze_audio

    return integrated_analyze_audio(*args, **kwargs)

__all__ = ["analyze_audio"]
