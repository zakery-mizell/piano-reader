# piano-reader

Local web app that analyzes rough phone recordings of solo piano. Upload a
recording and the app decodes it, transcribes notes, and labels musical sections
with keys, chords, and scales, rendered over an interactive waveform. It runs
entirely on your machine; nothing leaves localhost at runtime.

## Prerequisites

- **uv** — manages the Python 3.11 virtual environment and dependencies
  (install from <https://docs.astral.sh/uv/>).
- **ffmpeg** — audio decoding. Expected at `/opt/homebrew/bin/ffmpeg`
  (`brew install ffmpeg`).
- **fluid-synth** — only needed to render the test fixtures, not to run the app
  (`brew install fluid-synth`).

The default transcription engine is `muscriptor-large` (Mirelo/Kyutai's open
MuScriptor Large model), chosen after it proved out in day-to-day listening on
real recordings. It requires a one-time gated weight download
(`backend/.venv/bin/python -m backend.pipeline.muscriptor_setup large`). The
`piano_transcription_inference` engine remains available as the fast, low-memory
baseline, and the Basic Pitch ONNX adapter behind `--engine basic-pitch`.

## Quick start

```bash
./run.sh
```

`run.sh` is idempotent and safe to re-run. On a fresh checkout it:

1. creates the Python 3.11 venv at `backend/.venv` (via `uv venv`) if missing;
2. installs dependencies (`uv pip install -e .`);
3. performs one-time network downloads **only if they are missing** — the
   GeneralUser GS SoundFont (fixture rendering) and the piano transcription model
   weights (Zenodo checkpoint, cached under
   `~/piano_transcription_inference_data/`);
4. serves the app.

Once running, open **<http://127.0.0.1:8000>** in a browser. After the one-time
downloads complete, subsequent launches and every analysis are fully offline.

## Using the app

- **Supported formats:** `.wav`, `.mp3`, `.m4a`. Other extensions and corrupt
  audio are rejected with a readable error.
- **Transcription model:** choose the current piano-specific model or the
  experimental **Mirelo / MuScriptor Large** model before uploading. Each saved
  analysis records and displays which transcriber produced its notes.
- **Hints (optional):** condition an upload with what you already know — free text
  like `12-bar blues in E minor: i bVI bVI bVI bVI i biii biii bVII IV IV i`
  (key, bar count, and roman-numeral progression are parsed; lowercase = minor),
  and/or pick a previously corrected analysis as a **Template** so its key, bar
  count, and per-bar progression guide the new one. Hints constrain the chorus
  grid and chord labels; a declared progression is applied only when it actually
  matches the detected roots, and all boundaries still come from the audio. The
  hints used are stored in the result as `analysis_hints`.
- **Piano roll:** every detected note is drawn by pitch and real recorded time.
  There is no grid: nothing is snapped, quantized, or forced onto a meter. Section
  colors and boundaries remain visible behind the notes, and the horizontal scale is
  adjustable. A **Compact** toggle hides pitch rows with no notes and labels every
  remaining row. **✏ Box note** draws a labeled box over any time/pitch region (e.g.
  “left hand vamp”); boxes can be renamed, moved, and deleted.
- **Corrections:** chord, scale, and section pills live in three rows pinned
  under the piano roll and share its time scale. Drag a pill to move it, drag an edge
  to resize — edges snap to detected note starts/ends, never to a grid — double-click
  it to rename (free text like `C pentatonic + b7` is fine), and double-click empty
  row space to add. Shift-click selects a range; Cmd/Ctrl+C/V copies and pastes it at
  the playhead. The inspector offers root/quality dropdowns for chords and
  root/scale-kind dropdowns for scales; overall key and form are edited directly in
  the summary line. **Save changes** updates the local saved analysis while
  preserving the original detected timelines.
- **Note editing:** the **♪ Edit notes** mode makes the MIDI notes themselves
  editable — drag empty space to draw a note, drag a note to move it (vertical drag
  re-pitches), drag an edge to resize, Delete removes it. The first time edited
  notes are saved, the untouched transcription is preserved in
  `detected_timelines.notes` and the analysis is marked `notes_read_only: false`,
  so the original evidence is never silently lost.
- **Form detection on real recordings:** the engine detects a false start (a short
  opening gesture, a silence, then a restart), finds the repeating chorus period by
  chroma self-similarity, fits an 8/12/16-bar grid to it by cross-chorus agreement
  and harmonic purity, labels every bar's chord with cross-chorus pattern completion,
  and emits a windowed scale track that prefers pentatonic labels when the pentatonic
  collection covers the melody. Through-formed pieces with no repeating chorus fall
  back to texture-novelty sections (symbolic Foote novelty over chroma, register,
  density, and dynamics). A reusable LLM prompt for MIDI-only section analysis lives
  in `docs/prompts/midi-section-analysis.md`, and worked analyses of the sample
  recordings in `docs/musical-analyses.md`.
- **Saved analyses:** completed analyses automatically appear in the local **Saved
  analyses** library with their audio, notes, and corrections, including after the app
  restarts. Each row has a **×** button that permanently deletes the analysis and its
  audio from this Mac. **Export JSON** creates a portable backup; **Open analysis JSON**
  reopens that workspace later without rerunning transcription. Audio is not embedded in
  an exported JSON, so the imported workspace remains inspectable but has no playback.
- **Your recordings:** put real recordings anywhere; the app copies uploads into
  `analysis-output/api/`. The `samples/` directory holds the user's own
  recordings and is read-only — never modified by the app or tooling.
- **No-piano / low-confidence:** if a recording has no detectable piano (the note
  surface is too sparse), analysis still completes but returns `no_piano: true`
  with low `confidence`, and the UI shows an explicit "No piano detected / low
  confidence" state instead of inventing sections.

## Analysis JSON schema

All analysis output flows through one documented JSON schema; the UI reads only
that schema. It is documented in **`docs/schema.md`** and includes
`tuning_offset_cents`, `transcription_engine`, `notes`, `sections`,
`overall_key`, nullable `form`, `confidence`, and `no_piano`.

## Analysis CLI

```bash
backend/.venv/bin/python -m backend.analyze tests/fixtures/renders/clean/c_major_piece.wav -o /tmp/c_major.analysis.json
```

The CLI runs decode, tuning estimation/compensation, transcription, and symbolic
inference, then writes the documented schema. Corrupt audio and unsupported
extensions exit nonzero with a one-line `error: ...` message.

Optional engine selection:

```bash
backend/.venv/bin/python -m backend.analyze audio.wav -o out.json --engine piano_transcription_inference
backend/.venv/bin/python -m backend.analyze audio.wav -o out.json --engine basic-pitch
backend/.venv/bin/python -m backend.analyze audio.wav -o out.json --engine muscriptor-large
```

`backend.pipeline.cli` remains as a compatibility wrapper around the same
integrated analyzer.

## Experimental Mirelo / MuScriptor Large

The open model behind Mirelo's release is **MuScriptor Large** (1.4B
parameters). Its weights use the **CC BY-NC 4.0** license, so they are suitable
for non-commercial experimentation but are not a drop-in commercial dependency.
Mirelo also states that its hosted Studio uses a separately improved model
trained on more data, so local open-weight results are not expected to exactly
match the website demo.

