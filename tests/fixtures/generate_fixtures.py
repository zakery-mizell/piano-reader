from __future__ import annotations

import json
import math
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import mido

ROOT = Path(__file__).resolve().parent
MIDI_DIR = ROOT / "midi"
GROUND_TRUTH_DIR = ROOT / "ground_truth"
NOTE_EVENTS_DIR = ROOT / "note_events"
MANIFEST_PATH = ROOT / "manifest.json"

BPM = 120
TICKS_PER_BEAT = 480
BEAT_SECONDS = 60.0 / BPM
BAR_SECONDS = BEAT_SECONDS * 4
GENERATOR_SEED = 20260709

NOTE_PC = {
    "C": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
}

CHORD_INTERVALS = {
    "maj": [0, 4, 7],
    "min": [0, 3, 7],
    "dim": [0, 3, 6],
    "aug": [0, 4, 8],
    "7": [0, 4, 7, 10],
    "maj7": [0, 4, 7, 11],
    "m7": [0, 3, 7, 10],
    "m7b5": [0, 3, 6, 10],
}

QUALITY_LABEL = {
    "maj": "maj",
    "min": "m",
    "dim": "dim",
    "aug": "aug",
    "7": "7",
    "maj7": "maj7",
    "m7": "m7",
    "m7b5": "m7b5",
}

SCALE_INTERVALS = {
    "major": [0, 2, 4, 5, 7, 9, 11, 12],
    "natural_minor": [0, 2, 3, 5, 7, 8, 10, 12],
    "major_pentatonic": [0, 2, 4, 7, 9, 12],
    "minor_pentatonic": [0, 3, 5, 7, 10, 12],
    "blues": [0, 3, 5, 6, 7, 10, 12],
    "dorian": [0, 2, 3, 5, 7, 9, 10, 12],
    "mixolydian": [0, 2, 4, 5, 7, 9, 10, 12],
}


@dataclass(frozen=True)
class NoteEvent:
    pitch: int
    onset_s: float
    offset_s: float
    velocity: int = 84

    def as_json(self) -> dict:
        return {
            "pitch": self.pitch,
            "onset_s": round(self.onset_s, 4),
            "offset_s": round(self.offset_s, 4),
            "velocity": self.velocity,
        }


def reset_generated_dirs() -> None:
    for path in (MIDI_DIR, GROUND_TRUTH_DIR, NOTE_EVENTS_DIR):
        if path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True, exist_ok=True)


def midi_pitch(root: str, octave: int) -> int:
    return NOTE_PC[root] + (octave + 1) * 12


def add_note(
    events: list[NoteEvent],
    pitch: int,
    onset_s: float,
    duration_s: float,
    velocity: int = 84,
) -> None:
    if duration_s <= 0:
        raise ValueError(f"duration must be positive: {duration_s}")
    events.append(
        NoteEvent(
            pitch=pitch,
            onset_s=round(onset_s, 4),
            offset_s=round(onset_s + duration_s, 4),
            velocity=velocity,
        )
    )


def chord_pitches(root: str, quality: str, octave: int = 4) -> list[int]:
    base = midi_pitch(root, octave)
    return [base + interval for interval in CHORD_INTERVALS[quality]]


def add_chord(
    events: list[NoteEvent],
    root: str,
    quality: str,
    onset_s: float,
    duration_s: float,
    velocity: int = 74,
    octave: int = 4,
    bass: bool = True,
) -> None:
    if bass:
        add_note(events, midi_pitch(root, 2), onset_s, duration_s, velocity=max(54, velocity - 10))
    for pitch in chord_pitches(root, quality, octave):
        add_note(events, pitch, onset_s, duration_s, velocity=velocity)


def scale_pitches(root: str, scale: str, octave: int = 4) -> list[int]:
    base = midi_pitch(root, octave)
    return [base + interval for interval in SCALE_INTERVALS[scale]]


def chord_label(root: str, quality: str) -> str:
    return f"{root}{QUALITY_LABEL[quality]}"


def chord_segment(root: str, quality: str, start_s: float, end_s: float) -> dict:
    return {
        "start_s": round(start_s, 4),
        "end_s": round(end_s, 4),
        "root": root,
        "quality": quality,
        "label": chord_label(root, quality),
    }


