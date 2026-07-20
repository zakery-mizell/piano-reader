# Analysis Result Schema

`python -m backend.analyze <audio> -o out.json` writes one JSON object. The same
shape is the API/UI contract.

Required top-level fields:

- `analysis_id`: string derived from the input filename or API job id.
- `status`: `queued`, `running`, `complete`, or `failed`.
- `error`: nullable string.
- `tuning_offset_cents`: nullable number; positive means the source piano is sharp.
- `transcription_engine`: `{name, version}`.
- `notes`: transcribed MIDI-style events `{pitch, onset_s, offset_s, velocity}`.
- `sections`: ordered musical sections.
- `overall_key`: nullable string label.
- `form`: nullable string; `null` means no confident form claim. When a repeating chord
  cycle is detected it reads like `repeating 8-chord cycle`; the 12-bar blues label takes
  precedence when the blues detector fires.
- `overall_notes`: nullable free-text description of the whole piece (up to 4000
  characters), written by the user in the browser's Notes field. Engines never
  populate it.
- `form_sections`: ordered high-level form blocks `{start_s, end_s, label}`. Labels are
  `Chorus 1`, `Chorus 2`, ... for a detected repeating cycle (or blues choruses), and fall
  back to neutral `Section 1`, `Section 2`, ... aligned to the harmonic `sections` when no
  cycle is found.
- `chord_track`: flat, fine-grained chord timeline `{start_s, end_s, label}` covering the
  whole recording (one entry per detected chord event, before per-section aggregation).
  The richer per-section `chords` field is retained for compatibility.
- `melody_track`: user-annotated melody timeline `{start_s, end_s, label}`. Engines emit
  an empty array; entries are created in the browser's melody pill row and free-text
  labels (e.g. `E pentatonic run`) are allowed.
- `scale_track`: scale-in-use timeline `{start_s, end_s, label}`. The engine populates it
  from windowed scale ranking (aligned to the chorus bar grid when one is detected, with
  a minimum-collection preference so pentatonic playing is labeled as the pentatonic,
  not its 7-note superset); it is user-editable like the other pill rows.
- `roll_annotations`: user-drawn labeled boxes over the piano roll,
  `{start_s, end_s, low_pitch, high_pitch, label}` — e.g. marking a left-hand vamp or a
  repeated line. Engines emit an empty array.
- `analysis_hints`: optional priors supplied with the upload (tonic, mode, bars per
  chorus, roman-numeral progression, original hint text) — recorded for
  transparency about what conditioned the analysis.
- `confidence`: 0..1 aggregate analysis confidence.
- `no_piano`: boolean, true when the note event surface is too sparse to analyze.
- `annotation_metadata`: optional object added by the browser's **Save JSON** action.
  It identifies the `piano-reader-analysis` format and records its version,
  save/export time, and whether the note events are still the untouched
  transcription (`notes_read_only`; becomes `false` once notes are edited and
  saved). `chord_track`, `form_sections`, `melody_track`, `scale_track`,
  `overall_key`, `form`, `overall_notes`, and (when edited) `notes` contain the
  user's corrections.
- `detected_timelines`: optional preserved copy of the model-generated `chord_track`,
  `form_sections`, `melody_track`, and `scale_track` (created the first time
  corrections are saved), plus `notes` — the untouched transcription — preserved the
  first time edited notes are saved. `roll_annotations` are purely user data.

Saved JSON files intentionally do not embed source audio. Opening one restores the
piano roll, inferred details, and editable timelines without rerunning transcription;
playback requires analyzing or otherwise reopening the source audio separately.

Each section contains:

- `start_s`, `end_s`: section bounds in seconds.
- `key`: nullable key/tonal-center label such as `C major`, `D dorian`, or `F blues`.
- `chords`: chord events with `start_s`, `end_s`, `root`, `root_pc`, `quality`,
  `label`, and `score`.
- `scales`: ranked scale-use candidates with `root`, `root_pc`, `kind`, `label`, and
  `score`.
- `evidence.pitch_class_histogram`: normalized 12-bin pitch-class support, C through B.
- `evidence.bass_notes`: low-register note events supporting bass/root inference.

Compatibility note: `note_events` is currently emitted as an alias of `notes` for older
tests and scripts. New consumers should read `notes`.
