from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.inference import (
    analyze_notes,
    clip_notes,
    detect_chords,
    detect_cycle,
    detect_sections,
    estimate_key,
    identify_chord,
    rank_scales,
    transpose_notes,
)
from backend.inference.theory import NOTE_NAME_TO_PC

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures"


def load_notes(fixture_id: str) -> list[dict]:
    return json.loads((FIXTURE_ROOT / "note_events" / f"{fixture_id}.json").read_text())


def load_ground_truth(fixture_id: str) -> dict:
    return json.loads((FIXTURE_ROOT / "ground_truth" / f"{fixture_id}.json").read_text())


def root_pc(root: str) -> int:
    return NOTE_NAME_TO_PC[root]


def assert_root_and_kind(observed: dict, expected: dict) -> None:
    assert observed["root_pc"] == root_pc(expected["root"])
    assert observed["kind"] == expected["kind"]


def test_key_estimation_single_key_fixtures_and_all_transpositions() -> None:
    c_notes = load_notes("c_major_piece")
    a_notes = load_notes("a_minor_piece")

    assert estimate_key(c_notes)["label"] == "C major"
    assert estimate_key(a_notes)["label"] == "A minor"

    for semitones in range(1, 12):
        transposed = estimate_key(transpose_notes(c_notes, semitones))
        assert transposed["root_pc"] == semitones % 12
        assert transposed["mode"] == "major"


def test_bass_aware_canonical_dorian_contrast() -> None:
    with_bass = analyze_notes(load_notes("d_dorian_canonical"), analysis_id="with-bass")
    without_bass = analyze_notes(load_notes("d_dorian_bass_removed"), analysis_id="without-bass")

    with_key = with_bass["sections"][0]["key_details"]
    without_key = estimate_key(load_notes("d_dorian_bass_removed"))

    assert with_key["root_pc"] == root_pc("D")
    assert with_key["mode"] in {"natural_minor", "dorian", "minor_pentatonic"}
    assert with_key["label"] != "C major"
    assert without_key["root_pc"] in {root_pc("C"), root_pc("A")}
    assert without_bass["sections"][0]["key_details"]["root_pc"] in {root_pc("C"), root_pc("A")}


@pytest.mark.parametrize("fixture_id", ["block_chord_progression", "arpeggiated_chord_progression"])
def test_chord_detection_block_and_arpeggiated_vocabulary(fixture_id: str) -> None:
    detected = detect_chords(load_notes(fixture_id))
    expected = load_ground_truth(fixture_id)["chords"]

    assert len(detected) == len(expected)
    for observed, target in zip(detected, expected, strict=True):
        assert observed["root_pc"] == root_pc(target["root"])
        assert observed["quality"] == target["quality"]
        assert observed["start_s"] == pytest.approx(target["start_s"], abs=0.05)
        assert observed["end_s"] == pytest.approx(target["end_s"], abs=0.25)


def _note(pitch: int, onset_s: float, offset_s: float) -> dict:
    return {"pitch": pitch, "onset_s": onset_s, "offset_s": offset_s, "velocity": 80}


def _sixth_voicing(bass_pitch: int, upper_pitches: list[int]) -> list[dict]:
    # Same {A, C, E, G}-style pitch-class set held for one window; only the bass differs.
    notes = [_note(bass_pitch, 0.0, 2.0)]
    notes += [_note(pitch, 0.0, 2.0) for pitch in upper_pitches]
    return notes


def test_sixth_chord_bass_disambiguation_maj6_vs_m7() -> None:
    # A-C-E-G pitch set: C bass -> C6, A bass -> Am7 (previous behavior when ambiguous).
    upper = [69, 72, 76, 79]  # A4, C5, E5, G5
    c_bass = identify_chord(_sixth_voicing(48, upper))  # C3 bass
    a_bass = identify_chord(_sixth_voicing(45, upper))  # A2 bass

    assert c_bass["quality"] == "6"
    assert c_bass["label"] == "C6"
    assert a_bass["quality"] == "m7"
    assert a_bass["label"] == "Am7"


def test_sixth_chord_bass_disambiguation_m6_vs_m7b5() -> None:
    # C-Eb-G-A pitch set: C bass -> Cm6, A bass -> Am7b5.
    upper = [72, 75, 79, 81]  # C5, Eb5, G5, A5
    c_bass = identify_chord(_sixth_voicing(48, upper))  # C3 bass
    a_bass = identify_chord(_sixth_voicing(45, upper))  # A2 bass

    assert c_bass["quality"] == "m6"
    assert c_bass["label"] == "Cm6"
    assert a_bass["quality"] == "m7b5"
    assert a_bass["label"] == "Am7b5"


