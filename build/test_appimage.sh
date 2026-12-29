#!/usr/bin/env bash
#
# test_appimage.sh - end-to-end tests of the CLI shell + container.
#
# The AppImage is a thin CLI: these tests start the container with a local image
# and exercise the real commands through the API. Each tool section installs
# its runtime/weights first (the downloads are large; use --only to pick).
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(tr -d '[:space:]' < "$ROOT_DIR/VERSION")"
APPIMAGE="${AIGAMETOOLS_TEST_APPIMAGE:-$ROOT_DIR/dist/aigametools-${VERSION}-linux-x86_64.appimage}"
IMAGE="${AIGAMETOOLS_TEST_IMAGE:-aigametools:test}"
TESTS="$ROOT_DIR/.build-aigametools/tests"
HOME_DIR="$TESTS/home"
OUT="$TESTS/out"
LOGS="$TESTS/logs"
PYTHON="${PYTHON:-python3}"
ONLY=""
SKIP_GPU=0
SHELL_ONLY=0
DEPS_ONLY=0
KEEP=0

export AIGAMETOOLS_DIR="$HOME_DIR/.aigametools"
export AIGAMETOOLS_BIN_DIR="$HOME_DIR/bin"
export AIGAMETOOLS_SKIP_PATH_UPDATE=1

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Usage: build/test_appimage.sh [options]

Options:
  --appimage PATH   AppImage to test (default: dist/aigametools-<version>-linux-x86_64.appimage)
  --image IMG       container image (default: aigametools:test)
  --only LIST       piper,flux,ace,moss,skin,ardy,trellis,mesh (comma-separated)
  --skip-gpu        do not run GPU tools
  --shell-only      only setup + info/devices/deps/jobs
  --deps-only       only install the runtimes used by the selected tools
  --keep            keep the container and test directories
  -h, --help        this help

Requires Docker with the compose plugin. The container must not be running
elsewhere (the compose project/container is named aigametools). TRELLIS.2 needs
HF_TOKEN (gated DINOv3 weights).
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --appimage) APPIMAGE="$2"; shift 2 ;;
    --appimage=*) APPIMAGE="${1#*=}"; shift ;;
    --image) IMAGE="$2"; shift 2 ;;
    --image=*) IMAGE="${1#*=}"; shift ;;
    --only) ONLY="$2"; shift 2 ;;
    --only=*) ONLY="${1#*=}"; shift ;;
    --skip-gpu) SKIP_GPU=1; shift ;;
    --shell-only) SHELL_ONLY=1; shift ;;
    --deps-only) DEPS_ONLY=1; shift ;;
    --keep) KEEP=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

[ -x "$APPIMAGE" ] || die "AppImage not found/executable: $APPIMAGE"
command -v docker >/dev/null 2>&1 || die "docker not found"

selected() {
  local name="$1"
  [ -z "$ONLY" ] && return 0
  case ",$ONLY," in *",$name,"*) return 0 ;; esac
  return 1
}

gpu_present() {
  [ -r /dev/kfd ] && [ -d /dev/dri ] && return 0
  command -v nvidia-smi >/dev/null 2>&1 && return 0
  return 1
}

has_gpu() {
  [ "$SKIP_GPU" = "1" ] && return 1
  gpu_present
}

if docker ps --format '{{.Names}}' | grep -qx aigametools; then
  die "a container named 'aigametools' is already running; stop it (aigametools unsetup) or use another environment"
fi

cleanup() {
  if [ "$KEEP" = "1" ]; then
    log "keeping the container (--keep)"
    return
  fi
  "$APPIMAGE" unsetup --purge >/dev/null 2>&1 || true
}
trap cleanup EXIT

if [ "$KEEP" != "1" ]; then
  rm -rf "$HOME_DIR"
fi
rm -rf "$OUT" "$LOGS"
mkdir -p "$HOME_DIR" "$OUT" "$LOGS"
: > "$TESTS/summary.txt"

summary_line() { printf '%s\n' "$*" | tee -a "$TESTS/summary.txt"; }

