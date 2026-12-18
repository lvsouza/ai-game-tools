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

usage() {
  cat <<'EOF'
Uso: build/test_appimage.sh [opções]

  --appimage PATH   AppImage a testar (default: AIGameTools-x86_64.AppImage)
  --only LIST       piper,flux,ace,moss,skin,trellis,mesh,ui
  --no-ui           não roda o teste da UI
  --skip-gpu        não roda flux/moss/skin/trellis
  --shell-only      testa só a casca (info, deps status e UI), sem gerar
  --deps-only       só baixa/instala dependências das ferramentas em $STATE
  -h, --help        esta ajuda
EOF
}

ONLY=""
WITH_UI=1
SKIP_GPU=0
SHELL_ONLY=0
DEPS_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --appimage) [ $# -ge 2 ] || die "--appimage exige valor"; APPIMAGE="$2"; shift 2 ;;
    --appimage=*) APPIMAGE="${1#*=}"; shift ;;
    --only) [ $# -ge 2 ] || die "--only exige valor"; ONLY="$2"; shift 2 ;;
    --only=*) ONLY="${1#*=}"; shift ;;
    --no-ui) WITH_UI=0; shift ;;
    --skip-gpu) SKIP_GPU=1; shift ;;
    --shell-only) SHELL_ONLY=1; shift ;;
    --deps-only) DEPS_ONLY=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "opção desconhecida: $1" ;;
  esac
done

[ -x "$APPIMAGE" ] || die "AppImage não encontrado/executável: $APPIMAGE"

exec 9>"$LOCK"
if ! flock -n 9; then
  die "outra bateria de testes já está rodando ($LOCK)"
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
      die "há processos KFD ativos; recusando rodar teste em paralelo"
    fi
    return 0
  fi
  if command -v nvidia-smi >/dev/null 2>&1; then
    local procs
    procs="$(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null || true)"
    if [ -n "$procs" ]; then
      printf '%s\n' "$procs" >&2
      die "há processos CUDA ativos; recusando rodar teste em paralelo"
    fi
    return 0
  fi
  die "GPU indisponível: nem /dev/kfd+/dev/dri (AMD) nem nvidia-smi (NVIDIA)"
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
  [ -s "$file" ] || die "áudio ausente/vazio: $file"
  file "$file" | grep -qi 'WAVE audio' || file "$file" | grep -qi 'FLAC' || die "formato inesperado: $file"
  if command -v ffprobe >/dev/null 2>&1; then
    ffprobe -v error -show_entries format=duration,format_name -of default=nw=1 "$file" >> "$LOGS/ffprobe.log" 2>&1 || die "ffprobe falhou: $file"
  fi
}

check_image() {
  local file="$1"
  [ -s "$file" ] || die "imagem ausente/vazia: $file"
  if command -v identify >/dev/null 2>&1; then
    identify "$file" >/dev/null 2>&1 || die "imagem inválida: $file"
  fi
}

check_glb() {
  local file="$1"
  [ -s "$file" ] || die "GLB ausente/vazio: $file"
  [ "$(stat -c %s "$file")" -gt 1000 ] || die "GLB pequeno demais: $file"
  head -c 4 "$file" | grep -q 'glTF' || die "assinatura GLB inválida: $file"
}

run_piper() {
  selected piper || return 0
  log "Piper (CPU)"
  host_snapshot "piper antes"
  local dir="$OUT/piper" data="$STATE"
  mkdir -p "$dir" "$data"
  AIGAMETOOLS_DATA_DIR="$data" run_timed piper 120 \
    "$APPIMAGE" audio speak --text "Teste de build do aigametools." --language pt \
    --length-scale 1.0 -o "$dir/piper.wav" || die "piper falhou (ver $LOGS/piper.log)"
  check_audio "$dir/piper.wav"
  summary_line "piper OK $(stat -c %s "$dir/piper.wav") bytes $(cat "$TESTS/.last" | cut -f3)s"
}

run_flux() {
  selected flux || return 0
  [ "$SKIP_GPU" = "1" ] && return 0
  log "FLUX (Vulkan/GPU)"
  gpu_idle_check
  host_snapshot "flux antes"
  local dir="$OUT/flux" data="$STATE"
  mkdir -p "$dir" "$data"
  AIGAMETOOLS_DATA_DIR="$data" run_timed flux 900 \
    "$APPIMAGE" image create --prompt "a small red cube on a white background" \
    --preset fast --profile distilled --width 512 --height 512 --steps 4 \
    --seed 42 -o "$dir/flux.png" --json || die "flux falhou (ver $LOGS/flux.log)"
  check_image "$dir/flux.png"
  summary_line "flux OK $(stat -c %s "$dir/flux.png") bytes $(cat "$TESTS/.last" | cut -f3)s"
  wait_after_job
}

