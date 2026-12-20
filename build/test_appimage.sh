#!/usr/bin/env bash
#
# test_appimage.sh - sequential smoke/generation tests for AIGameTools.
#
# One tool at a time. GPU jobs require /dev/kfd + /dev/dri and an idle KFD.
# All outputs/logs stay under .build-aigametools/tests.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APPIMAGE="${AIGAMETOOLS_TEST_APPIMAGE:-$ROOT_DIR/AIGameTools-x86_64.AppImage}"
TESTS="$ROOT_DIR/.build-aigametools/tests"
OUT="$TESTS/out"
DATA="$TESTS/data"
LOGS="$TESTS/logs"
UI_PORT="${AIGAMETOOLS_TEST_UI_PORT:-17880}"
PYTHON="${PYTHON:-python3}"
LOCK="$TESTS/.lock"
STATE="$DATA/state"

mkdir -p "$OUT" "$DATA" "$LOGS"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }
summary_line() { printf '%s\n' "$*" >> "$TESTS/summary.txt"; }

# Procedural test fixtures (generated locally, no third-party assets).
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

usage() {
  cat <<'EOF'
Usage: build/test_appimage.sh [options]

  --appimage PATH   AppImage to test (default: AIGameTools-x86_64.AppImage)
  --only LIST       piper,flux,ace,moss,skin,trellis,mesh,ui
  --no-ui           do not run the UI test
  --skip-gpu        do not run flux/moss/skin/trellis
  --shell-only      test only the shell (info, deps status and UI), without generating
  --deps-only       only download/install tool dependencies in $STATE
  -h, --help        this help
EOF
}

ONLY=""
WITH_UI=1
SKIP_GPU=0
SHELL_ONLY=0
DEPS_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --appimage) [ $# -ge 2 ] || die "--appimage requires a value"; APPIMAGE="$2"; shift 2 ;;
    --appimage=*) APPIMAGE="${1#*=}"; shift ;;
    --only) [ $# -ge 2 ] || die "--only requires a value"; ONLY="$2"; shift 2 ;;
    --only=*) ONLY="${1#*=}"; shift ;;
    --no-ui) WITH_UI=0; shift ;;
    --skip-gpu) SKIP_GPU=1; shift ;;
    --shell-only) SHELL_ONLY=1; shift ;;
    --deps-only) DEPS_ONLY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

[ -x "$APPIMAGE" ] || die "AppImage not found/executable: $APPIMAGE"

exec 9>"$LOCK"
if ! flock -n 9; then
  die "another test run is already in progress ($LOCK)"
fi

: > "$TESTS/summary.txt"

selected() {
  local name="$1"
  [ -z "$ONLY" ] && return 0
  case ",$ONLY," in *",$name,"*) return 0 ;; esac
  return 1
}

host_snapshot() {
  local label="$1"
  {
    printf '\n--- %s ---\n' "$label"
    date -u +%Y-%m-%dT%H:%M:%SZ
    free -h || true
    df -h "$ROOT_DIR" | tail -1 || true
    if command -v amd-smi >/dev/null 2>&1; then amd-smi monitor -v 2>&1 | head -5 || true; fi
    if command -v rocm-smi >/dev/null 2>&1; then rocm-smi --showpids 2>&1 | sed -n '/KFD Processes/,$p' | head -12 || true; fi
  }
}

gpu_idle_check() {
  if [ -r /dev/kfd ] && [ -d /dev/dri ]; then
    local out
    out="$(rocm-smi --showpids 2>&1 || true)"
    if ! printf '%s' "$out" | grep -q 'No KFD PIDs currently running'; then
      printf '%s\n' "$out" >&2
      die "active KFD processes; refusing to run the test in parallel"
    fi
    return 0
  fi
  if command -v nvidia-smi >/dev/null 2>&1; then
    local procs
    procs="$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null || true)"
    if [ -n "$procs" ]; then
      printf '%s\n' "$procs" >&2
      die "active CUDA processes; refusing to run the test in parallel"
    fi
    return 0
  fi
  die "GPU unavailable: neither /dev/kfd+/dev/dri (AMD) nor nvidia-smi (NVIDIA)"
}

wait_after_job() {
  sleep 8
  gpu_idle_check || true
}

run_timed() {
  local name="$1" timeout_s="$2"
  shift 2
  local log="$LOGS/$name.log"
  local start end status=0
  start="$(date +%s)"
  {
    printf 'CMD:'
    printf ' %q' "$@"
    printf '\n\n'
    /usr/bin/time -v timeout "${timeout_s}s" "$@"
  } >"$log" 2>&1 || status=$?
  end="$(date +%s)"
  printf '%s\t%s\t%s\n' "$name" "$status" "$((end-start))" > "$TESTS/.last"
  return "$status"
}

