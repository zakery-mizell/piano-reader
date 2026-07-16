"""Documented analysis-result JSON schema shared by CLI, API, and frontend."""

ANALYSIS_RESULT_SCHEMA: dict = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "PianoReaderAnalysisResult",
    "type": "object",
    "required": [
        "analysis_id",
        "status",
        "tuning_offset_cents",
        "notes",
        "sections",
        "overall_key",
        "form",
        "confidence",
        "no_piano",
    ],
    "properties": {
        "analysis_id": {"type": "string"},
        "status": {"enum": ["queued", "running", "complete", "failed"]},
        "error": {"type": ["string", "null"]},
        "tuning_offset_cents": {"type": ["number", "null"]},
        "transcription_engine": {
            "type": "object",
            "required": ["name", "version"],
            "properties": {
                "name": {"type": "string"},
                "version": {"type": ["string", "null"]},
            },
        },
        "overall_key": {"type": ["string", "null"]},
        "form": {"type": ["string", "null"]},
        "form_details": {"type": "object"},
        "modulations": {"type": "array"},
        "local_keys": {"type": "array"},
        "form_sections": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["start_s", "end_s", "label"],
                "properties": {
                    "start_s": {"type": "number", "minimum": 0},
                    "end_s": {"type": "number", "minimum": 0},
                    "label": {"type": "string"},
                },
            },
        },
        "chords": {"type": "array"},
        "chord_track": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["start_s", "end_s", "label"],
                "properties": {
                    "start_s": {"type": "number", "minimum": 0},
                    "end_s": {"type": "number", "minimum": 0},
                    "label": {"type": "string"},
                },
            },
        },
        "melody_track": {
            "type": "array",
            "description": "User-annotated melody labels over time; engines do not populate it.",
            "items": {
                "type": "object",
                "required": ["start_s", "end_s", "label"],
                "properties": {
                    "start_s": {"type": "number", "minimum": 0},
                    "end_s": {"type": "number", "minimum": 0},
                    "label": {"type": "string"},
                },
            },
        },
        "scale_track": {
            "type": "array",
            "description": "Scale-in-use labels over time; engine-detected and user-editable.",
            "items": {
                "type": "object",
                "required": ["start_s", "end_s", "label"],
                "properties": {
                    "start_s": {"type": "number", "minimum": 0},
                    "end_s": {"type": "number", "minimum": 0},
                    "label": {"type": "string"},
                },
            },
        },
        "roll_annotations": {
            "type": "array",
            "description": "User-drawn labeled boxes over a time range and pitch range of the piano roll.",
            "items": {
                "type": "object",
                "required": ["start_s", "end_s", "low_pitch", "high_pitch", "label"],
                "properties": {
                    "start_s": {"type": "number", "minimum": 0},
                    "end_s": {"type": "number", "minimum": 0},
                    "low_pitch": {"type": "integer", "minimum": 0, "maximum": 127},
                    "high_pitch": {"type": "integer", "minimum": 0, "maximum": 127},
                    "label": {"type": "string"},
                },
            },
        },
        "analysis_hints": {
            "type": ["object", "null"],
            "description": "Priors supplied with the upload (key, bar count, progression).",
        },
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "no_piano": {"type": "boolean"},
        "annotation_metadata": {
            "type": "object",
            "required": ["format", "version", "notes_read_only"],
            "properties": {
                "format": {"const": "piano-reader-analysis"},
                "version": {"type": "integer", "minimum": 1},
                "exported_at": {"type": "string"},
                "saved_at": {"type": "number"},
                "notes_read_only": {"type": "boolean"},
            },
        },
        "detected_timelines": {
            "type": "object",
            "properties": {
                "chord_track": {"type": "array"},
                "form_sections": {"type": "array"},
                "melody_track": {"type": "array"},
                "scale_track": {"type": "array"},
                "notes": {"type": "array"},
            },
        },
        "notes": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["pitch", "onset_s", "offset_s", "velocity"],
                "properties": {
                    "pitch": {"type": "integer", "minimum": 0, "maximum": 127},
                    "onset_s": {"type": "number", "minimum": 0},
                    "offset_s": {"type": "number", "minimum": 0},
                    "velocity": {"type": "integer", "minimum": 0, "maximum": 127},
                },
            },
        },
        "note_events": {
            "type": "array",
            "description": "Deprecated compatibility alias for notes.",
        },
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["start_s", "end_s", "key", "chords", "scales", "evidence"],
                "properties": {
                    "start_s": {"type": "number", "minimum": 0},
                    "end_s": {"type": "number", "minimum": 0},
                    "key": {"type": ["string", "null"]},
                    "chords": {"type": "array"},
                    "scales": {"type": "array"},
                    "evidence": {
                        "type": "object",
                        "required": ["pitch_class_histogram", "bass_notes"],
                        "properties": {
                            "pitch_class_histogram": {
                                "type": "array",
                                "minItems": 12,
                                "maxItems": 12,
                                "items": {"type": "number"},
                            },
                            "bass_notes": {"type": "array"},
                        },
                    },
                },
            },
        },
    },
}
