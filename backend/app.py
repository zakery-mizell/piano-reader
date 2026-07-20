from __future__ import annotations

import json
import math
import os
import re
import shutil
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, File, Form, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from backend.analyze import analyze_audio as run_analysis
from backend.inference.hints import hints_from_reference, merge_hints, parse_hint_text
from backend.pipeline.decode import SUPPORTED_EXTENSIONS, PipelineError, decode_audio, probe_duration_s
from backend.pipeline.transcribe import (
    DEFAULT_ENGINE,
    canonical_engine_name,
    transcription_engine_catalog,
)

ROOT_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT_DIR / "frontend"
DEFAULT_DATA_DIR = ROOT_DIR / "analysis-output" / "api"
UPLOAD_CHUNK_BYTES = 1024 * 1024
MAX_WORKERS = max(1, int(os.environ.get("PIANO_READER_API_WORKERS", "1")))
CONTENT_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
}
ANALYSIS_ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")
METADATA_FILENAME = "metadata.json"


@dataclass
class AnalysisJob:
    analysis_id: str
    status: str
    progress: float
    upload_path: Path
    result_path: Path
    original_filename: str
    engine: str = DEFAULT_ENGINE
    error: str | None = None
    created_at: float = 0.0
    updated_at: float = 0.0
    hints_text: str | None = None
    reference_analysis_id: str | None = None


app = FastAPI(title="piano-reader", version="0.1.0")
_executor = ThreadPoolExecutor(max_workers=MAX_WORKERS, thread_name_prefix="piano-reader-api")
_jobs: dict[str, AnalysisJob] = {}
_jobs_lock = threading.Lock()


def _data_dir() -> Path:
    return Path(os.environ.get("PIANO_READER_DATA_DIR", DEFAULT_DATA_DIR))


def _job_dir(analysis_id: str) -> Path:
    return _data_dir() / analysis_id


def _valid_analysis_id(analysis_id: str) -> bool:
    return bool(ANALYSIS_ID_PATTERN.fullmatch(analysis_id))


def _now() -> float:
    return time.time()


def _json_error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": message})


def _job_payload(job: AnalysisJob) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "analysis_id": job.analysis_id,
        "status": job.status,
        "progress": job.progress,
        "engine": job.engine,
        "error": job.error,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "original_filename": job.original_filename,
        "audio_url": f"/api/analyses/{job.analysis_id}/audio",
    }
    if job.status == "completed":
        payload["result_url"] = f"/api/analyses/{job.analysis_id}/result"
    return payload


def _get_memory_job(analysis_id: str) -> AnalysisJob | None:
    with _jobs_lock:
        return _jobs.get(analysis_id)


def _load_job_from_disk(analysis_id: str) -> AnalysisJob | None:
    if not _valid_analysis_id(analysis_id):
        return None
    analysis_dir = _job_dir(analysis_id)
    result_path = analysis_dir / "result.json"
    if not result_path.is_file():
        return None
    audio_paths = [analysis_dir / f"{analysis_id}{suffix}" for suffix in sorted(SUPPORTED_EXTENSIONS)]
    upload_path = next((path for path in audio_paths if path.is_file()), None)
    if upload_path is None:
        return None

    metadata: dict[str, Any] = {}
    metadata_path = analysis_dir / METADATA_FILENAME
    if metadata_path.is_file():
        try:
            loaded = json.loads(metadata_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                metadata = loaded
        except (OSError, ValueError):
            metadata = {}
    stat = result_path.stat()
    return AnalysisJob(
        analysis_id=analysis_id,
        status="completed",
        progress=1.0,
        upload_path=upload_path,
        result_path=result_path,
        original_filename=str(metadata.get("original_filename") or f"Saved analysis {analysis_id[:8]}"),
        engine=str(metadata.get("engine") or DEFAULT_ENGINE),
        created_at=float(metadata.get("created_at") or stat.st_ctime),
        updated_at=float(metadata.get("updated_at") or stat.st_mtime),
    )


def _get_job(analysis_id: str) -> AnalysisJob | None:
    job = _get_memory_job(analysis_id)
    if job is not None:
        return job
    recovered = _load_job_from_disk(analysis_id)
    if recovered is None:
        return None
    with _jobs_lock:
        return _jobs.setdefault(analysis_id, recovered)


def _write_job_metadata(job: AnalysisJob) -> None:
    metadata = {
        "analysis_id": job.analysis_id,
        "original_filename": job.original_filename,
        "engine": job.engine,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
    }
    destination = _job_dir(job.analysis_id) / METADATA_FILENAME
    temporary = destination.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, destination)


