#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

NODE_VERSION="${NODE_VERSION:-24.24.0}"
NODE_URL="${NODE_URL:-https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-x64.tar.xz}"
NODE_SIZE="${NODE_SIZE:-32331820}"
NODE_SHA256="${NODE_SHA256:-e18f625c59096773a08eabc889e41a9b44a265478ca3ad36441b66f8216dde17}"

step "Node.js: system dependencies"
apt_install ca-certificates curl tar xz-utils

step "Node.js $NODE_VERSION (linux-x64)"
ARCHIVE="$CACHE/node-v$NODE_VERSION-linux-x64.tar.xz"
fetch_file "$NODE_URL" "$ARCHIVE" "$NODE_SIZE" "$NODE_SHA256"

WORK="$CACHE/nodejs-extract"
rm -rf "$WORK"
mkdir -p "$WORK" "$TARGET/usr"
tar -xJf "$ARCHIVE" -C "$WORK" --strip-components=1
# Runtime-only layout: node/npm/npx/corepack + LICENSE. Headers (include/),
# man pages and docs are omitted to keep the shared runtime small.
cp -a "$WORK/bin" "$WORK/lib" "$TARGET/usr/"
cp "$WORK/LICENSE" "$TARGET/usr/LICENSE"
rm -rf "$WORK"

[ -x "$TARGET/usr/bin/node" ] || die "node binary missing"
PATH="$TARGET/usr/bin:$PATH" "$TARGET/usr/bin/node" --version >/dev/null
PATH="$TARGET/usr/bin:$PATH" "$TARGET/usr/bin/npm" --version >/dev/null
progress 100 "runtime installed"
