#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

HUB="$TARGET/models/hf/hub"
LEGACY="$DATA/tools/trellis2model/models/hf/hub/models--ZhengPeng7--BiRefNet"
TARGET_CACHE="$HUB/models--ZhengPeng7--BiRefNet"
mkdir -p "$HUB"

if [ ! -d "$TARGET_CACHE" ] && [ -d "$LEGACY" ]; then
  step "BiRefNet: reusing snapshot from trellis2model"
  mkdir -p "$TARGET_CACHE"
  cp -a "$LEGACY/." "$TARGET_CACHE/"
fi

step "BiRefNet: weights (~445 MB)"
hf_cache "ZhengPeng7/BiRefNet" "$HUB" "${BIREFNET_REVISION:-e2bf8e4460fc8fa32bba5ea4d94b3233d367b0e4}"
progress 100 "weights installed"
