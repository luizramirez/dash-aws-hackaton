#!/usr/bin/env bash
# Build the API Lambda zip: app code plus Linux-compatible dependencies for Python 3.12.
set -euo pipefail
cd "$(dirname "$0")/.."

rm -rf build dist && mkdir -p build dist
./.venv/bin/pip install --quiet \
  --platform manylinux2014_x86_64 --implementation cp --python-version 3.12 \
  --only-binary=:all: --target build \
  strands-agents pillow

cp -R family_faces build/
(cd build && zip -qr ../dist/api.zip .)
echo "built dist/api.zip ($(du -h dist/api.zip | cut -f1))"
