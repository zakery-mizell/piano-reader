from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from backend.analyze import analyze_audio
from backend.pipeline.decode import PipelineError
from backend.pipeline.transcribe import DEFAULT_ENGINE


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Analyze piano audio to full analysis JSON.")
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
        print(f"error: pipeline failed: {exc}", file=sys.stderr)
        return 1

    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
