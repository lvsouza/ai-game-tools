#!/usr/bin/env bash
#
# build-appimage.sh - Stage the meshtools payload (Blender headless + scripts).
#
# The outer build-appimage.sh calls this with APPDIR + SKIP_APPIMAGE=1. The
# Blender runtime comes from Docker (appimage/Dockerfile.build) unless
# MESHTOOLS_BLENDER_SRC points to an extracted Blender directory.
#
# Env:
#   APPDIR                 staging directory (default: .build-appimage/AppDir)
#   SKIP_APPIMAGE          skip creating a standalone AppImage (outer build)
#   MESHTOOLS_BLENDER_SRC  reuse an extracted Blender dir
#   BLENDER_VERSION        default 4.5.9
#   BLENDER_SHA256         default pinned to the 4.5.9 Linux x64 tarball
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-appimage"
APPDIR="${APPDIR:-$BUILD_DIR/AppDir}"
BLENDER_VERSION="${BLENDER_VERSION:-4.5.9}"
BLENDER_SHA256="${BLENDER_SHA256:-dcdc3eca6c9825bb35a8033b689c053f3cb5a9b0cd2a61b2eac2a49436b4ad3d}"
RUNTIME_DIR="${MESHTOOLS_BLENDER_SRC:-$BUILD_DIR/blender-$BLENDER_VERSION}"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

docker_build() {
  local -a limit_args=()
  local cpu_limit="${AIGAMETOOLS_DOCKER_CPU_LIMIT:-${AIGAMETOOLS_CPU_LIMIT:-}}"
  case "$cpu_limit" in ''|*[!0-9]*) cpu_limit="" ;; esac
  if [ -n "$cpu_limit" ] && [ "$cpu_limit" -gt 0 ]; then
    limit_args=(
      --resource cpu-period=100000
      --resource "cpu-quota=$((cpu_limit * 100000))"
      --resource cpu-shares=128
    )
  fi
  docker build "${limit_args[@]}" "$@"
}

fetch_runtime_docker() {
  log "building Blender runtime in Docker ($BLENDER_VERSION)"
  docker_build -f "$APPIMAGE_SRC/Dockerfile.build" -t meshtools-env \
    --build-arg "BLENDER_VERSION=$BLENDER_VERSION" \
    --build-arg "BLENDER_SHA256=$BLENDER_SHA256" "$APPIMAGE_SRC"
  mkdir -p "$BUILD_DIR"
  rm -rf "$RUNTIME_DIR"
  docker run --rm -v "$BUILD_DIR:/host" meshtools-env sh -c \
    "cp -a /payload/blender /host/blender-$BLENDER_VERSION && chown -R $(id -u):$(id -g) /host/blender-$BLENDER_VERSION"
}

ensure_runtime() {
  if [ -x "$RUNTIME_DIR/blender" ]; then
    log "reusing Blender runtime: $RUNTIME_DIR"
    return 0
  fi
  fetch_runtime_docker
  [ -x "$RUNTIME_DIR/blender" ] || die "Blender runtime missing after build: $RUNTIME_DIR"
}

assemble() {
  log "assembling $APPDIR"
  rm -rf "$APPDIR/usr/share/meshtools"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/meshtools"

  install -m 755 "$APPIMAGE_SRC/meshtools" "$APPDIR/usr/bin/meshtools"
  install -m 644 "$APPIMAGE_SRC/schema.json" "$APPDIR/usr/share/meshtools/schema.json"
  rm -rf "$APPDIR/usr/share/meshtools/scripts" "$APPDIR/usr/share/meshtools/docs"
  cp -a "$APPIMAGE_SRC/scripts" "$APPDIR/usr/share/meshtools/scripts"
  cp -a "$APPIMAGE_SRC/docs" "$APPDIR/usr/share/meshtools/docs"
  if [ -d "$ROOT_DIR/../../ui/web/public/rig-presets" ]; then
    cp -a "$ROOT_DIR/../../ui/web/public/rig-presets" "$APPDIR/usr/share/meshtools/rig-presets"
  fi
  find "$APPDIR/usr/share/meshtools/scripts" -name '__pycache__' -type d -prune -exec rm -rf {} +

  log "Blender runtime"
  if [ "${MESHTOOLS_LINK_RUNTIME:-1}" = "1" ]; then
    cp -al "$RUNTIME_DIR" "$APPDIR/usr/share/meshtools/blender" 2>/dev/null \
      || cp -a "$RUNTIME_DIR" "$APPDIR/usr/share/meshtools/blender"
  else
    cp -a "$RUNTIME_DIR" "$APPDIR/usr/share/meshtools/blender"
  fi

  log "payload size: $(du -sh "$APPDIR/usr/share/meshtools" | awk '{print $1}')"
}

main() {
  ensure_runtime
  assemble
  if [ "${SKIP_APPIMAGE:-0}" = "1" ]; then
    log "skipping AppImage (SKIP_APPIMAGE=1)"
    return 0
  fi
  log "done (standalone AppImage packaging is handled by the unified build)"
}
main
