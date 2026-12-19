#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

apt_install ca-certificates curl

MODEL_NAME="Qwen3-4B-Q8_0.gguf"
MODEL_URL="https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/main/${MODEL_NAME}"
MODEL_SHA256="eed555233267a33c7e8ee31682762cc7751b3f6d224039086e0e846f05fffa5d"
MODEL_SIZE=4280405792

step "Qwen3-4B: shared text model (~4.3 GB)"
mkdir -p "$TARGET/models"
fetch_file "$MODEL_URL" "$TARGET/models/$MODEL_NAME" "$MODEL_SIZE" "$MODEL_SHA256"
if [ -d "$ASSETS/qwen3/licenses" ]; then
  mkdir -p "$TARGET/licenses"
  cp -a "$ASSETS/qwen3/licenses/." "$TARGET/licenses/"
fi
progress 100 "weights installed"
