# Prompt: section analysis of a solo-piano MIDI transcription

Use this prompt with any capable LLM when the built-in detectors (chorus grid,
texture novelty) fail or need a second opinion. It asks the model to segment a piece
into musical sections from the note list alone — no audio. Paste the JSON note list
where indicated. Written to work even with weaker models: it forces the model to
compute intermediate tables before naming sections, so it cannot skip to a guess.

---

You are analyzing a solo piano performance. You are given only a transcribed note
list — no audio, no meter, no bar lines. The performance is expressive: timing is
loose, tempo may drift, and nothing is quantized.

INPUT FORMAT
A JSON array of note events, each `{"pitch": <0-127 MIDI>, "onset_s": <seconds>,
"offset_s": <seconds>, "velocity": <1-127>}`, sorted by onset time.

YOUR TASK
Divide the performance into musical sections the way an attentive listener would,
then describe each section. Work strictly in the following order and show each
step's output before moving on.

STEP 1 — Feature table.
Split the piece into consecutive 8-second windows. For every window report, in a
table: (a) note count; (b) mean MIDI pitch; (c) lowest pitch; (d) highest pitch;
(e) mean velocity; (f) the 3 most-used pitch classes by total duration (name them
C, C#, D, ... B); (g) longest silence inside the window, in seconds.

STEP 2 — Change flags.
Compare each window to the previous one. Flag a window when ANY of these hold:
mean pitch moved by more than 5 semitones; note count changed by more than 40%;
the top-3 pitch-class set shares at most one pitch class with the previous
window's; a silence of 1.0 s or longer occurs; mean velocity changed by more than
15. List the flagged window start times.

STEP 3 — Boundary decisions.
Cluster adjacent flags: flags within 8 s of each other form a chain. For each
chain, place a boundary at the window with the MOST flag types (ties: earliest).
If a chain spans more than 16 s, the music is changing continuously — split the
chain at its strongest interior flag as well, so long chains yield two boundaries,
not one. Discard any boundary that would create a section shorter than 10 s. A
boundary is stronger when several flag types fire at once — when in doubt, keep
the strong ones and drop the weak ones. Report the final boundary times.

STEP 4 — Section descriptions.
For each resulting section report: start and end time; a texture description
(dense/sparse, low/high register, loud/soft, running lines vs. block chords vs.
arpeggios); the pitch-class collection it uses and the most plausible scale or
mode name for it; the most likely local tonal center (the pitch class that gets
the most bass-register duration and phrase-ending weight).

STEP 5 — Form summary.
Compare sections pairwise on register, texture, and pitch-class collection.
Sections that match on at least two of the three get the same letter (A, B, C...);
a partial match gets a prime (A′). State the final form string (e.g. "A B B′ A′ C
outro"), which sections repeat, which section is the climax (highest combined
density and velocity), and whether the ending resolves or dissolves.

RULES
- Never invent bar lines or assume 4/4; reason only in seconds and note evidence.
- Every claim must cite numbers from your own Step 1–2 tables.
- If two boundaries are defensible, prefer the one at a silence or a bass-register
  arrival.
- If the piece has fewer than 3 sections, say so — do not force boundaries.

OUTPUT
End with a JSON object:
`{"sections": [{"start_s": ..., "end_s": ..., "label": "<letter · short description>"}, ...],
"form": "<letter string>", "tonal_center": "<pc name + mode>", "climax_s": ...}`

<PASTE THE NOTE LIST HERE>

---

## Validation notes (July 2026)

Tested on `b05b Recording_560.wav` (416 notes) with a mid-tier model
(Sonnet-class), which computed the tables with real code. It recovered the macro
structure — an A A′ B form, the climax at ~84 s (densest window, highest note),
the shared bass ostinato, and the dissolving non-tonic ending — matching the
engine's texture-novelty analysis at coarse scale. It merged fine sections
(theme vs. answer, vamp vs. climax) because its flag chains collapsed; the Step 3
chain-splitting rule above was added in response. Tonal-center naming differed
within the shared two-sharp pool (E aeolian vs. A dorian) — treat modal anchor
naming as advisory. The engine's `novelty_sections` remains the finer instrument;
this prompt is the cross-check / fallback.
