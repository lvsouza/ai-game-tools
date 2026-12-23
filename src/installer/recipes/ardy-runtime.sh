#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

ARDY_COMMIT="${ARDY_COMMIT:-e706e27acc88070918308a10922b8f7174d0825e}"
TORCH_PIN="${TORCH_PIN:-2.14.0+rocm10.2.0}"
TORCHVISION_PIN="${TORCHVISION_PIN:-0.29.2+rocm10.2.0}"
PAYLOAD="$TARGET/usr/share/ardy"
PY="$PAYLOAD/python"
SRC="$PAYLOAD/src"

step "ARDY: system dependencies"
apt_install git curl ca-certificates build-essential cmake pkg-config \
  python3 python3-venv libgomp1

step "ARDY: Python 3.11 + PyTorch ($(gpu_vendor), ${GPU_ARCH:-auto})"
python_venv 3.11 "$PY"
if [ "$(gpu_vendor)" = "nvidia" ]; then
  install_torch "$PY/bin/python3.11" \
    "torch==${TORCH_BASE_VERSION}" "torchvision==${TORCHVISION_BASE_VERSION}"
else
  install_torch "$PY/bin/python3.11" \
    "torch[device-${GPU_ARCH}]==${TORCH_PIN}" \
    "torchvision==${TORCHVISION_PIN}"
fi
if [ -e /dev/kfd ] || [ -e /dev/nvidia0 ] || [ -e /dev/nvidiactl ]; then
  torch_assert_gpu "$PY/bin/python3.11"
else
  info "no GPU device visible; ARDY will run on CPU"
fi

step "ARDY: upstream code @ $ARDY_COMMIT"
if [ ! -d "$SRC/.git" ]; then
  rm -rf "$SRC"
  git clone --quiet https://github.com/nv-tlabs/ardy.git "$SRC"
fi
git -C "$SRC" checkout -q "$ARDY_COMMIT"

step "ARDY: Python dependencies (core inference; no demo/TensorRT extras)"
CMAKE_BUILD_PARALLEL_LEVEL="$MAX_JOBS" \
  "$PY/bin/python3.11" -m pip install --no-cache-dir -e "$SRC"
"$PY/bin/python3.11" -m pip install --no-cache-dir bitsandbytes

step "ARDY: schema and scripts"
mkdir -p "$PAYLOAD/scripts"
cp -a "$ASSETS/ardy/schema.json" "$PAYLOAD/schema.json"
cp -a "$ASSETS/ardy/scripts/." "$PAYLOAD/scripts/"
progress 100 "runtime installed"
