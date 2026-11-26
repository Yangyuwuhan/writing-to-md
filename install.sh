#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
CLEAN_UV_CACHE=0
if [ -z "${UV_CACHE_DIR:-}" ]; then
  export UV_CACHE_DIR="$PWD/.uv-cache"
  CLEAN_UV_CACHE=1
fi

# Bundled wheels are built for CPython 3.10; prefer that interpreter offline.
PYBIN="${PYTHON:-}"
if [ -d vendor/wheels ] && [ -z "$PYBIN" ]; then
  if command -v python3.10 >/dev/null 2>&1; then PYBIN=python3.10
  else echo "offline wheels need CPython 3.10; set PYTHON=/path/to/python3.10" >&2; exit 1; fi
fi

if [ ! -x .venv/bin/python ]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv .venv ${PYBIN:+--python "$PYBIN"}
  else
    "${PYBIN:-python3}" -m venv .venv
  fi
fi

if command -v uv >/dev/null 2>&1; then
  if [ -d vendor/wheels ]; then
    uv pip install --python .venv/bin/python --no-index --find-links vendor/wheels -r requirements.txt
  else
    uv pip install --python .venv/bin/python -r requirements.txt
  fi
else
  if [ -d vendor/wheels ]; then
    .venv/bin/pip install --no-index --find-links vendor/wheels -r requirements.txt
  else
    .venv/bin/pip install -r requirements.txt
  fi
fi

if [ "$CLEAN_UV_CACHE" = 1 ]; then rm -rf "$UV_CACHE_DIR"; fi
echo "ok: .venv/bin/python"
