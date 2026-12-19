#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

MODEL_DIR="$TARGET/models/MOSS-SoundEffect-v2.0"
mkdir -p "$MODEL_DIR"

step "MOSS: downloading weights (~11.2 GB)"
hf_snapshot "OpenMOSS-Team/MOSS-SoundEffect-v2.0" "$MODEL_DIR" "${MOSS_REVISION:-517659da401f2702565ddafda9379efc7ccfc6ab}"

[ -f "$MODEL_DIR/model_index.json" ] || die "model_index.json missing"
progress 100 "weights installed"
