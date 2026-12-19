#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

apt_install ca-certificates curl
mkdir -p "$TARGET/models"

step "FLUX: downloading weights (~13.2 GB)"
fetch_file "https://huggingface.co/leejet/FLUX.2-klein-4B-GGUF/resolve/main/flux-2-klein-4b-Q8_0.gguf" \
  "$TARGET/models/flux-2-klein-4b-Q8_0.gguf" 4300629440 \
  0bba6951258ec8f92d51114a8fa13e66828297bfff58a738f52729b3ef66fa28
fetch_file "https://huggingface.co/leejet/FLUX.2-klein-base-4B-GGUF/resolve/main/flux-2-klein-base-4b-Q8_0.gguf" \
  "$TARGET/models/flux-2-klein-base-4b-Q8_0.gguf" 4300629440 \
  197fbc64147d4f0a0ddf4c9e667b05a3790a73ed12f92d391f0f4d286ee30fe8
fetch_file "https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q8_0.gguf" \
  "$TARGET/models/Qwen3-4B-Q8_0.gguf" 4280405792 \
  eed555233267a33c7e8ee31682762cc7751b3f6d224039086e0e846f05fffa5d
fetch_file "https://huggingface.co/Comfy-Org/flux2-dev/resolve/main/split_files/vae/flux2-vae.safetensors" \
  "$TARGET/models/flux2-vae.safetensors" 336213556 \
  d64f3a68e1cc4f9f4e29b6e0da38a0204fe9a49f2d4053f0ec1fa1ca02f9c4b5
progress 100 "weights installed"
