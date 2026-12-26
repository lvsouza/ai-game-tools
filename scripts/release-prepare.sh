#!/usr/bin/env bash
#
# release-prepare.sh - sync the version, build and validate release artifacts.
#
# Called by @semantic-release/exec with the next release version as $1.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="${1:?usage: release-prepare.sh <version>}"
IMAGE="${IMAGE:-ghcr.io/lvsouza/ai-game-tools}"
REVISION="${GITHUB_SHA:-$(git -C "$ROOT_DIR" rev-parse HEAD 2>/dev/null || echo unknown)}"

cd "$ROOT_DIR"

echo "==> release $VERSION (${REVISION:0:12})"
python3 "$ROOT_DIR/scripts/set-version.py" "$VERSION"

if [ ! -f "$ROOT_DIR/src/ui/dist/index.html" ]; then
  echo "error: src/ui/dist not found; build the frontend first" >&2
  exit 2
fi

./build-appimage.sh
python3 "$ROOT_DIR/scripts/package-deb.py"
./build-container.sh \
  --tag "${IMAGE}:${VERSION}" \
  --version "$VERSION" \
  --revision "$REVISION"
appimage="$ROOT_DIR/dist/aigametools-${VERSION}-linux-x86_64.appimage"
deb="$ROOT_DIR/dist/aigametools-${VERSION}-linux-x86_64.deb"
(cd "$ROOT_DIR/dist" && sha256sum -c \
  "aigametools-${VERSION}-linux-x86_64.appimage.sha256" \
  "aigametools-${VERSION}-linux-x86_64.deb.sha256")
bash "$ROOT_DIR/scripts/smoke-test.sh" \
  "$appimage" \
  "${IMAGE}:${VERSION}" \
  "$VERSION" \
  "$deb"
