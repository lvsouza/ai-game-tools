#!/usr/bin/env bash
#
# build-appimage.sh - Build the Trellis2Model AppImage (TRELLIS.2, Python/ROCm).
#
# Two ways to obtain the runtime environment:
#   * default: build it in Docker (appimage/Dockerfile.build -> .build-appimage/env)
#   * --no-docker: reuse ENV_PREFIX / SRC_DIR / TP are taken from env if set
#
# Weights are taken from MODELS_HF (a HF cache "hub" parent, i.e. contains hub/)
# or fetched by appimage/fetch-models.sh from SOURCE_HF.
#
# Env overrides:
#   GPU_ARCH (gfx1102)  ENV_PREFIX  SRC_DIR  MODELS_HF  SOURCE_HF
#   APPIMAGETOOL_URL
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-appimage"
APPDIR="${APPDIR:-$BUILD_DIR/AppDir}"
GPU_ARCH="${GPU_ARCH:-gfx1102}"
TRELLIS_COMMIT="${TRELLIS_COMMIT:-577fb7c8f57be2202d149188059ed5f76610f1a9}"

ENV_PREFIX="${ENV_PREFIX:-$BUILD_DIR/env/prefix}"
SRC_DIR="${SRC_DIR:-$BUILD_DIR/src}"
MODELS_HF="${MODELS_HF:-$BUILD_DIR/models/hf}"
SOURCE_HF="${SOURCE_HF:-$ROOT_DIR/data/huggingface}"
OUTPUT="$ROOT_DIR/Trellis2Model-x86_64.AppImage"
APPIMAGETOOL_URL="${APPIMAGETOOL_URL:-https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage}"
APPIMAGETOOL="$BUILD_DIR/appimagetool-x86_64.AppImage"

NO_DOCKER=0
for a in "$@"; do case "$a" in --no-docker) NO_DOCKER=1 ;; *) echo "unknown arg: $a" >&2; exit 2 ;; esac; done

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
link_or_copy() { cp -al "$1" "$2" 2>/dev/null || cp -a --no-preserve=ownership "$1" "$2"; }

build_env_docker() {
  log "building runtime environment in Docker (GPU_ARCH=$GPU_ARCH)"
  cp -f "$ROOT_DIR/../../../build/constraints-common.txt" "$APPIMAGE_SRC/constraints-common.txt"
  docker_build -f "$APPIMAGE_SRC/Dockerfile.build" -t trellis2model-env \
    --build-arg "GPU_ARCH=$GPU_ARCH" \
    --build-arg "TRELLIS_COMMIT=$TRELLIS_COMMIT" \
    --build-arg "MAX_JOBS=${MAX_JOBS:-8}" "$APPIMAGE_SRC"
  mkdir -p "$BUILD_DIR/env"
  rm -rf "$BUILD_DIR/env/prefix" "$BUILD_DIR/src-docker"
  docker run --rm -v "$BUILD_DIR:/host" trellis2model-env sh -c \
    "cp -a /opt/prefix /host/env/prefix && cp -a /work/src /host/src-docker && chown -R $(id -u):$(id -g) /host/env /host/src-docker"
  ENV_PREFIX="$BUILD_DIR/env/prefix"
  SRC_DIR="$BUILD_DIR/src-docker"
}

fetch_models() {
  log "weights"
  if SOURCE_HF="$SOURCE_HF" MODELS_HF="$MODELS_HF" PREFIX="$ENV_PREFIX" SRC="$SRC_DIR" \
       bash "$APPIMAGE_SRC/fetch-models.sh"; then
    :
  else
    die "weights not ready (see appimage/fetch-models.sh)"
  fi
}

assemble() {
  log "assembling AppDir"
  local src="$SRC_DIR" prefix="$ENV_PREFIX" models="$MODELS_HF"
  [ -x "$prefix/bin/python3.12" ] || die "missing env prefix: $prefix (run without --no-docker or set ENV_PREFIX)"
  [ -d "$src" ] || die "missing source: $src"
  [ -d "$models/hub" ] || die "missing models: $models/hub"

  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/trellis2model"

  cp -f "$APPIMAGE_SRC/trellis2model" "$APPDIR/usr/bin/trellis2model"
  cp -f "$APPIMAGE_SRC/AppRun" "$APPDIR/AppRun"
  cp -f "$APPIMAGE_SRC/trellis2model.desktop" "$APPDIR/trellis2model.desktop"
  cp -f "$APPIMAGE_SRC/trellis2model.png" "$APPDIR/trellis2model.png"
  cp -f "$APPIMAGE_SRC/schema.json" "$APPDIR/usr/share/trellis2model/schema.json"
  rm -rf "$APPDIR/usr/share/trellis2model/docs"
  cp -a "$APPIMAGE_SRC/docs" "$APPDIR/usr/share/trellis2model/docs"
  ln -sf trellis2model.png "$APPDIR/.DirIcon"

  log "python runtime (hardlink/copy)"
  link_or_copy "$prefix" "$APPDIR/usr/share/trellis2model/python"

  log "application source (TRELLIS.2 fork + patched third_party)"
  mkdir -p "$APPDIR/usr/share/trellis2model/src"
  tar -C "$src" --exclude=.git --exclude=runs --exclude=cache --exclude=__pycache__ --exclude='*.pyc' \
    -cf - . | tar -C "$APPDIR/usr/share/trellis2model/src" -xf -

  log "model weights (~17 GB)"
  mkdir -p "$APPDIR/usr/share/trellis2model/models"
  link_or_copy "$models" "$APPDIR/usr/share/trellis2model/models/hf"
  # DINOv3 is not redistributed: the wrapper downloads it from Meta's official
  # gated repository on first use.
  rm -rf "$APPDIR/usr/share/trellis2model/models/hf/hub/models--facebook--dinov3-vitl16-pretrain-lvd1689m"

  chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/trellis2model"
  log "AppDir size: $(du -sh "$APPDIR" | awk '{print $1}')"
}

build_appimage() {
  if [ "${SKIP_APPIMAGE:-0}" = "1" ]; then
    log "skipping AppImage (SKIP_APPIMAGE=1)"
    return 0
  fi
  log "appimagetool"
  mkdir -p "$BUILD_DIR"
  if [ ! -x "$APPIMAGETOOL" ]; then
    curl -fL --retry 5 --retry-delay 3 -o "$APPIMAGETOOL.part" "$APPIMAGETOOL_URL"
    mv "$APPIMAGETOOL.part" "$APPIMAGETOOL"; chmod +x "$APPIMAGETOOL"
  fi
  log "building $OUTPUT"
  rm -f "$OUTPUT"
  ARCH=x86_64 "$APPIMAGETOOL" --appimage-extract-and-run --no-appstream "$APPDIR" "$OUTPUT"
  chmod +x "$OUTPUT"
  printf 'done: %s (%s)\n' "$OUTPUT" "$(du -h "$OUTPUT" | awk '{print $1}')"
}

main() {
  if [ "$NO_DOCKER" -eq 0 ]; then build_env_docker; fi
  fetch_models
  assemble
  build_appimage
}
main
