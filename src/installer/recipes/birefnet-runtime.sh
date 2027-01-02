#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

TORCH_PIN="${TORCH_PIN:-2.14.0+rocm10.2.0}"
TORCHVISION_PIN="${TORCHVISION_PIN:-0.29.2+rocm10.2.0}"
PAYLOAD="$TARGET/usr/share/birefnet"
PY="$PAYLOAD/python"

step "BiRefNet: system dependencies"
apt_install curl ca-certificates python3 python3-venv libjpeg-dev zlib1g-dev \
  libgl1 libglib2.0-0 libgomp1 libnuma1 libdrm2 libelf1 libpciaccess0

step "BiRefNet: Python 3.12 + PyTorch ($(gpu_vendor), ${GPU_ARCH:-auto})"
python_venv 3.12 "$PY"
if [ "$(gpu_vendor)" = "nvidia" ]; then
  install_torch "$PY/bin/python3.12" \
    "torch==${TORCH_BASE_VERSION}" "torchvision==${TORCHVISION_BASE_VERSION}"
else
  install_torch "$PY/bin/python3.12" \
    "torch[device-${GPU_ARCH}]==${TORCH_PIN}" \
    "torchvision==${TORCHVISION_PIN}"
fi
torch_assert_gpu "$PY/bin/python3.12"

step "BiRefNet: Python dependencies"
"$PY/bin/python3.12" -m pip install --no-cache-dir \
  "numpy==2.5.5" \
  "pillow==12.3.0" \
  "safetensors==0.8.0" \
  "huggingface-hub==0.36.2" \
  "transformers==4.57.6" \
  "timm==1.0.31" \
  "kornia==0.9.2" \
  "einops==0.8.2" \
  "scipy==1.18.1"

mkdir -p "$PAYLOAD/scripts"
cp -a "$ASSETS/birefnet/scripts/background.py" "$PAYLOAD/scripts/background.py"
progress 100 "runtime installed"
