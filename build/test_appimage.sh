#!/usr/bin/env bash
#
# test_appimage.sh - end-to-end tests of the CLI shell + container.
#
# The AppImage is a thin CLI: these tests start the container with a local image
# and exercise the real commands through the API. GPU tools are optional and
# need a GPU plus their runtimes/weights installed.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APPIMAGE="${AIGAMETOOLS_TEST_APPIMAGE:-$ROOT_DIR/AIGameTools-x86_64.AppImage}"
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

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Usage: build/test_appimage.sh [options]

Options:
  --appimage PATH   AppImage to test (default: AIGameTools-x86_64.AppImage)
  --image IMG       container image (default: aigametools:test)
  --only LIST       shell,piper,mesh,gpu (comma-separated)
  --skip-gpu        do not run GPU tools
  --shell-only      only setup + info/devices/deps/jobs
  --deps-only       only install the runtimes used by the CPU tests
  --keep            keep the container and test directories
  -h, --help        this help

Requires Docker with the compose plugin. The container must not be running
elsewhere (the compose project/container is named aigametools).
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

rm -rf "$HOME_DIR" "$OUT" "$LOGS"
mkdir -p "$HOME_DIR" "$OUT" "$LOGS"

check_wav() {
  local file="$1"
  [ -s "$file" ] || die "audio missing/empty: $file"
  file "$file" | grep -qi 'WAVE audio' || die "unexpected format: $file"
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

  if [ "$SHELL_ONLY" = "1" ]; then
    log "shell tests OK"
    return
  fi

  if selected piper; then
    log "piper (CPU)"
    "$APPIMAGE" deps install pipertts --parts runtime,models
    [ "$DEPS_ONLY" = "1" ] || "$APPIMAGE" audio speak \
      --text "Teste de build do aigametools." --language pt \
      --length-scale 1.0 -o "$OUT/piper.wav"
    [ "$DEPS_ONLY" = "1" ] || check_wav "$OUT/piper.wav"
  fi

  if selected mesh; then
    log "meshtools (Blender, CPU)"
    "$APPIMAGE" deps install meshtools --parts runtime
    if [ "$DEPS_ONLY" = "0" ]; then
      make_test_mesh "$OUT/sphere.obj"
      "$APPIMAGE" mesh cleanup "$OUT/sphere.obj" -o "$OUT/sphere_clean.glb" --target-faces 5000
      check_glb "$OUT/sphere_clean.glb"
    fi
  fi

  if [ "$DEPS_ONLY" = "1" ]; then
    log "dependencies installed"
    return
  fi

  if [ "$SKIP_GPU" = "0" ] && selected gpu; then
    log "GPU tools (requires runtimes/weights installed in the container)"
    "$APPIMAGE" image create --prompt "a small red cube" --preset fast \
      --width 512 --height 512 --steps 4 -o "$OUT/flux.png" || \
      printf 'warning: FLUX failed (runtime not installed?)\n' >&2
  fi

  log "summary"
  {
    printf 'shell OK\n'
    [ -f "$OUT/piper.wav" ] && printf 'piper OK %s bytes\n' "$(stat -c %s "$OUT/piper.wav")"
    [ -f "$OUT/sphere_clean.glb" ] && printf 'mesh OK %s bytes\n' "$(stat -c %s "$OUT/sphere_clean.glb")"
  } | tee "$TESTS/summary.txt"
}

main
