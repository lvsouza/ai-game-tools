#!/usr/bin/env bash
set -euo pipefail

# HSA_OVERRIDE_GFX_VERSION vazio = nao definir (as wheels device-gfx1102 nao precisam).
if [ -z "${HSA_OVERRIDE_GFX_VERSION:-}" ]; then
  unset HSA_OVERRIDE_GFX_VERSION
fi

export HF_HOME="${HF_HOME:-/data/huggingface}"
export OUTPUT_DIR="${OUTPUT_DIR:-/data/outputs}"
export MODEL_ID="${MODEL_ID:-OpenMOSS-Team/MOSS-SoundEffect-v2.0}"
mkdir -p "${HF_HOME}" "${OUTPUT_DIR}"

MODE="${1:-web}"
shift || true

if [ "${MODE}" = "download" ] || [ "${PRELOAD:-1}" != "0" ]; then
  echo "[entrypoint] Verificando/baixando pesos de ${MODEL_ID} em ${HF_HOME} ..."
  python - <<'PY'
import os
from huggingface_hub import snapshot_download

model_id = os.environ.get("MODEL_ID", "OpenMOSS-Team/MOSS-SoundEffect-v2.0")
path = snapshot_download(
    repo_id=model_id,
    token=os.environ.get("HF_TOKEN") or None,
)
print(f"[entrypoint] Pesos em: {path}")
PY
fi

if [ "${MODE}" = "download" ]; then
  exit 0
fi

if [ "${MODE}" = "cli" ]; then
  exec python /opt/app/generate.py "$@"
fi

exec python /opt/app/app.py
