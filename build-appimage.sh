#!/usr/bin/env bash
#
# build-appimage.sh - build the single AIGameTools AppImage.
#
# The heavy phase needs Docker, network and a lot of free disk. Use --prepare to
# validate prerequisites without building anything.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$ROOT_DIR/src"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-aigametools"
STAGE_DIR="$BUILD_DIR/tools"

# Keep every temporary file inside the project (including the AppImage runtime
# extraction done by appimagetool --appimage-extract-and-run).
export TMPDIR="$BUILD_DIR/tmp"
cleanup_tmp() { rm -rf "$TMPDIR"/appimage_extracted_* 2>/dev/null || true; }
trap cleanup_tmp EXIT
FINAL_APPDIR="$BUILD_DIR/AppDir"
OUTPUT="${AIGAMETOOLS_OUTPUT:-$ROOT_DIR/AIGameTools-x86_64.AppImage}"
APPIMAGETOOL_URL="${APPIMAGETOOL_URL:-https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage}"
APPIMAGETOOL="$BUILD_DIR/appimagetool-x86_64.AppImage"

TOOL_KEYS=(acestepmusic fluximage mosssfx pipertts skintokensrig trellis2model meshtools localai)
declare -A TOOL_SRC=(
  [acestepmusic]="tools/ace-step-1.5"
  [fluximage]="tools/flux2-klein-4b"
  [mosssfx]="tools/moss-soundeffect"
  [pipertts]="tools/piper-tts"
  [skintokensrig]="tools/skin-tokens"
  [trellis2model]="tools/trellis2"
  [meshtools]="tools/mesh-tools"
  [localai]="tools/local-llm"
)
declare -A TOOL_LABEL=(
  [acestepmusic]="ACE-Step (música, CPU)"
  [fluximage]="FLUX.2 Klein (imagem, Vulkan)"
  [mosssfx]="MOSS SoundEffect (ROCm)"
  [pipertts]="Piper TTS (CPU)"
  [skintokensrig]="SkinTokens Rig (ROCm)"
  [trellis2model]="TRELLIS.2 (3D, ROCm)"
  [meshtools]="Blender (malha/LOD, CPU)"
  [localai]="Nomeador local (Bonsai 2 2B, CPU)"
)

PREPARE=0
SKIP_BUILD=0
SKIP_WEB=0
STAGE_ONLY=0
CLEANUP_DOCKER=0
CLEAN=0
DEDUPE=1
DEDUPE_MODELS=1
PRUNE_WEB=1
PRUNE_GPU_KERNELS=0
SKIP_ANIMATIONS=0
REFRESH_ANIMATIONS=0
MIN_FREE_GB="${AIGAMETOOLS_MIN_FREE_GB:-120}"
COMP="zstd"
ZSTD_LEVEL="${AIGAMETOOLS_ZSTD_LEVEL:-19}"
SQUASHFS_BLOCK="${AIGAMETOOLS_SQUASHFS_BLOCK:-1M}"
ONLY=""
ONLY_SET=0
CPU_LIMIT="${AIGAMETOOLS_CPU_LIMIT:-}"

