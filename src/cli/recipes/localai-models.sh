#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

MODEL_NAME="Ternary-Bonsai-2-2B-Q2_0.gguf"
MODEL_URL="https://huggingface.co/prism-ml/Ternary-Bonsai-2-2B-gguf/resolve/main/${MODEL_NAME}"
MODEL_SHA256="c2893fa6f951daee8b7263d5f49b455e57989ef56417a22125b03566dc560650"
MODEL_SIZE=546689504

step "Nomeador local: Bonsai 2 2B Q2_0 (~547 MB)"
mkdir -p "$TARGET/models"
fetch_file "$MODEL_URL" "$TARGET/models/$MODEL_NAME" "$MODEL_SIZE" "$MODEL_SHA256"
progress 100 "pesos instalados"
