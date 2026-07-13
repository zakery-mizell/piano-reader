# Decision: chord vocabulary breadth (2026-07-09, orchestrator, pass-1 contract review finding 7)

Vocabulary for VAL-INFER-003: {maj, min, dim, aug, 7, maj7, m7, m7b5}.
- m7b5 (half-diminished) ADDED: ubiquitous in jazz/minor contexts; cheap template.
- 6/m6 and extended alterations (b9, #11, 13) EXCLUDED: 6 chords are structurally
  ambiguous with relative-m7 inversions; extensions add label noise without serving the
  user's stated need (section-level harmonic context). A 6 chord may label as its
  relative m7; a colored dominant labels plain 7. Must be listed in README limitations.
User can veto at final plan confirmation (will be mentioned in the planning summary).

## Addendum (2026-07-09, user-requested revision): add 6/m6 via bass disambiguation

The user reported a real recording whose opening C6 chord was labeled `Am7`. Because C6 and
Am7 are the identical pitch-class set `{A, C, E, G}`, template scoring alone cannot separate
them — but the bass note can. Per user request we now ADD `6` and `m6` to the vocabulary and
disambiguate by the sounding bass:

- Chords are still scored over the original base vocabulary `{maj, min, dim, aug, 7, maj7,
  m7, m7b5}`, so ambiguous cases keep the previous m7/m7b5 spelling (no behavior change when
  there is no clear bass).
- A base `m7` is re-spelled `6` (and `m7b5` re-spelled `m6`) only when the duration-weighted
  lowest sounding note during the event is a minor third below the seventh's root — i.e. the
  bass names the 6th-chord root. So `{A,C,E,G}` over a C bass → `C6`; over an A bass → `Am7`.

This supersedes only the 6/m6 exclusion of the original decision. Extended alterations
(b9, #11, 13) remain excluded as before. Implemented in `backend/inference/chords.py`
(`_event_bass_pc`, `_apply_bass_disambiguation`) and `theory.py`; covered by explicit
C6-vs-Am7 and Cm6-vs-Am7b5 unit tests in `tests/test_inference_engine.py`.