def _write_result_atomic(path: Path, result: dict[str, Any]) -> None:
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def _set_job_status(analysis_id: str, *, status: str, progress: float, error: str | None = None) -> None:
    with _jobs_lock:
        job = _jobs[analysis_id]
        job.status = status
        job.progress = progress
        job.error = error
        job.updated_at = _now()


def _safe_filename(filename: str | None) -> str:
    if not filename:
        return "upload"
    return Path(filename).name or "upload"


async def _save_upload(upload: UploadFile, destination: Path) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    byte_count = 0
    with destination.open("wb") as handle:
        while True:
            chunk = await upload.read(UPLOAD_CHUNK_BYTES)
            if not chunk:
                break
            byte_count += len(chunk)
            handle.write(chunk)
    return byte_count


def _validate_uploaded_audio(path: Path) -> None:
    # Use the shared decoder for API upload validation so corrupt containers fail
    # the same way they fail through the CLI analysis path.
    decode_audio(path)


def _resolve_hints(job: AnalysisJob) -> dict | None:
    """Merge free-text hints with a reference analysis; text wins on conflict."""

    text_hints = parse_hint_text(job.hints_text or "")
    reference_hints: dict = {}
    if job.reference_analysis_id and _valid_analysis_id(job.reference_analysis_id):
        reference = _get_job(job.reference_analysis_id)
        if reference is not None and reference.result_path.is_file():
            try:
                reference_hints = hints_from_reference(json.loads(reference.result_path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                reference_hints = {}
    merged = merge_hints(text_hints, reference_hints)
    return merged or None


def _run_analysis_job(analysis_id: str) -> None:
    job = _get_job(analysis_id)
    if job is None:
        return

    _set_job_status(analysis_id, status="processing", progress=0.2)
    try:
        result = run_analysis(job.upload_path, engine=job.engine, hints=_resolve_hints(job))
        _write_result_atomic(job.result_path, result)
    except PipelineError as exc:
        _set_job_status(analysis_id, status="failed", progress=1.0, error=str(exc))
        return
    except Exception as exc:  # pragma: no cover - exercised by real failures, not expected tests.
        _set_job_status(analysis_id, status="failed", progress=1.0, error=f"analysis failed: {exc}")
        return

    _set_job_status(analysis_id, status="completed", progress=1.0)
    completed = _get_memory_job(analysis_id)
    if completed is not None:
        _write_job_metadata(completed)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def _result_duration(result: dict[str, Any]) -> float:
    ends: list[float] = []
    for field in ("notes", "sections", "form_sections", "chord_track", "chords", "melody_track", "scale_track"):
        for item in result.get(field, []):
            if isinstance(item, dict):
                value = item.get("offset_s" if field == "notes" else "end_s")
                if isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(float(value)):
                    ends.append(float(value))
    return max(ends, default=0.0)


def _validate_timeline(items: Any, *, kind: str, duration_s: float) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        raise ValueError(f"{kind} timeline must be an array")
    validated: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"{kind} item {index} must be an object")
        label = item.get("label")
        start = item.get("start_s")
        end = item.get("end_s")
        if not isinstance(label, str) or not label.strip() or len(label.strip()) > 80:
            raise ValueError(f"{kind} item {index} has an invalid label")
        if (
            not isinstance(start, int | float)
            or isinstance(start, bool)
            or not isinstance(end, int | float)
            or isinstance(end, bool)
            or not math.isfinite(float(start))
            or not math.isfinite(float(end))
            or float(start) < 0
            or float(end) <= float(start)
        ):
            raise ValueError(f"{kind} item {index} has an invalid time range")
        if duration_s > 0 and float(end) > duration_s + 0.05:
            raise ValueError(f"{kind} item {index} ends after the recording")
        validated.append(
            {
                "start_s": round(float(start), 3),
                "end_s": round(float(end), 3),
                "label": label.strip(),
            }
        )
    return sorted(validated, key=lambda item: (item["start_s"], item["end_s"], item["label"]))


def _validate_roll_annotations(items: Any, *, duration_s: float) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        raise ValueError("roll_annotations must be an array")
    validated: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"roll annotation {index} must be an object")
        label = item.get("label")
        start = item.get("start_s")
        end = item.get("end_s")
        low = item.get("low_pitch")
        high = item.get("high_pitch")
        if not isinstance(label, str) or not label.strip() or len(label.strip()) > 80:
            raise ValueError(f"roll annotation {index} has an invalid label")
        if (
            not isinstance(start, int | float)
            or isinstance(start, bool)
            or not isinstance(end, int | float)
            or isinstance(end, bool)
            or not math.isfinite(float(start))
            or not math.isfinite(float(end))
            or float(start) < 0
            or float(end) <= float(start)
        ):
            raise ValueError(f"roll annotation {index} has an invalid time range")
        if duration_s > 0 and float(end) > duration_s + 0.05:
            raise ValueError(f"roll annotation {index} ends after the recording")
        if (
            not isinstance(low, int)
            or isinstance(low, bool)
            or not isinstance(high, int)
            or isinstance(high, bool)
            or not 0 <= low <= 127
            or not 0 <= high <= 127
            or low > high
        ):
            raise ValueError(f"roll annotation {index} has an invalid pitch range")
        validated.append(
            {
                "start_s": round(float(start), 3),
                "end_s": round(float(end), 3),
                "low_pitch": low,
                "high_pitch": high,
                "label": label.strip(),
            }
        )
    return sorted(validated, key=lambda item: (item["start_s"], item["end_s"], item["label"]))


