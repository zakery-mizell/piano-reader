# Musical tendencies — guidance for cleaning up transcription analyses

Derived from the six player-corrected analyses in the library (July 2026):
Blues For Getting Lost, Selection Blues (b04b), Recording 560 (b05b), How
Insensitive (277), Non Newtonian Density (320), Recording 527. Use these as
priors when interpreting a new transcription — they describe what this player
tends to do, so a reading that fits them should be preferred over one that
doesn't, all else equal. Sample size is six pieces; revise as the corpus grows.

## Harmonic dialect

1. **Blues chassis, modal engine.** Most pieces are blues-family forms, but
   functional dominants are removed or replaced: plagal chains (bVII–IV–i),
   sus4 and 6th chords where a V7 would go, dorian IV in minor keys. A V chord
   is usually color or a pedal, not a leading-tone cadence.
2. **Tritone / diminished-cycle root relations are the main tension device.**
   Chords pair across a tritone or minor-third cycle: polychord panels
   (Eb6 + A5+, Db6 + G7), tritone-sub chains in codas, side-slip neighbor
   chords (bII, bIII, bVI around a blues tonic).
3. **Whole-tone / b5 dominants at cadence points.** D7#4, C7#4#5b7, E7b5b9,
   F7b5, 9b5 voicings — expect flattened/raised fifths on dominants,
   especially approaching an ending.
4. **Resolution by absorption, not departure.** The tritone tension tends to
   resolve by becoming lydian color over the tonic ("Bb Lydian #4 as
   Resolution", lydian dominant over a pastoral cycle) rather than by
   classical voice-leading.
5. **Mutable-degree toggles as a story device.** b3→3, b9→9, +6↔m6
   ("Resolving Bb to B", "Transforming Eb to E", "Switch Gm+6 and Gm+m6").
   A single chromatic pair flickering between flat and natural is often the
   point of a passage — label the resolution moment, not just the scales.
6. **6th chords are the default major color.** C6, G6, D6, Eb6, Bb6, B6
   appear constantly; a 6th chord is more likely than maj7 when both fit.
7. **Endings dissolve.** Open, usually thirdless closes: bare octaves/fifths
   (E–B; G–D–A as "G2"), stacked-triad blurs, register sinking, no cadence.
   Only covers of standards cadence conventionally.

## Melodic habits

- **Pentatonic plus one color note** is the standard cell, named from the
  major-pentatonic root even in minor contexts: "G major pentatonic + C",
  "C Pent (+5)", "G Pent + 4th", "Fmin Pent + 7".
- Custom tetratonic cells appear at climaxes (D–E–A–B; D–Eb–A–Bb as
  chromatic-mediant planing shells).
- Climax = register cascade (a fast run spanning most of the keyboard),
  usually late in the piece, followed by dissolution.

## Form habits

- Few, long sections: 3–4 per piece (Head / Chorus 1 / Chorus 2 / Ending,
  or Section 1–3 + Cadence). Phrase-level events are not sections.
- Elastic bar lengths over a steady harmonic cycle; choruses of unequal
  duration are normal. Track the harmonic cycle, not a beat grid.
- Turnaround figures (e.g. D7→C6) are connective tissue *between* sections
  and belong to none of them.
- Roughly one "experiment" per section: each pass over the cycle tries a
  different superimposition or color.

## Labeling conventions (write pills the way the player does)

- **Chords:** plain triads unless the 7th is structural; "X + Y" for stacked
  polychords; sus4, add2 ("G2"), 7#4, 6-with-7 composites ("C67") are all
  legal labels; genuinely ambiguous sonorities keep both readings joined by
  "or" ("Bb9b5, or C7 drop 7th"). Slash chords for inversions (F/C).
- **Boundaries on bass arrivals**, never fixed time windows.
- **Scale pills are sparse**: only where a deliberate superimposition or
  scale choice happens, not wall-to-wall coverage. No scale pill = default
  pool of the key.
- **Chords can be absent**: passages that are linear, planing, or one-chord
  vamps may carry no chord pills at all — an annotation explains instead.
- **Repeats inherit their labels.** When a section repeats an earlier
  section's cycle, the player often leaves it thinly labeled or fully blank —
  the harmony is the previous section's, carried by ear, and sometimes the
  section is not even marked as a repeat because it is obvious from the
  notes. A blank stretch inside a repeated section means "same as before",
  never "long passage with no chords or scales". Label density is highest in
  the first statement of each cycle; read later choruses through the first.
- **Roll annotations** mark: blue-note resolutions, bass walks ("G to Bb"),
  planing passages, breaths/caesuras, and honest uncertainty ("A?").

## Anti-patterns seen in engine output (avoid)

- maj7 / m7 / 6 labels when the 7th or 6th is only melodic passing tone —
  the player relabels these to plain triads.
- m7b5 / dim spellings for blues-mixture sonorities (a Gm blues vamp is not
  a chain of Gm7b5/Gdim/Edim).
- Mode or scale claims over thirdless content (bare fifths are not evidence
  of major, minor, or pentatonic anything).
- Fixed 2-second chord windows and 8-second scale windows.
- Over-segmenting form from texture novelty: a new phrase, register, or
  superimposition is not a new section if the harmonic cycle continues.