run_timed() {
  local name="$1" timeout_s="$2"
  shift 2
  local log_file="$LOGS/$name.log"
  local start end status=0
  start="$(date +%s)"
  {
    printf 'CMD:'
    printf ' %q' "$@"
    printf '\n\n'
    timeout "${timeout_s}s" "$@"
  } >"$log_file" 2>&1 || status=$?
  end="$(date +%s)"
  printf '%s\t%s\t%s\n' "$name" "$status" "$((end - start))" > "$TESTS/.last"
  return "$status"
}

check_wav() {
  local file="$1"
  [ -s "$file" ] || die "audio missing/empty: $file"
  file "$file" | grep -qi 'WAVE audio' || file "$file" | grep -qi 'FLAC' || die "unexpected format: $file"
}

check_image() {
  local file="$1"
  [ -s "$file" ] || die "image missing/empty: $file"
  if command -v identify >/dev/null 2>&1; then
    identify "$file" >/dev/null 2>&1 || die "invalid image: $file"
  fi
}

check_glb() {
  local file="$1"
  [ -s "$file" ] || die "GLB missing/empty: $file"
  [ "$(stat -c %s "$file")" -gt 1000 ] || die "GLB too small: $file"
  head -c 4 "$file" | grep -q 'glTF' || die "invalid GLB signature: $file"
}

make_test_mesh() {
  "$PYTHON" - "$1" <<'PY'
import math, sys
path = sys.argv[1]
seg, rings = 24, 16
verts, faces = [], []
for i in range(rings + 1):
    theta = math.pi * i / rings
    for j in range(seg):
        phi = 2 * math.pi * j / seg
        verts.append((math.sin(theta) * math.cos(phi), math.cos(theta), math.sin(theta) * math.sin(phi)))
for i in range(rings):
    for j in range(seg):
        a = i * seg + j + 1
        b = i * seg + (j + 1) % seg + 1
        c = (i + 1) * seg + (j + 1) % seg + 1
        d = (i + 1) * seg + j + 1
        faces.append((a, b, c, d))
with open(path, "w", encoding="utf-8") as handle:
    handle.write("# procedural UV sphere (test fixture)\n")
    for x, y, z in verts:
        handle.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
    for a, b, c, d in faces:
        handle.write(f"f {a} {b} {c} {d}\n")
PY
}

make_test_png() {
  "$PYTHON" - "$1" <<'PY'
import struct, sys, zlib
w = h = 512
rows = []
for y in range(h):
    row = bytearray([0])
    for x in range(w):
        dx, dy = x - w / 2, y - h / 2
        inside = dx * dx + dy * dy < (w * 0.3) ** 2
        row += bytes((210, 110, 50)) if inside else bytes((245, 245, 245))
    rows.append(bytes(row))
raw = b"".join(rows)
def chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
png = b"\x89PNG\r\n\x1a\n"
png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
png += chunk(b"IDAT", zlib.compress(raw, 9))
png += chunk(b"IEND", b"")
open(sys.argv[1], "wb").write(png)
PY
}

install_dep() {
  local tool="$1"
  shift
  log "deps install $tool $*"
  "$APPIMAGE" deps install "$tool" "$@"
}

run_piper() {
  selected piper || return 0
  log "Piper (CPU)"
  install_dep pipertts --parts runtime,models
  [ "$DEPS_ONLY" = "1" ] && return 0
  local project="$TESTS/projects/piper"
  rm -rf "$project" && mkdir -p "$project"
  run_timed piper 300 "$APPIMAGE" py '
import aigametools

job = aigametools.audio.speak(
    text="Teste de build do aigametools.",
    language="pt",
    length_scale=1.0,
)
aigametools.download(job, dest="piper.wav")
' --project "$project" -o "$OUT" \
    || die "piper failed (see $LOGS/piper.log)"
  check_wav "$OUT/piper.wav"
  summary_line "piper OK $(stat -c %s "$OUT/piper.wav") bytes"
}

run_flux() {
  selected flux || return 0
  has_gpu || return 0
  log "FLUX (Vulkan/GPU)"
  install_dep fluximage qwen3
  [ "$DEPS_ONLY" = "1" ] && return 0
  local project="$TESTS/projects/flux"
  rm -rf "$project" && mkdir -p "$project"
  run_timed flux 1800 "$APPIMAGE" py '
import aigametools

job = aigametools.image.create(
    prompt="a small red cube on a white background",
    preset="fast",
    profile="distilled",
    width=512,
    height=512,
    steps=4,
    seed=42,
)
aigametools.download(job, dest="flux.png")
' --project "$project" -o "$OUT" \
    || die "flux failed (see $LOGS/flux.log)"
  check_image "$OUT/flux.png"
  summary_line "flux OK $(stat -c %s "$OUT/flux.png") bytes"
}

