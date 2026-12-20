#!/usr/bin/env bash
# Save a screenshot of the device to .screens/<name>.png (default: latest) and print its path.
. "$(dirname "$0")/env.sh"
mkdir -p "$PROJECT_DIR/.screens"
OUT="$PROJECT_DIR/.screens/${1:-latest}.png"
adb exec-out screencap -p > "$OUT"
echo "$OUT"