def test_cycle_detection_clean_fuzzy_and_none() -> None:
    clean = [0, 5, 7, 5] * 4  # four repeats of a 4-chord turnaround
    fuzzy = [0, 5, 7, 5, 0, 5, 7, 5, 0, 2, 7, 5, 0, 5, 7, 5]  # one wrong slot
    through_composed = [0, 2, 4, 5, 7, 9, 11, 1, 3, 6, 8, 10]

    clean_cycle = detect_cycle(clean)
    fuzzy_cycle = detect_cycle(fuzzy)

    assert clean_cycle is not None and clean_cycle["period"] == 4
    assert clean_cycle["agreement"] == 1.0
    assert fuzzy_cycle is not None and fuzzy_cycle["period"] == 4
    assert 0.6 <= fuzzy_cycle["agreement"] < 1.0
    assert detect_cycle(through_composed) is None


def test_scale_usage_per_detected_section_and_transposition() -> None:
    result = analyze_notes(load_notes("long_form_3min"), analysis_id="long-form")
    expected_sections = load_ground_truth("long_form_3min")["sections"]

    assert len(result["sections"]) == len(expected_sections)
    for observed, expected in zip(result["sections"], expected_sections, strict=True):
        assert observed["start_s"] == pytest.approx(expected["start_s"], abs=2.0)
        assert observed["end_s"] == pytest.approx(expected["end_s"], abs=2.0)
        assert_root_and_kind(observed["scales"][0], expected["scales"][0])

    c_major_transposed = transpose_notes(load_notes("c_major_piece"), 5)
    top_transposed = rank_scales(c_major_transposed, limit=1)[0]
    assert top_transposed["root_pc"] == root_pc("F")
    assert top_transposed["kind"] == "major"


def test_section_boundaries_and_stable_passage_hysteresis() -> None:
    modulation = analyze_notes(load_notes("c_to_g_modulation"), analysis_id="modulation")
    assert len(modulation["sections"]) == 2
    assert modulation["sections"][1]["start_s"] == pytest.approx(32.0, abs=2.0)

    stable_notes = clip_notes(load_notes("long_form_3min"), 0.0, 32.0)
    stable_sections = detect_sections(stable_notes)
    assert len(stable_sections) <= 2


def test_form_modulation_overall_key_and_unknown_abstention() -> None:
    blues = analyze_notes(load_notes("f_12_bar_blues"), analysis_id="blues")
    assert blues["form_details"]["kind"] == "12-bar blues"
    assert blues["overall_key"] == "F blues"

    modulation = analyze_notes(load_notes("c_to_g_modulation"), analysis_id="modulation")
    assert [item["label"] for item in modulation["local_keys"]] == ["C major", "G major"]
    assert modulation["modulations"] == [{"from": "C major", "to": "G major", "change_s": 32.0}]
    assert modulation["overall_key"] == "C major"

    single_key = analyze_notes(load_notes("c_major_piece"), analysis_id="single-key")
    assert single_key["overall_key"] == "C major"

    unknown = analyze_notes(load_notes("block_chord_progression"), analysis_id="unknown-form")
    assert unknown["form_details"]["kind"] == "unknown"


def _chorus_test_notes() -> list[dict]:
    """A false start, then three choruses of a 12-bar minor progression at 1.5 s bars."""

    notes = [_note(pitch, 0.2 + 0.2 * index, 0.4 + 0.2 * index) for index, pitch in enumerate((52, 55, 59))]
    e_min = (40, 52, 55, 59)
    c_maj = (36, 48, 52, 55)
    g_min = (43, 55, 58, 62)
    d_maj = (38, 50, 54, 57)
    a_maj = (45, 57, 61, 64)
    progression = [e_min, c_maj, c_maj, c_maj, c_maj, e_min, g_min, g_min, d_maj, a_maj, a_maj, e_min]
    cursor = 3.0
    for _ in range(3):
        for chord in progression:
            notes.extend(_note(pitch, cursor, cursor + 1.45) for pitch in chord)
            cursor += 1.5
    return notes


def test_false_start_chorus_grid_and_bar_chords() -> None:
    result = analyze_notes(_chorus_test_notes(), analysis_id="chorus-test")
    details = result["form_details"]

    assert result["form_sections"][0]["label"] == "False start"
    assert details["kind"] == "12-bar chorus"
    assert details["bars_per_chorus"] == 12
    assert details["cycles"] == 3
    labels = [section["label"] for section in result["form_sections"]]
    assert labels == ["False start", "Chorus 1", "Chorus 2", "Chorus 3"]

    # Repeated bars merge into segments within a chorus (never across the boundary):
    # [Em, Cmaj x4, Em, Gm x2, Dmaj, Amaj x2, Em] -> 7 segments per chorus.
    assert len(result["chord_track"]) == 21
    chorus_labels = [chord["label"] for chord in result["chord_track"][:7]]
    assert chorus_labels == ["Em", "Cmaj", "Em", "Gm", "Dmaj", "Amaj", "Em"]
    labels = [chord["label"] for chord in result["chord_track"]]
    assert labels[7:14] == labels[:7] == labels[14:21]

    assert isinstance(result["scale_track"], list)
    assert all(track["end_s"] > track["start_s"] for track in result["scale_track"])