One-time setup:

1. Accept the license at <https://huggingface.co/MuScriptor/muscriptor-large>.
2. Authenticate locally without putting the token in this repository:

   ```bash
   backend/.venv/bin/hf auth login
   ```

3. Download the weights:

   ```bash
   backend/.venv/bin/python -m backend.pipeline.muscriptor_setup large
   ```

The 5.1 GiB checkpoint is stored under the ignored project-local directory
`.model-cache/muscriptor-large/`; it is never committed to GitHub and is never
downloaded during an analysis. On this Apple Silicon Mac the adapter uses MPS,
conditions the multi-instrument model on `acoustic_piano`, and uses neutral MIDI
velocity because MuScriptor recovers pitch and timing but not loudness.

The reproducible comparison command is:

```bash
backend/.venv/bin/python -m backend.benchmarks.compare_transcription \
  --engine muscriptor-large \
  --fixtures c_major_piece d_dorian_canonical arpeggiated_chord_progression \
  --kinds clean degraded \
  --output analysis-output/benchmarks/muscriptor-large.json
```

The same command with `--engine piano_transcription_inference` is the fixed
baseline. On the representative six-case run, MuScriptor Large scored **0.885**
mean pitch-exact onset F1 versus **0.892** for the default. It improved two
degraded cases but regressed several clean cases, used about **11.0 GB** peak RAM
versus **1.9 GB**, and ran at **0.81×** audio duration versus **0.30×**. Despite
the near-tied fixture score, it is now the default based on stronger results on
the user's real recordings; the engine remains an editable per-upload choice.
The complete per-case record and reproduction commands are in
**`docs/mirelo-evaluation.md`**.

