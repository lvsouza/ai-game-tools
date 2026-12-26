#!/usr/bin/env bash
#
# regression.sh - size metrics + diff against the validated baseline.
#
#   build/regression.sh --baseline [--with-tests]
#   build/regression.sh --report
#
# --baseline   records .build-aigametools/regression/baseline.json (sizes of the
#              AppDir, each tool runtime, the final AppImage) and, with
#              --with-tests, runs the full battery in build/test_appimage.sh.
# --report     re-collects the same metrics into current.json and prints the
#              diff against baseline.json (per tool and total).
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APPIMAGE_VERSION="$(tr -d '[:space:]' < "$ROOT_DIR/VERSION")"
BUILD_DIR="$ROOT_DIR/.build-aigametools"
REG_DIR="$BUILD_DIR/regression"
BASELINE_FILE="$REG_DIR/baseline.json"
CURRENT="$REG_DIR/current.json"
APPIMAGE_DEFAULT="$ROOT_DIR/dist/aigametools-${APPIMAGE_VERSION}-linux-x86_64.AppImage"

TOOL_KEYS=(acestepmusic ardy fluximage mosssfx pipertts skintokensrig trellis2model)

BASELINE=0
REPORT=0
WITH_TESTS=0
APPIMAGE_OVERRIDE="${AIGAMETOOLS_TEST_APPIMAGE:-}"

while [ $# -gt 0 ]; do
  case "$1" in
    --baseline) BASELINE=1; shift ;;
    --report) REPORT=1; shift ;;
    --with-tests) WITH_TESTS=1; shift ;;
    --appimage) [ $# -ge 2 ] || { echo "error: --appimage requires a value" >&2; exit 2; }; APPIMAGE_OVERRIDE="$2"; shift 2 ;;
    --appimage=*) APPIMAGE_OVERRIDE="${1#*=}"; shift ;;
    -h|--help)
      printf 'Usage: build/regression.sh --baseline [--with-tests] | --report [--appimage PATH]\n'
      exit 0 ;;
    *) echo "error: unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ "$BASELINE" = "0" ] && [ "$REPORT" = "0" ]; then
  echo "error: use --baseline or --report" >&2
  exit 2
fi

mkdir -p "$REG_DIR"

# Metrics snapshot for the shell AppImage: AppDir and final AppImage size.
# Runtimes/weights live in the user data dir and are not part of the artifact.
collect() {
  local out="$1"
  local appimage="${APPIMAGE_OVERRIDE:-$APPIMAGE_DEFAULT}"
  python3 - "$ROOT_DIR" "$out" "$appimage" <<'PY'
import json, os, subprocess, sys, datetime

root, out, appimage = sys.argv[1], sys.argv[2], sys.argv[3]
build = os.path.join(root, ".build-aigametools")

def du_bytes(path: str) -> int | None:
    if not os.path.isdir(path):
        return None
    raw = subprocess.run(["du", "-sb", path], capture_output=True, text=True, check=True).stdout.split()[0]
    return int(raw)

def size_of(path: str) -> int | None:
    return os.path.getsize(path) if os.path.isfile(path) else None

appdir = os.path.join(build, "AppDir")
appdir_bytes = du_bytes(appdir)

metrics = {
    "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "appdir_bytes": appdir_bytes,
    "appimage_bytes": size_of(appimage),
    "appimage_path": appimage if os.path.isfile(appimage) else None,
    "tools": {},
}
with open(out, "w", encoding="utf-8") as fh:
    json.dump(metrics, fh, indent=1)
print(f"metrics: {out}")
if appdir_bytes:
    print(f"  AppDir: {appdir_bytes/1073741824:.2f} GiB")
PY
}

if [ "$BASELINE" = "1" ]; then
  collect "$BASELINE_FILE"
  if [ "$WITH_TESTS" = "1" ]; then
    echo "==> full test battery (baseline)"
    bash "$ROOT_DIR/build/test_appimage.sh"
    cp "$BUILD_DIR/tests/summary.txt" "$REG_DIR/baseline-summary.txt"
    echo "test baseline: $REG_DIR/baseline-summary.txt"
  fi
  exit 0
fi

# --report
[ -f "$BASELINE_FILE" ] || { echo "error: baseline missing: $BASELINE_FILE (run --baseline first)" >&2; exit 2; }
collect "$CURRENT"
python3 - "$BASELINE_FILE" "$CURRENT" <<'PY'
import json, sys

GIB = 1073741824.0
base, cur = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))

def human(v):
    return f"{v/GIB:6.2f} GiB" if v is not None else "      –   "

print("\n==> diff vs baseline")
print(f"{'':22} {'baseline':>14} {'current':>14} {'delta':>12}")
appdir_b, appdir_c = base.get("appdir_bytes"), cur.get("appdir_bytes")
print(f"{'AppDir (total)':22} {human(appdir_b)} {human(appdir_c)} {human((appdir_c or 0)-(appdir_b or 0))}")
img_b, img_c = base.get("appimage_bytes"), cur.get("appimage_bytes")
print(f"{'AppImage':22} {human(img_b)} {human(img_c)} {human((img_c or 0)-(img_b or 0))}")
print()
PY
