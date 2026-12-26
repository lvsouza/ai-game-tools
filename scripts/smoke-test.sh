#!/usr/bin/env bash
#
# smoke-test.sh - validate the built AppImage and container image.
#
# Usage: scripts/smoke-test.sh <appimage> <image:tag> <expected-version>
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APPIMAGE="${1:?usage: smoke-test.sh <appimage> <image:tag> <expected-version>}"
IMAGE_REF="${2:?usage: smoke-test.sh <appimage> <image:tag> <expected-version>}"
EXPECTED_VERSION="${3:?usage: smoke-test.sh <appimage> <image:tag> <expected-version>}"
PORT="${AIGAMETOOLS_SMOKE_PORT:-17899}"

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/aigametools-smoke-XXXXXX")"
APPIMAGE_BIN="$WORK_DIR/squashfs-root/AppRun"
CLEANUP_APPIMAGE=""

cleanup() {
  if [ -n "$CLEANUP_APPIMAGE" ] && [ -x "$APPIMAGE_BIN" ]; then
    "$APPIMAGE_BIN" unsetup >/dev/null 2>&1 || true
  fi
  rm -rf "$WORK_DIR"
}
trap cleanup EXIT

[ -x "$APPIMAGE" ] || { echo "error: AppImage not executable: $APPIMAGE" >&2; exit 1; }
command -v docker >/dev/null 2>&1 || { echo "error: docker not found" >&2; exit 1; }
if docker ps -a --format '{{.Names}}' | grep -qx 'aigametools'; then
  echo "error: a container named 'aigametools' already exists; stop it (aigametools unsetup) before running smoke tests" >&2
  exit 1
fi

echo "==> AppImage smoke test ($EXPECTED_VERSION)"
(
  cd "$WORK_DIR"
  "$APPIMAGE" --appimage-extract >/dev/null
)
test -x "$APPIMAGE_BIN"
version_output="$("$APPIMAGE_BIN" version)"
case "$version_output" in
  "$EXPECTED_VERSION "*|"$EXPECTED_VERSION") ;;
  *)
    echo "error: AppImage version mismatch: expected '$EXPECTED_VERSION', got '$version_output'" >&2
    exit 1
    ;;
esac
"$APPIMAGE_BIN" help >/dev/null

echo "==> container import smoke test ($IMAGE_REF)"
docker run --rm --entrypoint python3 "$IMAGE_REF" \
  -c "import sys; sys.path.insert(0, '/opt/aigametools/ui'); import server; assert server.APP_VERSION == '$EXPECTED_VERSION', server.APP_VERSION; print('server imports OK', server.APP_VERSION)"

echo "==> CLI + container integration"
export AIGAMETOOLS_DIR="$WORK_DIR/home/.aigametools"
export AIGAMETOOLS_BIN_DIR="$WORK_DIR/home/bin"
export AIGAMETOOLS_SKIP_PATH_UPDATE=1
export APPIMAGE="$APPIMAGE_BIN"
CLEANUP_APPIMAGE=1
"$APPIMAGE_BIN" setup --image "$IMAGE_REF" --port "$PORT"
"$APPIMAGE_BIN" info --json > "$WORK_DIR/info.json"
python3 - "$WORK_DIR/info.json" "$EXPECTED_VERSION" <<'PY'
import json
import sys

data = json.load(open(sys.argv[1], encoding="utf-8"))
expected = sys.argv[2]
assert data.get("mode") == "container", data
assert data.get("version") == expected, (data.get("version"), expected)
assert data.get("commit"), data
print("info: container API OK")
PY
"$APPIMAGE_BIN" deps status >/dev/null
"$APPIMAGE_BIN" jobs list >/dev/null
"$APPIMAGE_BIN" unsetup
CLEANUP_APPIMAGE=""
echo "smoke test OK"
