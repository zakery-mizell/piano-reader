from __future__ import annotations

import argparse
import json
from pathlib import Path

import mido

DEFAULT_TOLERANCE_S = 0.05


def load_transcription_events(path: Path) -> list[dict]:
    payload = json.loads(path.read_text())
    if isinstance(payload, list):
        events = payload
    elif isinstance(payload, dict):
        for key in ("note_events", "notes", "events"):
            if key in payload:
                events = payload[key]
                break
        else:
            raise ValueError(f"No note-event list found in {path}")
    else:
        raise ValueError(f"Unsupported transcription JSON in {path}")
    return [
        {
            "pitch": int(event["pitch"]),
            "onset_s": float(event["onset_s"]),
            "offset_s": float(event.get("offset_s", event["onset_s"])),
            "velocity": int(event.get("velocity", 0)),
        }
        for event in events
    ]


def midi_note_events(path: Path) -> list[dict]:
    midi = mido.MidiFile(path)
    tempo = mido.bpm2tempo(120)
    seconds = 0.0
    active: dict[tuple[int, int], list[tuple[float, int]]] = {}
    events: list[dict] = []

    for message in mido.merge_tracks(midi.tracks):
        seconds += mido.tick2second(message.time, midi.ticks_per_beat, tempo)
        if message.type == "set_tempo":
            tempo = message.tempo
            continue
        if not hasattr(message, "note"):
            continue
        channel = getattr(message, "channel", 0)
        key = (channel, message.note)
        if message.type == "note_on" and message.velocity > 0:
            active.setdefault(key, []).append((seconds, message.velocity))
        elif message.type in {"note_off", "note_on"}:
            starts = active.get(key)
            if starts:
                onset_s, velocity = starts.pop(0)
                events.append(
                    {
                        "pitch": int(message.note),
                        "onset_s": onset_s,
                        "offset_s": seconds,
                        "velocity": int(velocity),
                    }
                )
    return sorted(events, key=lambda event: (event["onset_s"], event["pitch"], event["offset_s"]))


def onset_f1(predicted: list[dict], reference: list[dict], tolerance_s: float = DEFAULT_TOLERANCE_S) -> dict:
    matched_predictions: set[int] = set()
    true_positives = 0
    predicted_sorted = sorted(predicted, key=lambda event: (event["pitch"], event["onset_s"]))

    for ref in sorted(reference, key=lambda event: (event["onset_s"], event["pitch"])):
        best_index = None
        best_delta = None
        for index, pred in enumerate(predicted_sorted):
            if index in matched_predictions or pred["pitch"] != ref["pitch"]:
                continue
            delta = abs(pred["onset_s"] - ref["onset_s"])
            if delta <= tolerance_s and (best_delta is None or delta < best_delta):
                best_index = index
                best_delta = delta
        if best_index is not None:
            matched_predictions.add(best_index)
            true_positives += 1

    precision = true_positives / len(predicted) if predicted else 0.0
    recall = true_positives / len(reference) if reference else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positives": true_positives,
        "predicted": len(predicted),
        "reference": len(reference),
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "tolerance_s": tolerance_s,
    }


def score_files(transcription_json: Path, midi_path: Path, tolerance_s: float = DEFAULT_TOLERANCE_S) -> dict:
    predicted = load_transcription_events(transcription_json)
    reference = midi_note_events(midi_path)
    result = onset_f1(predicted, reference, tolerance_s)
    result["transcription_json"] = str(transcription_json)
    result["midi_path"] = str(midi_path)
    return result


def score_manifest(manifest_path: Path, transcription_dir: Path, tolerance_s: float) -> dict:
    manifest = json.loads(manifest_path.read_text())
    root = manifest_path.parent
    results = []
    for entry in manifest["fixtures"]:
        transcription = transcription_dir / f"{entry['id']}.json"
        if not transcription.exists():
            raise FileNotFoundError(f"Missing transcription JSON: {transcription}")
        results.append(score_files(transcription, root / entry["midi_path"], tolerance_s))
    mean_f1 = sum(result["f1"] for result in results) / len(results) if results else 0.0
    return {"mean_f1": mean_f1, "fixtures": results, "tolerance_s": tolerance_s}


def main() -> None:
    parser = argparse.ArgumentParser(description="Pitch-exact onset F1 against ground-truth MIDI.")
    parser.add_argument("transcription_json", nargs="?", type=Path)
    parser.add_argument("midi_path", nargs="?", type=Path)
    parser.add_argument("--manifest", type=Path, help="Fixture manifest for batch scoring.")
    parser.add_argument("--transcription-dir", type=Path, help="Directory containing <fixture_id>.json transcription files.")
    parser.add_argument("--tolerance-s", type=float, default=DEFAULT_TOLERANCE_S)
    args = parser.parse_args()

    if args.manifest:
        if not args.transcription_dir:
            raise SystemExit("--manifest requires --transcription-dir")
        result = score_manifest(args.manifest, args.transcription_dir, args.tolerance_s)
    else:
        if not args.transcription_json or not args.midi_path:
            raise SystemExit("Provide transcription_json and midi_path, or use --manifest with --transcription-dir")
        result = score_files(args.transcription_json, args.midi_path, args.tolerance_s)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

