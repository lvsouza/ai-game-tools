#!/usr/bin/env bash
#
# validate_tools.sh - run each tool through the real stack and collect results.
#
# Keeps the container between runs so a failed tool can be fixed and retried
# without losing installed runtimes. Outputs, logs and the manifest are written
# to validation-results/ for manual review.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(tr -d '[:space:]' < "$ROOT_DIR/VERSION")"
APPIMAGE="${AIGAMETOOLS_TEST_APPIMAGE:-$ROOT_DIR/dist/aigametools-${VERSION}-linux-x86_64.appimage}"
IMAGE="${AIGAMETOOLS_TEST_IMAGE:-aigametools:test}"
WORK="$ROOT_DIR/.build-aigametools/validation-work"
RESULTS="$ROOT_DIR/validation-results/run"
ONLY=""
SKIP_GPU=0
CLEANUP=0
TOKEN="${HF_TOKEN:-}"

export AIGAMETOOLS_DIR="$WORK/home/.aigametools"
export AIGAMETOOLS_BIN_DIR="$WORK/home/bin"
export AIGAMETOOLS_SKIP_PATH_UPDATE=1

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Usage: build/validate_tools.sh [options]

Options:
  --appimage PATH   AppImage to use (default: dist/aigametools-<version>-linux-x86_64.appimage)
  --image IMG       container image (default: aigametools:test)
  --only LIST       piper,mesh,flux,moss,ace,skin,ardy,trellis (comma-separated)
  --results DIR     results directory (default: validation-results/run)
  --token TOKEN     Hugging Face token for TRELLIS.2 (default: $HF_TOKEN or the tool .env)
  --skip-gpu        do not run GPU tools
  --cleanup         stop the container and delete the state at the end
  -h, --help        this help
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
    --results) RESULTS="$2"; shift 2 ;;
    --results=*) RESULTS="${1#*=}"; shift ;;
    --token) TOKEN="$2"; shift 2 ;;
    --token=*) TOKEN="${1#*=}"; shift ;;
    --skip-gpu) SKIP_GPU=1; shift ;;
    --cleanup) CLEANUP=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

[ -x "$APPIMAGE" ] || die "AppImage not found/executable: $APPIMAGE"
command -v docker >/dev/null 2>&1 || die "docker not found"

if [ -z "$TOKEN" ] && [ -f "$ROOT_DIR/src/tools/trellis2/.env" ]; then
  TOKEN="$(sed -n 's/^HF_TOKEN=//p' "$ROOT_DIR/src/tools/trellis2/.env" | head -n1)"
fi

mkdir -p "$RESULTS/outputs" "$RESULTS/logs"
MANIFEST="$RESULTS/manifest.json"
[ -f "$MANIFEST" ] || printf '{"tools": {}}\n' > "$MANIFEST"

selected() {
  [ -z "$ONLY" ] && return 0
  case ",$ONLY," in *",$1,"*) return 0 ;; esac
  return 1
}

gpu_present() {
  { [ -r /dev/kfd ] && [ -d /dev/dri ]; } || command -v nvidia-smi >/dev/null 2>&1
}

has_gpu() {
  [ "$SKIP_GPU" = "1" ] && return 1
  gpu_present
}

cleanup() {
  [ "$CLEANUP" = "1" ] || return 0
  log "cleanup"
  "$APPIMAGE" unsetup --purge >/dev/null 2>&1 || true
}
trap cleanup EXIT

ensure_container() {
  if docker ps --format '{{.Names}}' | grep -qx aigametools; then
    log "reusing the running aigametools container"
    return 0
  fi
  if docker ps -a --format '{{.Names}}' | grep -qx aigametools; then
    docker rm -f aigametools >/dev/null
  fi
  log "setup"
  "$APPIMAGE" setup --image "$IMAGE"
}

