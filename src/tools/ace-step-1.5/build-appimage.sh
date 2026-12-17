#!/usr/bin/env bash
#
# build-appimage.sh - Build the acestepmusic AppImage (ACE-Step 1.5, Python/CPU-only).
#
# Default: build the runtime in Docker (appimage/Dockerfile.build) and extract a
# relocatable prefix + source. Weights are taken from ./checkpoints (embedded).
#
#   ./build-appimage.sh
#   ENV_PREFIX=/path SRC_DIR=/path MODELS_DIR=/path ./build-appimage.sh --no-docker
#
# Env overrides: ENV_PREFIX SRC_DIR MODELS_DIR APPIMAGETOOL_URL
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-appimage"
APPDIR="${APPDIR:-$BUILD_DIR/AppDir}"
ACESTEP_COMMIT="${ACESTEP_COMMIT:-ca1e85fe9430179831e6bc6be790c332190a3866}"

ENV_PREFIX="${ENV_PREFIX:-$BUILD_DIR/env/prefix}"
SRC_DIR="${SRC_DIR:-$BUILD_DIR/src}"
MODELS_DIR="${MODELS_DIR:-$ROOT_DIR/checkpoints}"
OUTPUT="$ROOT_DIR/acestepmusic-x86_64.AppImage"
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
  log "building CPU-only runtime environment in Docker"
  cp -f "$ROOT_DIR/../../../build/constraints-common.txt" "$APPIMAGE_SRC/constraints-common.txt"
  docker_build -f "$APPIMAGE_SRC/Dockerfile.build" -t acestepmusic-env \
    --build-arg "ACESTEP_COMMIT=$ACESTEP_COMMIT" "$APPIMAGE_SRC"
  mkdir -p "$BUILD_DIR/env"
  rm -rf "$BUILD_DIR/env/prefix" "$BUILD_DIR/src"
  docker run --rm -v "$BUILD_DIR:/host" acestepmusic-env sh -c \
    "cp -a /opt/prefix /host/env/prefix && cp -a /work/src /host/src && chown -R $(id -u):$(id -g) /host/env /host/src"
  ENV_PREFIX="$BUILD_DIR/env/prefix"
  SRC_DIR="$BUILD_DIR/src"
  log "freeing the temporary build image"
  docker rmi -f acestepmusic-env >/dev/null 2>&1 || true
}

models_complete() {
  local req=(acestep-v15-turbo acestep-v15-base vae Qwen3-Embedding-0.6B acestep-5Hz-lm-0.6B acestep-5Hz-lm-1.7B)
  local name p
  for name in "${req[@]}"; do
    p="$MODELS_DIR/$name"
    if [ -f "$p/model.safetensors" ] || [ -f "$p/diffusion_pytorch_model.safetensors" ] || [ -f "$p/pytorch_model.bin" ]; then
      :
    else
      return 1
    fi
  done
  return 0
}

fetch_models() {
  log "fetching ACE-Step weights into $MODELS_DIR"
  local py="$ENV_PREFIX/bin/python3.12"
  [ -x "$py" ] || die "missing env prefix before fetching weights: $ENV_PREFIX"
  mkdir -p "$MODELS_DIR"
  (
    cd "$SRC_DIR"
    PYTHONPATH="$SRC_DIR:$SRC_DIR/shims" \
    ACESTEP_CHECKPOINTS_DIR="$MODELS_DIR" \
    HF_HOME="${HF_HOME:-$ROOT_DIR/.build-appimage/hf-cache}" \
      "$py" -m acestep.model_downloader
  ) || die "failed to download ACE-Step weights into $MODELS_DIR"
}

check_models() {
  log "weights"
  [ -d "$MODELS_DIR" ] || die "missing models dir: $MODELS_DIR"
  local req=(acestep-v15-turbo acestep-v15-base vae Qwen3-Embedding-0.6B acestep-5Hz-lm-0.6B acestep-5Hz-lm-1.7B)
  local missing=0 name p
  for name in "${req[@]}"; do
    p="$MODELS_DIR/$name"
    if [ -f "$p/model.safetensors" ] || [ -f "$p/diffusion_pytorch_model.safetensors" ] || [ -f "$p/pytorch_model.bin" ]; then
      echo "   ok   $name"
    else
      echo "   MISS $name"; missing=1
    fi
  done
  [ "$missing" -eq 0 ] || die "incomplete models in $MODELS_DIR"
  log "models size: $(du -sh "$MODELS_DIR" | awk '{print $1}')"
}

assemble() {
  log "assembling AppDir"
  local src="$SRC_DIR" prefix="$ENV_PREFIX" models="$MODELS_DIR"
  [ -x "$prefix/bin/python3.12" ] || die "missing env prefix: $prefix"
  [ -d "$src/acestep" ] || die "missing source: $src"
  [ -d "$src/shims/torchaudio" ] || die "missing torchaudio shim in $src/shims"
  [ -d "$models/acestep-v15-turbo" ] || die "missing models: $models"

  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/acestepmusic"

  cp -f "$APPIMAGE_SRC/acestepmusic" "$APPDIR/usr/bin/acestepmusic"
  cp -f "$APPIMAGE_SRC/AppRun" "$APPDIR/AppRun"
  cp -f "$APPIMAGE_SRC/acestepmusic.desktop" "$APPDIR/acestepmusic.desktop"
  cp -f "$APPIMAGE_SRC/acestepmusic.png" "$APPDIR/acestepmusic.png"
  cp -f "$APPIMAGE_SRC/schema.json" "$APPDIR/usr/share/acestepmusic/schema.json"
  rm -rf "$APPDIR/usr/share/acestepmusic/docs"
  cp -a "$APPIMAGE_SRC/docs" "$APPDIR/usr/share/acestepmusic/docs"
  ln -sf acestepmusic.png "$APPDIR/.DirIcon"

  log "python runtime (hardlink/copy)"
  link_or_copy "$prefix" "$APPDIR/usr/share/acestepmusic/python"

  log "application source (ACE-Step + shims + CLI)"
  mkdir -p "$APPDIR/usr/share/acestepmusic/src"
  tar -C "$src" --exclude=.git --exclude=runs --exclude=cache --exclude=__pycache__ --exclude='*.pyc' \
    -cf - . | tar -C "$APPDIR/usr/share/acestepmusic/src" -xf -
  cp -f "$APPIMAGE_SRC/cli_generate.py" "$APPDIR/usr/share/acestepmusic/src/cli_generate.py"
  cp -f "$APPIMAGE_SRC/cli_format.py" "$APPDIR/usr/share/acestepmusic/src/cli_format.py"
  cp -f "$APPIMAGE_SRC/cli_analyze.py" "$APPDIR/usr/share/acestepmusic/src/cli_analyze.py"

  log "model weights (~11 GB)"
  link_or_copy "$models" "$APPDIR/usr/share/acestepmusic/models"

  chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/acestepmusic"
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
  if ! models_complete && [ "${ACESTEP_FETCH_MODELS:-0}" = "1" ]; then
    fetch_models
  fi
  check_models
  assemble
  build_appimage
}
main
