#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

HUB="$TARGET/models/hf/hub"
mkdir -p "$HUB"

step "TRELLIS.2: pesos principais (~18 GB)"
hf_cache "microsoft/TRELLIS.2-4B" "$HUB" "${TRELLIS2_REVISION:-af44b45f2e35a493886929c6d786e563ec68364d}"
hf_cache "microsoft/TRELLIS-image-large" "$HUB" "${TRELLIS_IMAGE_REVISION:-25e0d31ffbebe4b5a97464dd851910efc3002d96}"
hf_cache "ZhengPeng7/BiRefNet" "$HUB" "${BIREFNET_REVISION:-e2bf8e4460fc8fa32bba5ea4d94b3233d367b0e4}"

if [ "${AIGAMETOOLS_USE_MIRROR:-0}" = "1" ]; then
  step "TRELLIS.2: DINOv3 via espelho público (sem token)"
  hf_cache_mirror \
    "${DINOV3_MIRROR:-camenduru/dinov3-vitl16-pretrain-lvd1689m}" \
    "facebook/dinov3-vitl16-pretrain-lvd1689m" \
    "$HUB"
else
  step "TRELLIS.2: DINOv3 oficial (gated)"
  [ -n "${HF_TOKEN:-}" ] || die "DINOv3 requer HF_TOKEN ou --mirror"
  hf_cache "facebook/dinov3-vitl16-pretrain-lvd1689m" "$HUB" \
    "${DINOV3_REVISION:-ea8dc2863c51be0a264bab82070e3e8836b02d51}"
fi

progress 100 "pesos instalados"
