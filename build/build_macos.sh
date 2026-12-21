#!/usr/bin/env bash
# Build the macOS release: PyInstaller .app bundle + .dmg, ad-hoc signed.
#
#   ./build/build_macos.sh
#
# Output: dist/SlideX.app, dist/SlideX-<version>.dmg
# Requirements: macOS with Xcode command line tools (they ship `codesign`,
# `hdiutil` and the SDK PyInstaller links against). Everything Python is
# installed into build/.venv-build so the system Python is never touched.
#
# The DMG is signed ad-hoc: it opens on any Mac with right-click -> Open, and
# Gatekeeper stops nagging after the first launch. Notarization needs a paid
# Apple Developer account and is intentionally not done here.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ "$(uname -s)" != "Darwin" ]; then
  echo "error: macOS builds must run on macOS (PyInstaller links the system SDK)." >&2
  exit 1
fi

VERSION="$(python3 - <<'PY'
import re, pathlib
text = pathlib.Path("desktop/slidex/__init__.py").read_text()
print(re.search(r'__version__ = "([^"]+)"', text).group(1))
PY
)"
ARCH="$(uname -m)"
VENV="$ROOT/build/.venv-build"
DIST="$ROOT/dist"
STAGE="$ROOT/build/dmg"
APP="$DIST/SlideX.app"
DMG="$DIST/SlideX-${VERSION}.dmg"

echo "==> SlideX $VERSION ($ARCH)"

if [ ! -x "$VENV/bin/python" ]; then
  echo "==> creating build venv"
  python3 -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install --quiet --upgrade pip
"$VENV/bin/python" -m pip install --quiet -r desktop/requirements.txt "pyinstaller>=6.10,<7"

echo "==> generating icon"
"$VENV/bin/python" build/make_icon.py

echo "==> running test suite"
"$VENV/bin/python" -m pip install --quiet -r desktop/requirements-dev.txt
(cd desktop && QT_QPA_PLATFORM=offscreen "$VENV/bin/python" -m pytest -q)

echo "==> PyInstaller"
rm -rf "$APP" "$DIST/SlideX"
"$VENV/bin/pyinstaller" --clean --noconfirm --distpath "$DIST" --workpath "$ROOT/build/pyinstaller" \
  build/slidex.spec

if [ ! -d "$APP" ]; then
  echo "error: $APP was not produced" >&2
  exit 1
fi

echo "==> ad-hoc signing"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

echo "==> smoke-testing the bundled binary"
QT_QPA_PLATFORM=offscreen "$APP/Contents/MacOS/SlideX" --headless-selftest >/dev/null

echo "==> staging .dmg"
rm -rf "$STAGE"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$DMG"
hdiutil create -quiet -volname "SlideX $VERSION" -srcfolder "$STAGE" -fs HFS+ -ov -format UDZO "$DMG"
rm -rf "$STAGE"

echo
echo "==> done"
echo "    app: $APP"
echo "    dmg: $DMG"
echo "    First launch: right-click SlideX -> Open (unsigned/ad-hoc build)."
shasum -a 256 "$DMG"