run_ace() {
  selected ace || return 0
  log "ACE-Step (CPU)"
  install_dep acestepmusic
  [ "$DEPS_ONLY" = "1" ] && return 0
  local project="$TESTS/projects/ace"
  rm -rf "$project" && mkdir -p "$project"
  run_timed ace 2400 "$APPIMAGE" py '
import aigametools

try:
    job = aigametools.audio.music(
        prompt="short calm piano melody",
        duration=10,
        steps=8,
        seed=42,
        format="wav",
    )
except aigametools.JobError:
    job = aigametools.audio.music(
        prompt="short calm piano melody",
        duration=10,
        steps=8,
        seed=42,
        no_lm=True,
        format="wav",
    )
aigametools.download(job, dest="ace.wav")
' --project "$project" -o "$OUT" \
    || die "ace failed (see $LOGS/ace.log)"
  check_wav "$OUT/ace.wav"
  summary_line "ace OK $(stat -c %s "$OUT/ace.wav") bytes"
}

run_moss() {
  selected moss || return 0
  has_gpu || return 0
  log "MOSS SoundEffect (GPU)"
  install_dep mosssfx
  [ "$DEPS_ONLY" = "1" ] && return 0
  local project="$TESTS/projects/moss"
  rm -rf "$project" && mkdir -p "$project"
  run_timed moss 1800 "$APPIMAGE" py '
import aigametools

job = aigametools.audio.effect(
    prompt="A camera shutter click.",
    seconds=2,
    steps=10,
    seed=42,
)
aigametools.download(job, dest="moss.wav")
' --project "$project" -o "$OUT" \
    || die "moss failed (see $LOGS/moss.log)"
  check_wav "$OUT/moss.wav"
  summary_line "moss OK $(stat -c %s "$OUT/moss.wav") bytes"
}

run_skin() {
  selected skin || return 0
  has_gpu || return 0
  log "SkinTokens (GPU)"
  install_dep skintokensrig
  [ "$DEPS_ONLY" = "1" ] && return 0
  local project="$TESTS/projects/skin"
  rm -rf "$project" && mkdir -p "$project"
  make_test_mesh "$project/sphere_rig.obj"
  run_timed skin 1800 "$APPIMAGE" py '
import aigametools

job = aigametools.rig.create(input="sphere_rig.obj", num_beams=1)
aigametools.download(job, dest="model_rigged.glb")
' --project "$project" -o "$OUT" \
    || die "skin failed (see $LOGS/skin.log)"
  check_glb "$OUT/model_rigged.glb"
  summary_line "skin OK $(stat -c %s "$OUT/model_rigged.glb") bytes"
}

run_ardy() {
  selected ardy || return 0
  has_gpu || return 0
  log "ARDY (GPU)"
  install_dep ardy
  [ "$DEPS_ONLY" = "1" ] && return 0
  if [ ! -f "$OUT/model_rigged.glb" ]; then
    summary_line "ardy skipped (needs a rigged model: include skin in --only)"
    return 0
  fi
  local project="$TESTS/projects/ardy"
  rm -rf "$project" && mkdir -p "$project"
  cp "$OUT/model_rigged.glb" "$project/model_rigged.glb"
  run_timed ardy 2400 "$APPIMAGE" py '
import aigametools

job = aigametools.animation.ardy(
    target="model_rigged.glb",
    prompt="A person waves.",
    duration=3,
    seed=42,
)
aigametools.download(job, dest="ardy_wave.glb")
' --project "$project" -o "$OUT" \
    || die "ardy failed (see $LOGS/ardy.log)"
  check_glb "$OUT/ardy_wave.glb"
  summary_line "ardy OK $(stat -c %s "$OUT/ardy_wave.glb") bytes"
}

