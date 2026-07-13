#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="$ROOT_DIR/GeneralUser_GS_v1.471.sf2"
TMP="$TARGET.tmp"
URL="https://raw.githubusercontent.com/ROCKNIX/generaluser-gs/main/GeneralUser%20GS%20v1.471.sf2"
MIN_BYTES=20000000

if [ -f "$TARGET" ]; then
  bytes="$(wc -c < "$TARGET" | tr -d ' ')"
  if [ "$bytes" -ge "$MIN_BYTES" ]; then
    echo "Soundfont already present: $TARGET ($bytes bytes)"
    exit 0
  fi
  echo "Existing soundfont is too small; replacing: $TARGET ($bytes bytes)" >&2
fi

rm -f "$TMP"
curl --fail --location --retry 3 --output "$TMP" "$URL"
bytes="$(wc -c < "$TMP" | tr -d ' ')"

if [ "$bytes" -lt "$MIN_BYTES" ]; then
  rm -f "$TMP"
  echo "Downloaded soundfont is too small: $bytes bytes" >&2
  exit 1
fi

mv "$TMP" "$TARGET"
echo "Downloaded GeneralUser GS v1.471 SoundFont: $TARGET ($bytes bytes)"