log() { printf '\n==> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }
human_gib() { awk -v b="${1:-0}" 'BEGIN{printf "%.1f GiB", b/1073741824}'; }

usage() {
  cat <<'EOF'
Uso: ./build-appimage.sh [opções]

Opções:
  --prepare              valida dependências e mostra o plano, sem buildar
  --only LIST            constrói apenas tools de LIST (ex.: pipertts,fluximage)
  --stage-only           builda staging + dedupe, sem montar/empacotar o AppImage
  --cpu-limit N          limita builds Docker, MAX_JOBS e mksquashfs a N núcleos
  --cleanup-docker       remove imagens Docker de build após cada staging bem-sucedido
  --skip-build           não roda os builds; apenas monta/empacota o staging existente
  --skip-web             não recompila o frontend (usa src/ui/dist existente)
  --skip-animations      não verifica/vendoriza o catálogo de animações
  --refresh-animations   rebaixa/regenera o catálogo Mesh2Motion (rede)
  --clean                remove .build-aigametools e sai
  --no-dedupe            não hardlinka arquivos idênticos entre tools
  --no-dedupe-models     não hardlinka pesos/HF-cache byte-idênticos entre tools
  --no-prune-web         mantém Gradio/UI web nos runtimes (não recomendado)
  --prune-gpu-kernels    poda kernels hipBLASLt/Tensile não-gfx1102 (opt-in)
  --comp zstd|xz|gzip    compressão do squashfs (default: zstd)
  --output PATH          AppImage de saída
  --min-free-gb N        espaço livre mínimo para build (default: 120)
  -h, --help             esta ajuda

Ambiente:
  ACESTEP_MODELS_DIR     pesos do ACE-Step (default: src/tools/ace-step-1.5/checkpoints)
  ACESTEP_FETCH_MODELS   1 = tentar baixar pesos do ACE-Step no build (default: 1)
  MOSS_SOURCE_HF         cache HF local do MOSS (default: src/tools/moss-soundeffect/data/huggingface)
  SKIN_SOURCE_MODELS     pesos locais do SkinTokens (default: src/tools/skin-tokens/data)
  TRELLIS_SOURCE_HF      cache HF local do TRELLIS (default: src/tools/trellis2/data/huggingface)
  HF_TOKEN               token para o DINOv3 gated (ou use src/tools/trellis2/.env)
  AIGAMETOOLS_CPU_LIMIT  equivalente a --cpu-limit

Tudo é gerado dentro de .build-aigametools/, exceto o AppImage final.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --prepare) PREPARE=1; shift ;;
    --skip-build) SKIP_BUILD=1; shift ;;
    --skip-web) SKIP_WEB=1; shift ;;
    --skip-animations) SKIP_ANIMATIONS=1; shift ;;
    --refresh-animations) REFRESH_ANIMATIONS=1; shift ;;
    --stage-only) STAGE_ONLY=1; shift ;;
    --cleanup-docker) CLEANUP_DOCKER=1; shift ;;
    --cpu-limit) [ $# -ge 2 ] || die "--cpu-limit exige valor"; CPU_LIMIT="$2"; shift 2 ;;
    --cpu-limit=*) CPU_LIMIT="${1#*=}"; shift ;;
    --clean) CLEAN=1; shift ;;
    --no-dedupe) DEDUPE=0; shift ;;
    --no-dedupe-models) DEDUPE_MODELS=0; shift ;;
    --no-prune-web) PRUNE_WEB=0; shift ;;
    --prune-gpu-kernels) PRUNE_GPU_KERNELS=1; shift ;;
    --only) [ $# -ge 2 ] || die "--only exige valor"; ONLY="$2"; ONLY_SET=1; shift 2 ;;
    --only=*) ONLY="${1#*=}"; ONLY_SET=1; shift ;;
    --comp) [ $# -ge 2 ] || die "--comp exige valor"; COMP="$2"; shift 2 ;;
    --comp=*) COMP="${1#*=}"; shift ;;
    --output) [ $# -ge 2 ] || die "--output exige valor"; OUTPUT="$2"; shift 2 ;;
    --output=*) OUTPUT="${1#*=}"; shift ;;
    --min-free-gb) [ $# -ge 2 ] || die "--min-free-gb exige valor"; MIN_FREE_GB="$2"; shift 2 ;;
    --min-free-gb=*) MIN_FREE_GB="${1#*=}"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "opção desconhecida: $1" ;;
  esac
done