check_audio() {
  local file="$1"
  [ -s "$file" ] || die "audio missing/empty: $file"
  file "$file" | grep -qi 'WAVE audio' || file "$file" | grep -qi 'FLAC' || die "unexpected format: $file"
  if command -v ffprobe >/dev/null 2>&1; then
    ffprobe -v error -show_entries format=duration,format_name -of default=nw=1 "$file" >> "$LOGS/ffprobe.log" 2>&1 || die "ffprobe failed: $file"
  fi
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

run_piper() {
  selected piper || return 0
  log "Piper (CPU)"
  host_snapshot "piper before"
  local dir="$OUT/piper" data="$STATE"
  mkdir -p "$dir" "$data"
  AIGAMETOOLS_DATA_DIR="$data" run_timed piper 120 \
    "$APPIMAGE" audio speak --text "Teste de build do aigametools." --language pt \
    --length-scale 1.0 -o "$dir/piper.wav" || die "piper failed (see $LOGS/piper.log)"
  check_audio "$dir/piper.wav"
  summary_line "piper OK $(stat -c %s "$dir/piper.wav") bytes $(cat "$TESTS/.last" | cut -f3)s"
}

run_flux() {
  selected flux || return 0
  [ "$SKIP_GPU" = "1" ] && return 0
  log "FLUX (Vulkan/GPU)"
  gpu_idle_check
  host_snapshot "flux before"
  local dir="$OUT/flux" data="$STATE"
  mkdir -p "$dir" "$data"
  AIGAMETOOLS_DATA_DIR="$data" run_timed flux 900 \
    "$APPIMAGE" image create --prompt "a small red cube on a white background" \
    --preset fast --profile distilled --width 512 --height 512 --steps 4 \
    --seed 42 -o "$dir/flux.png" --json || die "flux failed (see $LOGS/flux.log)"
  check_image "$dir/flux.png"
  summary_line "flux OK $(stat -c %s "$dir/flux.png") bytes $(cat "$TESTS/.last" | cut -f3)s"
  wait_after_job
}

run_ace() {
  selected ace || return 0
  log "ACE-Step (CPU)"
  host_snapshot "ace before"
  local dir="$OUT/ace" data="$STATE"
  mkdir -p "$dir" "$data"
  AIGAMETOOLS_DATA_DIR="$data" run_timed ace 1800 \
    "$APPIMAGE" audio music --prompt "short calm piano melody" --duration 10 \
    --steps 8 --seed 42 --format wav -o "$dir/ace.wav" --json \
    || { log "ACE failed; retrying with --no-lm"; \
         AIGAMETOOLS_DATA_DIR="$data" run_timed ace-nolm 1800 \
           "$APPIMAGE" audio music --prompt "short calm piano melody" --duration 10 \
           --steps 8 --seed 42 --no-lm --format wav -o "$dir/ace.wav" --json \
           || die "ace failed (see $LOGS/ace.log and $LOGS/ace-nolm.log)"; }
  check_audio "$dir/ace.wav"
  summary_line "ace OK $(stat -c %s "$dir/ace.wav") bytes"
}

run_moss() {
  selected moss || return 0
  [ "$SKIP_GPU" = "1" ] && return 0
  log "MOSS SoundEffect (ROCm)"
  gpu_idle_check
  host_snapshot "moss before"
  local dir="$OUT/moss" data="$STATE"
  mkdir -p "$dir" "$data"
  AIGAMETOOLS_DATA_DIR="$data" run_timed moss 1200 \
    "$APPIMAGE" audio effect "A camera shutter click." --seconds 2 --steps 10 \
    --seed 42 -o "$dir/moss.wav" --json || die "moss failed (see $LOGS/moss.log)"
  check_audio "$dir/moss.wav"
  summary_line "moss OK $(stat -c %s "$dir/moss.wav") bytes $(cat "$TESTS/.last" | cut -f3)s"
  wait_after_job
}

run_skin() {
  selected skin || return 0
  [ "$SKIP_GPU" = "1" ] && return 0
  log "SkinTokens (ROCm)"
  gpu_idle_check
  host_snapshot "skin before"
  local dir="$OUT/skin" data="$STATE"
  mkdir -p "$dir" "$data"
  local input="$dir/sphere.obj"
  make_test_mesh "$input"
  AIGAMETOOLS_DATA_DIR="$data" run_timed skin 1500 \
    "$APPIMAGE" rig create "$input" -o "$dir/model_rigged.glb" --num-beams 1 --json \
    || die "skin failed (see $LOGS/skin.log)"
  check_glb "$dir/model_rigged.glb"
  AIGAMETOOLS_DATA_DIR="$data" timeout 180 "$APPIMAGE" rig inspect "$dir/model_rigged.glb" --json \
    > "$LOGS/skin-inspect.log" 2>&1 || true
  grep -q '"has_weights": true' "$LOGS/skin-inspect.log" || warn_skin_inspect
  summary_line "skin OK $(stat -c %s "$dir/model_rigged.glb") bytes $(cat "$TESTS/.last" | cut -f3)s"
  wait_after_job
}

warn_skin_inspect() {
  printf 'warning: skin inspect did not report has_weights=true; see %s\n' "$LOGS/skin-inspect.log" >&2
}

run_trellis() {
  selected trellis || return 0
  [ "$SKIP_GPU" = "1" ] && return 0
  log "TRELLIS.2 (ROCm)"
  gpu_idle_check
  host_snapshot "trellis before"
  local dir="$OUT/trellis" data="$STATE"
  mkdir -p "$dir" "$data"
  local input="$dir/input.png"
  make_test_png "$input"
  AIGAMETOOLS_DATA_DIR="$data" run_timed trellis 2400 \
    "$APPIMAGE" model3d create "$input" -o "$dir/model.glb" --pipeline 512 \
    --steps 8 --texture-size 1024 --decimation 50000 --profile low-vram \
    --one-sided-remesh --seed 42 --json || { log "TRELLIS failed; retrying with reduced parameters"; \
      AIGAMETOOLS_DATA_DIR="$data" run_timed trellis-small 2400 \
        "$APPIMAGE" model3d create "$input" -o "$dir/model.glb" --pipeline 512 \
        --steps 4 --texture-size 1024 --decimation 20000 --profile low-vram \
        --one-sided-remesh --seed 42 --json || die "trellis failed (see $LOGS/trellis.log and $LOGS/trellis-small.log)"; }
  check_glb "$dir/model.glb"
  AIGAMETOOLS_DATA_DIR="$data" timeout 180 "$APPIMAGE" model3d inspect "$dir/model.glb" \
    > "$LOGS/trellis-inspect.log" 2>&1 || true
  summary_line "trellis OK $(stat -c %s "$dir/model.glb") bytes $(cat "$TESTS/.last" | cut -f3)s"
  wait_after_job
}

run_mesh() {
  selected mesh || return 0
  local dir="$OUT/mesh" data="$STATE" input
  mkdir -p "$dir"
  input="$OUT/trellis/model.glb"
  [ -f "$input" ] || die "mesh input missing (run the trellis test first)"
  host_snapshot "mesh before"

  AIGAMETOOLS_DATA_DIR="$data" run_timed mesh-cleanup 600 \
    "$APPIMAGE" mesh cleanup "$input" -o "$dir/cow_clean.glb" --target-faces 20000 \
    || die "mesh cleanup failed (see $LOGS/mesh-cleanup.log)"
  [ -s "$dir/cow_clean.glb" ] || die "mesh cleanup did not generate a GLB"
  [ -s "$dir/cow_clean.report.json" ] || die "mesh cleanup did not generate a report"

  AIGAMETOOLS_DATA_DIR="$data" run_timed mesh-lod 900 \
    "$APPIMAGE" mesh lod "$dir/cow_clean.glb" -o "$dir/cow_lod0.glb" --levels 2 --no-bake-normals \
    || die "mesh lod failed (see $LOGS/mesh-lod.log)"
  [ -s "$dir/lods.json" ] || die "mesh lod did not generate lods.json"
  "$PYTHON" - "$dir/lods.json" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
assert len(data.get("levels", [])) >= 2, data
print("mesh: LODs OK")
PY

  summary_line "mesh OK $(stat -c %s "$dir/cow_clean.glb") bytes $(cat "$TESTS/.last" | cut -f3)s"
}

run_ui() {
  selected ui || return 0
  [ "$WITH_UI" = "1" ] || return 0
  log "real UI (Piper, queue)"
  local data="$STATE"
  local workspace="$OUT/ui-workspace"
  mkdir -p "$data" "$workspace"
  local log="$LOGS/ui.log"
  ( cd "$workspace" && exec env AIGAMETOOLS_DATA_DIR="$data" "$APPIMAGE" ui --host 127.0.0.1 --port "$UI_PORT" ) >"$log" 2>&1 &
  local pid=$!
  local ok=0
  for _ in $(seq 1 40); do
    if curl -fsS "http://127.0.0.1:$UI_PORT/api/health" >/dev/null 2>&1; then ok=1; break; fi
    sleep 0.25
  done
  if [ "$ok" != "1" ]; then
    kill "$pid" 2>/dev/null || true
    die "UI did not respond (see $log)"
  fi
  "$PYTHON" - "$UI_PORT" "$OUT/ui" "$workspace" <<'PY'
import json, os, sys, time, urllib.request
port=sys.argv[1]; out=sys.argv[2]; workspace=sys.argv[3]
outputs=os.path.join(workspace,".aigametools","outputs")
uploads=os.path.join(workspace,".aigametools","uploads")
os.makedirs(out, exist_ok=True)
base=f"http://127.0.0.1:{port}"
def req(method,path,payload=None):
    data=json.dumps(payload).encode() if payload is not None else None
    r=urllib.request.Request(base+path,data=data,method=method,headers={"Content-Type":"application/json"} if data else {})
    with urllib.request.urlopen(r,timeout=30) as resp:
        return json.loads(resp.read().decode())
health=req("GET","/api/health")
if health.get("outputs_dir") != outputs:
    raise SystemExit(f"unexpected outputs_dir: {health.get('outputs_dir')} != {outputs}")
if health.get("uploads_dir") != uploads:
    raise SystemExit(f"unexpected uploads_dir: {health.get('uploads_dir')} != {uploads}")
deps=req("GET","/api/dependencies")
if deps.get("mode") != "appimage" or not deps.get("installable"):
    raise SystemExit(f"dependencies not installable in the AppImage: {deps.get('mode')} installable={deps.get('installable')}")
piper=next((t for t in deps.get("tools",[]) if t["id"]=="pipertts"), None)
if not piper or piper.get("status") not in ("installed","embedded"):
    print("ui health OK (jobs skipped: pipertts not installed; use --deps-only)")
    raise SystemExit(0)
first=req("POST","/api/jobs",{"tool":"audio.speak","values":{"text":"primeiro job da UI","language":"pt"},"advanced":""})
second=req("POST","/api/jobs",{"tool":"audio.speak","values":{"text":"segundo job da UI","language":"pt"},"advanced":""})
queued=req("GET",f"/api/jobs/{second['id']}")
if queued["status"] != "queued":
    raise SystemExit(f"second job was not queued: {queued['status']}")
for job in (first, second):
    for _ in range(240):
        j=req("GET",f"/api/jobs/{job['id']}")
        if j["status"] in ("done","error","canceled"):
            if j["status"] != "done":
                raise SystemExit(f"job {job['id']} finished {j['status']}: {j.get('error')}")
            for a in j["artifacts"]:
                published=os.path.join(outputs, a["name"])
                if not os.path.isfile(published):
                    raise SystemExit(f"artifact not published to the workspace: {a['name']}")
                with urllib.request.urlopen(base+a["url"],timeout=30) as resp:
                    blob=resp.read()
                open(os.path.join(out, a["name"]),"wb").write(blob)
            break
        time.sleep(0.25)
    else:
        raise SystemExit(f"timeout no job {job['id']}")
print("ui queue OK")
PY
  local st=$?
  kill "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
  [ "$st" -eq 0 ] || die "UI failed (see $log)"
  summary_line "ui OK"
}

main() {
  log "tests: $APPIMAGE"
  "$APPIMAGE" info --json > "$LOGS/info.json" 2>"$LOGS/info.err" || die "info failed"
  "$PYTHON" - "$LOGS/info.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
if d.get("mode") != "appimage" or d.get("embedded") is not False or d.get("installable") is not True:
    raise SystemExit(f"AppImage is not the expected shell: {d}")
present=[t["id"] for t in d.get("tools",[]) if t.get("present") and t.get("models_present")]
print("info: shell OK; fully installed tools:", ", ".join(present) or "none")
PY

  if [ "$DEPS_ONLY" = "1" ]; then
    mkdir -p "$STATE"
    AIGAMETOOLS_DATA_DIR="$STATE" "$APPIMAGE" deps install pipertts --parts runtime,models
    AIGAMETOOLS_DATA_DIR="$STATE" "$APPIMAGE" deps install meshtools --parts runtime
    exit 0
  fi

  if [ "$SHELL_ONLY" = "1" ]; then
    run_ui
    log "summary"
    cat "$TESTS/summary.txt"
    exit 0
  fi

  for tool in acestepmusic fluximage mosssfx skintokensrig trellis2model meshtools; do
    if "$APPIMAGE" run "$tool" schema >/dev/null 2>&1; then :; else
      printf 'warning: schema for %s failed (runtime not installed?)\n' "$tool" >&2
    fi
  done

  run_piper
  run_flux
  run_ace
  run_moss
  run_skin
  run_trellis
  run_mesh
  run_ui
  log "summary"
  cat "$TESTS/summary.txt"
}

main "$@"
