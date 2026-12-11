#!/usr/bin/env bash
# Valida o runtime no prefixo e limpa o que nao e necessario em runtime.
set -euo pipefail

PREFIX="${PREFIX:?PREFIX is required}"
WORK="${WORK:?WORK is required}"
GPU_ARCH="${GPU_ARCH:-gfx1102}"
PY="$PREFIX/bin/python3.12"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

[ -x "$PY" ] || die "missing python: $PY"
[ -d "$WORK/src" ] || die "missing src: $WORK/src"

# rocm-sdk init so faz sentido com o pacote de desenvolvimento (nao usamos em runtime).
if [ -x "$PREFIX/bin/rocm-sdk" ] && [ -d "$PREFIX/lib/python3.12/site-packages/_rocm_sdk_devel" ]; then
  log "rocm-sdk init"
  "$PREFIX/bin/rocm-sdk" init || true
fi

log "removendo a UI web Gradio (substituída por aigametools ui)"
"$PY" -m pip uninstall -y gradio gradio_client >/dev/null 2>&1 || true
if "$PY" -c 'import gradio' >/dev/null 2>&1; then
  die "gradio ainda está instalado no prefixo"
fi

log "validando imports"
"$PY" - <<'PY'
import torch
print("torch", torch.__version__, "| hip", torch.version.hip)
assert torch.version.hip, "PyTorch nao e build ROCm"
import torchaudio
print("torchaudio", torchaudio.__version__)
import moss_soundeffect_v2
print("moss_soundeffect_v2 OK")
import soundfile, numpy
print("soundfile", soundfile.__version__, "| numpy", numpy.__version__)
import audiotools
print("audiotools OK")
PY

log "limpando caches/pyc"
find "$PREFIX" -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
find "$PREFIX" -name '*.pyc' -delete 2>/dev/null || true
rm -rf "$PREFIX"/share/jupyter "$PREFIX"/share/man 2>/dev/null || true

# O tree de compilacao ROCm (se existir) nao e necessario em runtime.
ROCM_DEVEL="$PREFIX/lib/python3.12/site-packages/_rocm_sdk_devel"
if [ -d "$ROCM_DEVEL" ]; then
  log "removendo _rocm_sdk_devel"
  rm -rf "$ROCM_DEVEL"
fi

log "runtime pronto: $PREFIX"
