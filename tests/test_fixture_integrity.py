from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf

from tests.metrics import score_files

FIXTURE_ROOT = Path(__file__).resolve().parent / "fixtures"
MANIFEST_PATH = FIXTURE_ROOT / "manifest.json"

REQUIRED_ROLES = {
    "c_major_piece",
    "a_minor_piece",
    "d_dorian_canonical",
    "d_dorian_bass_removed",
    "f_12_bar_blues",
    "c_to_g_modulation",
    "block_chord_progression",
    "arpeggiated_chord_progression",
    "long_form_3min",
    "harmonically_stable_20s",
}
REQUIRED_CHORD_QUALITIES = {"maj", "min", "dim", "aug", "7", "maj7", "m7", "m7b5"}
REQUIRED_SCALE_KINDS = {"major", "major_pentatonic", "minor_pentatonic", "blues", "dorian", "mixolydian"}


def load_manifest() -> dict:
    return json.loads(MANIFEST_PATH.read_text())


def test_manifest_contains_required_fixture_coverage() -> None:
    manifest = load_manifest()
    fixtures = manifest["fixtures"]
    roles = {role for entry in fixtures for role in entry["roles"]}
    assert REQUIRED_ROLES <= roles
    assert REQUIRED_CHORD_QUALITIES <= set(manifest["coverage"]["chord_qualities"])
    assert REQUIRED_SCALE_KINDS <= set(manifest["coverage"]["scale_kinds"])
    assert any(entry["duration_s"] >= 180.0 for entry in fixtures)

    required_manifest_roles = set(manifest["required_coverage"]["roles"])
    assert required_manifest_roles <= roles


def test_fixture_files_and_note_event_exports_exist() -> None:
    manifest = load_manifest()
    for entry in manifest["fixtures"]:
        for key in ("midi_path", "ground_truth_path", "note_events_path", "clean_audio_path", "degraded_audio_path"):
            assert (FIXTURE_ROOT / entry[key]).exists(), f"{entry['id']} missing {key}"

        notes = json.loads((FIXTURE_ROOT / entry["note_events_path"]).read_text())
        assert notes, f"{entry['id']} has no note events"
        for note in notes:
            assert {"pitch", "onset_s", "offset_s", "velocity"} == set(note)
            assert 0 <= note["pitch"] <= 127
            assert note["onset_s"] < note["offset_s"]
            assert 0 <= note["velocity"] <= 127


def test_encoded_examples_exist() -> None:
    manifest = load_manifest()
    clean_examples = [path for entry in manifest["fixtures"] for path in entry.get("clean_encoded_paths", [])]
    degraded_examples = [path for entry in manifest["fixtures"] for path in entry.get("degraded_encoded_paths", [])]
    assert any(path.endswith(".mp3") for path in clean_examples)
    assert any(path.endswith(".m4a") for path in clean_examples)
    assert any(path.endswith(".mp3") for path in degraded_examples)
    assert any(path.endswith(".m4a") for path in degraded_examples)
    for path in clean_examples + degraded_examples:
        assert (FIXTURE_ROOT / path).exists(), f"missing encoded audio {path}"


def test_degraded_audio_snr_and_metadata_are_at_or_below_floor() -> None:
    manifest = load_manifest()
    for entry in manifest["fixtures"]:
        clean, clean_sr = sf.read(FIXTURE_ROOT / entry["clean_audio_path"], always_2d=False)
        degraded, degraded_sr = sf.read(FIXTURE_ROOT / entry["degraded_audio_path"], always_2d=False)
        assert clean_sr == degraded_sr
        if clean.ndim > 1:
            clean = np.mean(clean, axis=1)
        if degraded.ndim > 1:
            degraded = np.mean(degraded, axis=1)
        length = min(len(clean), len(degraded))
        clean = clean[:length].astype(np.float64)
        degraded = degraded[:length].astype(np.float64)
        noise = degraded - clean
        measured_snr = 10.0 * math.log10(float(np.mean(clean * clean)) / max(float(np.mean(noise * noise)), 1e-18))
        assert measured_snr <= 20.0, f"{entry['id']} measured SNR too mild: {measured_snr:.2f} dB"

        metadata_path = (FIXTURE_ROOT / entry["degraded_audio_path"]).with_suffix(".degradation.json")
        metadata = json.loads(metadata_path.read_text())
        assert metadata["noise_snr_db"] <= 20.0
        assert 20.0 <= metadata["detune_cents"] <= 40.0
        assert metadata["bandpass_low_hz"] == 150.0
        assert metadata["bandpass_high_hz"] == 8000.0
        assert metadata["small_room_ir"]["wet_mix"] > 0.0


def test_symbolic_note_exports_match_ground_truth_midi() -> None:
    manifest = load_manifest()
    for entry in manifest["fixtures"]:
        result = score_files(FIXTURE_ROOT / entry["note_events_path"], FIXTURE_ROOT / entry["midi_path"])
        assert result["f1"] == 1.0