def key_segment(label: str, start_s: float, end_s: float) -> dict:
    tonic, *mode_parts = label.split()
    return {
        "start_s": round(start_s, 4),
        "end_s": round(end_s, 4),
        "label": label,
        "tonic": tonic,
        "mode": " ".join(mode_parts),
    }


def scale_segment(root: str, scale: str, start_s: float, end_s: float) -> dict:
    return {
        "start_s": round(start_s, 4),
        "end_s": round(end_s, 4),
        "root": root,
        "kind": scale,
        "label": f"{root} {scale.replace('_', ' ')}",
    }


def add_scale_melody(
    events: list[NoteEvent],
    root: str,
    scale: str,
    start_s: float,
    bars: int,
    velocity: int = 83,
    octave: int = 4,
    add_grace_blue_notes: bool = False,
) -> None:
    pitches = scale_pitches(root, scale, octave)
    step_duration = BEAT_SECONDS * 0.82
    for bar in range(bars):
        bar_start = start_s + bar * BAR_SECONDS
        for beat in range(4):
            pitch = pitches[(bar + beat) % len(pitches)]
            onset = bar_start + beat * BEAT_SECONDS
            add_note(events, pitch, onset, step_duration, velocity)
        if add_grace_blue_notes and bar % 2 == 0:
            grace_onset = bar_start + 2 * BEAT_SECONDS - 0.08
            add_note(events, midi_pitch(root, octave) + 6, grace_onset, 0.08, velocity - 6)


def write_midi(events: list[NoteEvent], path: Path) -> None:
    midi = mido.MidiFile(ticks_per_beat=TICKS_PER_BEAT)
    track = mido.MidiTrack()
    midi.tracks.append(track)
    track.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(BPM), time=0))
    track.append(mido.Message("program_change", channel=0, program=0, time=0))

    timed_messages: list[tuple[int, int, mido.Message]] = []
    ticks_per_second = TICKS_PER_BEAT / BEAT_SECONDS
    for event in events:
        start_tick = int(round(event.onset_s * ticks_per_second))
        end_tick = int(round(event.offset_s * ticks_per_second))
        timed_messages.append(
            (
                start_tick,
                1,
                mido.Message("note_on", channel=0, note=event.pitch, velocity=event.velocity),
            )
        )
        timed_messages.append(
            (
                end_tick,
                0,
                mido.Message("note_off", channel=0, note=event.pitch, velocity=0),
            )
        )

    timed_messages.sort(key=lambda item: (item[0], item[1], item[2].note))
    previous_tick = 0
    for tick, _order, message in timed_messages:
        message.time = tick - previous_tick
        track.append(message)
        previous_tick = tick
    track.append(mido.MetaMessage("end_of_track", time=0))
    midi.save(path)


def fixture_duration(events: Iterable[NoteEvent]) -> float:
    return round(max(event.offset_s for event in events), 4)


def write_fixture(
    manifest_entries: list[dict],
    fixture_id: str,
    title: str,
    roles: list[str],
    tags: list[str],
    events: list[NoteEvent],
    ground_truth: dict,
    encoded_clean: bool = False,
    encoded_degraded: bool = False,
) -> None:
    events = sorted(events, key=lambda event: (event.onset_s, event.pitch, event.offset_s))
    duration_s = fixture_duration(events)
    midi_path = MIDI_DIR / f"{fixture_id}.mid"
    gt_path = GROUND_TRUTH_DIR / f"{fixture_id}.json"
    notes_path = NOTE_EVENTS_DIR / f"{fixture_id}.json"

    write_midi(events, midi_path)
    notes_payload = [event.as_json() for event in events]
    notes_path.write_text(json.dumps(notes_payload, indent=2) + "\n")

    clean_audio_path = Path("renders") / "clean" / f"{fixture_id}.wav"
    degraded_audio_path = Path("renders") / "degraded" / f"{fixture_id}.wav"
    clean_encoded_paths = []
    degraded_encoded_paths = []
    if encoded_clean:
        clean_encoded_paths = [
            (Path("renders") / "clean" / f"{fixture_id}.mp3").as_posix(),
            (Path("renders") / "clean" / f"{fixture_id}.m4a").as_posix(),
        ]
    if encoded_degraded:
        degraded_encoded_paths = [
            (Path("renders") / "degraded" / f"{fixture_id}.mp3").as_posix(),
            (Path("renders") / "degraded" / f"{fixture_id}.m4a").as_posix(),
        ]

    gt_payload = {
        "id": fixture_id,
        "title": title,
        "duration_s": duration_s,
        "bpm": BPM,
        "roles": roles,
        "tags": tags,
        "midi_path": midi_path.relative_to(ROOT).as_posix(),
        "note_events_path": notes_path.relative_to(ROOT).as_posix(),
        **ground_truth,
    }
    gt_path.write_text(json.dumps(gt_payload, indent=2) + "\n")

    manifest_entries.append(
        {
            "id": fixture_id,
            "title": title,
            "duration_s": duration_s,
            "roles": roles,
            "tags": tags,
            "midi_path": midi_path.relative_to(ROOT).as_posix(),
            "ground_truth_path": gt_path.relative_to(ROOT).as_posix(),
            "note_events_path": notes_path.relative_to(ROOT).as_posix(),
            "clean_audio_path": clean_audio_path.as_posix(),
            "degraded_audio_path": degraded_audio_path.as_posix(),
            "clean_encoded_paths": clean_encoded_paths,
            "degraded_encoded_paths": degraded_encoded_paths,
        }
    )


