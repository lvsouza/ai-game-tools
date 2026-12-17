#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

ACESTEP_COMMIT="${ACESTEP_COMMIT:-ca1e85fe9430179831e6bc6be790c332190a3866}"
SRC="$TARGET/usr/share/acestepmusic/src"
PY="$TARGET/usr/share/acestepmusic/python"
CONSTRAINTS="$COMMON_ASSETS/constraints-common.txt"

step "ACE-Step: dependências do sistema"
apt_install git curl ca-certificates build-essential pkg-config tar gzip xz-utils \
  libsndfile1 ffmpeg libgomp1 python3 python3-venv

step "ACE-Step: Python 3.12"
python_venv 3.12 "$PY"
mkdir -p "$SRC" "$TARGET/usr/bin" "$TARGET/usr/share/acestepmusic"

if [ ! -x "$PY/bin/pip" ]; then
  "$PY/bin/python3" -m ensurepip --upgrade
fi

step "ACE-Step: PyTorch CPU 2.14.0"
"$PY/bin/python3" -m pip install --no-cache-dir \
  --index-url https://download.pytorch.org/whl/cpu \
  --extra-index-url https://pypi.org/simple \
  "torch==2.14.0+cpu"

step "ACE-Step: dependências Python"
[ -f "$CONSTRAINTS" ] || die "constraints-common.txt ausente"
"$PY/bin/python3" -m pip install --no-cache-dir -c "$CONSTRAINTS" \
  "transformers>=4.51.0,<4.58.0" "diffusers" "matplotlib>=3.7.5" \
  "scipy>=1.10.1" "soundfile>=0.13.1" "loguru>=0.7.3" "einops>=0.8.1" \
  "accelerate>=1.12.0" "fastapi>=0.110.0" "diskcache" \
  "uvicorn[standard]>=0.27.0" "python-multipart>=0.0.18" "python-dotenv" \
  "numba>=0.63.1" "vector-quantize-pytorch>=1.27.15" "toml" "safetensors" \
  "modelscope" "peft>=0.18.0" "lycoris-lora" "lightning>=2.0.0" \
  "tensorboard>=2.20.0" "typer-slim>=0.21.1" "pytorch-wavelets>=1.3.0" \
  "pywavelets>=1.9.0" "xxhash" "pyyaml" "setuptools>=77,<81" "imageio-ffmpeg"
"$PY/bin/python3" -m pip uninstall -y -q gradio gradio_client >/dev/null 2>&1 || true

step "ACE-Step: código upstream @ $ACESTEP_COMMIT"
if [ ! -d "$SRC/.git" ]; then
  rm -rf "$SRC"
  git clone --quiet https://github.com/ACE-Music/ACE-Step-1.5.git "$SRC"
fi
git -C "$SRC" checkout -q "$ACESTEP_COMMIT"

step "ACE-Step: patches e wrappers"
mkdir -p "$SRC/shims"
cp -a "$ASSETS/acestepmusic/shims/torchaudio" "$SRC/shims/torchaudio"
cp -a "$ASSETS/acestepmusic/cli_generate.py" "$ASSETS/acestepmusic/cli_analyze.py" "$ASSETS/acestepmusic/cli_format.py" "$SRC/"
"$PY/bin/python3" "$ASSETS/acestepmusic/patch_source.py" "$SRC"

cat > "$PY/bin/ffmpeg" <<'SH'
#!/bin/sh
HERE="$(cd "$(dirname "$0")" && pwd)"
exec "$("$HERE/python3" -c 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())')" "$@"
SH
chmod 755 "$PY/bin/ffmpeg"

install_wrapper "$TARGET/usr/bin/acestepmusic"
cp -a "$ASSETS/acestepmusic/schema.json" "$TARGET/usr/share/acestepmusic/schema.json"
mkdir -p "$TARGET/usr/share/acestepmusic/docs"
cp -a "$ASSETS/acestepmusic/docs/." "$TARGET/usr/share/acestepmusic/docs/"
progress 100 "runtime instalado"
