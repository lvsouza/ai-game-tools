#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

HUB="$TARGET/hf/hub"
CKPT="$TARGET/checkpoints"
mkdir -p "$HUB" "$CKPT"

step "ARDY: SOMA checkpoint (human, 30 FPS, horizon 60)"
hf_snapshot "nvidia/ARDY-SOMA-RP-30FPS-Horizon60" \
  "$CKPT/ARDY-SOMA-RP-30FPS-Horizon60" "${ARDY_SOMA_REVISION:-main}"

if [ -n "${ARDY_EXTRA_CHECKPOINTS:-}" ]; then
  for repo in $ARDY_EXTRA_CHECKPOINTS; do
    step "ARDY: extra checkpoint $repo"
    hf_snapshot "nvidia/$repo" "$CKPT/$repo"
  done
fi

step "ARDY: LLM2Vec text encoder (gated, ~16 GB)"
[ -n "${HF_TOKEN:-}" ] || die "LLM2Vec/Llama-3 requer HF_TOKEN (aceite a licença em https://huggingface.co/McGill-NLP/LLM2Vec-Meta-Llama-3-8B-Instruct-mntp)"
hf_cache "McGill-NLP/LLM2Vec-Meta-Llama-3-8B-Instruct-mntp" "$HUB" \
  "${LLM2VEC_BASE_REVISION:-main}"
hf_cache "McGill-NLP/LLM2Vec-Meta-Llama-3-8B-Instruct-mntp-supervised" "$HUB" \
  "${LLM2VEC_SUPERVISED_REVISION:-main}"

progress 100 "weights installed"