def build_progression_fixture(
    progression: list[tuple[str, str]],
    melody_root: str,
    melody_scale: str,
    repeat_count: int,
    bars_per_chord: int = 1,
) -> tuple[list[NoteEvent], list[dict]]:
    events: list[NoteEvent] = []
    chords: list[dict] = []
    expanded = progression * repeat_count
    for index, (root, quality) in enumerate(expanded):
        start = index * bars_per_chord * BAR_SECONDS
        end = start + bars_per_chord * BAR_SECONDS
        add_chord(events, root, quality, start, end - start - 0.1)
        chords.append(chord_segment(root, quality, start, end))
    add_scale_melody(events, melody_root, melody_scale, 0.0, len(expanded) * bars_per_chord)
    return events, chords


def build_c_major(manifest_entries: list[dict]) -> None:
    progression = [("C", "maj"), ("F", "maj"), ("G", "7"), ("C", "maj")]
    events, chords = build_progression_fixture(progression, "C", "major", repeat_count=4)
    duration = len(progression) * 4 * BAR_SECONDS
    write_fixture(
        manifest_entries,
        "c_major_piece",
        "C-major diatonic study",
        ["c_major_piece", "scale_major"],
        ["clean-key-oracle", "diatonic"],
        events,
        {
            "keys": [key_segment("C major", 0.0, duration)],
            "sections": [
                {
                    "start_s": 0.0,
                    "end_s": duration,
                    "key": "C major",
                    "chords": chords,
                    "scales": [scale_segment("C", "major", 0.0, duration)],
                }
            ],
            "chords": chords,
            "scales": [scale_segment("C", "major", 0.0, duration)],
            "form": {"label": "periodic diatonic progression"},
        },
        encoded_clean=True,
    )


def build_a_minor(manifest_entries: list[dict]) -> None:
    progression = [("A", "min"), ("D", "min"), ("E", "7"), ("A", "min")]
    events, chords = build_progression_fixture(progression, "A", "natural_minor", repeat_count=4)
    duration = len(progression) * 4 * BAR_SECONDS
    write_fixture(
        manifest_entries,
        "a_minor_piece",
        "A-minor study",
        ["a_minor_piece", "scale_natural_minor"],
        ["minor-key-oracle"],
        events,
        {
            "keys": [key_segment("A minor", 0.0, duration)],
            "sections": [
                {
                    "start_s": 0.0,
                    "end_s": duration,
                    "key": "A minor",
                    "chords": chords,
                    "scales": [scale_segment("A", "natural_minor", 0.0, duration)],
                }
            ],
            "chords": chords,
            "scales": [scale_segment("A", "natural_minor", 0.0, duration)],
            "form": {"label": "minor-key study"},
        },
    )


