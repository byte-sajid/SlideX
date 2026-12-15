#!/usr/bin/env bash
# Build the Linux release: PyInstaller one-file binary + .deb package.
#
#   ./build/build_deb.sh
#
# Output: dist/SlideX (binary), dist/slidex_<version>_<arch>.deb
# Requirements: python3-venv, dpkg-deb (Debian/Ubuntu). Everything else is
# installed into build/.venv-build so the system Python is never touched.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="$(python3 - <<'PY'
import re, pathlib
text = pathlib.Path("desktop/slidex/__init__.py").read_text()
print(re.search(r'__version__ = "([^"]+)"', text).group(1))
PY
)"
ARCH="$(dpkg --print-architecture 2>/dev/null || echo amd64)"
VENV="$ROOT/build/.venv-build"
STAGE="$ROOT/build/stage"
DIST="$ROOT/dist"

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
(cd desktop && "$VENV/bin/python" -m pytest -q)

echo "==> PyInstaller"
"$VENV/bin/pyinstaller" --clean --noconfirm --distpath "$DIST" --workpath "$ROOT/build/pyinstaller" \
  build/slidex.spec

echo "==> staging .deb"
rm -rf "$STAGE"
install -d "$STAGE/DEBIAN" \
  "$STAGE/usr/bin" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/icons/hicolor/256x256/apps" \
  "$STAGE/usr/share/doc/slidex"

install -m 0755 "$DIST/SlideX" "$STAGE/usr/bin/slidex"
install -m 0644 desktop/slidex/assets/slidex.png "$STAGE/usr/share/icons/hicolor/256x256/apps/slidex.png"
install -m 0644 build/linux/slidex.desktop "$STAGE/usr/share/applications/slidex.desktop"

SIZE_KB="$(du -sk "$STAGE/usr" | cut -f1)"
sed -e "s/@VERSION@/$VERSION/g" -e "s/@ARCH@/$ARCH/g" -e "s/@SIZE_KB@/$SIZE_KB/g" \
  build/linux/control > "$STAGE/DEBIAN/control"
install -m 0755 build/linux/postinst "$STAGE/DEBIAN/postinst"
install -m 0755 build/linux/prerm "$STAGE/DEBIAN/prerm"
sed -e "s/@VERSION@/$VERSION/g" build/linux/copyright > "$STAGE/usr/share/doc/slidex/copyright"

DEB="$DIST/slidex_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$DEB" >/dev/null

echo
echo "==> done"
echo "    binary: $DIST/SlideX"
echo "    package: $DEB"
dpkg-deb --info "$DEB" | sed -n '1,12p'
