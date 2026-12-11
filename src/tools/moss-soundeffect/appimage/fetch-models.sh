#!/usr/bin/env bash
# Prepara a pasta de modelos embutida (flat, sem symlinks do cache HF).
set -euo pipefail

SOURCE_HF="${SOURCE_HF:?}"
MODELS_OUT="${MODELS_OUT:?}"
PREFIX="${PREFIX:?}"

REPO="MOSS-SoundEffect-v2.0"
DEST="$MODELS_OUT/$REPO"
HF_REPO="models--OpenMOSS-Team--MOSS-SoundEffect-v2.0"

mkdir -p "$MODELS_OUT"

SNAP=""
if [ -d "$SOURCE_HF/hub/$HF_REPO/snapshots" ]; then
  SNAP="$(ls -1d "$SOURCE_HF/hub/$HF_REPO/snapshots/"* 2>/dev/null | head -n1 || true)"
fi

if [ -n "$SNAP" ]; then
  echo "copy weights: $SNAP -> $DEST"
  rm -rf "$DEST"
  mkdir -p "$DEST"
  cp -aL "$SNAP/." "$DEST/"
else
  echo "weights not found in $SOURCE_HF; downloading from Hugging Face"
  rm -rf "$DEST"
  mkdir -p "$DEST"
  "$PREFIX/bin/python3.12" - "$DEST" <<'PY'
import sys
from huggingface_hub import snapshot_download
snapshot_download("OpenMOSS-Team/MOSS-SoundEffect-v2.0", local_dir=sys.argv[1])
PY
fi

REQUIRED=(
  model_index.json
  transformer/config.json
  transformer/diffusion_pytorch_model.safetensors
  text_encoder/config.json
  text_encoder/model.safetensors.index.json
  tokenizer/tokenizer.json
  tokenizer/tokenizer_config.json
  vae/config.json
  vae/vae_128d_48k.pth
  scheduler/scheduler_config.json
)

missing=0
for f in "${REQUIRED[@]}"; do
  if [ ! -f "$DEST/$f" ]; then
    echo "MISSING: $f" >&2
    missing=1
  fi
done
shards="$(ls -1 "$DEST"/text_encoder/model-*.safetensors 2>/dev/null | wc -l)"
if [ "${shards:-0}" -lt 1 ]; then
  echo "MISSING: text_encoder/model-*.safetensors" >&2
  missing=1
fi
[ "$missing" -eq 0 ] || { echo "weights incomplete in $DEST" >&2; exit 1; }

echo "weights ready: $DEST ($(du -sh "$DEST" | awk '{print $1}'))"
