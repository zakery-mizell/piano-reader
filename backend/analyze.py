from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

from backend.inference import analyze_notes
from backend.pipeline.bridge import prepare_notes_for_inference
from backend.pipeline.decode import PipelineError, decode_audio
from backend.pipeline.transcribe import DEFAULT_ENGINE, engine_info_json, get_transcriber
from backend.pipeline.tuning import compensate_tuning, estimate_tuning_offset_cents


def _schema_result(symbolic: dict, *, tuning_offset_cents: float, transcription_engine: dict) -> dict:
    form_details = symbolic.get("form_details") or {}
    form_label = symbolic.get("form")
    if form_details.get("kind") == "unknown" or form_label == "unknown form":
        form_label = None
    notes = symbolic.get("notes") or symbolic.get("note_events") or []
    return {
        "analysis_id": symbolic["analysis_id"],
        "status": "complete",
        "error": None,
        "tuning_offset_cents": tuning_offset_cents,
        "transcription_engine": transcription_engine,
        "notes": notes,
        "note_events": notes,
        "sections": symbolic["sections"],
        "overall_key": symbolic.get("overall_key"),
        "form": form_label,
        "form_details": form_details,
        "modulations": symbolic.get("modulations", []),
        "local_keys": symbolic.get("local_keys", []),
        "form_sections": symbolic.get("form_sections", []),
        "chords": symbolic.get("chords", []),
        "chord_track": symbolic.get("chord_track", []),
        "melody_track": symbolic.get("melody_track", []),
        "scale_track": symbolic.get("scale_track", []),
        "analysis_hints": symbolic.get("analysis_hints"),
        "roll_annotations": symbolic.get("roll_annotations", []),
        "confidence": symbolic.get("confidence", 0.0),
        "no_piano": symbolic.get("no_piano", False),
    }


def analyze_audio(
    audio_path: Path | str,
    *,
    engine: str = DEFAULT_ENGINE,
    compensate: bool = True,
    hints: dict | None = None,
) -> dict:
    """Run decode -> tuning -> transcription -> symbolic inference."""

    path = Path(audio_path)
    decoded = decode_audio(path)
    tuning_offset_cents = estimate_tuning_offset_cents(decoded.samples, decoded.sample_rate)
    transcription_audio = decoded
    if compensate:
        compensated = compensate_tuning(decoded.samples, decoded.sample_rate, tuning_offset_cents)
        transcription_audio = replace(decoded, samples=compensated)

    transcriber = get_transcriber(engine)
    raw_notes = transcriber.transcribe(transcription_audio)
    notes = prepare_notes_for_inference(raw_notes, audio_duration_s=decoded.duration_s)
    symbolic = analyze_notes(notes, analysis_id=path.stem, hints=hints)
    return _schema_result(
        symbolic,
        tuning_offset_cents=tuning_offset_cents,
        transcription_engine=engine_info_json(transcriber),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze piano audio into the Piano Reader JSON schema.")
    parser.add_argument("audio", type=Path, help="Input .wav, .mp3, or .m4a audio file.")
    parser.add_argument("-o", "--output", required=True, type=Path, help="Output analysis JSON path.")
    parser.add_argument(
        "--engine",
        default=DEFAULT_ENGINE,
        choices=["basic-pitch", "piano_transcription_inference", "muscriptor-large"],
        help="Transcription engine adapter to use.",
    )
    parser.add_argument(
        "--no-tuning-compensation",
        action="store_true",
        help="Report tuning offset without pitch-shifting audio before transcription.",
    )
    parser.add_argument("--debug", action="store_true", help="Show tracebacks for unexpected errors.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = analyze_audio(
            args.audio,
            engine=args.engine,
            compensate=not args.no_tuning_compensation,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    except PipelineError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        if args.debug:
            raise
        print(f"error: analysis failed: {exc}", file=sys.stderr)
        return 1

    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
