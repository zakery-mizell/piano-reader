from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MANIFEST_PATH = ROOT / "manifest.json"
DEFAULT_SOUNDFONT = ROOT / "GeneralUser_GS_v1.471.sf2"
SAMPLE_RATE = 44100
FFMPEG = Path("/opt/homebrew/bin/ffmpeg")


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        raise SystemExit("Missing manifest.json. Run tests/fixtures/generate_fixtures.py first.")
    return json.loads(MANIFEST_PATH.read_text())


def require_tool(name: str) -> str:
    tool = shutil.which(name)
    if not tool:
        raise SystemExit(f"Missing required command: {name}")
    return tool


def ffmpeg_path() -> str:
    if FFMPEG.exists():
        return str(FFMPEG)
    return require_tool("ffmpeg")


def render_fixture(entry: dict, soundfont: Path, fluidsynth: str) -> None:
    midi_path = ROOT / entry["midi_path"]
    output_path = ROOT / entry["clean_audio_path"]
    output_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        fluidsynth,
        "-ni",
        "-F",
        str(output_path),
        "-r",
        str(SAMPLE_RATE),
        str(soundfont),
        str(midi_path),
    ]
    subprocess.run(command, check=True)
    print(f"rendered {output_path.relative_to(ROOT)}")


def encode_audio(input_path: Path, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    codec_args = ["-codec:a", "libmp3lame", "-q:a", "2"] if output_path.suffix == ".mp3" else ["-codec:a", "aac", "-b:a", "192k"]
    command = [ffmpeg_path(), "-y", "-hide_banner", "-loglevel", "error", "-i", str(input_path), *codec_args, str(output_path)]
    subprocess.run(command, check=True)
    print(f"encoded {output_path.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Render MIDI fixtures to clean WAV with fluidsynth.")
    parser.add_argument("--fixture", help="Render only one fixture id.")
    parser.add_argument("--soundfont", type=Path, default=DEFAULT_SOUNDFONT)
    parser.add_argument("--skip-encode", action="store_true")
    args = parser.parse_args()

    if not args.soundfont.exists():
        raise SystemExit(f"Missing soundfont: {args.soundfont}. Run tests/fixtures/fetch_soundfont.sh")

    manifest = load_manifest()
    fluidsynth = require_tool("fluidsynth")
    entries = [entry for entry in manifest["fixtures"] if not args.fixture or entry["id"] == args.fixture]
    if not entries:
        raise SystemExit(f"No fixture matched: {args.fixture}")

    for entry in entries:
        render_fixture(entry, args.soundfont, fluidsynth)

    if not args.skip_encode:
        for entry in entries:
            for encoded_path in entry.get("clean_encoded_paths", []):
                encode_audio(ROOT / entry["clean_audio_path"], ROOT / encoded_path)


if __name__ == "__main__":
    main()
