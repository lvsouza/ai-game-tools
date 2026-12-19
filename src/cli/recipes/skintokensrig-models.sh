#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

REPO="VAST-AI/SkinTokens"
SRC="$TARGET/src"
mkdir -p "$SRC/experiments/articulation_xl_quantization_256_token_4" \
         "$SRC/experiments/skin_vae_2_10_32768" "$SRC/models/Qwen3-0.6B"

step "SkinTokens: checkpoints ~1,6 GB"
hf_file "$REPO" "experiments/articulation_xl_quantization_256_token_4/grpo_1400.ckpt" \
  "$SRC/experiments/articulation_xl_quantization_256_token_4/grpo_1400.ckpt" \
  "${SKINTOKENS_REVISION:-}"
hf_file "$REPO" "experiments/skin_vae_2_10_32768/last.ckpt" \
  "$SRC/experiments/skin_vae_2_10_32768/last.ckpt" \
  "${SKINTOKENS_REVISION:-}"

step "SkinTokens: config/tokenizer do Qwen3-0.6B"
for name in config.json generation_config.json tokenizer_config.json tokenizer.json vocab.json merges.txt; do
  hf_file "Qwen/Qwen3-0.6B" "$name" "$SRC/models/Qwen3-0.6B/$name" "${QWEN3_REVISION:-}"
done
progress 100 "weights installed"
