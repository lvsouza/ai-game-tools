#!/usr/bin/env bash
# Build the relocatable TRELLIS.2 runtime into PREFIX.
#
# PREFIX must already contain the standalone CPython with torch/torchvision
# (ROCm or CUDA). This script installs the lock dependencies, clones the pinned
# third_party sources, applies the patches and builds the GPU extensions for
# GPU_ARCH. On AMD it drops the ROCm devel tree (compile-time only) after
# verifying the runtime still imports.
#
# Env: PREFIX, WORK, AIGAMETOOLS_GPU_VENDOR (amd|nvidia), GPU_ARCH,
#      CUDA_HOME (NVIDIA), MAX_JOBS (default 8)
set -euo pipefail

PREFIX="${PREFIX:?PREFIX is required}"
WORK="${WORK:?WORK is required}"
GPU_VENDOR="${AIGAMETOOLS_GPU_VENDOR:-amd}"
if [ -z "${GPU_ARCH:-}" ]; then
  if [ "$GPU_VENDOR" = "nvidia" ]; then GPU_ARCH=8.9; else GPU_ARCH=gfx1102; fi
fi
MAX_JOBS="${MAX_JOBS:-8}"
SRC="$WORK/src"
TP="$SRC/third_party"
PY="$PREFIX/bin/python3.12"
SP="$PREFIX/lib/python3.12/site-packages"
ROCM_DEVEL="$SP/_rocm_sdk_devel"
CONSTRAINTS="${AIGAMETOOLS_CONSTRAINTS:-/work/constraints-common.txt}"
PATCH_RUNS="${AIGAMETOOLS_PATCH_RUNS:-/work/patch-runs-dir.py}"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

[ -x "$PY" ] || die "missing python: $PY"
[ -d "$SRC" ] || die "missing source checkout: $SRC"

if [ "$GPU_VENDOR" = "nvidia" ]; then
  [ -n "${CUDA_HOME:-}" ] && [ -x "$CUDA_HOME/bin/nvcc" ] ||     die "missing CUDA toolkit: set CUDA_HOME with bin/nvcc (install the nvidia runtime deps first)"
  export PATH="$CUDA_HOME/bin:$PREFIX/bin:$PATH"
  export CUDA_PATH="$CUDA_HOME"
  export TORCH_CUDA_ARCH_LIST="${TORCH_CUDA_ARCH_LIST:-$GPU_ARCH}"
  export FORCE_CUDA=1 MAX_JOBS
  export PYTORCH_CUDA_ALLOC_CONF="${PYTORCH_CUDA_ALLOC_CONF:-expandable_segments:True}"
else
  [ -d "$ROCM_DEVEL" ] || die "missing ROCm devel tree: $ROCM_DEVEL (run rocm-sdk init first)"
  export PATH="$ROCM_DEVEL/bin:$PREFIX/bin:$PATH"
  export ROCM_HOME="$ROCM_DEVEL" ROCM_PATH="$ROCM_DEVEL" HIP_PATH="$ROCM_DEVEL" HIP_HOME="$ROCM_DEVEL" CUDA_HOME="$ROCM_DEVEL"
  export PYTORCH_ROCM_ARCH="$GPU_ARCH" AMDGPU_TARGETS="$GPU_ARCH" HCC_AMDGPU_TARGET="$GPU_ARCH"
  export GPU_ARCHS="$GPU_ARCH" FORCE_CUDA=1 BUILD_TARGET=rocm MAX_JOBS
  export TORCH_BLAS_PREFER_HIPBLASLT=0 TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1
fi

if [ -f "$PATCH_RUNS" ]; then
  "$PY" "$PATCH_RUNS" "$SRC"
fi

pip_install() { "$PY" -m pip install --break-system-packages --no-cache-dir --constraint "$CONSTRAINTS" "$@"; }

log "python dependencies (locked)"
pip_install -r "$SRC/requirements-lock.txt"
pip_install --no-deps "git+https://github.com/EasternJournalist/utils3d.git@9a4eb15e4021b67b12c460c7057d642626897ec8"
# Optional Pixal3D imports; failures must not stop the TRELLIS.2 build.
pip_install --no-deps "moge @ git+https://github.com/microsoft/MoGe.git@74fbce054ebed49800de42d0ad0e83495065719a" || true
pip_install --no-deps "utils3d-moge @ git+https://github.com/EasternJournalist/utils3d-moge.git@62f09d58509485564e24d5d9f6aac9ee9ebc0c37" || true

