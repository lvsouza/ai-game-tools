#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

HUB="$TARGET/models/hf/hub"
mkdir -p "$HUB"

step "TRELLIS.2: main weights (~18 GB)"
hf_cache "microsoft/TRELLIS.2-4B" "$HUB" "${TRELLIS2_REVISION:-af44b45f2e35a493886929c6d786e563ec68364d}"
hf_cache "microsoft/TRELLIS-image-large" "$HUB" "${TRELLIS_IMAGE_REVISION:-25e0d31ffbebe4b5a97464dd851910efc3002d96}"

step "TRELLIS.2: sharing BiRefNet weights from the birefnet dependency"
BIREFNET_CACHE="$DATA/tools/birefnet/models/hf/hub/models--ZhengPeng7--BiRefNet"
[ -d "$BIREFNET_CACHE" ] || die "BiRefNet weights missing in $BIREFNET_CACHE (install birefnet first)"
rm -rf "$HUB/models--ZhengPeng7--BiRefNet"
ln -s "$BIREFNET_CACHE" "$HUB/models--ZhengPeng7--BiRefNet"

step "TRELLIS.2: DINOv3 oficial (gated)"
[ -n "${HF_TOKEN:-}" ] || die "DINOv3 requer HF_TOKEN (aceite a licença em https://huggingface.co/facebook/dinov3-vitl16-pretrain-lvd1689m)"
hf_cache "facebook/dinov3-vitl16-pretrain-lvd1689m" "$HUB" \
  "${DINOV3_REVISION:-ea8dc2863c51be0a264bab82070e3e8836b02d51}"

progress 100 "weights installed"
