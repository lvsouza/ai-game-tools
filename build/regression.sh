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
BUILD_DIR="$ROOT_DIR/.build-aigametools"
REG_DIR="$BUILD_DIR/regression"
BASELINE_FILE="$REG_DIR/baseline.json"
CURRENT="$REG_DIR/current.json"
APPIMAGE_DEFAULT="$ROOT_DIR/AIGameTools-x86_64.AppImage"

TOOL_KEYS=(acestepmusic fluximage mosssfx pipertts skintokensrig trellis2model)

BASELINE=0
REPORT=0
WITH_TESTS=0
APPIMAGE_OVERRIDE="${AIGAMETOOLS_TEST_APPIMAGE:-}"

while [ $# -gt 0 ]; do
  case "$1" in
    --baseline) BASELINE=1; shift ;;
    --report) REPORT=1; shift ;;
    --with-tests) WITH_TESTS=1; shift ;;
    --appimage) [ $# -ge 2 ] || { echo "error: --appimage exige valor" >&2; exit 2; }; APPIMAGE_OVERRIDE="$2"; shift 2 ;;
    --appimage=*) APPIMAGE_OVERRIDE="${1#*=}"; shift ;;
    -h|--help)
      printf 'Uso: build/regression.sh --baseline [--with-tests] | --report [--appimage PATH]\n'
      exit 0 ;;
    *) echo "error: opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

if [ "$BASELINE" = "0" ] && [ "$REPORT" = "0" ]; then
  echo "error: use --baseline ou --report" >&2
  exit 2
fi

mkdir -p "$REG_DIR"

# Metrics snapshot. du -sb double-counts hardlinks shared between tools, but the
# same rule applied to baseline and current keeps the diff meaningful. The
# AppDir total counts shared blocks once (its own tree), so it is the honest
# number for the final package.
collect() {
  local out="$1"
  local appimage="${APPIMAGE_OVERRIDE:-$APPIMAGE_DEFAULT}"
  python3 - "$ROOT_DIR" "$out" "$appimage" <<'PY'
import json, os, subprocess, sys, datetime

root, out, appimage = sys.argv[1], sys.argv[2], sys.argv[3]
build = os.path.join(root, ".build-aigametools")
tools = {
    "acestepmusic": "acestepmusic",
    "fluximage": "fluximage",
    "mosssfx": "mosssfx",
    "pipertts": "pipertts",
    "skintokensrig": "skintokensrig",
    "trellis2model": "trellis2model",
}

def du_bytes(path: str) -> int | None:
    if not os.path.isdir(path):
        return None
    raw = subprocess.run(["du", "-sb", path], capture_output=True, text=True, check=True).stdout.split()[0]
    return int(raw)

def size_of(path: str) -> int | None:
    return os.path.getsize(path) if os.path.isfile(path) else None

def human_bytes(v) -> int | None:
    return int(v) if v is not None else None

appdir = os.path.join(build, "AppDir")
appdir_bytes = du_bytes(appdir)

tool_metrics = {}
for tool, sub in tools.items():
    payload = os.path.join(build, "tools", tool, "usr", "share", sub)
    runtime = os.path.join(payload, "python")
    models = os.path.join(payload, "models")
    entry = {
        "payload_bytes": du_bytes(payload),
        "runtime_bytes": du_bytes(runtime),
        "models_bytes": du_bytes(models),
    }
    site = None
    if runtime and os.path.isdir(runtime):
        lib = os.path.join(runtime, "lib")
        if os.path.isdir(lib):
            for name in sorted(os.listdir(lib)):
                sp = os.path.join(lib, name, "site-packages")
                if os.path.isdir(sp):
                    site = sp
                    break
    entry["site_packages_bytes"] = du_bytes(site) if site else None
    tool_metrics[tool] = entry

metrics = {
    "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "appdir_bytes": appdir_bytes,
    "appimage_bytes": size_of(appimage),
    "appimage_path": appimage if os.path.isfile(appimage) else None,
    "tools": tool_metrics,
}
with open(out, "w", encoding="utf-8") as fh:
    json.dump(metrics, fh, indent=1)
print(f"métricas: {out}")
if appdir_bytes:
    print(f"  AppDir: {appdir_bytes/1073741824:.2f} GiB")
PY
}

if [ "$BASELINE" = "1" ]; then
  collect "$BASELINE_FILE"
  if [ "$WITH_TESTS" = "1" ]; then
    echo "==> bateria completa de testes (baseline)"
    bash "$ROOT_DIR/build/test_appimage.sh"
    cp "$BUILD_DIR/tests/summary.txt" "$REG_DIR/baseline-summary.txt"
    echo "baseline de testes: $REG_DIR/baseline-summary.txt"
  fi
  exit 0
fi

# --report
[ -f "$BASELINE_FILE" ] || { echo "error: baseline ausente: $BASELINE_FILE (rode --baseline antes)" >&2; exit 2; }
collect "$CURRENT"
python3 - "$BASELINE_FILE" "$CURRENT" <<'PY'
import json, sys

GIB = 1073741824.0
base, cur = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))

def human(v):
    return f"{v/GIB:6.2f} GiB" if v is not None else "      –   "

print("\n==> diff vs baseline")
print(f"{'':22} {'baseline':>14} {'atual':>14} {'delta':>12}")
appdir_b, appdir_c = base.get("appdir_bytes"), cur.get("appdir_bytes")
print(f"{'AppDir (total)':22} {human(appdir_b)} {human(appdir_c)} {human((appdir_c or 0)-(appdir_b or 0))}")
img_b, img_c = base.get("appimage_bytes"), cur.get("appimage_bytes")
print(f"{'AppImage':22} {human(img_b)} {human(img_c)} {human((img_c or 0)-(img_b or 0))}")
print()
for tool, entry in base.get("tools", {}).items():
    c = cur.get("tools", {}).get(tool, {})
    for key in ("payload_bytes", "runtime_bytes", "models_bytes", "site_packages_bytes"):
        b, v = entry.get(key), c.get(key)
        label = f"{tool}.{key.split('_')[0]}"
        print(f"{label:22} {human(b)} {human(v)} {human((v or 0)-(b or 0))}")
print()
PY
