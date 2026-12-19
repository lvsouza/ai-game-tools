#!/usr/bin/env bash
#
# build-appimage.sh - build the single AIGameTools AppImage (shell only).
#
# The AppImage contains only our code: CLI/dispatcher, web server, compiled UI,
# installer, recipes and the small project-owned installer assets. Runtimes,
# weights and the animation catalog are downloaded by the user from the tools
# screen (same model as the slim container).
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="$ROOT_DIR/src"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-aigametools"
FINAL_APPDIR="$BUILD_DIR/AppDir"
OUTPUT="${AIGAMETOOLS_OUTPUT:-$ROOT_DIR/AIGameTools-x86_64.AppImage}"
APPIMAGETOOL_URL="${APPIMAGETOOL_URL:-https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage}"
APPIMAGETOOL="$BUILD_DIR/appimagetool-x86_64.AppImage"

# Keep every temporary file inside the project (including the AppImage runtime
# extraction done by appimagetool --appimage-extract-and-run).
export TMPDIR="$BUILD_DIR/tmp"
cleanup_tmp() { rm -rf "$TMPDIR"/appimage_extracted_* 2>/dev/null || true; }
trap cleanup_tmp EXIT

PREPARE=0
SKIP_WEB=0
SKIP_ANIMATIONS=0
REFRESH_ANIMATIONS=0
CLEAN=0
MIN_FREE_GB="${AIGAMETOOLS_MIN_FREE_GB:-5}"
COMP="zstd"
ZSTD_LEVEL="${AIGAMETOOLS_ZSTD_LEVEL:-19}"
SQUASHFS_BLOCK="${AIGAMETOOLS_SQUASHFS_BLOCK:-1M}"
CPU_LIMIT="${AIGAMETOOLS_CPU_LIMIT:-}"

log() { printf '\n==> %s\n' "$*"; }
warn() { printf 'warning: %s\n' "$*" >&2; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

usage() {
  cat <<'EOF'
Uso: ./build-appimage.sh [opções]

Opções:
  --prepare              valida dependências e mostra o plano, sem buildar
  --skip-web             não recompila o frontend (usa src/ui/dist existente)
  --skip-animations      não verifica/vendoriza o catálogo de animações
  --refresh-animations   rebaixa/regenera o catálogo Mesh2Motion (rede)
  --cpu-limit N          limita mksquashfs a N núcleos
  --clean                remove .build-aigametools e sai
  --comp zstd|xz|gzip    compressão do squashfs (default: zstd)
  --output PATH          AppImage de saída
  --min-free-gb N        espaço livre mínimo para build (default: 5)
  -h, --help             esta ajuda

O AppImage gerado é uma casca: runtimes, pesos e catálogo são baixados pela
tela Configurações → Ferramentas. Nada de terceiros é embutido.

Tudo é gerado dentro de .build-aigametools/, exceto o AppImage final.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --prepare) PREPARE=1; shift ;;
    --skip-web) SKIP_WEB=1; shift ;;
    --skip-animations) SKIP_ANIMATIONS=1; shift ;;
    --refresh-animations) REFRESH_ANIMATIONS=1; shift ;;
    --cpu-limit) [ $# -ge 2 ] || die "--cpu-limit exige valor"; CPU_LIMIT="$2"; shift 2 ;;
    --cpu-limit=*) CPU_LIMIT="${1#*=}"; shift ;;
    --clean) CLEAN=1; shift ;;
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
fi

if [ "$CLEAN" = "1" ]; then
  rm -rf "$BUILD_DIR"
  printf 'removido: %s\n' "$BUILD_DIR"
  exit 0
fi

available_gb() {
  local kb
  kb="$(df -Pk "$ROOT_DIR" 2>/dev/null | awk 'NR==2{print $4}')" || kb=0
  [ -n "$kb" ] || kb=0
  printf '%s\n' "$((kb / 1024 / 1024))"
}

