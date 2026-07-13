#!/usr/bin/env bash
# Double-click launcher: starts the piano-reader server and opens it in your
# browser. Closing this window will stop the app.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

URL="http://127.0.0.1:8000"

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
