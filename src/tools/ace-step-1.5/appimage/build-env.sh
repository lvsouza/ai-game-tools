#!/usr/bin/env bash
# Build the relocatable CPU-only ACE-Step runtime into PREFIX.
#
# PREFIX already contains the standalone CPython + torch CPU (installed by
# Dockerfile.build). This script installs the Python dependencies, drops in the
# torchaudio shim, applies the source patches, wires ffmpeg and validates.
#
# Env: PREFIX, WORK
set -euo pipefail

PREFIX="${PREFIX:?PREFIX is required}"
WORK="${WORK:?WORK is required}"
SRC="$WORK/src"
PY="$PREFIX/bin/python3.12"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

[ -x "$PY" ] || die "missing python: $PY"
[ -d "$SRC" ] || die "missing source checkout: $SRC"

export PATH="$PREFIX/bin:$PATH"
export PYTHONUNBUFFERED=1

cat > /tmp/acestep-constraints.txt <<'EOF'
torch==2.14.0+cpu
EOF

pip_install() {
  "$PY" -m pip install --break-system-packages --no-cache-dir \
    --index-url https://pypi.org/simple \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    --constraint /tmp/acestep-constraints.txt \
    --constraint /work/constraints-common.txt "$@"
}

log "python dependencies (torch pinned to CPU)"
pip_install \
  "transformers>=4.51.0,<4.58.0" \
  "diffusers" \
  "matplotlib>=3.7.5" \
  "scipy>=1.10.1" \
  "soundfile>=0.13.1" \
  "loguru>=0.7.3" \
  "einops>=0.8.1" \
  "accelerate>=1.12.0" \
  "fastapi>=0.110.0" \
  "diskcache" \
  "uvicorn[standard]>=0.27.0" \
  "python-multipart>=0.0.18" \
  "python-dotenv" \
  "numba>=0.63.1" \
  "vector-quantize-pytorch>=1.27.15" \
  "toml" \
  "safetensors" \
  "modelscope" \
  "peft>=0.18.0" \
  "lycoris-lora" \
  "lightning>=2.0.0" \
  "tensorboard>=2.20.0" \
  "typer-slim>=0.21.1" \
  "pytorch-wavelets>=1.3.0" \
  "pywavelets>=1.9.0" \
  "xxhash" \
  "pyyaml" \
  "setuptools>=77,<81" \
  "imageio-ffmpeg"

log "removendo a UI web Gradio (substituída por aigametools ui)"
"$PY" -m pip uninstall -y gradio gradio_client >/dev/null 2>&1 || true
if "$PY" -c 'import gradio' >/dev/null 2>&1; then
  die "gradio ainda está instalado no prefixo"
fi

log "verify the CPU torch is intact"
"$PY" - <<'PY'
import torch
if getattr(torch.version, "cuda", None) is not None or getattr(torch.version, "hip", None) is not None:
    raise SystemExit("FATAL: a CUDA/ROCm torch was installed; expected CPU-only")
print("torch", torch.__version__, "| cuda:", torch.version.cuda, "| hip:", getattr(torch.version, "hip", None))
PY

log "torchaudio shim"
mkdir -p "$SRC/shims"
rm -rf "$SRC/shims/torchaudio"
cp -a "$WORK/shims/torchaudio" "$SRC/shims/torchaudio"

log "source patches (constrained decoding + CPU profile)"
"$PY" "$WORK/patch_source.py" "$SRC"

log "ffmpeg wrapper (imageio-ffmpeg)"
cat > "$PREFIX/bin/ffmpeg" <<'SH'
#!/bin/sh
HERE="$(cd "$(dirname "$0")" && pwd)"
exec "$("$HERE/python3.12" -c 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())')" "$@"
SH
chmod +x "$PREFIX/bin/ffmpeg"
"$PREFIX/bin/ffmpeg" -version >/dev/null 2>&1 || die "ffmpeg wrapper failed"

log "import check"
PYTHONPATH="$SRC:$SRC/shims" "$PY" - <<'PY'
import torch
import torchaudio
print("torch", torch.__version__, "| cuda_available", torch.cuda.is_available())
print("torchaudio shim", torchaudio.__version__)
import acestep.audio_utils  # noqa: F401
import acestep.handler  # noqa: F401
import acestep.llm_inference  # noqa: F401
import acestep.inference  # noqa: F401
import pytorch_wavelets  # noqa: F401  (DCW)
import pkg_resources  # noqa: F401  (pytorch_wavelets dependency)
from acestep.gpu_config import get_gpu_config
cfg = get_gpu_config()
print("ACE-Step imports OK | DCW deps OK | CPU tier:", cfg.tier, "| max duration with LM:", cfg.max_duration_with_lm)
PY

log "torchaudio shim round-trip"
PYTHONPATH="$SRC:$SRC/shims" "$PY" - <<'PY'
import os, tempfile, torch, torchaudio
x = torch.randn(2, 48000) * 0.1
p = tempfile.mktemp(suffix=".wav")
torchaudio.save(p, x, 48000)
y, sr = torchaudio.load(p)
print("shim OK", tuple(y.shape), sr)
os.unlink(p)
PY

echo
echo "environment ready: $PREFIX"