def _validate_notes(items: Any) -> list[dict[str, Any]]:
    if not isinstance(items, list):
        raise ValueError("notes must be an array")
    if len(items) > 20000:
        raise ValueError("notes array is unreasonably large")
    validated: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"note {index} must be an object")
        pitch = item.get("pitch")
        onset = item.get("onset_s")
        offset = item.get("offset_s")
        velocity = item.get("velocity", 80)
        if not isinstance(pitch, int) or isinstance(pitch, bool) or not 0 <= pitch <= 127:
            raise ValueError(f"note {index} has an invalid pitch")
        if (
            not isinstance(onset, int | float)
            or isinstance(onset, bool)
            or not isinstance(offset, int | float)
            or isinstance(offset, bool)
            or not math.isfinite(float(onset))
            or not math.isfinite(float(offset))
            or float(onset) < 0
            or float(offset) <= float(onset)
        ):
            raise ValueError(f"note {index} has an invalid time range")
        if not isinstance(velocity, int) or isinstance(velocity, bool) or not 1 <= velocity <= 127:
            raise ValueError(f"note {index} has an invalid velocity")
        validated.append(
            {
                "pitch": pitch,
                "onset_s": round(float(onset), 6),
                "offset_s": round(float(offset), 6),
                "velocity": velocity,
            }
        )
    return sorted(validated, key=lambda note: (note["onset_s"], note["pitch"], note["offset_s"]))


def _validate_editable_text(payload: dict[str, Any], field: str, current: Any, *, max_chars: int = 80) -> str | None:
    """Editable summary text (overall key, form, notes): absent keeps the stored value."""
    if field not in payload:
        return current if isinstance(current, str) or current is None else None
    value = payload.get(field)
    if value is None:
        return None
    if not isinstance(value, str) or len(value.strip()) > max_chars:
        raise ValueError(f"{field} must be null or a string of at most {max_chars} characters")
    return value.strip() or None


