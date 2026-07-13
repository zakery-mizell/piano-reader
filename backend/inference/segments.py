"""Section boundary detection from harmonic/key profile changes."""

from __future__ import annotations

from collections.abc import Iterable

from .events import RawNote, normalize_notes, note_span
from .keys import estimate_key

# Eight-second windows cover four fixture bars, smoothing local chord changes while still
# placing a modulation or scale-section boundary within the ±2 second contract tolerance.
SECTION_WINDOW_S = 8.0

# A valid section should last at least two profile windows; this hysteresis prevents
# stable passages from fragmenting on one noisy harmonic estimate.
MIN_SECTION_S = 16.0

# Adjacent section boundaries within this tolerance are considered the same musical
# change point and are merged into the later, more stable label.
BOUNDARY_MERGE_TOLERANCE_S = 2.0


def _section_key(item: dict) -> tuple[int | None, str | None]:
    return (item.get("root_pc"), item.get("mode"))


def _raw_window_keys(notes: list, start_s: float, end_s: float) -> list[dict]:
    windows: list[dict] = []
    cursor = start_s
    while cursor < end_s - 1e-6:
        window_end = min(end_s, cursor + SECTION_WINDOW_S)
        key = estimate_key(notes, cursor, window_end)
        windows.append({"start_s": round(cursor, 4), "end_s": round(window_end, 4), "key": key})
        cursor = window_end
    return windows


def _runs(windows: list[dict]) -> list[dict]:
    runs: list[dict] = []
    for window in windows:
        key_id = _section_key(window["key"])
        if runs and runs[-1]["key_id"] == key_id:
            runs[-1]["end_s"] = window["end_s"]
            runs[-1]["windows"].append(window)
        else:
            runs.append(
                {
                    "start_s": window["start_s"],
                    "end_s": window["end_s"],
                    "key": window["key"],
                    "key_id": key_id,
                    "windows": [window],
                }
            )
    return runs


def _combine_runs(runs: list[dict]) -> dict:
    combined = dict(runs[-1])
    combined["start_s"] = runs[0]["start_s"]
    combined["end_s"] = runs[-1]["end_s"]
    combined["windows"] = [window for run in runs for window in run["windows"]]
    return combined


def _run_duration(run: dict) -> float:
    return run["end_s"] - run["start_s"]


def _merge_short_runs(runs: list[dict]) -> list[dict]:
    if len(runs) <= 1:
        return runs
    merged: list[dict] = []
    index = 0
    while index < len(runs):
        run = runs[index]
        if _run_duration(run) >= MIN_SECTION_S:
            merged.append(dict(run))
            index += 1
            continue

        cluster = [run]
        index += 1
        while index < len(runs) and _run_duration(runs[index]) < MIN_SECTION_S:
            cluster.append(runs[index])
            index += 1
            if cluster[-1]["end_s"] - cluster[0]["start_s"] >= MIN_SECTION_S:
                break

        cluster_duration = cluster[-1]["end_s"] - cluster[0]["start_s"]
        if cluster_duration >= MIN_SECTION_S:
            merged.append(_combine_runs(cluster))
        elif not merged and index < len(runs):
            merged.append(_combine_runs(cluster + [runs[index]]))
            index += 1
        elif merged:
            merged[-1] = _combine_runs([merged[-1], *cluster])
        else:
            merged.append(_combine_runs(cluster))
    return merged


def detect_sections(notes: Iterable[RawNote]) -> list[dict]:
    normalized = normalize_notes(notes)
    if not normalized:
        return []
    start_s, end_s = note_span(normalized)
    start_s = 0.0 if start_s > 0.0 else start_s
    if end_s - start_s <= MIN_SECTION_S:
        key = estimate_key(normalized, start_s, end_s)
        return [{"start_s": round(start_s, 4), "end_s": round(end_s, 4), "key": key["label"], "key_details": key}]

    windows = _raw_window_keys(normalized, start_s, end_s)
    raw_runs = _runs(windows)
    if raw_runs and all(_run_duration(run) < MIN_SECTION_S for run in raw_runs):
        key = estimate_key(normalized, start_s, end_s)
        return [{"start_s": round(start_s, 4), "end_s": round(end_s, 4), "key": key["label"], "key_details": key}]

    runs = _merge_short_runs(raw_runs)
    sections: list[dict] = []
    previous_end: float | None = None
    for run in runs:
        section_start = run["start_s"]
        if previous_end is not None and section_start - previous_end <= BOUNDARY_MERGE_TOLERANCE_S:
            section_start = previous_end
        key = estimate_key(normalized, section_start, run["end_s"])
        sections.append(
            {
                "start_s": round(section_start, 4),
                "end_s": round(run["end_s"], 4),
                "key": key["label"],
                "key_details": key,
            }
        )
        previous_end = run["end_s"]

    merged_sections: list[dict] = []
    for section in sections:
        if merged_sections and merged_sections[-1]["key"] == section["key"]:
            combined_start = merged_sections[-1]["start_s"]
            combined_end = section["end_s"]
            key = estimate_key(normalized, combined_start, combined_end)
            merged_sections[-1] = {
                "start_s": combined_start,
                "end_s": combined_end,
                "key": key["label"],
                "key_details": key,
            }
        else:
            merged_sections.append(section)
    return merged_sections
