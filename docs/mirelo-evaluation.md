# MuScriptor Large evaluation

Evaluated 2026-07-13 on the project's Apple Silicon Mac (64 GB unified memory),
using MuScriptor 0.2.1 on MPS. The fixed scoring reference is Piano Reader's
existing `piano_transcription_inference` 0.0.6 adapter. Both engines received the
same decoded audio, tuning compensation, and pinned MIDI ground truth. Higher
pitch-exact onset F1 is better; lower real-time factor and peak memory are better.

## Representative fixture results

| Fixture | Condition | Existing piano engine | MuScriptor Large | MuScriptor delta |
| --- | --- | ---: | ---: | ---: |
| C-major piece | Clean | 0.9189 | 0.8235 | -0.0954 |
| C-major piece | Degraded | 0.7547 | 0.8182 | +0.0635 |
| D-dorian canonical | Clean | 0.9583 | 0.8671 | -0.0912 |
| D-dorian canonical | Degraded | 0.8599 | 0.8571 | -0.0028 |
| Arpeggiated progression | Clean | 0.9883 | 0.9801 | -0.0082 |
| Arpeggiated progression | Degraded | 0.8690 | 0.9641 | +0.0951 |
| **Mean** | **All six** | **0.8915** | **0.8850** | **-0.0065** |

| Resource measure | Existing piano engine | MuScriptor Large |
| --- | ---: | ---: |
| Mean real-time factor | 0.3015× | 0.8082× |
| Peak resident memory | 1,898.9 MB | 11,036.9 MB |

The large model is not a clean overall promotion. It materially improved two
degraded cases, especially the arpeggiated progression, but regressed the two
simpler clean cases and used much more memory. It remains an opt-in per-upload
engine while the existing piano-specific engine stays the default.

## Real recording sanity check

The shortest read-only user sample, `9 Recording_527 Blues.wav` (50.9 seconds),
has no ground-truth MIDI and therefore was not included in the score. Both
engines independently produced the same high-level analysis:

- overall key: G dorian;
- sections: G minor from 0–24 seconds, then G dorian;
- existing engine: 351 notes, confidence 0.711;
- MuScriptor Large: 323 notes, confidence 0.795.

This is supporting plausibility evidence, not an accuracy oracle.

## Reproduction

```bash
backend/.venv/bin/python -m backend.benchmarks.compare_transcription \
  --engine piano_transcription_inference \
  --fixtures c_major_piece d_dorian_canonical arpeggiated_chord_progression \
  --kinds clean degraded \
  --output analysis-output/benchmarks/pti-representative.json

PIANO_READER_MUSCRIPTOR_DEVICE=mps \
backend/.venv/bin/python -m backend.benchmarks.compare_transcription \
  --engine muscriptor-large \
  --fixtures c_major_piece d_dorian_canonical arpeggiated_chord_progression \
  --kinds clean degraded \
  --output analysis-output/benchmarks/muscriptor-large-representative.json
```

The ignored raw JSON outputs contain per-case note counts, elapsed times,
precision, recall, and F1. Fixture MIDI, degradation settings, and ground truth
remain unchanged.
