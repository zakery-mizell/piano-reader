"""Aggregate symbolic analysis entrypoint."""

from __future__ import annotations

from collections.abc import Iterable

from .chords import detect_chords
from .events import RawNote, clip_notes, normalize_notes, note_span
from .form import analyze_form, detect_blues_form
from .keys import estimate_key
from .profiles import BASS_CUTOFF_MIDI, bass_histogram, melodic_histogram, normalized, pitch_class_histogram
from .scales import build_scale_track, rank_scales
from .segments import detect_sections
from .theory import pc_name


def _section_bass_notes(notes: list, start_s: float, end_s: float) -> list[dict]:
    bass_notes = []
    for note in notes:
        if note.pitch >= BASS_CUTOFF_MIDI or note.overlap_s(start_s, end_s) <= 0.0:
            continue
        bass_notes.append(note.as_dict())
    return bass_notes


def _promote_key_scale(scales: list[dict], key_details: dict) -> list[dict]:
    if not key_details.get("mixolydian_third_unsupported"):
        return scales
    key_mode = key_details.get("mode")
    key_root = key_details.get("root_pc")
    for scale in scales:
        if scale["root_pc"] == key_root and scale["kind"] == key_mode:
            return [scale] + [item for item in scales if item is not scale]
    return scales


def _apply_blues_override(section: dict, notes: list) -> dict:
    clipped = clip_notes(notes, section["start_s"], section["end_s"])
    blues = detect_blues_form(clipped)
    if blues is None:
        return section
    root_pc = int(blues["root_pc"])
    blues_scale = {
        "root_pc": root_pc,
        "root": pc_name(root_pc),
        "kind": "blues",
        "label": blues["key"],
        "score": 1.0,
    }
    scales = [blues_scale] + [
        scale
        for scale in section["scales"]
        if not (scale["root_pc"] == root_pc and scale["kind"] == "blues")
    ]
    return {
        **section,
        "key": blues["key"],
        "key_details": {
            "root_pc": root_pc,
            "root": pc_name(root_pc),
            "mode": "blues",
            "label": blues["key"],
            "score": 1.0,
            "form_evidence": blues,
            "rankings": section["key_details"].get("rankings", []),
        },
        "scales": scales[:5],
    }


def _build_scale_track_payload(notes: list, sections: list[dict], form_payload: dict) -> list[dict]:
    if not notes:
        return []
    chorus = form_payload.get("chorus")
    false_start = form_payload.get("false_start")
    span_start = min(note.onset_s for note in notes)
    span_end = max(note.offset_s for note in notes)
    start_s = false_start["restart_s"] if false_start else span_start
    key_hint = None
    if sections:
        details = sections[0].get("key_details", {})
        if details.get("root_pc") is not None and details.get("mode") is not None:
            key_hint = (details["root_pc"], details["mode"])
    if chorus is not None:
        # Two-bar windows aligned to the chorus grid track scale changes at the rate
        # players actually switch collections (per phrase), not per section.
        return build_scale_track(
            notes,
            start_s=chorus["grid_start_s"],
            end_s=span_end,
            window_s=chorus["bar_s"] * 2,
            key_hint=key_hint,
        )
    return build_scale_track(notes, start_s=start_s, end_s=span_end, key_hint=key_hint)


def _confidence(sections: list[dict], no_piano: bool) -> float:
    if no_piano or not sections:
        return 0.0
    scores = [float(section.get("key_details", {}).get("score", 0.0)) for section in sections]
    return round(min(1.0, max(0.0, sum(scores) / len(scores) / 3.0)), 3)


def analyze_notes(notes: Iterable[RawNote], *, analysis_id: str = "symbolic", hints: dict | None = None) -> dict:
    normalized_notes = normalize_notes(notes)
    sections = detect_sections(normalized_notes)
    section_payloads: list[dict] = []
    for section in sections:
        key_details = estimate_key(normalized_notes, section["start_s"], section["end_s"])
        key_hint = None
        if key_details["root_pc"] is not None and key_details["mode"] is not None:
            key_hint = (key_details["root_pc"], key_details["mode"])
        scales = rank_scales(normalized_notes, section["start_s"], section["end_s"], key_hint=key_hint, limit=5)
        scales = _promote_key_scale(scales, key_details)
        chords = [
            chord
            for chord in detect_chords(normalized_notes, merge_repeats=True)
            if chord["end_s"] > section["start_s"] and chord["start_s"] < section["end_s"]
        ]
        evidence = {
            "pitch_class_histogram": [round(value, 6) for value in normalized(pitch_class_histogram(normalized_notes, section["start_s"], section["end_s"], bass_weighted=True, grace_tolerant=True))],
            "melodic_profile": [round(value, 6) for value in normalized(melodic_histogram(normalized_notes, section["start_s"], section["end_s"]))],
            "bass_profile": [round(value, 6) for value in normalized(bass_histogram(normalized_notes, section["start_s"], section["end_s"]))],
            "bass_notes": _section_bass_notes(normalized_notes, section["start_s"], section["end_s"]),
        }
        evidence["pitch_class_profile"] = evidence["pitch_class_histogram"]
        section_payloads.append(
            {
                "start_s": section["start_s"],
                "end_s": section["end_s"],
                "key": key_details["label"],
                "key_details": key_details,
                "chords": chords,
                "scales": scales,
                "evidence": evidence,
            }
        )

    section_payloads = [_apply_blues_override(section, normalized_notes) for section in section_payloads]
    form_payload = analyze_form(normalized_notes, section_payloads, hints)
    # A detected chorus grid yields bar-accurate chords for real tempos; the fixed
    # 2-second grid remains the default so fixture-calibrated behavior is unchanged.
    chord_track_full = form_payload.get("chord_track_override") or detect_chords(normalized_notes, merge_repeats=True)
    chord_track = [
        {"start_s": chord["start_s"], "end_s": chord["end_s"], "label": chord["label"]}
        for chord in chord_track_full
    ]
    scale_track = _build_scale_track_payload(normalized_notes, section_payloads, form_payload)
    total_duration = sum(note.duration_s for note in normalized_notes)
    span_start, span_end = note_span(normalized_notes)
    no_piano = len(normalized_notes) < 4 or total_duration < 0.5 or span_end - span_start < 0.5
    notes_payload = [note.as_dict() for note in normalized_notes]
    return {
        "analysis_id": analysis_id,
        "status": "complete",
        "error": None,
        "tuning_offset_cents": None,
        "overall_key": form_payload["overall_key"],
        "form": form_payload["form"]["label"],
        "form_details": form_payload["form"],
        "modulations": form_payload["modulations"],
        "local_keys": form_payload["local_keys"],
        "form_sections": form_payload["form_sections"],
        "notes": notes_payload,
        "note_events": notes_payload,
        "chords": chord_track_full,
        "chord_track": chord_track,
        "scale_track": scale_track,
        "sections": section_payloads,
        "confidence": _confidence(section_payloads, no_piano),
        "no_piano": no_piano,
        "analysis_hints": hints or None,
    }