def dorian_melody_events(include_bass: bool) -> tuple[list[NoteEvent], list[dict]]:
    events: list[NoteEvent] = []
    bars = 16
    melody = [midi_pitch("C", 4), midi_pitch("D", 4), midi_pitch("E", 4), midi_pitch("G", 4), midi_pitch("A", 4), midi_pitch("G", 4)]
    for bar in range(bars):
        bar_start = bar * BAR_SECONDS
        if include_bass:
            add_note(events, midi_pitch("D", 2), bar_start, BAR_SECONDS * 0.95, 76)
            if bar % 4 == 0:
                add_note(events, midi_pitch("D", 1), bar_start, BAR_SECONDS * 1.9, 62)
        for beat in range(4):
            pitch = melody[(bar + beat) % len(melody)]
            add_note(events, pitch, bar_start + beat * BEAT_SECONDS, BEAT_SECONDS * 0.76, 86)
        if bar % 2 == 0:
            add_note(events, midi_pitch("Eb", 4), bar_start + BEAT_SECONDS - 0.07, 0.07, 70)
        if bar % 4 == 2:
            add_note(events, midi_pitch("Gb", 4), bar_start + 3 * BEAT_SECONDS - 0.07, 0.07, 68)
    chords = [chord_segment("D", "m7", 0.0, bars * BAR_SECONDS)]
    return events, chords


def build_d_dorian(manifest_entries: list[dict]) -> None:
    events, chords = dorian_melody_events(include_bass=True)
    duration = 16 * BAR_SECONDS
    write_fixture(
        manifest_entries,
        "d_dorian_canonical",
        "Canonical D-dorian bass-aware scenario",
        ["d_dorian_canonical", "scale_dorian", "blue_note_gestures"],
        ["bass-aware", "c-pentatonic-melody", "low-d-bass"],
        events,
        {
            "keys": [key_segment("D dorian", 0.0, duration)],
            "sections": [
                {
                    "start_s": 0.0,
                    "end_s": duration,
                    "key": "D dorian",
                    "chords": chords,
                    "scales": [
                        scale_segment("D", "dorian", 0.0, duration),
                        scale_segment("C", "major_pentatonic", 0.0, duration),
                    ],
                    "expectation": "Low D bass makes this D minor / D dorian territory, not C major.",
                }
            ],
            "chords": chords,
            "scales": [
                scale_segment("D", "dorian", 0.0, duration),
                scale_segment("C", "major_pentatonic", 0.0, duration),
            ],
            "form": {"label": "modal vamp"},
        },
    )

    melody_only, melody_chords = dorian_melody_events(include_bass=False)
    write_fixture(
        manifest_entries,
        "d_dorian_bass_removed",
        "Canonical melody with bass removed",
        ["d_dorian_bass_removed", "symbolic_bass_contrast", "scale_major_pentatonic"],
        ["c-pentatonic-melody", "bass-removed"],
        melody_only,
        {
            "variant_of": "d_dorian_canonical",
            "keys": [key_segment("C major pentatonic", 0.0, duration)],
            "sections": [
                {
                    "start_s": 0.0,
                    "end_s": duration,
                    "key": "C major pentatonic",
                    "chords": melody_chords,
                    "scales": [scale_segment("C", "major_pentatonic", 0.0, duration)],
                    "expectation": "Without the low D bass, the same melody is a C-pentatonic contrast oracle.",
                }
            ],
            "chords": melody_chords,
            "scales": [scale_segment("C", "major_pentatonic", 0.0, duration)],
            "form": {"label": "melodic contrast"},
        },
    )


