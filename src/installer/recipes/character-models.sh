#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/_common.sh"

GNM_REVISION="${GNM_REVISION:-8d61589a34a9d2edbaf29a36bf280421f3aab632}"
BASE="https://huggingface.co/google/gnm-v4/resolve/${GNM_REVISION}/v4_0"

step "Character: downloading GNM weights"
apt_install ca-certificates curl
mkdir -p "$TARGET/models"
fetch_file "$BASE/gnm_body.npz" "$TARGET/models/gnm_body.npz" 78725750 "262c7a3ff1a3b28926b3b251324a58c465eace7a8d1950c9da28f41db3556353"
fetch_file "$BASE/gnm_head.npz" "$TARGET/models/gnm_head.npz" 53838789 "89bfb586614cf9baf7afbbe552877d6e96ea9d1877117fb8d01ebca0b0a2fc44"
progress 100 "weights installed"
