#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
deps=(-r requirements.txt)
if [ "${1:-}" = "--images-only" ]; then deps=("pillow>=10.0"); fi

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
    uv pip install --python .venv/bin/python --no-index --find-links vendor/wheels "${deps[@]}"
  else
    uv pip install --python .venv/bin/python "${deps[@]}"
  fi
else
  if [ -d vendor/wheels ]; then
    .venv/bin/pip install --no-index --find-links vendor/wheels "${deps[@]}"
  else
    .venv/bin/pip install "${deps[@]}"
  fi
fi

echo "ok: .venv/bin/python"
