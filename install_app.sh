#!/bin/bash
# Install the built ASCII Studio.app (default: /Applications).
set -euo pipefail
cd "$(dirname "$0")"

SRC="dist/ASCII Studio.app"
DEST_DIR="${1:-/Applications}"

if [ ! -d "$SRC" ]; then
    echo "No build found at $SRC. Run ./build_app.sh first." >&2
    exit 1
fi

mkdir -p "$DEST_DIR"
rm -rf "$DEST_DIR/ASCII Studio.app"
cp -R "$SRC" "$DEST_DIR/"
echo "Installed: $DEST_DIR/ASCII Studio.app"
