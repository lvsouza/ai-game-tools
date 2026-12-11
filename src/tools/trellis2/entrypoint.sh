#!/usr/bin/env bash
# First start: build the ROCm environment (needs the GPU for the final check).
# Later starts: reuse the persisted .venv under ./data, then serve the web UI.
set -euo pipefail

cd /opt/trellis2

export GPU_ARCH="${GPU_ARCH:-gfx1102}"
export BACKEND=rocm
export HF_HOME="${HF_HOME:-/data/huggingface}"

# Files are written into bind mounts owned by the host user; keep them accessible.
umask 0000

REV="$(cat /opt/trellis2/.image-revision 2>/dev/null || true)"
if [ "$(cat .venv/.trellis2-ready 2>/dev/null || true)" != "$REV" ]; then
  echo "[trellis2] preparing the ROCm environment for ${GPU_ARCH} (first run, 10-40 min)..."
  echo "[trellis2] this downloads PyTorch ROCm 10.2, clones the pinned sources and compiles the HIP extensions."
  ./setup.sh
  printf '%s\n' "$REV" > .venv/.trellis2-ready
fi

# shellcheck disable=SC1091
source ./env.sh

if [ "${AUTO_DOWNLOAD:-0}" = "1" ]; then
  echo "[trellis2] downloading model weights for: ${PIPELINES:-512}"
  # shellcheck disable=SC2086
  python download_models.py --pipelines ${PIPELINES:-512} || \
    echo "[trellis2] model download failed; use the Models tab in the web UI"
fi

echo "[trellis2] web UI on http://0.0.0.0:${PORT:-7860}"
# shellcheck disable=SC2086
exec python app.py --host 0.0.0.0 --port "${PORT:-7860}" ${APP_ARGS:-}