record() {
  local tool="$1" status="$2" command="$3" duration="$4" error="${5:-}"
  python3 - "$MANIFEST" "$tool" "$status" "$command" "$duration" "$error" "$RESULTS" <<'PY'
import hashlib, json, os, sys
manifest_path, tool, status, command, duration, error, results = sys.argv[1:8]
with open(manifest_path, encoding="utf-8") as handle:
    data = json.load(handle)
artifacts = []
folder = os.path.join(results, "outputs", tool)
for root, _dirs, names in os.walk(folder):
    for name in sorted(names):
        path = os.path.join(root, name)
        if not os.path.isfile(path):
            continue
        digest = hashlib.sha256(open(path, "rb").read()).hexdigest()
        artifacts.append({
            "name": os.path.relpath(path, folder),
            "size": os.path.getsize(path),
            "sha256": digest,
            "path": os.path.relpath(path, results),
        })
data.setdefault("tools", {})[tool] = {
    "status": status,
    "command": command,
    "duration_s": int(duration or 0),
    "error": error or None,
    "artifacts": artifacts,
    "log": f"logs/{tool}.log",
}
with open(manifest_path, "w", encoding="utf-8") as handle:
    json.dump(data, handle, indent=1, ensure_ascii=False)
    handle.write("\n")

lines = ["# Tool validation", "", f"Results: `{results}`", "", "| Tool | Status | Time | Files | Size |", "|---|---|---|---|---|"]
for name, entry in data.get("tools", {}).items():
    size = sum(int(item.get("size") or 0) for item in entry.get("artifacts", []))
    lines.append(
        f"| {name} | {entry.get('status')} | {entry.get('duration_s', 0)}s | "
        f"{len(entry.get('artifacts', []))} | {size} B |"
    )
lines.append("")
with open(os.path.join(results, "summary.md"), "w", encoding="utf-8") as handle:
    handle.write("\n".join(lines))
print(f"[{tool}] {status}")
PY
}

make_mesh() {
  python3 - "$1" <<'PY'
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
    handle.write("# procedural UV sphere\n")
    for x, y, z in verts:
        handle.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
    for a, b, c, d in faces:
        handle.write(f"f {a} {b} {c} {d}\n")
PY
}

make_png() {
  python3 - "$1" <<'PY'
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
png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
open(sys.argv[1], "wb").write(png)
PY
}

check_file() {
  local file="$1"
  if [ -s "$file" ]; then return 0; fi
  printf 'missing/empty output: %s\n' "$file" >&2
  return 1
}

