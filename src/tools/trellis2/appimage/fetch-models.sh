#!/usr/bin/env bash
# Prepare the HF cache to embed in the AppImage: {MODELS_HF}/hub/models--*.
#
# Copies the four needed repos from SOURCE_HF (default: <project>/data/huggingface)
# and then verifies with model_weights that every pipeline + shape encoder is
# present. Missing public weights are fetched with download_models.py; DINOv3 is
# gated on facebook/, so it must already be present in SOURCE_HF (e.g. the mirror
# seeded at snapshots/<rev>/) or the fetch stops there.
set -euo pipefail

SOURCE_HF="${SOURCE_HF:?}"
MODELS_HF="${MODELS_HF:?}"
PREFIX="${PREFIX:?}"
SRC="${SRC:?}"
GPU_ARCH="${GPU_ARCH:-gfx1102}"

PY="$PREFIX/bin/python3.12"
REPOS="models--microsoft--TRELLIS.2-4B models--microsoft--TRELLIS-image-large models--facebook--dinov3-vitl16-pretrain-lvd1689m models--ZhengPeng7--BiRefNet"

mkdir -p "$MODELS_HF/hub"
for r in $REPOS; do
  if [ ! -d "$MODELS_HF/hub/$r" ]; then
    if [ -d "$SOURCE_HF/hub/$r" ]; then
      echo "copy $r"
      cp -a --no-preserve=ownership "$SOURCE_HF/hub/$r" "$MODELS_HF/hub/"
    fi
  fi
done

check() {
  env PYTHONPATH="$SRC:$SRC/third_party/TRELLIS.2:$SRC/shims" HF_HOME="$MODELS_HF" "$PY" - <<'PY'
import model_weights as mw
keys=[]
for p in ("512","1024","1024_cascade"):
    for k in mw.pipeline_keys(p):
        if k not in keys: keys.append(k)
if "trellis2_shape_enc" not in keys: keys.append("trellis2_shape_enc")
missing=[k for k in keys if not mw.ITEMS[k].present()]
print("missing:", missing)
raise SystemExit(0 if not missing else 1)
PY
}

if ! check; then
  echo "fetching missing public weights with download_models.py (DINOv3 must already be present)"
  env PYTHONPATH="$SRC:$SRC/third_party/TRELLIS.2:$SRC/shims" HF_HOME="$MODELS_HF" \
    "$PY" "$SRC/download_models.py" --pipelines 512 1024 1024_cascade --with-shape-encoder
  check || { echo "weights still incomplete" >&2; exit 1; }
fi
echo "weights ready: $MODELS_HF"
