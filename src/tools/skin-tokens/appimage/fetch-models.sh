#!/usr/bin/env bash
# Ensure the embedded weights exist inside SRC:
#   experiments/articulation_xl_quantization_256_token_4/grpo_1400.ckpt
#   experiments/skin_vae_2_10_32768/last.ckpt
#   models/Qwen3-0.6B/config.json
#
# Copies from SOURCE_MODELS (default <project>/data) when available, otherwise runs
# the upstream download.py (network required at build time only).
#
# Env: SRC, PREFIX, SOURCE_MODELS
set -euo pipefail

SRC="${SRC:?SRC is required}"
PREFIX="${PREFIX:?PREFIX is required}"
SOURCE_MODELS="${SOURCE_MODELS:-}"
PY="$PREFIX/bin/python3.11"

MODEL_CKPT="experiments/articulation_xl_quantization_256_token_4/grpo_1400.ckpt"
VAE_CKPT="experiments/skin_vae_2_10_32768/last.ckpt"
LLM_CONFIG="models/Qwen3-0.6B/config.json"

present() { [ -s "$SRC/$1" ]; }
all_present() { present "$MODEL_CKPT" && present "$VAE_CKPT" && present "$LLM_CONFIG"; }

mkdir -p "$SRC/experiments" "$SRC/models"

if ! all_present && [ -n "$SOURCE_MODELS" ] && [ -d "$SOURCE_MODELS" ]; then
  echo "copying weights from $SOURCE_MODELS"
  if [ -d "$SOURCE_MODELS/experiments" ]; then
    mkdir -p "$SRC/experiments"
    cp -a "$SOURCE_MODELS/experiments/." "$SRC/experiments/"
  fi
  if [ -d "$SOURCE_MODELS/models" ]; then
    mkdir -p "$SRC/models"
    cp -a "$SOURCE_MODELS/models/." "$SRC/models/"
  fi
fi

if ! all_present; then
  echo "fetching weights with download.py (network required)"
  ( cd "$SRC" && "$PY" download.py --model )
fi

missing=""
present "$MODEL_CKPT" || missing="$missing $MODEL_CKPT"
present "$VAE_CKPT" || missing="$missing $VAE_CKPT"
present "$LLM_CONFIG" || missing="$missing $LLM_CONFIG"
if [ -n "$missing" ]; then
  echo "weights still missing:$missing" >&2
  exit 1
fi

printf 'weights ready: %s\n' "$SRC"
printf '  %s (%s)\n' "$MODEL_CKPT" "$(du -h "$SRC/$MODEL_CKPT" | awk '{print $1}')"
printf '  %s (%s)\n' "$VAE_CKPT" "$(du -h "$SRC/$VAE_CKPT" | awk '{print $1}')"
printf '  %s\n' "$LLM_CONFIG"