if [ -n "$CPU_LIMIT" ]; then
  case "$CPU_LIMIT" in
    ''|*[!0-9]*) die "--cpu-limit deve ser um inteiro positivo" ;;
  esac
  [ "$CPU_LIMIT" -gt 0 ] || die "--cpu-limit deve ser maior que zero"
  export AIGAMETOOLS_CPU_LIMIT="$CPU_LIMIT"
  export MAX_JOBS="$CPU_LIMIT"
  if command -v renice >/dev/null 2>&1; then
    renice -n 10 -p $$ >/dev/null 2>&1 || true
  fi
  if command -v ionice >/dev/null 2>&1; then
    ionice -c 3 -p $$ >/dev/null 2>&1 || true
  fi
  if command -v docker >/dev/null 2>&1; then
    if docker build --help 2>&1 | grep -q -- '--resource'; then
      export AIGAMETOOLS_DOCKER_CPU_LIMIT="$CPU_LIMIT"
    else
      warn "Docker sem suporte a --resource; aplicando limite via MAX_JOBS/threads"
      unset AIGAMETOOLS_DOCKER_CPU_LIMIT
    fi
  else
    export AIGAMETOOLS_DOCKER_CPU_LIMIT="$CPU_LIMIT"
  fi
fi

if [ "$CLEAN" = "1" ]; then
  rm -rf "$BUILD_DIR"
  printf 'removido: %s\n' "$BUILD_DIR"
  exit 0
fi

if [ "$ONLY_SET" = "1" ]; then
  IFS=',' read -r -a requested <<< "$ONLY"
  selected=()
  for tool in "${requested[@]}"; do
    tool="${tool// /}"
    [ -n "$tool" ] || continue
    found=0
    for known in "${TOOL_KEYS[@]}"; do [ "$tool" = "$known" ] && found=1; done
    [ "$found" = "1" ] || die "tool desconhecida em --only: $tool"
    selected+=("$tool")
  done
  TOOL_KEYS=("${selected[@]}")
fi

available_gb() {
  local kb
  kb="$(df -Pk "$ROOT_DIR" 2>/dev/null | awk 'NR==2{print $4}')" || kb=0
  [ -n "$kb" ] || kb=0
  printf '%s\n' "$((kb / 1024 / 1024))"
}

load_trellis_token() {
  if [ -z "${HF_TOKEN:-}" ] && [ -f "$SRC_DIR/tools/trellis2/.env" ]; then
    local token
    token="$(sed -n 's/^HF_TOKEN=//p' "$SRC_DIR/tools/trellis2/.env" | tail -n1)"
    if [ -n "$token" ]; then
      export HF_TOKEN="$token"
    fi
  fi
}

check_cmd() {
  command -v "$1" >/dev/null 2>&1
}

