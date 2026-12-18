#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

TRELLIS_COMMIT="${TRELLIS_COMMIT:-577fb7c8f57be2202d149188059ed5f76610f1a9}"
TORCH_PIN="${TORCH_PIN:-2.14.0+rocm10.2.0}"
TORCHVISION_PIN="${TORCHVISION_PIN:-0.29.0+rocm10.2.0}"
ROCM_PIN="${ROCM_PIN:-10.2.0}"
PAYLOAD="$TARGET/usr/share/trellis2model"
PY="$PAYLOAD/python"
WORK="$CACHE/trellis2-work"
SRC="$WORK/src"

step "TRELLIS.2: dependências de build"
apt_install git curl ca-certificates build-essential pkg-config tar gzip \
  python3 python3-venv python3-dev libjpeg-dev zlib1g-dev \
  libgl1 libglib2.0-0 libnuma1 libdrm2 libelf1 libpciaccess0 libgomp1 \
  ninja-build

step "TRELLIS.2: Python 3.12 + PyTorch ($(gpu_vendor), ${GPU_ARCH:-auto})"
python_venv 3.12 "$PY"
if [ "$(gpu_vendor)" = "nvidia" ]; then
  install_torch "$PY/bin/python3.12" \
    "torch==${TORCH_BASE_VERSION}" "torchvision==${TORCHVISION_BASE_VERSION}"
  step "TRELLIS.2: toolkit CUDA vendorizado"
  cuda_toolkit >/dev/null
else
  install_torch "$PY/bin/python3.12" \
    "torch[device-${GPU_ARCH}]==${TORCH_PIN}" \
    "torchvision[device-${GPU_ARCH}]==${TORCHVISION_PIN}" \
    "rocm[libraries,devel,device-${GPU_ARCH}]==${ROCM_PIN}"
  "$PY/bin/rocm-sdk" init
fi
torch_assert_gpu "$PY/bin/python3.12"

step "TRELLIS.2: código upstream @ $TRELLIS_COMMIT"
mkdir -p "$WORK"
if [ ! -d "$SRC/.git" ]; then
  rm -rf "$SRC"
  git clone --quiet https://github.com/4lbi3/trellis2-consumer.git "$SRC"
fi
git -C "$SRC" checkout -q "$TRELLIS_COMMIT"
for f in "$SRC/requirements-lock.txt" "$SRC/requirements.txt"; do
  if [ -f "$f" ]; then
    grep -viE '^(gradio|gradio[-_]client)([<>=!~].*)?$' "$f" > "$f.tmp" || true
    mv "$f.tmp" "$f"
  fi
done

CONSTRAINTS="$COMMON_ASSETS/constraints-common.txt"
[ -f "$CONSTRAINTS" ] || die "constraints-common.txt ausente"
AIGAMETOOLS_CONSTRAINTS="$CONSTRAINTS" \
  "$PY/bin/python3.12" "$ASSETS/trellis2model/apply-constraints.py" \
  "$SRC/requirements-lock.txt" "$SRC/requirements.txt"

step "TRELLIS.2: dependências e extensões HIP (pode demorar bastante)"
PREFIX="$PY" WORK="$WORK" GPU_ARCH="$GPU_ARCH" MAX_JOBS="$MAX_JOBS" \
  AIGAMETOOLS_CONSTRAINTS="$CONSTRAINTS" \
  AIGAMETOOLS_PATCH_RUNS="$ASSETS/trellis2model/patch-runs-dir.py" \
  bash "$ASSETS/trellis2model/build-env.sh"

rm -f "$SRC/app.py"
rm -rf "$SRC/.git" "$SRC/runs" "$SRC/cache"
rm -rf "$PAYLOAD/src"
mv "$SRC" "$PAYLOAD/src"

step "TRELLIS.2: wrappers"
install_wrapper "$TARGET/usr/bin/trellis2model"
cp -a "$ASSETS/trellis2model/schema.json" "$PAYLOAD/schema.json"
mkdir -p "$PAYLOAD/docs"
cp -a "$ASSETS/trellis2model/docs/." "$PAYLOAD/docs/"
progress 100 "runtime instalado"
