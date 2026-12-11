#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

MODELS="$(pwd)/models"
WORKFLOWS="$(pwd)/user/default/workflows"

mkdir -p "$MODELS/diffusion_models" "$MODELS/text_encoders" "$MODELS/vae" "$WORKFLOWS"

download() {
  local url="$1"
  local dst="$2"

  if [ -s "$dst" ]; then
    echo "[ok] ja existe: ${dst}"
    return 0
  fi

  echo "[..] baixando: $(basename "$dst")"
  local args=(-L --fail --retry 5 --retry-delay 3 --progress-bar)
  if [ -s "$dst.part" ]; then
    args+=(-C -)
  fi
  curl "${args[@]}" -o "$dst.part" "$url"
  mv "$dst.part" "$dst"
  echo "[ok] ${dst}"
}

download \
  "https://huggingface.co/unsloth/FLUX.2-klein-4B-GGUF/resolve/main/flux-2-klein-4b-Q8_0.gguf" \
  "$MODELS/diffusion_models/flux-2-klein-4b-Q8_0.gguf"

download \
  "https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q8_0.gguf" \
  "$MODELS/text_encoders/Qwen3-4B-Q8_0.gguf"

download \
  "https://huggingface.co/Comfy-Org/flux2-dev/resolve/main/split_files/vae/flux2-vae.safetensors" \
  "$MODELS/vae/flux2-vae.safetensors"

download \
  "https://raw.githubusercontent.com/Comfy-Org/workflow_templates/main/templates/image_flux2_klein_text_to_image.json" \
  "$WORKFLOWS/flux2_klein_4b_text_to_image.json"

download \
  "https://raw.githubusercontent.com/Comfy-Org/workflow_templates/main/templates/image_flux2_klein_image_edit_4b_distilled.json" \
  "$WORKFLOWS/flux2_klein_4b_edit_distilled.json"

echo
echo "Modelos prontos:"
while IFS= read -r f; do
  printf '  %6s  %s\n' "$(du -h "$f" | cut -f1)" "${f#"$MODELS"/}"
done < <(find "$MODELS" -type f | sort)
echo "Workflows em: $WORKFLOWS"