check_cmd() { command -v "$1" >/dev/null 2>&1; }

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
  if [ "$SKIP_WEB" = "0" ] && ! check_cmd npm; then
    if [ -f "$SRC_DIR/ui/dist/index.html" ]; then
      warn "npm ausente; usando src/ui/dist existente"
    else
      blockers+=("npm é necessário para compilar o frontend (ou gere src/ui/dist antes)")
    fi
  fi

  if [ "$available" -lt "$MIN_FREE_GB" ]; then
    blockers+=("espaço livre insuficiente: ${available} GiB < ${MIN_FREE_GB} GiB")
  fi

  printf '\n==> pré-requisitos\n'
  printf '  espaço livre: %s GiB (mínimo: %s GiB)\n' "$available" "$MIN_FREE_GB"
  printf '  npm:          %s\n' "$(check_cmd npm && printf ok || printf ausente)"
  printf '  python3:      %s\n' "$(check_cmd python3 && printf ok || printf ausente)"
  printf '  frontend:     %s\n' "$SRC_DIR/ui/dist"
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
  printf '  conteúdo:    casca (CLI + UI + instalador + receitas + assets)\n'
  printf '  frontend:    %s\n' "$([ "$SKIP_WEB" = "1" ] && printf 'reaproveitar dist' || printf 'compilar (npm run build)')"
  printf '  animações:   %s\n' "$([ "$SKIP_ANIMATIONS" = "1" ] && printf 'pular' || printf 'verificar/vendorizar metadados')"
  printf '  compressão:  %s\n' "$COMP"
  if [ -n "$CPU_LIMIT" ]; then
    printf '  limite de CPU: %s núcleos\n' "$CPU_LIMIT"
  else
    printf '  limite de CPU: sem limite\n'
  fi
  printf '\n  (modo --prepare: nada será buildado)\n'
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

stage_installer_assets() {
  log "staging: assets do instalador"
  python3 "$ROOT_DIR/build/stage-installer-assets.py" "$BUILD_DIR/installers" >/dev/null
}

prune_animation_payloads() {
  local dist="$1"
  local dir
  for dir in animation-catalog animation-catalog-cli; do
    [ -d "$dist/$dir" ] || continue
    find "$dist/$dir" -path '*/animations/*.glb' -delete 2>/dev/null || true
    find "$dist/$dir" -type d -name animations -empty -delete 2>/dev/null || true
    rm -f "$dist/$dir/catalog.json"
  done
}

assemble() {
  log "montando AppDir"
  [ -f "$SRC_DIR/ui/server.py" ] || die "server da UI ausente: $SRC_DIR/ui/server.py"
  [ -f "$SRC_DIR/ui/dist/index.html" ] || die "frontend não compilado: $SRC_DIR/ui/dist/index.html"
  rm -rf "$FINAL_APPDIR"
  mkdir -p "$FINAL_APPDIR/usr/bin" \
           "$FINAL_APPDIR/usr/share/aigametools/cli" \
           "$FINAL_APPDIR/usr/share/aigametools/ui"

  install -m 755 "$APPIMAGE_SRC/AppRun" "$FINAL_APPDIR/AppRun"
  install -m 755 "$SRC_DIR/cli/aigametools" "$FINAL_APPDIR/usr/bin/aigametools"
  install -m 644 "$APPIMAGE_SRC/aigametools.desktop" "$FINAL_APPDIR/aigametools.desktop"
  install -m 644 "$APPIMAGE_SRC/aigametools.png" "$FINAL_APPDIR/aigametools.png"
  ln -sfn aigametools.png "$FINAL_APPDIR/.DirIcon"

  local cli_dest="$FINAL_APPDIR/usr/share/aigametools/cli"
  cp -a "$SRC_DIR/cli/." "$cli_dest/"
  rm -rf "$cli_dest/__pycache__" "$cli_dest/.aigametools" \
         "$cli_dest/installers" "$cli_dest/recipes/__pycache__"
  cp -a "$BUILD_DIR/installers" "$cli_dest/installers"
  chmod +x "$cli_dest/installer.py" "$cli_dest/recipes/"*.sh

  local ui_dest="$FINAL_APPDIR/usr/share/aigametools/ui"
  install -m 644 "$SRC_DIR/ui/server.py" "$SRC_DIR/ui/tools.json" "$ui_dest/"
  cp -a "$SRC_DIR/ui/dist" "$ui_dest/dist"
  prune_animation_payloads "$ui_dest/dist"

  chmod +x "$FINAL_APPDIR/AppRun" "$FINAL_APPDIR/usr/bin/aigametools"
  chmod -R a+rX "$FINAL_APPDIR"
  log "conteúdo: cli $(du -sh "$cli_dest" | awk '{print $1}'), ui $(du -sh "$ui_dest" | awk '{print $1}')"
  log "tamanho do AppDir: $(du -sh "$FINAL_APPDIR" | awk '{print $1}')"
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

  mkdir -p "$BUILD_DIR/tmp"

  ensure_animations

  if [ "$SKIP_WEB" = "0" ]; then
    build_web
  else
    log "pulando build do frontend (--skip-web)"
    [ -f "$SRC_DIR/ui/dist/index.html" ] || die "src/ui/dist ausente; rode sem --skip-web"
  fi

  stage_installer_assets
  assemble
  build_image
}

main "$@"
