#!/usr/bin/env bash
#
# build-appimage.sh - Build the SkinTokensRig AppImage (TokenRig, Python/ROCm).
#
# Two ways to obtain the runtime environment:
#   * default: build it in Docker (appimage/Dockerfile.build -> .build-appimage/env)
#   * --no-docker: reuse ENV_PREFIX / SRC_DIR if set
#
# Weights are taken from SOURCE_MODELS (default <project>/data) or fetched by
# appimage/fetch-models.sh from Hugging Face.
#
# Env overrides:
#   GPU_ARCH  SKINTOKENS_COMMIT  ENV_PREFIX  SRC_DIR  SOURCE_MODELS
#   OUTPUT  APPIMAGETOOL_URL
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-appimage"
APPDIR="${APPDIR:-$BUILD_DIR/AppDir}"
GPU_ARCH="${GPU_ARCH:-gfx1102}"
SKINTOKENS_COMMIT="${SKINTOKENS_COMMIT:-273b691d35989d71cd17ff2895fdc735097b92d1}"

ENV_PREFIX="${ENV_PREFIX:-$BUILD_DIR/env/prefix}"
SRC_DIR="${SRC_DIR:-$BUILD_DIR/src}"
SOURCE_MODELS="${SOURCE_MODELS:-$ROOT_DIR/data}"
OUTPUT="${OUTPUT:-$ROOT_DIR/SkinTokensRig-x86_64.AppImage}"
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
  docker_build -f "$APPIMAGE_SRC/Dockerfile.build" -t skintokensrig-env \
    --build-arg "GPU_ARCH=$GPU_ARCH" --build-arg "SKINTOKENS_COMMIT=$SKINTOKENS_COMMIT" "$APPIMAGE_SRC"
  mkdir -p "$BUILD_DIR/env"
  rm -rf "$BUILD_DIR/env/prefix" "$BUILD_DIR/src-docker"
  docker run --rm -v "$BUILD_DIR:/host" skintokensrig-env sh -c \
    "cp -a /opt/prefix /host/env/prefix && cp -a /work/src /host/src-docker && chown -R $(id -u):$(id -g) /host/env /host/src-docker"
  ENV_PREFIX="$BUILD_DIR/env/prefix"
  SRC_DIR="$BUILD_DIR/src-docker"
}

fetch_models() {
  log "weights"
  if SRC="$SRC_DIR" PREFIX="$ENV_PREFIX" SOURCE_MODELS="$SOURCE_MODELS" \
       bash "$APPIMAGE_SRC/fetch-models.sh"; then
    :
  else
    die "weights not ready (see appimage/fetch-models.sh)"
  fi
}

assemble() {
  log "assembling AppDir"
  local src="$SRC_DIR" prefix="$ENV_PREFIX"
  [ -x "$prefix/bin/python3.11" ] || die "missing env prefix: $prefix (run without --no-docker or set ENV_PREFIX)"
  [ -d "$src" ] || die "missing source: $src"
  [ -s "$src/experiments/articulation_xl_quantization_256_token_4/grpo_1400.ckpt" ] || die "missing tokenrig checkpoint in $src"

  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/skintokensrig"

  cp -f "$APPIMAGE_SRC/skintokensrig" "$APPDIR/usr/bin/skintokensrig"
  cp -f "$APPIMAGE_SRC/AppRun" "$APPDIR/AppRun"
  cp -f "$APPIMAGE_SRC/skintokensrig.desktop" "$APPDIR/skintokensrig.desktop"
  cp -f "$APPIMAGE_SRC/skintokensrig.png" "$APPDIR/skintokensrig.png"
  cp -f "$APPIMAGE_SRC/schema.json" "$APPDIR/usr/share/skintokensrig/schema.json"
  rm -rf "$APPDIR/usr/share/skintokensrig/docs"
  cp -a "$APPIMAGE_SRC/docs" "$APPDIR/usr/share/skintokensrig/docs"
  ln -sf skintokensrig.png "$APPDIR/.DirIcon"

  log "python runtime (hardlink/copy)"
  link_or_copy "$prefix" "$APPDIR/usr/share/skintokensrig/python"

  log "application source + weights"
  mkdir -p "$APPDIR/usr/share/skintokensrig/src"
  tar -C "$src" --exclude=.git --exclude=runs --exclude=cache --exclude=__pycache__ --exclude='*.pyc' --exclude=tmp_gradio --exclude=tmp_ckpt \
    -cf - . | tar -C "$APPDIR/usr/share/skintokensrig/src" -xf -

  chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/skintokensrig"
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
