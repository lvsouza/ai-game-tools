#!/usr/bin/env bash
set -euo pipefail

cd "${COMFYUI_DIR:-/opt/ComfyUI}"

echo "==> ComfyUI"
echo "    HSA_OVERRIDE_GFX_VERSION = ${HSA_OVERRIDE_GFX_VERSION:-<unset>}"
echo "    PYTORCH_HIP_ALLOC_CONF   = ${PYTORCH_HIP_ALLOC_CONF:-<unset>}"
echo "    HIP_VISIBLE_DEVICES      = ${HIP_VISIBLE_DEVICES:-<unset>}"
echo "    args                     = $*"

exec python main.py "$@"
