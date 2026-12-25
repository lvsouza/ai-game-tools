#!/usr/bin/env bash
#
# package-native-cli.sh - build and package the universal macOS CLI executable.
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
NAME="aigametools-${VERSION}-macos-universal"
mkdir -p "$DIST"
rm -rf "$STAGE"
mkdir -p "$STAGE"
rm -f "$DIST/$NAME" "$DIST/$NAME.sha256"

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
  -output "$STAGE/$NAME"
lipo -info "$STAGE/$NAME"

chmod +x "$STAGE/$NAME"
"$STAGE/$NAME" version
"$STAGE/$NAME" help >/dev/null

cp "$STAGE/$NAME" "$DIST/$NAME"
(
  cd "$DIST"
  sha256_file "$NAME" > "$NAME.sha256"
)
ls -lh "$DIST/$NAME" "$DIST/$NAME.sha256"
