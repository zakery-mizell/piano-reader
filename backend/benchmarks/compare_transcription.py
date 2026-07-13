from __future__ import annotations

import argparse
import json
import platform
import resource
import time
from dataclasses import replace
from pathlib import Path

from backend.pipeline.bridge import prepare_notes_for_inference
from backend.pipeline.decode import decode_audio
from backend.pipeline.transcribe import engine_info_json, get_transcriber
from backend.pipeline.tuning import compensate_tuning, estimate_tuning_offset_cents
from tests.metrics import midi_note_events, onset_f1

ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = ROOT / "tests" / "fixtures"
DEFAULT_FIXTURES = (
    "c_major_piece",
    "d_dorian_canonical",
    "f_12_bar_blues",
    "arpeggiated_chord_progression",
)


def _peak_rss_mb() -> float:
    raw = float(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    return raw / (1024 * 1024) if platform.system() == "Darwin" else raw / 1024


def run_benchmark(engine: str, fixture_ids: list[str], kinds: list[str]) -> dict:
    manifest = json.loads((FIXTURE_ROOT / "manifest.json").read_text())
    entries = {entry["id"]: entry for entry in manifest["fixtures"]}
    transcriber = get_transcriber(engine)
    transcriber.ensure_weights()
    cases: list[dict] = []

    for fixture_id in fixture_ids:
        entry = entries[fixture_id]
        reference = midi_note_events(FIXTURE_ROOT / entry["midi_path"])
        for kind in kinds:
            print(f"[{engine}] {fixture_id} / {kind}", flush=True)
            path_key = "clean_audio_path" if kind == "clean" else "degraded_audio_path"
            audio_path = FIXTURE_ROOT / entry[path_key]
            decoded = decode_audio(audio_path)
            tuning = estimate_tuning_offset_cents(decoded.samples, decoded.sample_rate)
            samples = compensate_tuning(decoded.samples, decoded.sample_rate, tuning)
            prepared = replace(decoded, samples=samples)

            started = time.perf_counter()
            raw_notes = transcriber.transcribe(prepared)
            elapsed_s = time.perf_counter() - started
            notes = prepare_notes_for_inference(raw_notes, audio_duration_s=decoded.duration_s)
            score = onset_f1(notes, reference)
            print(
                f"  F1={score['f1']:.4f} notes={len(notes)} elapsed={elapsed_s:.1f}s",
                flush=True,
            )
            cases.append(
                {
                    "fixture": fixture_id,
                    "kind": kind,
                    "audio_duration_s": round(decoded.duration_s, 3),
                    "elapsed_s": round(elapsed_s, 3),
                    "realtime_factor": round(elapsed_s / decoded.duration_s, 4),
                    "note_count": len(notes),
                    "score": score,
                }
            )

    return {
        "engine": engine_info_json(transcriber),
        "fixture_ids": fixture_ids,
        "kinds": kinds,
        "mean_onset_f1": sum(case["score"]["f1"] for case in cases) / len(cases),
        "mean_realtime_factor": sum(case["realtime_factor"] for case in cases) / len(cases),
        "peak_rss_mb": round(_peak_rss_mb(), 1),
        "cases": cases,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare one transcription engine against the pinned MIDI fixture oracle."
    )
    parser.add_argument("--engine", required=True)
    parser.add_argument("--fixtures", nargs="+", default=list(DEFAULT_FIXTURES))
    parser.add_argument("--kinds", nargs="+", choices=("clean", "degraded"), default=["clean", "degraded"])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    result = run_benchmark(args.engine, args.fixtures, args.kinds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    summary = {
        key: result[key]
        for key in ("engine", "mean_onset_f1", "mean_realtime_factor", "peak_rss_mb")
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
