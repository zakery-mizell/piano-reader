#!/usr/bin/env bash
# Double-click launcher: starts the piano-reader server and opens it in your
# browser. Closing this window will stop the app.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

URL="http://127.0.0.1:8000"

# If a previous Piano Reader server is still running, stop it so this launch always
# serves the current code. Otherwise the stale server keeps the port, the new one
# cannot start, and the browser shows the old app. Only processes running this
# project's server (uvicorn backend.app:app) are ever touched.
for pid in $(lsof -ti :8000 2>/dev/null || true); do
  if ps -p "$pid" -o command= 2>/dev/null | grep -q "backend.app:app"; then
    echo "Stopping previous Piano Reader server (pid $pid)..."
    kill "$pid" 2>/dev/null || true
  fi
done
# Give the port a moment to free up before binding again.
for _ in 1 2 3 4 5 6 7 8 9 10; do
  if ! lsof -ti :8000 >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

# Open the browser once the server responds, without blocking startup.
(
  for _ in $(seq 1 120); do
    if curl -s -o /dev/null "$URL"; then
      open "$URL"
      break
    fi
    sleep 1
  done
) &

echo "Starting Piano Reader... this window will show setup/progress output."
echo "First run may take a few minutes (one-time downloads)."
echo "Leave this window open while you use the app. Close it to stop the server."
echo

./run.sh