main() {
  ensure_container
  mkdir -p "$WORK/projects"

  if selected piper; then
    local dir="$RESULTS/outputs/piper"
    local project="$WORK/projects/piper"
    mkdir -p "$dir" && rm -rf "$project" && mkdir -p "$project"
    "$APPIMAGE" deps install pipertts --parts runtime,models >"$RESULTS/logs/piper.log" 2>&1
    local start; start="$(date +%s)"
    if timeout 300 "$APPIMAGE" py '
import aigametools

job = aigametools.audio.speak(
    text="Teste de validação do aigametools.",
    language="pt",
)
aigametools.download(job, dest="speech.wav")
' --project "$project" -o "$dir" >>"$RESULTS/logs/piper.log" 2>&1 \
       && check_file "$dir/speech.wav"; then
      record piper pass "audio.speak" "$(( $(date +%s) - start ))"
    else
      record piper fail "audio.speak" "$(( $(date +%s) - start ))" "see logs/piper.log"
      return 1
    fi
  fi

  if selected mesh; then
    local dir="$RESULTS/outputs/mesh"
    local project="$WORK/projects/mesh"
    mkdir -p "$dir" && rm -rf "$project" && mkdir -p "$project"
    make_mesh "$project/sphere.obj"
    "$APPIMAGE" deps install meshtools --parts runtime >"$RESULTS/logs/mesh.log" 2>&1
    local start; start="$(date +%s)"
    if timeout 900 "$APPIMAGE" py '
import aigametools

clean = aigametools.mesh.cleanup(mesh="sphere.obj", target_faces=5000)
lod = aigametools.mesh.lod(
    mesh=clean.artifacts[0].path,
    levels=2,
    bake_normals=False,
)
aigametools.download(clean, dest="sphere_clean.glb")
aigametools.download(lod, dest="sphere_lod0.glb")
' --project "$project" -o "$dir" >>"$RESULTS/logs/mesh.log" 2>&1 \
       && check_file "$dir/sphere_clean.glb" && check_file "$dir/sphere_lod0.glb"; then
      record mesh pass "mesh.cleanup + mesh.lod" "$(( $(date +%s) - start ))"
    else
      record mesh fail "mesh.cleanup + mesh.lod" "$(( $(date +%s) - start ))" "see logs/mesh.log"
      return 1
    fi
  fi

  if selected flux && has_gpu; then
    local dir="$RESULTS/outputs/flux"
    local project="$WORK/projects/flux"
    mkdir -p "$dir" && rm -rf "$project" && mkdir -p "$project"
    if ! "$APPIMAGE" deps install fluximage qwen3 >"$RESULTS/logs/flux.log" 2>&1; then
      record flux fail "deps install" 0 "see logs/flux.log"
      return 1
    fi
    local start; start="$(date +%s)"
    if timeout 1800 "$APPIMAGE" py '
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
aigametools.download(job, dest="image.png")
' --project "$project" -o "$dir" >>"$RESULTS/logs/flux.log" 2>&1 \
       && check_file "$dir/image.png"; then
      record flux pass "image.create" "$(( $(date +%s) - start ))"
    else
      record flux fail "image.create" "$(( $(date +%s) - start ))" "see logs/flux.log"
      return 1
    fi
  fi

  if selected moss && has_gpu; then
    local dir="$RESULTS/outputs/moss"
    local project="$WORK/projects/moss"
    mkdir -p "$dir" && rm -rf "$project" && mkdir -p "$project"
    if ! "$APPIMAGE" deps install mosssfx >"$RESULTS/logs/moss.log" 2>&1; then
      record moss fail "deps install" 0 "see logs/moss.log"
      return 1
    fi
    local start; start="$(date +%s)"
    if timeout 1800 "$APPIMAGE" py '
import aigametools

job = aigametools.audio.effect(
    prompt="A camera shutter click.",
    seconds=2,
    steps=10,
    seed=42,
)
aigametools.download(job, dest="effect.wav")
' --project "$project" -o "$dir" >>"$RESULTS/logs/moss.log" 2>&1 \
       && check_file "$dir/effect.wav"; then
      record moss pass "audio.effect" "$(( $(date +%s) - start ))"
    else
      record moss fail "audio.effect" "$(( $(date +%s) - start ))" "see logs/moss.log"
      return 1
    fi
  fi

  if selected ace; then
    local dir="$RESULTS/outputs/ace"
    local project="$WORK/projects/ace"
    mkdir -p "$dir" && rm -rf "$project" && mkdir -p "$project"
    if ! "$APPIMAGE" deps install acestepmusic >"$RESULTS/logs/ace.log" 2>&1; then
      record ace fail "deps install" 0 "see logs/ace.log"
      return 1
    fi
    local start; start="$(date +%s)"
    if timeout 2400 "$APPIMAGE" py '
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
aigametools.download(job, dest="music.wav")
' --project "$project" -o "$dir" >>"$RESULTS/logs/ace.log" 2>&1 \
       && check_file "$dir/music.wav"; then
      record ace pass "audio.music" "$(( $(date +%s) - start ))"
    else
      record ace fail "audio.music" "$(( $(date +%s) - start ))" "see logs/ace.log"
      return 1
    fi
  fi

  if selected skin && has_gpu; then
    local dir="$RESULTS/outputs/skin"
    local project="$WORK/projects/skin"
    mkdir -p "$dir" && rm -rf "$project" && mkdir -p "$project"
    make_mesh "$project/sphere.obj"
    if ! "$APPIMAGE" deps install skintokensrig >"$RESULTS/logs/skin.log" 2>&1; then
      record skin fail "deps install" 0 "see logs/skin.log"
      return 1
    fi
    local start; start="$(date +%s)"
    if timeout 1800 "$APPIMAGE" py '
import aigametools

job = aigametools.rig.create(input="sphere.obj", num_beams=1)
aigametools.download(job, dest="rigged.glb")
' --project "$project" -o "$dir" >>"$RESULTS/logs/skin.log" 2>&1 \
       && check_file "$dir/rigged.glb"; then
      record skin pass "rig.create" "$(( $(date +%s) - start ))"
    else
      record skin fail "rig.create" "$(( $(date +%s) - start ))" "see logs/skin.log"
      return 1
    fi
  fi

  if selected ardy && has_gpu; then
    local dir="$RESULTS/outputs/ardy"
    local rigged="$RESULTS/outputs/skin/rigged.glb"
    local project="$WORK/projects/ardy"
    mkdir -p "$dir"
    if [ ! -f "$rigged" ]; then
      log "ardy skipped: needs --only skin,ardy to produce a rigged input"
    else
      rm -rf "$project" && mkdir -p "$project"
      cp "$rigged" "$project/rigged.glb"
      if ! "$APPIMAGE" deps install ardy >"$RESULTS/logs/ardy.log" 2>&1; then
        record ardy fail "deps install" 0 "see logs/ardy.log"
        return 1
      fi
      local start; start="$(date +%s)"
      if timeout 2400 "$APPIMAGE" py '
import aigametools

job = aigametools.animation.ardy(
    target="rigged.glb",
    prompt="A person waves.",
    duration=3,
    seed=42,
)
aigametools.download(job, dest="wave.glb")
' --project "$project" -o "$dir" >>"$RESULTS/logs/ardy.log" 2>&1 \
         && check_file "$dir/wave.glb"; then
        record ardy pass "animation.ardy" "$(( $(date +%s) - start ))"
      else
        record ardy fail "animation.ardy" "$(( $(date +%s) - start ))" "see logs/ardy.log"
        return 1
      fi
    fi
  fi

  if selected trellis && has_gpu; then
    local dir="$RESULTS/outputs/trellis"
    local project="$WORK/projects/trellis"
    mkdir -p "$dir" && rm -rf "$project" && mkdir -p "$project"
    if [ -n "$TOKEN" ]; then
      "$APPIMAGE" deps install trellis2model --token "$TOKEN" >"$RESULTS/logs/trellis.log" 2>&1 || {
        record trellis fail "deps install" 0 "see logs/trellis.log"
        return 1
      }
    else
      "$APPIMAGE" deps install trellis2model >"$RESULTS/logs/trellis.log" 2>&1 || {
        record trellis fail "deps install" 0 "see logs/trellis.log"
        return 1
      }
    fi
    make_png "$project/input.png"
    local start; start="$(date +%s)"
    if timeout 3000 "$APPIMAGE" py '
import aigametools

job = aigametools.model3d.create(
    image="input.png",
    pipeline="512",
    steps=8,
    texture_size="1024",
    decimation=50000,
    profile="low-vram",
    one_sided_remesh=True,
    seed=42,
)
aigametools.download(job, dest="model.glb")
' --project "$project" -o "$dir" >>"$RESULTS/logs/trellis.log" 2>&1 \
       && check_file "$dir/model.glb"; then
      record trellis pass "model3d.create" "$(( $(date +%s) - start ))"
    else
      record trellis fail "model3d.create" "$(( $(date +%s) - start ))" "see logs/trellis.log"
      return 1
    fi
  fi
}

main
