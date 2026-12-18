#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

MOSS_COMMIT="${MOSS_COMMIT:-6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0}"
TORCH_PIN="${TORCH_PIN:-2.14.0+rocm10.2.0}"
TORCHAUDIO_PIN="${TORCHAUDIO_PIN:-2.11.1+rocm10.2.0}"
SRC="$TARGET/usr/share/mosssfx/src"
PY="$TARGET/usr/share/mosssfx/python"
CONSTRAINTS="$CACHE/moss-constraints.txt"

step "MOSS: dependências do sistema"
apt_install git curl ca-certificates build-essential pkg-config tar gzip \
  python3 python3-venv libjpeg-dev zlib1g-dev libgl1 libglib2.0-0 libnuma1 \
  libdrm2 libelf1 libpciaccess0 libgomp1 libsndfile1 ffmpeg

step "MOSS: Python 3.12 + PyTorch ($(gpu_vendor), ${GPU_ARCH:-auto})"
python_venv 3.12 "$PY"
if [ "$(gpu_vendor)" = "nvidia" ]; then
  install_torch "$PY/bin/python3" \
    "torch==${TORCH_BASE_VERSION}" "torchaudio==${TORCHAUDIO_BASE_VERSION}"
else
  install_torch "$PY/bin/python3" \
    "torch[device-${GPU_ARCH}]==${TORCH_PIN}" \
    "torchaudio==${TORCHAUDIO_PIN}"
fi
torch_assert_gpu "$PY/bin/python3"

cat > "$CONSTRAINTS" <<EOF
torch==${TORCH_PIN}
torchvision==0.29.2+rocm10.2.0
torchaudio==${TORCHAUDIO_PIN}
numpy==1.26.4
EOF

step "MOSS: código upstream @ $MOSS_COMMIT"
if [ ! -d "$SRC/.git" ]; then
  rm -rf "$SRC"
  git clone --quiet https://github.com/OpenMOSS/MOSS-TTS.git "$SRC"
fi
git -C "$SRC" checkout -q "$MOSS_COMMIT"
sed -i '/"gradio==/d' "$SRC/moss_soundeffect_v2/pyproject.toml" 2>/dev/null || true

step "MOSS: dependências Python"
"$PY/bin/python3" -m pip install --no-cache-dir -c "$CONSTRAINTS" "$SRC/moss_soundeffect_v2"
"$PY/bin/python3" -m pip uninstall -y -q gradio gradio_client >/dev/null 2>&1 || true

mkdir -p "$TARGET/usr/bin" "$SRC" "$TARGET/usr/share/mosssfx/docs"
cp -a "$ASSETS/mosssfx/backend.py" "$ASSETS/mosssfx/generate.py" "$SRC/"
install_wrapper "$TARGET/usr/bin/mosssfx"
cp -a "$ASSETS/mosssfx/schema.json" "$TARGET/usr/share/mosssfx/schema.json"
cp -a "$ASSETS/mosssfx/docs/." "$TARGET/usr/share/mosssfx/docs/"
progress 100 "runtime instalado"