def test_false_start_requires_real_gap_and_short_fragment() -> None:
    from backend.inference.form import detect_false_start

    # Continuous playing: no false start.
    continuous = [_note(60, index * 0.5, index * 0.5 + 0.45) for index in range(40)]
    assert detect_false_start(continuous) is None

    # Short fragment, real silence, long remainder: false start detected.
    fragment = [_note(60, 0.0, 0.5), _note(64, 0.4, 0.9)]
    remainder = [_note(60, 3.0 + index * 0.5, 3.4 + index * 0.5) for index in range(40)]
    found = detect_false_start(fragment + remainder)
    assert found is not None
    assert found["end_s"] == pytest.approx(0.9, abs=0.01)
    assert found["restart_s"] == pytest.approx(3.0, abs=0.01)


def test_novelty_sections_split_contrasting_textures() -> None:
    from backend.inference.novelty import novelty_boundaries

    # 30 s of dense low material, then 30 s of sparse high material: one clear
    # texture boundary near t=30.
    notes = []
    t = 0.0
    while t < 30.0:
        notes.extend(_note(p, t, t + 0.4) for p in (36, 43, 48, 52))
        t += 0.5
    while t < 60.0:
        notes.append(_note(79 + int(t) % 5, t, t + 1.2))
        t += 1.5
    boundaries = novelty_boundaries(notes)
    assert boundaries, "expected at least one texture boundary"
    assert any(abs(b - 30.0) <= 3.0 for b in boundaries), boundaries


def test_hint_parsing_and_progression_conditioning() -> None:
    from backend.inference.hints import hints_from_reference, parse_hint_text

    hints = parse_hint_text(
        "12-bar blues in E minor: Imin-bVImaj-bVImaj-bVImaj bVImaj-Imin-bIIImin-bIIImin bVIImaj-IVmaj-IVmaj-Imin"
    )
    assert hints["tonic_pc"] == 4
    assert hints["mode"] == "minor"
    assert hints["bars_per_chorus"] == 12
    assert [slot["degree"] for slot in hints["progression"]] == [0, 8, 8, 8, 8, 0, 3, 3, 10, 5, 5, 0]
    assert hints["progression"][0]["quality"] == "min"
    assert hints["progression"][1]["quality"] == "maj"

    # A hinted progression steers the chorus labels: declare slot 9 (bVII) as a
    # dominant seventh and the conditioned analysis reports D7 there.
    hinted = dict(hints)
    hinted["progression"] = [dict(slot) for slot in hints["progression"]]
    hinted["progression"][8]["quality"] = "7"
    result = analyze_notes(_chorus_test_notes(), analysis_id="hinted", hints=hinted)
    labels = [chord["label"] for chord in result["chord_track"][:7]]
    assert labels == ["Em", "Cmaj", "Em", "Gm", "D7", "Amaj", "Em"]
    assert result["analysis_hints"]["bars_per_chorus"] == 12

    # Reference conditioning recovers the same priors from a corrected analysis.
    reference = {
        "overall_key": "E minor (dorian color)",
        "form": "12-bar blues (modified)",
        "form_sections": [{"label": "Chorus 1", "start_s": 0.0, "end_s": 18.0}],
        "chord_track": [
            {"label": "Em", "start_s": 0.0, "end_s": 1.5},
            {"label": "Cmaj", "start_s": 1.5, "end_s": 7.5},
            {"label": "Em", "start_s": 7.5, "end_s": 9.0},
            {"label": "Gm", "start_s": 9.0, "end_s": 12.0},
            {"label": "Dmaj", "start_s": 12.0, "end_s": 13.5},
            {"label": "Amaj", "start_s": 13.5, "end_s": 16.5},
            {"label": "Em", "start_s": 16.5, "end_s": 18.0},
        ],
    }
    recovered = hints_from_reference(reference)
    assert recovered["tonic_pc"] == 4
    assert recovered["bars_per_chorus"] == 12
    assert [slot["degree"] for slot in recovered["progression"]] == [0, 8, 8, 8, 8, 0, 3, 3, 10, 5, 5, 0]
