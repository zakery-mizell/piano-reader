from __future__ import annotations

import subprocess
from pathlib import Path


FRONTEND_ROOT = Path(__file__).resolve().parents[1] / "frontend"


def test_frontend_uses_local_wavesurfer_and_no_runtime_urls() -> None:
    index = (FRONTEND_ROOT / "index.html").read_text()
    assert "./vendor/wavesurfer.min.js" in index
    assert "https://" not in index
    assert "http://" not in index

    vendor = FRONTEND_ROOT / "vendor" / "wavesurfer.min.js"
    assert vendor.exists()
    assert vendor.stat().st_size > 10_000

    # The SVG namespace is an inert XML identifier required by standalone .svg
    # files, not a runtime fetch — exempt exactly that string and nothing else.
    svg_xmlns = 'xmlns="http://www.w3.org/2000/svg"'
    for path in FRONTEND_ROOT.rglob("*"):
        if path.is_file():
            text = path.read_text(errors="ignore").replace(svg_xmlns, "")
            assert "https://" not in text
            assert "http://" not in text
            assert "cdn" not in text.lower()


def test_frontend_exposes_contract_state_hooks() -> None:
    app_js = (FRONTEND_ROOT / "app.js").read_text()
    index = (FRONTEND_ROOT / "index.html").read_text()
    frontend_text = index + app_js
    for hook in [
        "data-testid=\"file-input\"",
        "data-testid=\"status-panel\"",
        "data-testid=\"waveform\"",
        "data-testid=\"piano-chord-strip\"",
        "data-testid=\"piano-scale-strip\"",
        "data-testid=\"piano-section-strip\"",
        "data-testid=\"annotate-toggle\"",
        "data-testid=\"note-edit-toggle\"",
        "data-testid=\"add-scale\"",
        "data-testid=\"chord-inspector\"",
        "data-testid=\"compact-toggle\"",
        "data-testid=\"overall-key\"",
        "data-testid=\"form-value\"",
        "data-testid=\"upload-toggle\"",
        "data-testid=\"no-piano-state\"",
        "data-testid=\"piano-roll\"",
        "data-testid=\"annotation-editor\"",
        "data-testid=\"open-analysis\"",
        "data-testid=\"export-analysis\"",
        "data-testid=\"save-corrections\"",
        "data-testid=\"saved-library\"",
        "data-testid=\"engine-select\"",
    ]:
        assert hook in index

    for fragment in [
        "\"/api/analyses\"",
        "pollAnalysis",
        "WaveSurfer.create",
        "melody_track",
        "scale_track",
        "roll_annotations",
        "snapToNoteEdge",
        "No piano detected / low confidence",
        "pianoReaderDebug",
        "normalizeImportedAnalysis",
        "exportAnalysisJson",
        "renderPianoRoll",
        "beginPillDrag",
        "startPillLabelEdit",
        "addPillAt",
        "deleteSavedAnalysis",
        "saveCorrectionsToLibrary",
        "loadSavedAnalyses",
        "loadTranscriptionEngines",
        "formData.append(\"engine\"",
    ]:
        assert fragment in frontend_text


def test_listening_play_keys_is_wired_and_tuned() -> None:
    index = (FRONTEND_ROOT / "index.html").read_text()
    app_js = (FRONTEND_ROOT / "app.js").read_text()
    assert 'data-testid="play-keys-toggle"' in index
    for fragment in [
        "setPlayKeysMode",
        "tuning_offset_cents",
        "createPeriodicWave",
        "keyFrequency",
        "keyPitchAtPoint",
        "fallingNotePitchAt",
        "resweepHeldPointers",
        "listeningAnnotationRects",
    ]:
        assert fragment in app_js


def test_frontend_javascript_is_syntactically_valid() -> None:
    completed = subprocess.run(
        ["node", "--check", str(FRONTEND_ROOT / "app.js")],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_hidden_results_stay_hidden_until_an_analysis_loads() -> None:
    index = (FRONTEND_ROOT / "index.html").read_text()
    style = (FRONTEND_ROOT / "style.css").read_text()
    assert 'id="results" data-testid="results-view" hidden' in index
    assert "[hidden]" in style
    assert "display: none !important" in style
