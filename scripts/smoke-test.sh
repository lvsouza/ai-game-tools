#!/usr/bin/env bash
#
# smoke-test.sh - validate the built AppImage, .deb and container image.
#
# Usage: scripts/smoke-test.sh <appimage> <image:tag> <expected-version> [deb]
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APPIMAGE="${1:?usage: smoke-test.sh <appimage> <image:tag> <expected-version> [deb]}"
IMAGE_REF="${2:?usage: smoke-test.sh <appimage> <image:tag> <expected-version> [deb]}"
EXPECTED_VERSION="${3:?usage: smoke-test.sh <appimage> <image:tag> <expected-version> [deb]}"
DEB="${4:-}"
PORT="${AIGAMETOOLS_SMOKE_PORT:-17899}"

if [ -e "$APPIMAGE" ]; then
  APPIMAGE="$(cd "$(dirname "$APPIMAGE")" && pwd)/$(basename "$APPIMAGE")"
fi
if [ -n "$DEB" ] && [ -f "$DEB" ]; then
  DEB="$(cd "$(dirname "$DEB")" && pwd)/$(basename "$DEB")"
fi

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

if [ -n "$DEB" ]; then
  [ -f "$DEB" ] || { echo "error: .deb package not found: $DEB" >&2; exit 1; }
  echo "==> .deb package smoke test ($EXPECTED_VERSION)"
  DEB_ROOT="$WORK_DIR/deb-root"
  mkdir -p "$DEB_ROOT"
  if command -v dpkg-deb >/dev/null 2>&1; then
    [ "$(dpkg-deb -f "$DEB" Package)" = "aigametools" ] || {
      echo "error: unexpected .deb package name" >&2
      exit 1
    }
    [ "$(dpkg-deb -f "$DEB" Architecture)" = "amd64" ] || {
      echo "error: unexpected .deb architecture" >&2
      exit 1
    }
    dpkg-deb --extract "$DEB" "$DEB_ROOT"
  else
    command -v ar >/dev/null 2>&1 || { echo "error: dpkg-deb or ar is required to inspect $DEB" >&2; exit 1; }
    (
      cd "$DEB_ROOT"
      ar x "$DEB" data.tar.gz
      tar -xzf data.tar.gz
      rm -f data.tar.gz
    )
  fi
  DEB_BIN="$DEB_ROOT/usr/bin/aigametools"
  test -x "$DEB_BIN" || { echo "error: .deb is missing /usr/bin/aigametools" >&2; exit 1; }
  test -f "$DEB_ROOT/usr/share/applications/aigametools.desktop" || {
    echo "error: .deb is missing the desktop entry" >&2
    exit 1
  }
  test -f "$DEB_ROOT/usr/share/icons/hicolor/512x512/apps/aigametools.png" || {
    echo "error: .deb is missing the application icon" >&2
    exit 1
  }
  deb_version_output="$("$DEB_BIN" version)"
  case "$deb_version_output" in
    "$EXPECTED_VERSION "*|"$EXPECTED_VERSION") ;;
    *)
      echo "error: .deb version mismatch: expected '$EXPECTED_VERSION', got '$deb_version_output'" >&2
      exit 1
      ;;
  esac
  "$DEB_BIN" help >/dev/null
fi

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
