#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

MODELS="$TARGET/models"
mkdir -p "$MODELS"

step "ACE-Step: pesos principais (~10 GB)"
hf_snapshot "ACE-Step/Ace-Step1.5" "$MODELS" "${ACESTEP_REVISION:-}"

step "ACE-Step: acestep-v15-base"
hf_snapshot "ACE-Step/acestep-v15-base" "$MODELS/acestep-v15-base" "${ACESTEP_BASE_REVISION:-}"

step "ACE-Step: acestep-5Hz-lm-0.6B"
hf_snapshot "ACE-Step/acestep-5Hz-lm-0.6B" "$MODELS/acestep-5Hz-lm-0.6B" "${ACESTEP_LM_REVISION:-}"

progress 100 "pesos instalados"
