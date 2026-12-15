#!/usr/bin/env bash
# Generate the self-signed Android release keystore used by build/build_apk.sh.
#
#   ./build/make_keystore.sh                 # new keystore + keystore.properties
#   ./build/make_keystore.sh --force         # replace existing (invalidates updates)
#
# The keystore and its password are development/release signing material:
#   android/release.jks        (git-ignored, back it up!)
#   android/keystore.properties(git-ignored)
#
# For CI, copy the two values into repository secrets (see README):
#   ANDROID_KEYSTORE_BASE64, ANDROID_STORE_PASSWORD,
#   ANDROID_KEY_ALIAS, ANDROID_KEY_PASSWORD
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

FORCE=0
[ "${1:-}" = "--force" ] && FORCE=1

KEYSTORE="android/release.jks"
PROPS="android/keystore.properties"
ALIAS="slidex"

if [ -f "$KEYSTORE" ] && [ "$FORCE" -ne 1 ]; then
  echo "Refusing to overwrite $KEYSTORE (use --force to replace it)." >&2
  exit 1
fi

if ! command -v keytool >/dev/null 2>&1; then
  if [ -n "${JAVA_HOME:-}" ] && [ -x "$JAVA_HOME/bin/keytool" ]; then
    PATH="$JAVA_HOME/bin:$PATH"
  else
    echo "keytool not found - install a JDK 17 or set JAVA_HOME." >&2
    exit 1
  fi
fi

STORE_PASSWORD="$(python3 -c 'import secrets,string; print("".join(secrets.choice(string.ascii_letters+string.digits) for _ in range(32)))')"
KEY_PASSWORD="$STORE_PASSWORD"

rm -f "$KEYSTORE" "$PROPS"
keytool -genkeypair \
  -keystore "$KEYSTORE" \
  -alias "$ALIAS" \
  -keyalg RSA \
  -keysize 4096 \
  -validity 10000 \
  -storepass "$STORE_PASSWORD" \
  -keypass "$KEY_PASSWORD" \
  -dname "CN=SlideX, OU=Mobile, O=SlideX, L=Local, ST=Local, C=US" \
  -noprompt >/dev/null

cat > "$PROPS" <<EOF
storeFile=release.jks
storePassword=$STORE_PASSWORD
keyAlias=$ALIAS
keyPassword=$KEY_PASSWORD
EOF
chmod 600 "$KEYSTORE" "$PROPS"

echo "==> wrote $KEYSTORE and $PROPS (mode 600, both git-ignored)"
keytool -list -v -keystore "$KEYSTORE" -alias "$ALIAS" -storepass "$STORE_PASSWORD" |
  grep -E "Alias name|Valid from|SHA256:" | sed 's/^/    /'
echo
echo "Back up $KEYSTORE and $PROPS - without them you cannot ship updates to the same app id."