def build_f_blues(manifest_entries: list[dict]) -> None:
    one_chorus = [
        ("F", "7"),
        ("Bb", "7"),
        ("F", "7"),
        ("F", "7"),
        ("Bb", "7"),
        ("Bb", "7"),
        ("F", "7"),
        ("F", "7"),
        ("C", "7"),
        ("Bb", "7"),
        ("F", "7"),
        ("C", "7"),
    ]
    progression = one_chorus * 2
    events: list[NoteEvent] = []
    chords: list[dict] = []
    blues_notes = scale_pitches("F", "blues", 4)
    for index, (root, quality) in enumerate(progression):
        start = index * BAR_SECONDS
        end = start + BAR_SECONDS
        add_chord(events, root, quality, start, BAR_SECONDS * 0.9, velocity=76, octave=3)
        chords.append(chord_segment(root, quality, start, end))
        for beat in range(4):
            add_note(events, blues_notes[(index + beat) % len(blues_notes)], start + beat * BEAT_SECONDS, BEAT_SECONDS * 0.72, 86)
        add_note(events, midi_pitch("B", 4), start + 2 * BEAT_SECONDS - 0.06, 0.06, 72)
    duration = len(progression) * BAR_SECONDS
    write_fixture(
        manifest_entries,
        "f_12_bar_blues",
        "F 12-bar blues",
        ["f_12_bar_blues", "scale_blues", "scale_minor_pentatonic", "scale_mixolydian", "blue_note_gestures"],
        ["dominant-blues", "form-oracle"],
        events,
        {
            "keys": [key_segment("F blues", 0.0, duration)],
            "sections": [
                {
                    "start_s": 0.0,
                    "end_s": duration,
                    "key": "F blues",
                    "chords": chords,
                    "scales": [
                        scale_segment("F", "blues", 0.0, duration),
                        scale_segment("F", "minor_pentatonic", 0.0, duration),
                        scale_segment("F", "mixolydian", 0.0, duration),
                    ],
                }
            ],
            "chords": chords,
            "scales": [
                scale_segment("F", "blues", 0.0, duration),
                scale_segment("F", "minor_pentatonic", 0.0, duration),
                scale_segment("F", "mixolydian", 0.0, duration),
            ],
            "form": {
                "label": "12-bar blues",
                "bar_pattern": "I7-IV7-I7-I7 / IV7-IV7-I7-I7 / V7-IV7-I7-V7",
                "choruses": 2,
            },
        },
    )


def build_c_to_g_modulation(manifest_entries: list[dict]) -> None:
    c_prog = [("C", "maj"), ("F", "maj"), ("G", "7"), ("C", "maj")] * 4
    g_prog = [("G", "maj"), ("C", "maj"), ("D", "7"), ("G", "maj")] * 4
    events: list[NoteEvent] = []
    chords: list[dict] = []
    for index, (root, quality) in enumerate(c_prog + g_prog):
        start = index * BAR_SECONDS
        end = start + BAR_SECONDS
        add_chord(events, root, quality, start, BAR_SECONDS * 0.9)
        chords.append(chord_segment(root, quality, start, end))
    add_scale_melody(events, "C", "major", 0.0, len(c_prog))
    change_time = len(c_prog) * BAR_SECONDS
    add_scale_melody(events, "G", "major", change_time, len(g_prog))
    duration = (len(c_prog) + len(g_prog)) * BAR_SECONDS
    write_fixture(
        manifest_entries,
        "c_to_g_modulation",
        "C to G modulation",
        ["c_to_g_modulation", "scale_major"],
        ["modulation-oracle"],
        events,
        {
            "modulations": [{"from": "C major", "to": "G major", "change_s": change_time}],
            "keys": [key_segment("C major", 0.0, change_time), key_segment("G major", change_time, duration)],
            "sections": [
                {
                    "start_s": 0.0,
                    "end_s": change_time,
                    "key": "C major",
                    "chords": [chord for chord in chords if chord["end_s"] <= change_time],
                    "scales": [scale_segment("C", "major", 0.0, change_time)],
                },
                {
                    "start_s": change_time,
                    "end_s": duration,
                    "key": "G major",
                    "chords": [chord for chord in chords if chord["start_s"] >= change_time],
                    "scales": [scale_segment("G", "major", change_time, duration)],
                },
            ],
            "chords": chords,
            "scales": [scale_segment("C", "major", 0.0, change_time), scale_segment("G", "major", change_time, duration)],
            "form": {"label": "binary modulation study"},
        },
    )


CHORD_VOCAB_PROGRESSION = [
    ("C", "maj"),
    ("D", "min"),
    ("E", "dim"),
    ("F", "aug"),
    ("G", "7"),
    ("C", "maj7"),
    ("A", "m7"),
    ("B", "m7b5"),
]


