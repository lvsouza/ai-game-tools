#!/usr/bin/env bash
#
# build-appimage.sh - Build the mosssfx AppImage (MOSS-SoundEffect v2.0, ROCm gfx1102).
#
#   ./build-appimage.sh            # build runtime in Docker -> prefix
#   ./build-appimage.sh --no-docker
#
# Env overrides:
#   GPU_ARCH (gfx1102)  ENV_PREFIX  SRC_DIR  MODELS_OUT  SOURCE_HF  APPIMAGETOOL_URL
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-appimage"
APPDIR="${APPDIR:-$BUILD_DIR/AppDir}"
GPU_ARCH="${GPU_ARCH:-gfx1102}"
MOSS_COMMIT="${MOSS_COMMIT:-6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0}"

ENV_PREFIX="${ENV_PREFIX:-$BUILD_DIR/env/prefix}"
SRC_DIR="${SRC_DIR:-$BUILD_DIR/src}"
MODELS_OUT="${MODELS_OUT:-$BUILD_DIR/models}"
SOURCE_HF="${SOURCE_HF:-$ROOT_DIR/data/huggingface}"
OUTPUT="$ROOT_DIR/MossSFX-x86_64.AppImage"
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
  log "building runtime in Docker (GPU_ARCH=$GPU_ARCH)"
  docker_build -f "$APPIMAGE_SRC/Dockerfile.build" -t mosssfx-env \
    --build-arg "GPU_ARCH=$GPU_ARCH" --build-arg "MOSS_COMMIT=$MOSS_COMMIT" "$ROOT_DIR"
  mkdir -p "$BUILD_DIR/env"
  rm -rf "$BUILD_DIR/env/prefix" "$BUILD_DIR/src"
  docker run --rm -v "$BUILD_DIR:/host" mosssfx-env sh -c \
    "cp -a /opt/prefix /host/env/prefix && cp -a /work/src /host/src && chown -R $(id -u):$(id -g) /host/env /host/src"
  ENV_PREFIX="$BUILD_DIR/env/prefix"
  SRC_DIR="$BUILD_DIR/src"
}

fetch_models() {
  log "weights"
  SOURCE_HF="$SOURCE_HF" MODELS_OUT="$MODELS_OUT" PREFIX="$ENV_PREFIX" \
    bash "$APPIMAGE_SRC/fetch-models.sh"
}

make_icon() {
  local out="$1"
  "$ENV_PREFIX/bin/python3.12" - "$out" <<'PY'
import sys
from PIL import Image, ImageDraw

size = 512
img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle([8, 8, size - 8, size - 8], radius=96, fill=(17, 24, 39, 255))
# speaker
d.rounded_rectangle([110, 196, 190, 316], radius=18, fill=(226, 232, 240, 255))
d.polygon([(190, 216), (270, 150), (270, 362), (190, 296)], fill=(226, 232, 240, 255))
# sound waves
for i, r in enumerate((70, 120, 170)):
    w = 26
    box = [270 - r + 60, 256 - r, 270 + r + 60, 256 + r]
    d.arc(box, start=300, end=60, fill=(45, 212, 191, 255), width=w)
img.save(sys.argv[1])
PY
}

assemble() {
  log "assembling AppDir"
  local prefix="$ENV_PREFIX" src="$SRC_DIR" models="$MODELS_OUT"
  [ -x "$prefix/bin/python3.12" ] || die "missing env prefix: $prefix (run without --no-docker or set ENV_PREFIX)"
  [ -d "$src" ] || die "missing source: $src"
  [ -f "$models/MOSS-SoundEffect-v2.0/model_index.json" ] || die "missing models: $models/MOSS-SoundEffect-v2.0"

  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/mosssfx"

  cp -f "$APPIMAGE_SRC/mosssfx" "$APPDIR/usr/bin/mosssfx"
  cp -f "$APPIMAGE_SRC/AppRun" "$APPDIR/AppRun"
  cp -f "$APPIMAGE_SRC/mosssfx.desktop" "$APPDIR/mosssfx.desktop"
  make_icon "$APPDIR/mosssfx.png"
  ln -sf mosssfx.png "$APPDIR/.DirIcon"

  mkdir -p "$APPDIR/usr/share/mosssfx/models"
  cp -f "$ROOT_DIR/docs/schema.json" "$APPDIR/usr/share/mosssfx/schema.json"
  cp -a "$ROOT_DIR/docs" "$APPDIR/usr/share/mosssfx/docs"
  [ -d "$ROOT_DIR/LICENSES" ] && cp -a "$ROOT_DIR/LICENSES" "$APPDIR/usr/share/mosssfx/LICENSES"
  [ -f "$ROOT_DIR/THIRD_PARTY_NOTICES.md" ] && cp -f "$ROOT_DIR/THIRD_PARTY_NOTICES.md" "$APPDIR/usr/share/mosssfx/"

  log "python runtime (hardlink/copy)"
  link_or_copy "$prefix" "$APPDIR/usr/share/mosssfx/python"

  log "application source"
  mkdir -p "$APPDIR/usr/share/mosssfx/src"
  tar -C "$src" --exclude=__pycache__ --exclude='*.pyc' -cf - . | tar -C "$APPDIR/usr/share/mosssfx/src" -xf -

  log "model weights (~11 GB)"
  link_or_copy "$models/MOSS-SoundEffect-v2.0" "$APPDIR/usr/share/mosssfx/models/MOSS-SoundEffect-v2.0"

  chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/mosssfx"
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