## Fixture Workflow

```bash
backend/.venv/bin/python tests/fixtures/generate_fixtures.py
backend/.venv/bin/python tests/fixtures/render.py
backend/.venv/bin/python tests/fixtures/degrade.py
backend/.venv/bin/python tests/metrics.py tests/fixtures/note_events/c_major_piece.json tests/fixtures/midi/c_major_piece.mid
backend/.venv/bin/python tests/metrics.py --manifest tests/fixtures/manifest.json --transcription-dir /tmp/transcriptions
backend/.venv/bin/python -m pytest
```

Generated fixture metadata is pinned in `tests/fixtures/manifest.json`. Ground
truth JSON files live under `tests/fixtures/ground_truth/`; symbolic note-event
exports live under `tests/fixtures/note_events/`.

## Symbolic Inference

The inference engine in `backend/inference/` operates only on note events with
`pitch`, `onset_s`, `offset_s`, and `velocity`. It provides:

- bass-aware key/tonal-center estimation;
- chord detection for `{maj, min, dim, aug, 6, m6, 7, maj7, m7, m7b5}`, with
  bass-aware 6th-vs-relative-seventh disambiguation;
- a fine-grained `chord_track` timeline plus per-section aggregated `chords`;
- per-section scale ranking for major, natural minor, major/minor pentatonic,
  blues, dorian, and mixolydian;
- harmonic section detection, modulation reporting, overall key aggregation,
  12-bar blues form detection, and repeating chord-cycle (chorus) detection that
  fills `form_sections`, all with explicit unknown-form abstention.

Example:

```bash
backend/.venv/bin/python - <<'PY'
import json
from pathlib import Path
from backend.inference import analyze_notes

notes = json.loads(Path("tests/fixtures/note_events/d_dorian_canonical.json").read_text())
result = analyze_notes(notes)
print(result["overall_key"], result["sections"][0]["scales"][0]["label"])
PY
```

## Limitations

This is a first validated engine with deliberate scope boundaries. Be honest with
its output:

- **Heuristic, best-effort form detection.** Song form is detected heuristically
  (currently 12-bar blues) and abstains with an explicit unknown state whenever no
  confident form is present. It is not a general structural analyzer.
- **Solo piano only.** The pipeline assumes a single, unaccompanied piano.
  Ensembles, vocals, or other instruments are out of scope and degrade results.
- **Local persistence only.** Saved analyses and corrections survive app
  restarts on this Mac, but they are not synced to cloud storage. Export JSON for
  portable backups; exported JSON intentionally does not embed the source audio.
- **Limited chord vocabulary.** The chord vocabulary is
  `{maj, min, dim, aug, 6, m6, 7, maj7, m7, m7b5}`. Sixth and minor-sixth chords (6/m6)
  are now detected via **bass-aware disambiguation**: because a 6th chord shares its exact
  pitch-class set with a relative m7/m7b5 (e.g. C6 == Am7), the sounding bass note decides
  the spelling — a C bass yields `C6`, an A bass yields `Am7`; when the bass is ambiguous
  the analyzer keeps the m7/m7b5 reading. Altered dominants and extended jazz spellings
  (b9, #11, 13) remain **excluded** and collapse to the nearest supported quality — a
  design decision, not a bug (`docs/decisions/chord-vocabulary.md`).
- **No-piano / low-confidence behavior.** For audio without a detectable piano the
  analysis returns `no_piano: true` with low confidence and no fabricated
  sections, rather than guessing keys or chords.

## Fully local at runtime

The frontend is static and build-free with no runtime CDN references; WaveSurfer
is vendored under `frontend/vendor/`, and every browser request targets localhost.
Model weights and the SoundFont are downloaded once during setup and are pure
cache hits during analysis — the analysis path makes no outbound network calls.
