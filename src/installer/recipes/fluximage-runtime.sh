#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

SDCPP_REF="${SDCPP_REF:-da1c031c0b1b0d3c4ee1a8fdfaa124be8eb8c723}"
BUILD="$CACHE/build/sdcpp-$SDCPP_REF"
BIN="$TARGET/usr/bin/sd-cli"
FLUX_BACKEND="${FLUX_BACKEND:-vulkan}"
BUILD_OUT="$BUILD/build-$FLUX_BACKEND"

mkdir -p "$TARGET/usr/bin" "$TARGET/usr/share/fluximage"
install_wrapper "$TARGET/usr/bin/fluximage"
cp -a "$ASSETS/fluximage/schema.json" "$TARGET/usr/share/fluximage/schema.json"

if [ -n "${SDCLI_BIN:-}" ] && [ -x "$SDCLI_BIN" ]; then
  step "FLUX: using sd-cli provided in SDCLI_BIN"
  cp -a "$SDCLI_BIN" "$BIN"
  progress 100 "runtime installed"
  exit 0
fi

if [ -x "$BIN" ] && "$BIN" --version >/dev/null 2>&1; then
  step "FLUX: sd-cli already present"
  progress 100 "runtime installed"
  exit 0
fi

step "FLUX: build dependencies ($FLUX_BACKEND)"
if [ "$FLUX_BACKEND" = "cuda" ]; then
  apt_install git curl ca-certificates build-essential cmake pkg-config libgomp1 libstdc++6
  cuda_toolkit --blas >/dev/null
else
  apt_install git curl ca-certificates build-essential cmake pkg-config \
    libvulkan-dev glslc spirv-headers libvulkan1 libgomp1 libstdc++6
fi

if [ ! -d "$BUILD/.git" ]; then
  rm -rf "$BUILD"
  step "FLUX: cloning stable-diffusion.cpp @ $SDCPP_REF"
  git clone --quiet https://github.com/leejet/stable-diffusion.cpp.git "$BUILD"
fi
git -C "$BUILD" checkout -q "$SDCPP_REF"
git -C "$BUILD" submodule update -q --init --recursive

step "FLUX: building sd-cli (may take a while)"
if [ "$FLUX_BACKEND" = "cuda" ]; then
  cmake -S "$BUILD" -B "$BUILD_OUT" \
    -DCMAKE_BUILD_TYPE=Release \
    -DSD_CUDA=ON \
    -DCMAKE_CUDA_ARCHITECTURES="$(cuda_cmake_architectures)" \
    -DSD_WEBP=OFF \
    -DSD_WEBM=OFF \
    -DSD_OPENSSL=OFF \
    >/dev/null
else
  cmake -S "$BUILD" -B "$BUILD_OUT" \
    -DCMAKE_BUILD_TYPE=Release \
    -DSD_VULKAN=ON \
    -DSD_WEBP=OFF \
    -DSD_WEBM=OFF \
    -DSD_OPENSSL=OFF \
    >/dev/null
fi
cmake --build "$BUILD_OUT" --config Release --parallel "$MAX_JOBS" >/dev/null
BIN_BUILT="$BUILD_OUT/bin/sd-cli"
[ -x "$BIN_BUILT" ] || die "sd-cli was not produced at $BIN_BUILT"
cp -a "$BIN_BUILT" "$BIN"
chmod 755 "$BIN"
"$BIN" --version >/dev/null
progress 100 "runtime installed"
