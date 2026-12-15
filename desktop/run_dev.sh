#!/usr/bin/env bash
# Development launcher: creates a venv on first run, then starts SlideBeam.
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -x .venv/bin/python ]]; then
  echo "Creating virtualenv in desktop/.venv ..."
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip >/dev/null
  .venv/bin/pip install -r requirements.txt
fi

exec .venv/bin/python -m slidebeam "$@"
