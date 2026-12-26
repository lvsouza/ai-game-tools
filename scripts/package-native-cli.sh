#!/usr/bin/env bash
#
# package-native-cli.sh - build and package the universal macOS CLI installer.
#
# Usage: scripts/package-native-cli.sh [universal-apple-darwin]
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:-universal-apple-darwin}"
if [ "$TARGET" != "universal-apple-darwin" ]; then
  echo "error: unsupported Unix target: $TARGET (expected universal-apple-darwin)" >&2
  exit 2
fi
cd "$ROOT_DIR"

VERSION="$(tr -d '[:space:]' < VERSION)"
STAGE="$ROOT_DIR/.build-aigametools/native-cli-macos-universal"
DIST="$ROOT_DIR/dist"
BIN_NAME="aigametools-${VERSION}-macos-universal"
PKG_NAME="aigametools-${VERSION}-macos-universal.pkg"
PKG_PATH="$DIST/$PKG_NAME"
PKG_ROOT="$STAGE/pkg-root"
EXPANDED="$STAGE/pkg-expanded"

for cmd in cargo pkgbuild pkgutil; do
  command -v "$cmd" >/dev/null 2>&1 || {
    echo "error: required command not found: $cmd" >&2
    exit 2
  }
done

mkdir -p "$DIST"
rm -rf "$STAGE"
mkdir -p "$STAGE"
rm -f \
  "$DIST/$BIN_NAME" \
  "$DIST/$BIN_NAME.sha256" \
  "$PKG_PATH" \
  "$PKG_PATH.sha256"

sha256_file() {
  local file="$1"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$file"
  else
    shasum -a 256 "$file"
  fi
}

cargo build --release --manifest-path src/cli/Cargo.toml --target x86_64-apple-darwin
cargo build --release --manifest-path src/cli/Cargo.toml --target aarch64-apple-darwin
lipo -create \
  src/cli/target/x86_64-apple-darwin/release/aigametools \
  src/cli/target/aarch64-apple-darwin/release/aigametools \
  -output "$STAGE/$BIN_NAME"
lipo -info "$STAGE/$BIN_NAME"

chmod +x "$STAGE/$BIN_NAME"
"$STAGE/$BIN_NAME" version
"$STAGE/$BIN_NAME" help >/dev/null

mkdir -p "$PKG_ROOT/usr/local/bin" "$PKG_ROOT/etc/paths.d"
install -m 755 "$STAGE/$BIN_NAME" "$PKG_ROOT/usr/local/bin/aigametools"
printf '%s\n' '/usr/local/bin' > "$PKG_ROOT/etc/paths.d/aigametools"
chmod 644 "$PKG_ROOT/etc/paths.d/aigametools"

pkgbuild \
  --root "$PKG_ROOT" \
  --identifier "com.lvsouza.aigametools" \
  --version "$VERSION" \
  --install-location "/" \
  --ownership recommended \
  "$PKG_PATH"

PAYLOAD_FILES="$(pkgutil --payload-files "$PKG_PATH")"
for required in usr/local/bin/aigametools etc/paths.d/aigametools; do
  if ! printf '%s\n' "$PAYLOAD_FILES" | grep -Eq "(^|/)${required}$"; then
    echo "error: .pkg payload is missing /$required" >&2
    exit 1
  fi
done

rm -rf "$EXPANDED"
pkgutil --expand-full "$PKG_PATH" "$EXPANDED"
PKG_BIN="$(find "$EXPANDED" -type f -path '*/usr/local/bin/aigametools' -print -quit)"
if [ -z "$PKG_BIN" ]; then
  echo "error: could not find /usr/local/bin/aigametools in expanded .pkg payload" >&2
  exit 1
fi
[ -x "$PKG_BIN" ] || {
  echo "error: packaged aigametools is not executable: $PKG_BIN" >&2
  exit 1
}
REPORTED_VERSION="$("$PKG_BIN" version | awk '{print $1}')"
if [ "$REPORTED_VERSION" != "$VERSION" ]; then
  echo "error: packaged CLI version mismatch: expected $VERSION, got $REPORTED_VERSION" >&2
  exit 1
fi
"$PKG_BIN" help >/dev/null

(
  cd "$DIST"
  HASH_LINE="$(sha256_file "$PKG_NAME")"
  DIGEST="${HASH_LINE%% *}"
  printf '%s  %s\n' "$DIGEST" "$PKG_NAME" > "$PKG_NAME.sha256"
)
ls -lh "$PKG_PATH" "$PKG_PATH.sha256"