# name | url | commit | patch prefix
SOURCES=(
  "TRELLIS.2|https://github.com/microsoft/TRELLIS.2.git|75fbf0183001ed9876c8dbb35de6b68552ee08bd|trellis2-"
  "CuMesh|https://github.com/JeffreyXiang/CuMesh.git|12289e1062f0603f2f0d0771b02e1395d247f26f|cumesh-"
  "FlexGEMM|https://github.com/JeffreyXiang/FlexGEMM.git|6dd94a859c26ee8246888502eada3dd8ad85532e|flexgemm-"
  "cubvh|https://github.com/ashawkey/cubvh.git|de1badf89b54975d407c42a02a47d41fa149e486|cubvh-"
  "meshoptimizer|https://github.com/zeux/meshoptimizer.git|9e1f07b159d3cb777f1c67ed31fc11fd117986f4|meshoptimizer-"
)

log "pinned sources + patches"
mkdir -p "$TP"
for spec in "${SOURCES[@]}"; do
  IFS='|' read -r name url commit prefix <<< "$spec"
  dir="$TP/$name"
  if [ ! -d "$dir/.git" ]; then git clone -q "$url" "$dir"; fi
  git -C "$dir" checkout -q -f --detach "$commit"
  git -C "$dir" clean -q -fd
  git -C "$dir" submodule update -q --init --recursive --force
  for p in "$SRC"/patches/"$prefix"*.patch; do
    [ -e "$p" ] || continue
    git -C "$dir" apply "$p"
  done
  echo "   $name @ $commit"
done

log "GPU extensions for $GPU_ARCH ($GPU_VENDOR, this can take a while)"
for name in CuMesh FlexGEMM TRELLIS.2/o-voxel; do
  echo "   $name"
  rm -rf "$TP/$name/build" "$TP/$name"/*.egg-info
  pip_install --no-build-isolation --no-deps --force-reinstall "$TP/$name"
done

log "cubvh (optional GPU BVH)"
rm -rf "$TP/cubvh/build" "$TP/cubvh"/*.egg-info
if ! pip_install --no-build-isolation --no-deps --force-reinstall "$TP/cubvh"; then
  "$PY" -m pip uninstall -y --break-system-packages cubvh >/dev/null 2>&1 || true
  echo "   WARNING: cubvh did not build; export falls back to libigl CPU"
fi

log "meshoptimizer (CPU simplifier)"
mkdir -p "$TP/meshoptimizer/build"
c++ -O3 -ffp-contract=off -std=c++11 -shared -fPIC "$TP/meshoptimizer"/src/*.cpp \
  -o "$TP/meshoptimizer/build/libmeshoptimizer.so"

log "patch FlexGEMM for GPU-less import checks during the Docker build"
GF_UTILS="$SP/flex_gemm/kernels/triton/utils.py"
if [ -f "$GF_UTILS" ]; then
  "$PY" - "$GF_UTILS" <<'PYEOF'
import sys
path = sys.argv[1]
text = open(path, encoding="utf-8").read()
text = text.replace(
    "def get_gpu_name():\n    return torch.cuda.get_device_name()",
    "def get_gpu_name():\n    try:\n        return torch.cuda.get_device_name()\n    except Exception:\n        return \"unknown\"",
)
text = text.replace(
    "def get_platform_name():\n    if torch.cuda.is_available():\n        if getattr(torch.version, 'hip', None) is not None:\n            return 'hip'\n        return 'cuda'\n    return 'unknown'",
    "def get_platform_name():\n    if getattr(torch.version, 'hip', None) is not None:\n        return 'hip'\n    if torch.cuda.is_available():\n        return 'cuda'\n    return 'unknown'",
)
open(path, "w", encoding="utf-8").write(text)
PYEOF
fi

log "runtime import check"
PYTHONPATH="$SRC:$TP/TRELLIS.2:$SRC/shims" "$PY" - <<'PY'
import torch, cumesh, flex_gemm, o_voxel, o_voxel.postprocess, utils3d
if torch.cuda.is_available():
    p = torch.cuda.get_device_properties(0)
    arch = getattr(p, "gcnArchName", None) or "%d.%d" % torch.cuda.get_device_capability(0)
    print("torch", torch.__version__, "| gpu", p.name, arch)
else:
    print("torch", torch.__version__, "| GPU not available during build")
print("extensions import OK")
PY

if [ "$GPU_VENDOR" != "nvidia" ]; then
  log "dropping the ROCm devel tree (compile-time only) and re-checking"
  mv "$ROCM_DEVEL" "$ROCM_DEVEL.off"
  if PYTHONPATH="$SRC:$TP/TRELLIS.2:$SRC/shims" "$PY" - <<'PY'
import torch, cumesh, flex_gemm, o_voxel, o_voxel.postprocess
print("runtime import OK without devel")
PY
  then
    rm -rf "$ROCM_DEVEL.off"
  else
    mv "$ROCM_DEVEL.off" "$ROCM_DEVEL"
    die "extensions need the ROCm devel tree at runtime; keeping it"
  fi
fi

echo
echo "environment ready: $PREFIX"