run_ace() {
  selected ace || return 0
  log "ACE-Step (CPU)"
  host_snapshot "ace antes"
  local dir="$OUT/ace" data="$STATE"
  mkdir -p "$dir" "$data"
  AIGAMETOOLS_DATA_DIR="$data" run_timed ace 1800 \
    "$APPIMAGE" audio music --prompt "short calm piano melody" --duration 10 \
    --steps 8 --seed 42 --format wav -o "$dir/ace.wav" --json \
    || { log "ACE falhou; tentando novamente com --no-lm"; \
         AIGAMETOOLS_DATA_DIR="$data" run_timed ace-nolm 1800 \
           "$APPIMAGE" audio music --prompt "short calm piano melody" --duration 10 \
           --steps 8 --seed 42 --no-lm --format wav -o "$dir/ace.wav" --json \
           || die "ace falhou (ver $LOGS/ace.log e $LOGS/ace-nolm.log)"; }
  check_audio "$dir/ace.wav"
  summary_line "ace OK $(stat -c %s "$dir/ace.wav") bytes"
}

run_moss() {
  selected moss || return 0
  [ "$SKIP_GPU" = "1" ] && return 0
  log "MOSS SoundEffect (ROCm)"
  gpu_idle_check
  host_snapshot "moss antes"
  local dir="$OUT/moss" data="$STATE"
  mkdir -p "$dir" "$data"
  AIGAMETOOLS_DATA_DIR="$data" run_timed moss 1200 \
    "$APPIMAGE" audio effect "A camera shutter click." --seconds 2 --steps 10 \
    --seed 42 -o "$dir/moss.wav" --json || die "moss falhou (ver $LOGS/moss.log)"
  check_audio "$dir/moss.wav"
  summary_line "moss OK $(stat -c %s "$dir/moss.wav") bytes $(cat "$TESTS/.last" | cut -f3)s"
  wait_after_job
}

run_skin() {
  selected skin || return 0
  [ "$SKIP_GPU" = "1" ] && return 0
  log "SkinTokens (ROCm)"
  gpu_idle_check
  host_snapshot "skin antes"
  local dir="$OUT/skin" data="$STATE"
  mkdir -p "$dir" "$data"
  local input="$ROOT_DIR/src/tools/skin-tokens/examples/cow.glb"
  [ -f "$input" ] || die "input do skin ausente: $input"
  AIGAMETOOLS_DATA_DIR="$data" run_timed skin 1500 \
    "$APPIMAGE" rig create "$input" -o "$dir/cow_rigged.glb" --num-beams 1 --json \
    || die "skin falhou (ver $LOGS/skin.log)"
  check_glb "$dir/cow_rigged.glb"
  AIGAMETOOLS_DATA_DIR="$data" timeout 180 "$APPIMAGE" rig inspect "$dir/cow_rigged.glb" --json \
    > "$LOGS/skin-inspect.log" 2>&1 || true
  grep -q '"has_weights": true' "$LOGS/skin-inspect.log" || warn_skin_inspect
  summary_line "skin OK $(stat -c %s "$dir/cow_rigged.glb") bytes $(cat "$TESTS/.last" | cut -f3)s"
  wait_after_job
}

warn_skin_inspect() {
  printf 'warning: skin inspect não reportou has_weights=true; ver %s\n' "$LOGS/skin-inspect.log" >&2
}

run_trellis() {
  selected trellis || return 0
  [ "$SKIP_GPU" = "1" ] && return 0
  log "TRELLIS.2 (ROCm)"
  gpu_idle_check
  host_snapshot "trellis antes"
  local dir="$OUT/trellis" data="$STATE"
  mkdir -p "$dir" "$data"
  local input="$ROOT_DIR/src/tools/trellis2/example/cozy_cow_left.jpeg"
  [ -f "$input" ] || die "input do trellis ausente: $input"
  AIGAMETOOLS_DATA_DIR="$data" run_timed trellis 2400 \
    "$APPIMAGE" model3d create "$input" -o "$dir/cow.glb" --pipeline 512 \
    --steps 8 --texture-size 1024 --decimation 50000 --profile low-vram \
    --seed 42 --json || { log "TRELLIS falhou; tentando parâmetros reduzidos"; \
      AIGAMETOOLS_DATA_DIR="$data" run_timed trellis-small 2400 \
        "$APPIMAGE" model3d create "$input" -o "$dir/cow.glb" --pipeline 512 \
        --steps 4 --texture-size 1024 --decimation 20000 --profile low-vram \
        --seed 42 --json || die "trellis falhou (ver $LOGS/trellis.log e $LOGS/trellis-small.log)"; }
  check_glb "$dir/cow.glb"
  AIGAMETOOLS_DATA_DIR="$data" timeout 180 "$APPIMAGE" model3d inspect "$dir/cow.glb" \
    > "$LOGS/trellis-inspect.log" 2>&1 || true
  summary_line "trellis OK $(stat -c %s "$dir/cow.glb") bytes $(cat "$TESTS/.last" | cut -f3)s"
  wait_after_job
}