check_prereqs() {
  local strict="$1"
  local blockers=()
  local available
  available="$(available_gb)"

  for cmd in bash python3 tar sha256sum; do
    check_cmd "$cmd" || blockers+=("comando ausente: $cmd")
  done
  if ! check_cmd curl && ! check_cmd wget; then
    blockers+=("curl ou wget é necessário")
  fi
  if [ "$SKIP_BUILD" = "0" ] && ! check_cmd docker; then
    blockers+=("Docker é necessário para construir os runtimes")
  fi

  if [ "$available" -lt "$MIN_FREE_GB" ]; then
    blockers+=("espaço livre insuficiente: ${available} GiB < ${MIN_FREE_GB} GiB")
  fi

  local ace_models="${ACESTEP_MODELS_DIR:-$SRC_DIR/tools/ace-step-1.5/checkpoints}"
  local missing_ace=()
  for name in acestep-v15-turbo acestep-v15-base vae Qwen3-Embedding-0.6B acestep-5Hz-lm-0.6B acestep-5Hz-lm-1.7B; do
    [ -d "$ace_models/$name" ] || missing_ace+=("$name")
  done
  if [ ${#missing_ace[@]} -gt 0 ]; then
    if [ "${ACESTEP_FETCH_MODELS:-1}" = "1" ]; then
      warn "ACE-Step: pesos ausentes em $ace_models (${missing_ace[*]}); o build tentará baixar."
    else
      blockers+=("ACE-Step: pesos ausentes em $ace_models (${missing_ace[*]})")
    fi
  fi

  load_trellis_token
  if [ -z "${HF_TOKEN:-}" ]; then
    warn "TRELLIS.2: HF_TOKEN não definido; o DINOv3 gated pode falhar no build."
  fi

  printf '\n==> pré-requisitos\n'
  printf '  espaço livre: %s GiB (mínimo: %s GiB)\n' "$available" "$MIN_FREE_GB"
  printf '  docker:       %s\n' "$(check_cmd docker && printf ok || printf ausente)"
  printf '  python3:      %s\n' "$(check_cmd python3 && printf ok || printf ausente)"
  printf '  ACE weights: %s\n' "$ace_models"
  printf '  TRELLIS token: %s\n' "$([ -n "${HF_TOKEN:-}" ] && printf definido || printf ausente)"
  printf '  staging:      %s\n' "$STAGE_DIR"
  printf '  saída:        %s\n' "$OUTPUT"

  if [ ${#blockers[@]} -gt 0 ]; then
    printf '\nBloqueios/avisos:\n'
    printf '  - %s\n' "${blockers[@]}"
    if [ "$strict" = "1" ] && [ "$PREPARE" != "1" ]; then
      die "corrija os bloqueios acima antes do build"
    fi
  fi
}

print_plan() {
  printf '\n==> plano de build\n'
  local tool src stage
  for tool in "${TOOL_KEYS[@]}"; do
    src="$SRC_DIR/${TOOL_SRC[$tool]}"
    stage="$STAGE_DIR/$tool"
    printf '  %-16s %-22s -> %s\n' "$tool" "$src" "$stage"
  done
  printf '\n  dedupe:        %s\n' "$([ "$DEDUPE" = "1" ] && printf sim || printf nao)"
  printf '  dedupe models: %s\n' "$([ "$DEDUPE_MODELS" = "1" ] && printf sim || printf nao)"
  printf '  prune web:     %s\n' "$([ "$PRUNE_WEB" = "1" ] && printf sim || printf nao)"
  printf '  prune kernels: %s\n' "$([ "$PRUNE_GPU_KERNELS" = "1" ] && printf sim || printf nao)"
  printf '  compressão:    %s\n' "$COMP"
  if [ -n "$CPU_LIMIT" ]; then
    printf '  limite de CPU: %s núcleos\n' "$CPU_LIMIT"
  else
    printf '  limite de CPU: sem limite\n'
  fi
  printf '\n  (modo --prepare: nada será buildado)\n'
}

build_animation_catalog_cli() {
  local web="$SRC_DIR/ui/web"
  [ -f "$web/scripts/decompress-animation-catalog.mjs" ] || return 0
  if ! check_cmd node; then
    warn "node ausente; catálogo de animação da CLI não será gerado"
    return 0
  fi
  if [ ! -d "$web/node_modules" ]; then
    warn "node_modules ausente; pulei a descompressão do catálogo de animação"
    return 0
  fi
  log "catálogo de animação (CLI, sem meshopt)"
  ( cd "$web" && node scripts/decompress-animation-catalog.mjs ) \
    || warn "falha ao descomprimir o catálogo de animação"
}

build_tool() {
  local tool="$1"
  local src="$SRC_DIR/${TOOL_SRC[$tool]}"
  local stage="$STAGE_DIR/$tool"
  [ -x "$src/build-appimage.sh" ] || die "build script ausente: $src/build-appimage.sh"

  local -a extra_env=(
    "APPDIR=$stage"
    "SKIP_APPIMAGE=1"
    "PRUNE_WEB=$PRUNE_WEB"
    "PRUNE_GPU_KERNELS=$PRUNE_GPU_KERNELS"
    "HF_HOME=$BUILD_DIR/hf-cache"
    "TMPDIR=$BUILD_DIR/tmp"
    "XDG_CACHE_HOME=$BUILD_DIR/cache"
  )
  case "$tool" in
    acestepmusic)
      extra_env+=("MODELS_DIR=${ACESTEP_MODELS_DIR:-$SRC_DIR/tools/ace-step-1.5/checkpoints}")
      extra_env+=("ACESTEP_FETCH_MODELS=${ACESTEP_FETCH_MODELS:-1}")
      ;;
    fluximage)
      extra_env+=("FLUXIMAGE_ARCH=x86_64")
      ;;
    mosssfx)
      extra_env+=("GPU_ARCH=${GPU_ARCH:-gfx1102}")
      extra_env+=("SOURCE_HF=${MOSS_SOURCE_HF:-$SRC_DIR/tools/moss-soundeffect/data/huggingface}")
      ;;
    pipertts)
      ;;
    skintokensrig)
      extra_env+=("GPU_ARCH=${GPU_ARCH:-gfx1102}")
      extra_env+=("SOURCE_MODELS=${SKIN_SOURCE_MODELS:-$SRC_DIR/tools/skin-tokens/data}")
      ;;
    trellis2model)
      extra_env+=("GPU_ARCH=${GPU_ARCH:-gfx1102}")
      extra_env+=("SOURCE_HF=${TRELLIS_SOURCE_HF:-$SRC_DIR/tools/trellis2/data/huggingface}")
      [ -n "${HF_TOKEN:-}" ] && extra_env+=("HF_TOKEN=$HF_TOKEN")
      ;;
    localai)
      extra_env+=("LOCALAI_MODELS_DIR=${LOCALAI_MODELS_DIR:-$SRC_DIR/tools/local-llm/models}")
      ;;
    meshtools)
      [ -n "${BLENDER_VERSION:-}" ] && extra_env+=("BLENDER_VERSION=$BLENDER_VERSION")
      [ -n "${BLENDER_SHA256:-}" ] && extra_env+=("BLENDER_SHA256=$BLENDER_SHA256")
      [ -n "${MESHTOOLS_BLENDER_SRC:-}" ] && extra_env+=("MESHTOOLS_BLENDER_SRC=$MESHTOOLS_BLENDER_SRC")
      ;;
    *) die "tool desconhecida: $tool" ;;
  esac

  log "build: $tool ($src)"
  mkdir -p "$BUILD_DIR/tmp" "$BUILD_DIR/cache" "$BUILD_DIR/hf-cache"
  ( cd "$src" && env "${extra_env[@]}" ./build-appimage.sh )
  if [ "$CLEANUP_DOCKER" = "1" ]; then
    cleanup_tool_image "$tool"
  fi
}

