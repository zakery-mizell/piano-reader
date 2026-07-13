#!/usr/bin/env bash
# One-command launch for piano-reader.
#
# Idempotent and safe to re-run: it creates the Python 3.11 venv, installs
# dependencies, performs one-time downloads (SoundFont + transcription model
# weights) only when they are missing, then serves the app on localhost:8000.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

VENV_DIR="$ROOT_DIR/backend/.venv"
PYTHON_BIN="$VENV_DIR/bin/python"
SOUNDFONT="$ROOT_DIR/tests/fixtures/GeneralUser_GS_v1.471.sf2"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: 'uv' is required but was not found on PATH." >&2
  echo "       install it from https://docs.astral.sh/uv/ and re-run ./run.sh" >&2
  exit 1
fi

# 1. Python 3.11 venv (created only if missing).
if [ ! -x "$PYTHON_BIN" ]; then
  echo "[setup] creating Python 3.11 venv at backend/.venv ..."
  uv venv --python 3.11 "$VENV_DIR"
fi

# 2. Dependencies (idempotent; installs the project in editable mode).
echo "[setup] installing dependencies ..."
uv pip install --python "$PYTHON_BIN" -e .

# 3. SoundFont for test-fixture rendering (one-time network download if missing).
if [ ! -f "$SOUNDFONT" ]; then
  echo "[setup] one-time download: GeneralUser GS SoundFont (network) ..."
  "$ROOT_DIR/tests/fixtures/fetch_soundfont.sh"
fi

# 4. Transcription model weights (one-time network download if missing). This
#    pre-warms the checkpoint cache so analysis never fetches while serving.
#    The piano baseline downloads automatically; the Mirelo/MuScriptor default
#    requires a one-time gated download, so its absence must not block launch.
echo "[setup] ensuring transcription model weights are cached (one-time network if missing) ..."
"$PYTHON_BIN" -m backend.pipeline.transcribe piano_transcription_inference
if ! "$PYTHON_BIN" -m backend.pipeline.transcribe muscriptor-large; then
  echo "[setup] Mirelo/MuScriptor Large weights are not downloaded yet. To get them, run:"
  echo "        $PYTHON_BIN -m backend.pipeline.muscriptor_setup large"
  echo "        The app still runs; the piano baseline engine remains selectable."
fi

# 5. Serve the FastAPI app + static UI.
echo "[run] piano-reader is starting on http://127.0.0.1:8000"
exec "$PYTHON_BIN" -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