run_trellis() {
  selected trellis || return 0
  has_gpu || return 0
  log "TRELLIS.2 (GPU)"
  if [ -n "${HF_TOKEN:-}" ]; then
    install_dep trellis2model --token "$HF_TOKEN"
  else
    install_dep trellis2model
  fi
  [ "$DEPS_ONLY" = "1" ] && return 0
  local project="$TESTS/projects/trellis"
  rm -rf "$project" && mkdir -p "$project"
  make_test_png "$project/trellis_input.png"
  run_timed trellis 3000 "$APPIMAGE" py '
import aigametools

try:
    job = aigametools.model3d.create(
        image="trellis_input.png",
        pipeline="512",
        steps=8,
        texture_size="1024",
        decimation=50000,
        profile="low-vram",
        one_sided_remesh=True,
        seed=42,
    )
except aigametools.JobError:
    job = aigametools.model3d.create(
        image="trellis_input.png",
        pipeline="512",
        steps=4,
        texture_size="1024",
        decimation=20000,
        profile="low-vram",
        one_sided_remesh=True,
        seed=42,
    )
aigametools.download(job, dest="model.glb")
' --project "$project" -o "$OUT" \
    || die "trellis failed (see $LOGS/trellis.log)"
  check_glb "$OUT/model.glb"
  summary_line "trellis OK $(stat -c %s "$OUT/model.glb") bytes"
}

run_mesh() {
  selected mesh || return 0
  log "meshtools (Blender, CPU)"
  install_dep meshtools --parts runtime
  [ "$DEPS_ONLY" = "1" ] && return 0
  local project="$TESTS/projects/mesh"
  rm -rf "$project" && mkdir -p "$project"
  make_test_mesh "$project/sphere.obj"
  cp "$ROOT_DIR/src/tools/mesh-tools/tests/fixtures/meshopt_basic.glb" "$project/meshopt_basic.glb"
  run_timed mesh-cleanup 900 "$APPIMAGE" py '
import aigametools

clean = aigametools.mesh.cleanup(mesh="sphere.obj", target_faces=5000)
lod = aigametools.mesh.lod(
    mesh=clean.artifacts[0].path,
    levels=2,
    bake_normals=False,
)
meshopt = aigametools.mesh.cleanup(mesh="meshopt_basic.glb")
aigametools.download(clean, dest="sphere_clean.glb")
aigametools.download(lod, dest="sphere_lod0.glb")
aigametools.download(meshopt, dest="meshopt_clean.glb")
' --project "$project" -o "$OUT" \
    || die "mesh cleanup/lod failed (see $LOGS/mesh-cleanup.log)"
  check_glb "$OUT/sphere_clean.glb"
  check_glb "$OUT/sphere_lod0.glb"
  check_glb "$OUT/meshopt_clean.glb"
  "$PYTHON" - "$OUT/meshopt_clean.glb" <<'PY'
import json, struct, sys
data = open(sys.argv[1], "rb").read()
length = struct.unpack_from("<I", data, 12)[0]
doc = json.loads(data[20:20 + length])
exts = set(doc.get("extensionsUsed") or []) | set(doc.get("extensionsRequired") or [])
assert not ({"EXT_meshopt_compression", "KHR_meshopt_compression"} & exts), exts
PY
  summary_line "mesh OK $(stat -c %s "$OUT/sphere_clean.glb") bytes"
}

main() {
  log "appimage: $APPIMAGE"
  log "image:    $IMAGE"
  log "setup"
  "$APPIMAGE" setup --image "$IMAGE"

  log "shell commands"
  "$APPIMAGE" version > "$LOGS/version.txt"
  "$APPIMAGE" help > "$LOGS/help.txt"
  "$APPIMAGE" info --json > "$LOGS/info.json"
  "$PYTHON" - "$LOGS/info.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
assert data.get("mode") == "container", data
assert data.get("outputs_dir"), data
print("info: container API OK")
PY
  "$APPIMAGE" devices > "$LOGS/devices.txt"
  "$APPIMAGE" deps status > "$LOGS/deps.txt"
  "$APPIMAGE" jobs list > "$LOGS/jobs.txt"
  "$APPIMAGE" ui > "$LOGS/ui.txt"

  if [ "$SHELL_ONLY" != "1" ]; then
    run_piper
    run_mesh
    run_flux
    run_moss
    run_ace
    run_skin
    run_ardy
    run_trellis
  fi

  log "summary"
  cat "$TESTS/summary.txt"
  printf 'logs: %s\n' "$LOGS"
}

main
