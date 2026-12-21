#!/usr/bin/env bash
# Validate the relocatable runtime and bundle the few libs that are not universal.
# Runs inside the container runtime recipe after torch + requirements are installed.
#
# Env: PREFIX, WORK, GPU_ARCH (default gfx1102)
set -euo pipefail

PREFIX="${PREFIX:?PREFIX is required}"
WORK="${WORK:?WORK is required}"
GPU_ARCH="${GPU_ARCH:-gfx1102}"
SRC="$WORK/src"
PY="$PREFIX/bin/python3.11"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

[ -x "$PY" ] || die "missing python: $PY"
[ -d "$SRC" ] || die "missing source checkout: $SRC"

log "bundling non-universal runtime libs into the prefix"
mkdir -p "$PREFIX/lib"
for lib in libusb-1.0.so.0 libtbb.so.12; do
  cp -a /usr/lib/x86_64-linux-gnu/${lib}* "$PREFIX/lib/" 2>/dev/null || true
done

log "enforcing removal of the Gradio web UI"
"$PY" -m pip uninstall -y gradio gradio_client >/dev/null 2>&1 || true
if "$PY" -c 'import gradio' >/dev/null 2>&1; then
  die "gradio is still installed in the prefix"
fi

log "python dependency import check"
"$PY" - <<'PY'
import torch, transformers, diffusers, open3d, bpy, trimesh, scipy, numpy
print("torch", torch.__version__, "| hip", torch.version.hip)
print("transformers", transformers.__version__, "| diffusers", diffusers.__version__)
print("numpy", numpy.__version__, "| scipy", scipy.__version__)
print("bpy", bpy.app.version_string, "| open3d", open3d.__version__)
PY

log "bpy GLB export smoke test"
try_bpy() {
  local name="$1" code="$2"
  set +e
  PYTHONFAULTHANDLER=1 "$PY" -c "$code" >/tmp/_bpy_$name.log 2>&1
  local st=$?
  set -e
  echo "   $name: exit=$st"
  [ "$st" -ne 0 ] && tail -n 8 /tmp/_bpy_$name.log || true
  return "$st"
}

BPY_V1='import os,bpy; out="/tmp/_bpy_v1.glb"; bpy.ops.export_scene.gltf(filepath=out); assert os.path.getsize(out)>0; print("ok",flush=True); os._exit(0)'
BPY_V2='import os,bpy; bpy.ops.wm.read_factory_settings(use_empty=False); bpy.ops.mesh.primitive_cube_add(); out="/tmp/_bpy_v2.glb"; bpy.ops.export_scene.gltf(filepath=out); assert os.path.getsize(out)>0; print("ok",flush=True); os._exit(0)'
BPY_V3='import os,bpy; bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.mesh.primitive_cube_add(); out="/tmp/_bpy_v3.glb"; bpy.ops.export_scene.gltf(filepath=out); assert os.path.getsize(out)>0; print("ok",flush=True); os._exit(0)'
BPY_V4='import os,sys; sys.path.insert(0,"/work/src"); from src.rig_package.parser.bpy import BpyParser; a=BpyParser.load(filepath="/work/src/examples/giraffe.glb"); BpyParser.export(a,"/tmp/_bpy_v4.glb"); assert os.path.getsize("/tmp/_bpy_v4.glb")>0; print("ok",flush=True); os._exit(0)'

ok=0
try_bpy v1 "$BPY_V1" && ok=1 || true
try_bpy v2 "$BPY_V2" && ok=1 || true
try_bpy v3 "$BPY_V3" && ok=1 || true
try_bpy v4 "$BPY_V4" && ok=1 || true
if [ "$ok" -ne 1 ]; then
  die "all bpy GLB export variants failed (see /tmp/_bpy_*.log above)"
fi

log "application import smoke test"
cd "$SRC"
PYTHONPATH="$SRC" "$PY" - <<'PY'
import demo
print("demo import OK")
PY

log "cleaning caches"
find "$SRC" -name __pycache__ -type d -prune -exec rm -rf {} + 2>/dev/null || true
rm -rf "$SRC/tmp_gradio" "$SRC/tmp_ckpt" "$SRC/runs"

echo
echo "environment ready: $PREFIX (GPU_ARCH=$GPU_ARCH)"