ensure_animations() {
  local base="$SRC_DIR/ui/web/public/animation-catalog"
  local catalog="$base/catalog.json"
  local thumbs="$base/thumbs"

  vendor_animations() {
    if [ ! -d "$SRC_DIR/ui/web/node_modules" ] && check_cmd npm; then
      ( cd "$SRC_DIR/ui/web" && npm ci --no-fund --no-audit )
    fi
    python3 "$ROOT_DIR/build/vendor-mesh2motion-animations.py" "$@"
  }

  if [ "$SKIP_ANIMATIONS" = "1" ]; then
    log "pulando catálogo de animações (--skip-animations)"
    return 0
  fi
  if [ "$REFRESH_ANIMATIONS" = "1" ]; then
    log "atualizando catálogo de animações (Mesh2Motion)…"
    vendor_animations --force || die "falha ao atualizar o catálogo de animações"
    return 0
  fi
  if [ -f "$catalog" ] && [ -d "$thumbs" ]; then
    local count
    count="$(find "$thumbs" -name '*.svg' | wc -l | tr -d ' ')"
    if [ "$count" -gt 0 ]; then
      log "catálogo de animações: ok ($count thumbnails)"
      return 0
    fi
  fi
  log "catálogo de animações ausente; vendorizando (Mesh2Motion)…"
  vendor_animations || die "falha ao vendorizar o catálogo de animações"
}

build_web() {
  log "build: frontend (React/Vite)"
  if ! check_cmd npm; then
    if [ -f "$SRC_DIR/ui/dist/index.html" ]; then
      warn "npm ausente; reaproveitando src/ui/dist existente"
      return 0
    fi
    die "npm é necessário para compilar o frontend (ou gere src/ui/dist antes do build)"
  fi
  (
    cd "$SRC_DIR/ui/web"
    [ -d node_modules ] || npm ci --no-fund --no-audit
    npm run build
  )
}