run_mesh() {
  selected mesh || return 0
  local dir="$OUT/mesh" data="$STATE" input
  mkdir -p "$dir"
  input="$OUT/trellis/cow.glb"
  [ -f "$input" ] || input="$ROOT_DIR/src/tools/trellis2/data/outputs/cozy_cow_left.glb"
  [ -f "$input" ] || die "input de malha ausente (rode o teste trellis ou use um GLB de exemplo)"
  host_snapshot "mesh antes"

  AIGAMETOOLS_DATA_DIR="$data" run_timed mesh-cleanup 600 \
    "$APPIMAGE" mesh cleanup "$input" -o "$dir/cow_clean.glb" --target-faces 20000 \
    || die "mesh cleanup falhou (ver $LOGS/mesh-cleanup.log)"
  [ -s "$dir/cow_clean.glb" ] || die "mesh cleanup não gerou GLB"
  [ -s "$dir/cow_clean.report.json" ] || die "mesh cleanup não gerou report"

  AIGAMETOOLS_DATA_DIR="$data" run_timed mesh-lod 900 \
    "$APPIMAGE" mesh lod "$dir/cow_clean.glb" -o "$dir/cow_lod0.glb" --levels 2 --no-bake-normals \
    || die "mesh lod falhou (ver $LOGS/mesh-lod.log)"
  [ -s "$dir/lods.json" ] || die "mesh lod não gerou lods.json"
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
  log "UI real (Piper, fila)"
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
    die "UI não respondeu (ver $log)"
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
    raise SystemExit(f"outputs_dir inesperado: {health.get('outputs_dir')} != {outputs}")
if health.get("uploads_dir") != uploads:
    raise SystemExit(f"uploads_dir inesperado: {health.get('uploads_dir')} != {uploads}")
deps=req("GET","/api/dependencies")
if deps.get("mode") != "appimage" or not deps.get("installable"):
    raise SystemExit(f"dependências não instaláveis no AppImage: {deps.get('mode')} installable={deps.get('installable')}")
piper=next((t for t in deps.get("tools",[]) if t["id"]=="pipertts"), None)
if not piper or piper.get("status") not in ("installed","embedded"):
    print("ui health OK (jobs pulados: pipertts não instalado; use --deps-only)")
    raise SystemExit(0)
first=req("POST","/api/jobs",{"tool":"audio.speak","values":{"text":"primeiro job da UI","language":"pt"},"advanced":""})
second=req("POST","/api/jobs",{"tool":"audio.speak","values":{"text":"segundo job da UI","language":"pt"},"advanced":""})
queued=req("GET",f"/api/jobs/{second['id']}")
if queued["status"] != "queued":
    raise SystemExit(f"segundo job não ficou na fila: {queued['status']}")
for job in (first, second):
    for _ in range(240):
        j=req("GET",f"/api/jobs/{job['id']}")
        if j["status"] in ("done","error","canceled"):
            if j["status"] != "done":
                raise SystemExit(f"job {job['id']} terminou {j['status']}: {j.get('error')}")
            for a in j["artifacts"]:
                published=os.path.join(outputs, a["name"])
                if not os.path.isfile(published):
                    raise SystemExit(f"artefato não publicado no workspace: {a['name']}")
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
  [ "$st" -eq 0 ] || die "UI falhou (ver $log)"
  summary_line "ui OK"
}

main() {
  log "testes: $APPIMAGE"
  "$APPIMAGE" info --json > "$LOGS/info.json" 2>"$LOGS/info.err" || die "info falhou"
  "$PYTHON" - "$LOGS/info.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
if d.get("mode") != "appimage" or d.get("embedded") is not False or d.get("installable") is not True:
    raise SystemExit(f"AppImage não é a casca esperada: {d}")
present=[t["id"] for t in d.get("tools",[]) if t.get("present") and t.get("models_present")]
print("info: casca OK; ferramentas completas instaladas:", ", ".join(present) or "nenhuma")
PY

  if [ "$DEPS_ONLY" = "1" ]; then
    mkdir -p "$STATE"
    AIGAMETOOLS_DATA_DIR="$STATE" "$APPIMAGE" deps install pipertts --parts runtime,models
    AIGAMETOOLS_DATA_DIR="$STATE" "$APPIMAGE" deps install meshtools --parts runtime
    exit 0
  fi

  if [ "$SHELL_ONLY" = "1" ]; then
    run_ui
    log "resumo"
    cat "$TESTS/summary.txt"
    exit 0
  fi

  for tool in acestepmusic fluximage mosssfx skintokensrig trellis2model meshtools; do
    if "$APPIMAGE" run "$tool" schema >/dev/null 2>&1; then :; else
      printf 'warning: schema de %s falhou (runtime não instalado?)\n' "$tool" >&2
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
  log "resumo"
  cat "$TESTS/summary.txt"
}

main "$@"
