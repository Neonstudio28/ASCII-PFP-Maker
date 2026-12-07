#!/bin/bash
# Build ASCII Studio.app from source.
set -euo pipefail
cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"

if [ ! -d .venv-build ]; then
    "$PYTHON" -m venv .venv-build
fi
.venv-build/bin/python -m pip install --upgrade pip -q
.venv-build/bin/python -m pip install -q pyinstaller pillow pillow-heif

.venv-build/bin/python make_icon.py
rm -rf build dist
.venv-build/bin/pyinstaller --noconfirm "ASCII Studio.spec"

echo
echo "Built: $(pwd)/dist/ASCII Studio.app"