def build_block_chords(manifest_entries: list[dict]) -> None:
    events: list[NoteEvent] = []
    chords: list[dict] = []
    bars_per_chord = 2
    for index, (root, quality) in enumerate(CHORD_VOCAB_PROGRESSION):
        start = index * bars_per_chord * BAR_SECONDS
        end = start + bars_per_chord * BAR_SECONDS
        add_chord(events, root, quality, start, BAR_SECONDS * 0.9, velocity=82, octave=3)
        add_chord(events, root, quality, start + BAR_SECONDS, BAR_SECONDS * 0.9, velocity=78, octave=3)
        chords.append(chord_segment(root, quality, start, end))
    duration = len(CHORD_VOCAB_PROGRESSION) * bars_per_chord * BAR_SECONDS
    write_fixture(
        manifest_entries,
        "block_chord_progression",
        "Block chord vocabulary progression",
        ["block_chord_progression", "chord_vocabulary_complete"],
        ["chord-oracle", "block-chords"],
        events,
        {
            "keys": [key_segment("C major", 0.0, duration)],
            "sections": [
                {
                    "start_s": 0.0,
                    "end_s": duration,
                    "key": "C major",
                    "chords": chords,
                    "scales": [scale_segment("C", "major", 0.0, duration)],
                }
            ],
            "chords": chords,
            "scales": [scale_segment("C", "major", 0.0, duration)],
            "form": {"label": "chord vocabulary blocks"},
        },
    )


def build_arpeggiated_chords(manifest_entries: list[dict]) -> None:
    events: list[NoteEvent] = []
    chords: list[dict] = []
    bars_per_chord = 2
    step = BEAT_SECONDS / 2
    for index, (root, quality) in enumerate(CHORD_VOCAB_PROGRESSION):
        start = index * bars_per_chord * BAR_SECONDS
        end = start + bars_per_chord * BAR_SECONDS
        pitches = [midi_pitch(root, 2)] + chord_pitches(root, quality, 4)
        cursor = start
        note_index = 0
        while cursor < end - 0.01:
            add_note(events, pitches[note_index % len(pitches)], cursor, step * 0.82, 80)
            cursor += step
            note_index += 1
        chords.append(chord_segment(root, quality, start, end))
    duration = len(CHORD_VOCAB_PROGRESSION) * bars_per_chord * BAR_SECONDS
    write_fixture(
        manifest_entries,
        "arpeggiated_chord_progression",
        "Arpeggiated chord vocabulary progression",
        ["arpeggiated_chord_progression", "chord_vocabulary_complete"],
        ["chord-oracle", "arpeggiated-chords"],
        events,
        {
            "same_progression_as": "block_chord_progression",
            "keys": [key_segment("C major", 0.0, duration)],
            "sections": [
                {
                    "start_s": 0.0,
                    "end_s": duration,
                    "key": "C major",
                    "chords": chords,
                    "scales": [scale_segment("C", "major", 0.0, duration)],
                }
            ],
            "chords": chords,
            "scales": [scale_segment("C", "major", 0.0, duration)],
            "form": {"label": "chord vocabulary arpeggios"},
        },
    )


