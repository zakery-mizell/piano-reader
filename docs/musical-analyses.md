# Musical analyses — Zakery's recordings

Analyses produced from MuScriptor-Large transcriptions plus the symbolic engine
(chorus grid, texture novelty, scale ranking), verified bar-by-bar against the note
evidence. Times reference the saved analyses in the local library.

---

## 1. Blues For Getting Lost (`1 1008 Blues For Getting Lost.MP3`)

**Form.** False start (3 notes, 2.1–2.9 s), a breath, then three elastic-but-regular
12-bar choruses (~19 s each, bar ≈ 1.58 s) from 5.3 s. **Key:** E minor with strong
dorian color. **Progression per chorus:**

    Em | C  | C | C  | C | Em | Gm | Gm | D | A | A | Em
    i  | bVI |...|    |   | i  |biii|    |bVII| IV |  | i

**What's going on.** This is a minor blues by skeleton, but almost everything a
textbook blues uses for tension has been swapped for modal color:

- The departure chord is not iv but **bVI major (C)** — and it gets four bars, a
  third of the form. That is the "Thrill Is Gone" move (B.B. King's minor blues
  leans on bVImaj7 the same way), stretched further.
- **biii minor (Gm)** is the exotic one. G–Bb–D against an E tonal center supplies
  b3, b5, and b7 — the three blue notes of E, harmonized as a chord. It functions
  as "the blues itself" rather than as a scale-degree chord.
- The cadence is **bVII → IV → i (D → A → Em)** — no dominant, no leading tone
  anywhere in the piece. IV major in a minor key is the dorian fingerprint, and
  D → A → Em is a double-plagal chain (gospel/rock lineage) rather than a V–i.
- The scale track confirms pentatonic-first playing: C major pentatonic over the
  bVI bars, E minor pentatonic/E blues at the returns, D major pentatonic over the
  bVII–IV turn, and — nice touch — **E major pentatonic over the final bar**: a
  melodic Picardy wink to close.

**Influences heard:** B.B. King/"Thrill Is Gone" minor-blues harmony; Miles-school
modal restraint (dorian IV, no functional dominants); gospel plagal cadences.

---

## 2. Selection Blues (`b04b 1017 selection Blues.mp3`)

**Form.** The same modified-blues family as Getting Lost, transposed to **D minor
(dorian color)** — i (Dm), bVI (Bbmaj7), bVII (C7), IV (G), plus bIII (F) — but
with **elastic meter**: six form-repeats of 20, 22, 12, 15, 16, and 12 s. The first
two passes are stretched half again longer than the later ones; bars are added
freely (the detector tracks the i → bVI/bIII → bVII → IV → i harmonic cycle rather
than counting beats, and boundaries land where the tonic returns after the IV).

**The deviations are the piece.** Each chorus warps the form differently:

- Chorus 2 inserts an **A-diminished passing bar** and doubles the tonic.
- Chorus 4 abandons the cadence entirely: **Em7b5 → Gm → Am**, a stepwise minor
  climb (ii° → iv → v) that lands on —
- **D MAJOR at 69 s**, the only major-tonic arrival in the piece, opening Chorus 5.
  It detonates the climax: at 73–75 s a **28-note cascade in two seconds** spans
  almost the whole keyboard and peaks at C6, immediately followed by a chromatic
  slide (Bm7b5 → Cm) that dissolves the glow back toward the minor pool. Marked on
  the roll.
- The last chorus never cadences: **Dm → Em7 → G**, and the piece ends on a held
  G+B dyad — an **open ending on IV**, hanging mid-air (boxed on the roll).

**Influences heard:** Keith Jarrett's rubato blues playing (elastic bar lengths,
gospel colors, climax-by-register); Brad Mehldau's taste for non-cadential endings;
the same Thrill-Is-Gone harmonic family as piece 1, treated freely.

---

## 3. Recording 560 (`b05b Recording_560.wav`)

**Not a blues — a through-formed sectional piece** over a two-sharp modal pool
(**A dorian / B minor / G major** ambiguity; the engine settles on A dorian).
Texture-novelty analysis segments it exactly where the ear does:

    A       0.0–18.5    theme: Bm–G–Em–Am–D7 rotation, mid register
    B      18.5–35.5    high answer (register jumps ~an octave), E-minor color
    B′     35.5–52.5    development of B over ii–V-ish shapes (Am7–D7)
    A′     52.5–62.5    shortened return (Bm–Gmaj7)
    vamp   62.5–81.5    static Em pedal, 16+ seconds — tension by repetition
    C      81.5–96.5    CLIMAX: chromatic-mediant planing D / Bb / Eb major,
                        densest playing in the piece (boxed on the roll)
    outro  96.5–117     A material dissolves; borrowed Gm shadow; no cadence

**What's going on.** The piece lives in one diatonic pool for four sections, holds
its breath on an Em pedal, and then breaks the pool spectacularly: **parallel major
chords a third apart (D → Bb → Eb)** — chromatic-mediant planing, the classic
impressionist/film-score gesture — precisely at the density peak. The full stop at
25 s (boxed) is a structural breath, not a false start: the phrase restarts in the
same material. The ending dissolves rather than resolves — register sinks, note
rate halves, and the last sonority leaves the dorian color hanging.

**Influences heard:** Debussy/Ravel planing (section C); folk-modal piano
minimalism in the A material (Einaudi-adjacent, but with far more harmonic risk);
post-rock build-and-release architecture (pedal vamp → climax → dissolve).

**Cross-check.** An independent LLM analysis from the MIDI alone (see
`docs/prompts/midi-section-analysis.md`) converged on the same macro reading —
an A A′ B arc, the climax at ~84 s, the recurring bass ostinato, and a dissolving
non-tonic ending — while merging the finer boundaries. The two methods disagree
only on how to name the modal anchor inside the shared two-sharp pool
(E aeolian vs. A dorian), which is genuinely ambiguous in this music.

---

## Method note

Blues-family pieces: chorus period from chroma self-similarity, bar grid by
cross-chorus agreement + harmonic purity, elastic repeats by tracking the harmonic
cycle phase (tonic re-arrival after the subdominant). Sectional pieces: symbolic
Foote novelty (chroma + register + density + velocity self-similarity,
checkerboard kernel). Scale labels prefer the smallest collection covering the
melody, so pentatonic playing is named as such. A reusable LLM prompt for
MIDI-only section analysis lives in `docs/prompts/midi-section-analysis.md`.