def _saved_analysis_summary(job: AnalysisJob) -> dict[str, Any] | None:
    try:
        result = json.loads(job.result_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return {
        "analysis_id": job.analysis_id,
        "original_filename": job.original_filename,
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "overall_key": result.get("overall_key"),
        "form": result.get("form"),
        "duration_s": round(_result_duration(result), 3),
        "note_count": len(result.get("notes", [])) if isinstance(result.get("notes"), list) else 0,
        "transcription_engine": result.get("transcription_engine"),
        "audio_url": f"/api/analyses/{job.analysis_id}/audio",
        "result_url": f"/api/analyses/{job.analysis_id}/result",
    }


@app.get("/api/analyses")
def list_saved_analyses() -> JSONResponse:
    root = _data_dir()
    summaries: list[dict[str, Any]] = []
    if root.is_dir():
        for analysis_dir in root.iterdir():
            if not analysis_dir.is_dir() or not _valid_analysis_id(analysis_dir.name):
                continue
            # Legacy validation artifacts predate library metadata and often have no
            # meaningful filename. Keep the user-facing library limited to analyses
            # created by persistence-aware versions of the app.
            if not (analysis_dir / METADATA_FILENAME).is_file():
                continue
            job = _get_job(analysis_dir.name)
            if job is None or job.status != "completed":
                continue
            summary = _saved_analysis_summary(job)
            if summary is not None:
                summaries.append(summary)
    summaries.sort(key=lambda item: (item["updated_at"], item["analysis_id"]), reverse=True)
    return JSONResponse(content={"analyses": summaries})


@app.get("/api/transcription-engines")
def list_transcription_engines() -> JSONResponse:
    return JSONResponse(
        content={
            "default": DEFAULT_ENGINE,
            "engines": transcription_engine_catalog(),
        }
    )


@app.post("/api/analyses", status_code=202)
async def create_analysis(
    file: UploadFile = File(...),
    engine: str = Form(DEFAULT_ENGINE),
    hints: str = Form(""),
    reference_analysis_id: str = Form(""),
) -> JSONResponse:
    try:
        selected_engine = canonical_engine_name(engine)
    except PipelineError as exc:
        return _json_error(422, str(exc))
    catalog_item = next(
        (item for item in transcription_engine_catalog() if item["id"] == selected_engine),
        None,
    )
    if catalog_item is not None and not catalog_item["available"]:
        return _json_error(
            409,
            f"{catalog_item['label']} is not ready; download its weights before uploading",
        )

    original_filename = _safe_filename(file.filename)
    suffix = Path(original_filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        return _json_error(415, f"unsupported audio extension '{suffix or '<none>'}'; supported: {supported}")

    analysis_id = uuid.uuid4().hex
    analysis_dir = _job_dir(analysis_id)
    upload_path = analysis_dir / f"{analysis_id}{suffix}"
    result_path = analysis_dir / "result.json"

    try:
        byte_count = await _save_upload(file, upload_path)
        if byte_count == 0:
            raise PipelineError("empty upload")
        _validate_uploaded_audio(upload_path)
    except PipelineError as exc:
        shutil.rmtree(analysis_dir, ignore_errors=True)
        return _json_error(400, str(exc))
    except Exception as exc:
        shutil.rmtree(analysis_dir, ignore_errors=True)
        return _json_error(400, f"could not read uploaded audio: {exc}")

    timestamp = _now()
    job = AnalysisJob(
        analysis_id=analysis_id,
        status="pending",
        progress=0.0,
        upload_path=upload_path,
        result_path=result_path,
        original_filename=original_filename,
        engine=selected_engine,
        created_at=timestamp,
        updated_at=timestamp,
        hints_text=hints.strip()[:2000] or None,
        reference_analysis_id=reference_analysis_id.strip() or None,
    )
    with _jobs_lock:
        _jobs[analysis_id] = job
    _write_job_metadata(job)
    response_payload = _job_payload(job)
    _executor.submit(_run_analysis_job, analysis_id)
    return JSONResponse(status_code=202, content=response_payload)


@app.get("/api/analyses/{analysis_id}")
def get_analysis_status(analysis_id: str) -> JSONResponse:
    job = _get_job(analysis_id)
    if job is None:
        return _json_error(404, "analysis not found")
    return JSONResponse(content=_job_payload(job))


@app.get("/api/analyses/{analysis_id}/result")
def get_analysis_result(analysis_id: str) -> JSONResponse:
    job = _get_job(analysis_id)
    if job is None:
        return _json_error(404, "analysis not found")
    if job.status == "failed":
        return _json_error(409, job.error or "analysis failed")
    if job.status != "completed":
        return _json_error(409, "analysis is not complete")
    if not job.result_path.exists():
        return _json_error(500, "analysis result is missing")
    return JSONResponse(content=json.loads(job.result_path.read_text(encoding="utf-8")))


@app.put("/api/analyses/{analysis_id}/annotations")
def save_analysis_annotations(analysis_id: str, payload: dict[str, Any] = Body(...)) -> JSONResponse:
    job = _get_job(analysis_id)
    if job is None:
        return _json_error(404, "analysis not found")
    if job.status != "completed" or not job.result_path.is_file():
        return _json_error(409, "analysis is not complete")
    try:
        result = json.loads(job.result_path.read_text(encoding="utf-8"))
        # Edits may extend up to the end of the audio itself, not just to the
        # last transcribed event: a section can cover a silent outro. The probe
        # returns 0.0 when the length is unknowable, falling back to content.
        duration_s = max(_result_duration(result), probe_duration_s(job.upload_path))
        chord_track = _validate_timeline(payload.get("chord_track"), kind="chord", duration_s=duration_s)
        form_sections = _validate_timeline(payload.get("form_sections"), kind="section", duration_s=duration_s)
        # Older clients do not send the newer tracks; keep whatever the result already has.
        if "melody_track" in payload:
            melody_track = _validate_timeline(payload.get("melody_track"), kind="melody", duration_s=duration_s)
        else:
            melody_track = result.get("melody_track", [])
        if "scale_track" in payload:
            scale_track = _validate_timeline(payload.get("scale_track"), kind="scale", duration_s=duration_s)
        else:
            scale_track = result.get("scale_track", [])
        if "roll_annotations" in payload:
            roll_annotations = _validate_roll_annotations(payload.get("roll_annotations"), duration_s=duration_s)
        else:
            roll_annotations = result.get("roll_annotations", [])
        overall_key = _validate_editable_text(payload, "overall_key", result.get("overall_key"))
        form = _validate_editable_text(payload, "form", result.get("form"))
        overall_notes = _validate_editable_text(payload, "overall_notes", result.get("overall_notes"), max_chars=4000)
        notes = _validate_notes(payload.get("notes")) if "notes" in payload else None
    except (OSError, ValueError) as exc:
        return _json_error(422, str(exc))

    if not isinstance(result.get("detected_timelines"), dict):
        result["detected_timelines"] = {
            "chord_track": result.get("chord_track", []),
            "form_sections": result.get("form_sections", []),
            "melody_track": result.get("melody_track", []),
            "scale_track": result.get("scale_track", []),
        }
    notes_edited = notes is not None and notes != result.get("notes")
    if notes_edited and "notes" not in result["detected_timelines"]:
        # First note edit: preserve the untouched transcription as evidence.
        result["detected_timelines"]["notes"] = result.get("notes", [])
    saved_at = _now()
    if notes is not None:
        result["notes"] = notes
        result["note_events"] = notes
    result["chord_track"] = chord_track
    result["form_sections"] = form_sections
    result["melody_track"] = melody_track
    result["scale_track"] = scale_track
    result["roll_annotations"] = roll_annotations
    result["overall_key"] = overall_key
    result["form"] = form
    result["overall_notes"] = overall_notes
    previously_edited = isinstance(result.get("annotation_metadata"), dict) and result["annotation_metadata"].get("notes_read_only") is False
    result["annotation_metadata"] = {
        "format": "piano-reader-analysis",
        "version": 1,
        "saved_at": saved_at,
        "notes_read_only": not (notes_edited or previously_edited),
    }
    try:
        _write_result_atomic(job.result_path, result)
        with _jobs_lock:
            memory_job = _jobs.get(analysis_id)
            if memory_job is not None:
                memory_job.updated_at = saved_at
                job = memory_job
        _write_job_metadata(job)
    except OSError as exc:
        return _json_error(500, f"could not save analysis: {exc}")
    return JSONResponse(content={"status": "saved", "updated_at": saved_at, "result": result})


@app.delete("/api/analyses/{analysis_id}")
def delete_analysis(analysis_id: str) -> JSONResponse:
    if not _valid_analysis_id(analysis_id):
        return _json_error(404, "analysis not found")
    analysis_dir = _job_dir(analysis_id)
    with _jobs_lock:
        job = _jobs.pop(analysis_id, None)
    if job is None and not analysis_dir.is_dir():
        return _json_error(404, "analysis not found")
    if job is not None and job.status in {"pending", "processing"}:
        with _jobs_lock:
            _jobs[analysis_id] = job
        return _json_error(409, "analysis is still processing; wait for it to finish before deleting")
    try:
        shutil.rmtree(analysis_dir, ignore_errors=False)
    except FileNotFoundError:
        pass
    except OSError as exc:
        return _json_error(500, f"could not delete analysis: {exc}")
    return JSONResponse(content={"status": "deleted", "analysis_id": analysis_id})


@app.get("/api/analyses/{analysis_id}/audio")
def get_analysis_audio(analysis_id: str) -> Response:
    job = _get_job(analysis_id)
    if job is None:
        return _json_error(404, "analysis not found")
    if not job.upload_path.exists():
        return _json_error(404, "uploaded audio is missing")
    media_type = CONTENT_TYPES.get(job.upload_path.suffix.lower(), "application/octet-stream")
    return FileResponse(
        job.upload_path,
        media_type=media_type,
        headers={"Accept-Ranges": "bytes"},
    )


def _reset_state_for_tests() -> None:
    with _jobs_lock:
        _jobs.clear()


class _NoStoreStaticFiles(StaticFiles):
    """Static frontend files must never be cached.

    Browsers apply heuristic caching when no Cache-Control header is present, and
    Safari in particular keeps executing a stale app.js long after the app updates.
    This is a local single-user app; caching buys nothing and staleness costs a lot.
    """

    def file_response(self, *args, **kwargs):  # type: ignore[override]
        response = super().file_response(*args, **kwargs)
        full_path = str(args[0]) if args else str(kwargs.get("full_path", ""))
        if full_path.endswith("favicon.svg"):
            # The tab icon is fetched lazily and out-of-band; with no-store any
            # badly-timed fetch (app closing, restart, restored tab) leaves the
            # tab blank with no cached copy to fall back on. Its URL is
            # mtime-stamped by serve_index, so a long cache can never go stale.
            response.headers["Cache-Control"] = "public, max-age=604800, immutable"
        else:
            response.headers["Cache-Control"] = "no-store"
        return response


@app.get("/", include_in_schema=False)
def serve_index() -> Response:
    """Serve index.html with version-stamped asset URLs.

    Each asset reference gets ?v=<mtime>, so every update is a brand-new URL that no
    previously cached entry (from any browser, any era of cache headers) can shadow.
    """

    html = (FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    for asset in ("style.css", "vendor/wavesurfer.min.js", "app.js", "favicon.svg"):
        asset_path = FRONTEND_DIR / asset
        if asset_path.is_file():
            html = html.replace(f'"./{asset}"', f'"./{asset}?v={int(asset_path.stat().st_mtime)}"')
    return Response(content=html, media_type="text/html", headers={"Cache-Control": "no-store"})


if FRONTEND_DIR.exists():
    app.mount("/", _NoStoreStaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