cleanup_tool_image() {
  local tool="$1" image
  case "$tool" in
    acestepmusic) image="acestepmusic-env" ;;
    fluximage) image="fluximage-sdcli" ;;
    mosssfx) image="mosssfx-env" ;;
    skintokensrig) image="skintokensrig-env" ;;
    trellis2model) image="trellis2model-env" ;;
    meshtools) image="meshtools-env" ;;
    *) return 0 ;;
  esac
  if docker image inspect "$image" >/dev/null 2>&1; then
    log "removendo imagem Docker: $image"
    docker rmi -f "$image" >/dev/null 2>&1 || warn "não foi possível remover $image"
  fi
}

assemble() {
  log "montando AppDir final"
  rm -rf "$FINAL_APPDIR"
  mkdir -p "$FINAL_APPDIR/usr/bin" "$FINAL_APPDIR/usr/share/aigametools/tools" \
           "$FINAL_APPDIR/usr/share/aigametools/ui"

  install -m 755 "$APPIMAGE_SRC/AppRun" "$FINAL_APPDIR/AppRun"
  install -m 755 "$SRC_DIR/cli/aigametools" "$FINAL_APPDIR/usr/bin/aigametools"
  install -m 755 "$SRC_DIR/cli/record_job.py" "$FINAL_APPDIR/usr/bin/aigametools-record-job"
  install -m 644 "$SRC_DIR/cli/naming.py" "$FINAL_APPDIR/usr/bin/naming.py"
  install -m 644 "$APPIMAGE_SRC/aigametools.desktop" "$FINAL_APPDIR/aigametools.desktop"
  install -m 644 "$APPIMAGE_SRC/aigametools.png" "$FINAL_APPDIR/aigametools.png"

  # UI: exactly what the server needs at runtime — backend + catalog + compiled
  # frontend. Sources (web/), tests and mocks never enter the package.
  local ui_dest="$FINAL_APPDIR/usr/share/aigametools/ui"
  install -m 644 "$SRC_DIR/ui/server.py" "$SRC_DIR/ui/tools.json" "$ui_dest/"
  # Metadados da aba Configurações → Ferramentas (o AppImage marca tudo como
  # embutido; o instalador não é incluído porque é 100% offline).
  install -m 644 "$SRC_DIR/cli/dependencies.json" "$ui_dest/dependencies.json"
  cp -a "$SRC_DIR/ui/dist" "$ui_dest/dist"
  log "ui no pacote: $(du -sh "$ui_dest" | awk '{print $1}')"
  ln -sfn aigametools.png "$FINAL_APPDIR/.DirIcon"

  local tool src stage dest
  for tool in "${TOOL_KEYS[@]}"; do
    stage="$STAGE_DIR/$tool"
    dest="$FINAL_APPDIR/usr/share/aigametools/tools/$tool"
    [ -d "$stage/usr" ] || die "staging incompleto para $tool: $stage/usr (use --skip-build após buildar)"
    mkdir -p "$dest"
    cp -al "$stage/usr" "$dest/" 2>/dev/null || cp -a "$stage/usr" "$dest/"
  done

  log "gerando schema agregado"
  python3 - "$FINAL_APPDIR" "$SRC_DIR" <<'PY'
import json, os, sys
final, src = sys.argv[1], sys.argv[2]
sources = {
    "acestepmusic": "tools/ace-step-1.5/appimage/schema.json",
    "fluximage": "tools/flux2-klein-4b/appimage/schema.json",
    "mosssfx": "tools/moss-soundeffect/docs/schema.json",
    "skintokensrig": "tools/skin-tokens/appimage/schema.json",
    "trellis2model": "tools/trellis2/appimage/schema.json",
    "meshtools": "tools/mesh-tools/appimage/schema.json",
}
merged = {
    "schema_version": "1.0",
    "name": "aigametools",
    "description": "Unified local AI generation suite (audio, image, 3D, rigging).",
    "tools": {},
}
for tool, rel in sources.items():
    path = os.path.join(src, rel)
    if os.path.isfile(path):
        try:
            with open(path, encoding="utf-8") as handle:
                merged["tools"][tool] = json.load(handle)
        except Exception as exc:
            merged["tools"][tool] = {"error": str(exc)}
merged["tools"]["pipertts"] = {
    "name": "pipertts",
    "description": "Piper text-to-speech CLI; see 'aigametools audio speak --help'.",
    "commands": {"speak": {"usage": "pipertts speak --text TEXT --language ID -o OUT.wav"}},
}
out = os.path.join(final, "usr/share/aigametools/schema.json")
os.makedirs(os.path.dirname(out), exist_ok=True)
with open(out, "w", encoding="utf-8") as handle:
    json.dump(merged, handle, indent=1, ensure_ascii=False)
print(f"schema: {out} ({len(merged['tools'])} tools)")
PY

  chmod +x "$FINAL_APPDIR/AppRun" "$FINAL_APPDIR/usr/bin/aigametools"
  # AppImages can be run by users other than the packager; make every payload
  # file at least a+rX (metadata-only, no content rewrite).
  chmod -R a+rX "$FINAL_APPDIR"
  log "tamanho do AppDir: $(du -sh "$FINAL_APPDIR" | awk '{print $1}')"
}

