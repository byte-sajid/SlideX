#!/usr/bin/env bash
# Build the signed release APK and verify it.
#
#   ./build/build_apk.sh
#
# Without android/keystore.properties the build still succeeds but is signed
# with the debug key (fine for sideloading, not for updates/Play). Create a
# proper key once with ./build/make_keystore.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/android"

# AGP 8.5 needs a full JDK 17 (jlink included); a JRE 21 without jlink fails.
pick_jdk() {
  local candidate
  for candidate in "${JAVA_HOME:-}" \
                   "$HOME/.jdks/jdk-17.0.21.1+2" \
                   "$HOME"/.jdks/jdk-17* \
                   /usr/lib/jvm/java-17-*; do
    [ -n "$candidate" ] && [ -x "$candidate/bin/jlink" ] && { echo "$candidate"; return 0; }
  done
  return 1
}

if ! JAVA_HOME="$(pick_jdk)"; then
  echo "No JDK 17 with jlink found - install one or set JAVA_HOME to a full JDK 17." >&2
  exit 1
fi
export JAVA_HOME
echo "==> JAVA_HOME=$JAVA_HOME"

VERSION="$(python3 - <<'PY'
import re, pathlib
text = pathlib.Path("../desktop/slidex/__init__.py").read_text()
print(re.search(r'__version__ = "([^"]+)"', text).group(1))
PY
)"

if [ -f keystore.properties ]; then
  echo "==> signing with android/keystore.properties"
else
  echo "!! No android/keystore.properties - the release APK will be debug-signed."
  echo "   Run ./build/make_keystore.sh once to create a release key."
fi

./gradlew --console=plain -q :app:testDebugUnitTest :app:assembleRelease

APK="app/build/outputs/apk/release/app-release.apk"
if [ ! -f "$APK" ]; then
  echo "missing $APK" >&2
  exit 1
fi

SDK_DIRS=()
[ -n "${ANDROID_HOME:-}" ] && SDK_DIRS+=("$ANDROID_HOME")
[ -n "${ANDROID_SDK_ROOT:-}" ] && SDK_DIRS+=("$ANDROID_SDK_ROOT")
SDK_DIRS+=("$HOME/Android/Sdk")
APKSIGNER=""
for sdk in "${SDK_DIRS[@]}"; do
  [ -d "$sdk" ] || continue
  found="$(find "$sdk" -path '*build-tools*' -name apksigner -type f 2>/dev/null | sort -V | tail -1 || true)"
  [ -n "$found" ] && APKSIGNER="$found" && break
done
if [ -n "$APKSIGNER" ]; then
  echo "==> apksigner verify"
  "$APKSIGNER" verify --print-certs "$APK" | sed -n '1,8p'
else
  echo "!! apksigner not found - skipping signature verification"
fi

install -d "$ROOT/dist"
OUT="$ROOT/dist/SlideX-$VERSION.apk"
cp "$APK" "$OUT"
echo
echo "==> done"
ls -lh "$OUT" | awk '{print "    APK: "$9" ("$5")"}'