def build_long_form(manifest_entries: list[dict]) -> None:
    events: list[NoteEvent] = []
    sections: list[dict] = []
    chords: list[dict] = []
    scales: list[dict] = []
    section_specs = [
        ("C", "maj", "C major", "major", "major scale stable C-major vamp"),
        ("F", "maj7", "F major pentatonic", "major_pentatonic", "major pentatonic section"),
        ("A", "m7", "A minor pentatonic", "minor_pentatonic", "minor pentatonic section"),
        ("D", "m7", "D dorian", "dorian", "dorian modal section"),
        ("G", "7", "G mixolydian", "mixolydian", "mixolydian dominant section"),
        ("F", "7", "F blues", "blues", "blues scale section with blue notes"),
    ]
    bars_per_section = 16
    for section_index, (root, quality, key_label, scale_name, description) in enumerate(section_specs):
        start = section_index * bars_per_section * BAR_SECONDS
        end = start + bars_per_section * BAR_SECONDS
        for bar in range(bars_per_section):
            bar_start = start + bar * BAR_SECONDS
            chord_root = root
            chord_quality = quality
            if scale_name == "blues":
                blues_cycle = [("F", "7"), ("Bb", "7"), ("F", "7"), ("F", "7"), ("Bb", "7"), ("Bb", "7"), ("F", "7"), ("F", "7"), ("C", "7"), ("Bb", "7"), ("F", "7"), ("C", "7")]
                chord_root, chord_quality = blues_cycle[bar % len(blues_cycle)]
            add_chord(events, chord_root, chord_quality, bar_start, BAR_SECONDS * 0.9, velocity=72, octave=3)
            chords.append(chord_segment(chord_root, chord_quality, bar_start, bar_start + BAR_SECONDS))
        add_scale_melody(
            events,
            root,
            scale_name,
            start,
            bars_per_section,
            velocity=82,
            add_grace_blue_notes=(scale_name == "blues"),
        )
        scale = scale_segment(root, scale_name, start, end)
        scales.append(scale)
        sections.append(
            {
                "start_s": round(start, 4),
                "end_s": round(end, 4),
                "key": key_label,
                "description": description,
                "chords": [chord for chord in chords if start <= chord["start_s"] < end],
                "scales": [scale],
            }
        )
    duration = len(section_specs) * bars_per_section * BAR_SECONDS
    write_fixture(
        manifest_entries,
        "long_form_3min",
        "Long-form scale and stability study",
        [
            "long_form_3min",
            "harmonically_stable_20s",
            "scale_major",
            "scale_major_pentatonic",
            "scale_minor_pentatonic",
            "scale_blues",
            "scale_dorian",
            "scale_mixolydian",
        ],
        ["duration-oracle", "scale-coverage", "stable-passage"],
        events,
        {
            "keys": [
                key_segment("C major", 0.0, 32.0),
                key_segment("F major pentatonic", 32.0, 64.0),
                key_segment("A minor pentatonic", 64.0, 96.0),
                key_segment("D dorian", 96.0, 128.0),
                key_segment("G mixolydian", 128.0, 160.0),
                key_segment("F blues", 160.0, duration),
            ],
            "sections": sections,
            "chords": chords,
            "scales": scales,
            "stable_passages": [{"start_s": 0.0, "end_s": 32.0, "harmony": "Cmaj vamp"}],
            "form": {"label": "six-section scale study"},
        },
        encoded_degraded=True,
    )


def write_manifest(entries: list[dict]) -> None:
    chord_qualities = sorted({chord["quality"] for entry in entries for chord in json.loads((ROOT / entry["ground_truth_path"]).read_text())["chords"]})
    scale_kinds = sorted({scale["kind"] for entry in entries for scale in json.loads((ROOT / entry["ground_truth_path"]).read_text())["scales"]})
    manifest = {
        "schema_version": 1,
        "generated_by": "tests/fixtures/generate_fixtures.py",
        "generator_seed": GENERATOR_SEED,
        "bpm": BPM,
        "sample_rate_hz": 44100,
        "soundfont": {
            "preferred_file": "GeneralUser_GS_v1.471.sf2",
            "fetch_script": "fetch_soundfont.sh",
            "source_url": "https://raw.githubusercontent.com/ROCKNIX/generaluser-gs/main/GeneralUser%20GS%20v1.471.sf2",
        },
        "required_coverage": {
            "roles": [
                "c_major_piece",
                "a_minor_piece",
                "d_dorian_canonical",
                "d_dorian_bass_removed",
                "f_12_bar_blues",
                "c_to_g_modulation",
                "block_chord_progression",
                "arpeggiated_chord_progression",
                "long_form_3min",
                "harmonically_stable_20s",
            ],
            "chord_qualities": ["maj", "min", "dim", "aug", "7", "maj7", "m7", "m7b5"],
            "scale_kinds": ["major", "major_pentatonic", "minor_pentatonic", "blues", "dorian", "mixolydian"],
            "degradation": {
                "noise_snr_db_max": 20.0,
                "band_limit_hz": [150, 8000],
                "detune_cents_range": [20, 40],
                "small_room_ir": True,
            },
        },
        "coverage": {
            "roles": sorted({role for entry in entries for role in entry["roles"]}),
            "chord_qualities": chord_qualities,
            "scale_kinds": scale_kinds,
        },
        "fixtures": entries,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2) + "\n")


def main() -> None:
    reset_generated_dirs()
    entries: list[dict] = []
    build_c_major(entries)
    build_a_minor(entries)
    build_d_dorian(entries)
    build_f_blues(entries)
    build_c_to_g_modulation(entries)
    build_block_chords(entries)
    build_arpeggiated_chords(entries)
    build_long_form(entries)
    write_manifest(entries)
    print(f"Wrote {len(entries)} fixtures to {ROOT}")


if __name__ == "__main__":
    main()

