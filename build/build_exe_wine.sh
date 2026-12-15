#!/usr/bin/env bash
# Best-effort *local* Windows build from Linux via Wine + the Windows Python
# installer. GitHub Actions (windows-latest) is the primary, tested path; this
# script exists for offline rebuilds and is intentionally conservative.
#
#   ./build/build_exe_wine.sh
#
# Requires: wine64, a Windows Python installed in the Wine prefix. Any failure
# is reported instead of silently producing a broken exe.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if ! command -v wine >/dev/null 2>&1; then
  echo "wine is not installed - use the GitHub Actions windows job instead." >&2
  exit 1
fi

WINEPY="$(find "$HOME/.wine" -iname 'python.exe' -path '*Python3*' 2>/dev/null | head -1 || true)"
if [ -z "$WINEPY" ]; then
  echo "No Windows Python found in the Wine prefix." >&2
  echo "Install one first, e.g.: wine python-3.12.7-amd64.exe" >&2
  exit 1
fi

echo "==> Windows Python: $WINEPY"
wine "$WINEPY" -m pip install --quiet -r desktop/requirements.txt "pyinstaller>=6.10,<7"
wine "$WINEPY" build/make_icon.py
wine "$WINEPY" -m PyInstaller --clean --noconfirm --distpath dist --workpath build/pyinstaller build/slidex.spec

if [ -f dist/SlideX.exe ]; then
  echo "==> dist/SlideX.exe"
  file dist/SlideX.exe
else
  echo "PyInstaller did not produce dist/SlideX.exe" >&2
  exit 1
fi