dedupe_stage() {
  [ "$DEDUPE" = "1" ] || return 0
  log "dedupe por hardlink entre tools"
  local -a args=(--root "$STAGE_DIR")
  [ "$DEDUPE_MODELS" = "1" ] && args+=(--include-models)
  python3 "$ROOT_DIR/build/dedupe.py" "${args[@]}"
}

build_image() {
  log "appimagetool"
  mkdir -p "$BUILD_DIR"
  if [ ! -x "$APPIMAGETOOL" ]; then
    if check_cmd curl; then
      curl -fL --retry 5 --retry-delay 3 -o "$APPIMAGETOOL.part" "$APPIMAGETOOL_URL"
    else
      wget -q -O "$APPIMAGETOOL.part" "$APPIMAGETOOL_URL"
    fi
    mv "$APPIMAGETOOL.part" "$APPIMAGETOOL"
    chmod +x "$APPIMAGETOOL"
  fi
  log "gerando $OUTPUT"
  rm -f "$OUTPUT"
  local -a comp_args=(--comp "$COMP")
  if [ -n "$CPU_LIMIT" ]; then
    comp_args+=(--mksquashfs-opt -processors --mksquashfs-opt "$CPU_LIMIT")
  fi
  case "$COMP" in
    zstd)
      comp_args+=(--mksquashfs-opt -Xcompression-level --mksquashfs-opt "$ZSTD_LEVEL")
      comp_args+=(--mksquashfs-opt -b --mksquashfs-opt "$SQUASHFS_BLOCK")
      ;;
  esac
  ARCH=x86_64 "$APPIMAGETOOL" --appimage-extract-and-run --no-appstream \
    "${comp_args[@]}" "$FINAL_APPDIR" "$OUTPUT"
  chmod +x "$OUTPUT"
  printf 'pronto: %s (%s)\n' "$OUTPUT" "$(du -h "$OUTPUT" | awk '{print $1}')"
}

main() {
  check_prereqs "$([ "$PREPARE" = "1" ] && printf 0 || printf 1)"
  print_plan
  if [ "$PREPARE" = "1" ]; then
    printf '\nPré-requisitos verificados. Nada foi buildado.\n'
    return 0
  fi

  mkdir -p "$STAGE_DIR" "$BUILD_DIR/tmp" "$BUILD_DIR/cache" "$BUILD_DIR/hf-cache"

  ensure_animations

  if [ "$SKIP_WEB" = "0" ]; then
    build_web
  else
    log "pulando build do frontend (--skip-web)"
    [ -f "$SRC_DIR/ui/dist/index.html" ] || die "src/ui/dist ausente; rode sem --skip-web"
  fi
  build_animation_catalog_cli

  if [ "$SKIP_BUILD" = "0" ]; then
    local tool
    for tool in "${TOOL_KEYS[@]}"; do
      build_tool "$tool"
    done
  else
    log "pulando builds (--skip-build)"
  fi

  dedupe_stage
  if [ "$STAGE_ONLY" = "1" ]; then
    log "stage-only: staging e dedupe concluídos; AppImage não será montado"
    return 0
  fi
  assemble
  build_image
}

main "$@"
