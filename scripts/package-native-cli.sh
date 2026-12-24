#!/usr/bin/env bash
#
# package-native-cli.sh - build and package a native CLI archive (Unix hosts).
#
# Usage: scripts/package-native-cli.sh <target>
#   x86_64-unknown-linux-musl
#   universal-apple-darwin   (x86_64 + aarch64 combined with lipo)
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TARGET="${1:?usage: package-native-cli.sh <target>}"
cd "$ROOT_DIR"

VERSION="$(tr -d '[:space:]' < VERSION)"
STAGE="$ROOT_DIR/.build-aigametools/native-cli-$TARGET"
mkdir -p "$ROOT_DIR/dist"
rm -rf "$STAGE"
mkdir -p "$STAGE"

sha256_file() {
  local file="$1"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$file"
  else
    shasum -a 256 "$file"
  fi
}

if [ "$TARGET" = "universal-apple-darwin" ]; then
  cargo build --release --manifest-path src/cli/Cargo.toml --target x86_64-apple-darwin
  cargo build --release --manifest-path src/cli/Cargo.toml --target aarch64-apple-darwin
  lipo -create \
    src/cli/target/x86_64-apple-darwin/release/aigametools \
    src/cli/target/aarch64-apple-darwin/release/aigametools \
    -output "$STAGE/aigametools"
  lipo -info "$STAGE/aigametools"
  NAME="aigametools-${VERSION}-macos-universal"
else
  cargo build --release --manifest-path src/cli/Cargo.toml --target "$TARGET"
  cp "src/cli/target/$TARGET/release/aigametools" "$STAGE/aigametools"
  NAME="aigametools-${VERSION}-${TARGET}"
fi

chmod +x "$STAGE/aigametools"
cp LICENSE "$STAGE/LICENSE"
"$STAGE/aigametools" version
"$STAGE/aigametools" help >/dev/null

ARCHIVE="dist/${NAME}.tar.gz"
tar -czf "$ARCHIVE" -C "$STAGE" aigametools LICENSE
(
  cd dist
  sha256_file "${NAME}.tar.gz" > "${NAME}.tar.gz.sha256"
)
ls -lh dist
