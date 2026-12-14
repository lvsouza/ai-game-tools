#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

SDCPP_REF="${SDCPP_REF:-da1c031c0b1b0d3c4ee1a8fdfaa124be8eb8c723}"
BUILD="$CACHE/build/sdcpp-$SDCPP_REF"
BIN="$TARGET/usr/bin/sd-cli"

mkdir -p "$TARGET/usr/bin" "$TARGET/usr/share/fluximage"
install_wrapper "$TARGET/usr/bin/fluximage"
cp -a "$ASSETS/fluximage/schema.json" "$TARGET/usr/share/fluximage/schema.json"

if [ -n "${SDCLI_BIN:-}" ] && [ -x "$SDCLI_BIN" ]; then
  step "FLUX: usando sd-cli fornecido em SDCLI_BIN"
  cp -a "$SDCLI_BIN" "$BIN"
  progress 100 "runtime instalado"
  exit 0
fi

if [ -x "$BIN" ] && "$BIN" --version >/dev/null 2>&1; then
  step "FLUX: sd-cli já presente"
  progress 100 "runtime instalado"
  exit 0
fi

step "FLUX: dependências de build (Vulkan/CMake)"
apt_install git curl ca-certificates build-essential cmake pkg-config \
  libvulkan-dev glslc spirv-headers libvulkan1 libgomp1 libstdc++6

if [ ! -d "$BUILD/.git" ]; then
  rm -rf "$BUILD"
  step "FLUX: clonando stable-diffusion.cpp @ $SDCPP_REF"
  git clone --quiet https://github.com/leejet/stable-diffusion.cpp.git "$BUILD"
fi
git -C "$BUILD" checkout -q "$SDCPP_REF"
git -C "$BUILD" submodule update -q --init --recursive

step "FLUX: compilando sd-cli (pode demorar)"
cmake -S "$BUILD" -B "$BUILD/build" \
  -DCMAKE_BUILD_TYPE=Release \
  -DSD_VULKAN=ON \
  -DSD_WEBP=OFF \
  -DSD_WEBM=OFF \
  -DSD_OPENSSL=OFF \
  >/dev/null
cmake --build "$BUILD/build" --config Release --parallel "$MAX_JOBS" >/dev/null
BIN_BUILT="$BUILD/build/bin/sd-cli"
[ -x "$BIN_BUILT" ] || die "sd-cli não foi gerado em $BIN_BUILT"
cp -a "$BIN_BUILT" "$BIN"
chmod 755 "$BIN"
"$BIN" --version >/dev/null
progress 100 "runtime instalado"
