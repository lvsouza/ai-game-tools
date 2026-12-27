#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

SKIN_COMMIT="${SKINTOKENS_COMMIT:-273b691d35989d71cd17ff2895fdc735097b92d1}"
TORCH_PIN="${TORCH_PIN:-2.14.0+rocm10.2.0}"
TORCHVISION_PIN="${TORCHVISION_PIN:-0.29.2+rocm10.2.0}"
PAYLOAD="$TARGET/usr/share/skintokensrig"
SRC="$PAYLOAD/src"
PY="$PAYLOAD/python"

step "SkinTokens: system dependencies"
apt_install git curl ca-certificates build-essential pkg-config python3 python3-venv \
  libgomp1 libstdc++6 libgl1 libglib2.0-0 libegl1 libgbm1 libx11-6 libxext6 \
  libxrender1 libxfixes3 libxi6 libxcursor1 libxrandr2 libxinerama1 \
  libxkbcommon0 libxxf86vm1 libsm6 libice6 libtbb12 libusb-1.0-0 libudev1 \
  libdrm2 libelf1 libpciaccess0 libnuma1

step "SkinTokens: Python 3.11 + PyTorch ($(gpu_vendor), ${GPU_ARCH:-auto})"
python_venv 3.11 "$PY"
if [ "$(gpu_vendor)" = "nvidia" ]; then
  install_torch "$PY/bin/python3.11" \
    "torch==${TORCH_BASE_VERSION}" "torchvision==${TORCHVISION_BASE_VERSION}"
else
  install_torch "$PY/bin/python3.11" \
    "torch[device-${GPU_ARCH}]==${TORCH_PIN}" \
    "torchvision==${TORCHVISION_PIN}"
fi
torch_assert_gpu "$PY/bin/python3.11"

step "SkinTokens: upstream code @ $SKIN_COMMIT"
if [ ! -d "$SRC/.git" ]; then
  rm -rf "$SRC"
  git clone --quiet https://github.com/VAST-AI-Research/SkinTokens.git "$SRC"
fi
git -C "$SRC" checkout -q "$SKIN_COMMIT"
git -C "$SRC" apply "$ASSETS/skintokensrig/skintokens-rocm.patch"
"$PY/bin/python3.11" "$ASSETS/skintokensrig/remove-gradio.py" "$SRC"

step "SkinTokens: Python dependencies"
"$PY/bin/python3.11" -m pip install --no-cache-dir -r "$SRC/requirements.txt"
# requests/tqdm were pulled in by gradio (removed below); demo.py imports them directly.
"$PY/bin/python3.11" -m pip install --no-cache-dir requests tqdm
"$PY/bin/python3.11" "$ASSETS/skintokensrig/patch-bpy-lifecycle.py" "$SRC"
"$PY/bin/python3.11" -m pip uninstall -y -q gradio gradio_client >/dev/null 2>&1 || true

step "SkinTokens: schema and weight paths"
cp -a "$ASSETS/skintokensrig/schema.json" "$PAYLOAD/schema.json"
mkdir -p "$PAYLOAD/scripts"
if [ -d "$ASSETS/skintokensrig/scripts" ]; then
  cp -a "$ASSETS/skintokensrig/scripts/." "$PAYLOAD/scripts/"
fi
mkdir -p "$DATA/tools/skintokensrig/src/experiments" \
         "$DATA/tools/skintokensrig/src/models"
ln -sfn "$DATA/tools/skintokensrig/src/experiments" "$SRC/experiments"
ln -sfn "$DATA/tools/skintokensrig/src/models" "$SRC/models"
progress 100 "runtime installed"
