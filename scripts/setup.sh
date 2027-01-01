#!/usr/bin/env sh
set -eu
if [ "$#" -lt 1 ] || [ "$1" != "--install" ]; then
    printf '%s\n' 'Use --install to sync the repository .venv with uv. Optionally add --full.'
    exit 0
fi
cd "$(dirname "$0")/.."
if [ "$#" -gt 1 ] && [ "$2" = "--full" ]; then
    uv sync --locked --python 3.12 --no-python-downloads --all-extras
else
    uv sync --locked --python 3.12 --no-python-downloads
fi
.venv/bin/python -B scripts/verify_installation.py
