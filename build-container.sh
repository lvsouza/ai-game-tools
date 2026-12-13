#!/usr/bin/env bash
#
# build-container.sh - build the container image.
#
# Default: PLACEHOLDER image (only unified CLI/UI, no runtimes/weights).
# --runtimes: embed the deduped per-tool runtimes from the AppImage staging
#             (.build-aigametools/AppDir) into a full image; weights are
#             fetched at runtime into /data/state (skintokensrig ships its
#             checkpoints until its upstream fetch is implemented).
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TAG="${AIGAMETOOLS_CONTAINER_TAG:-aigametools:placeholder}"
NO_CACHE=0
SKIP_CHECK=0
DEV_MODE=""
WITH_RUNTIMES=0
CONTEXT_DIR="$ROOT_DIR/.build-aigametools/container-context"

usage() {
  cat <<'EOF'
Uso: ./build-container.sh [opções]

Opções:
  --tag TAG       nome:tag da imagem (default: aigametools:placeholder)
  --runtimes      builda a imagem completa (Dockerfile.full) embutindo os
                  runtimes dedupados do staging do AppImage; exige
                  .build-aigametools/AppDir (rode ./build-appimage.sh antes)
  --no-cache      docker build --no-cache
  --skip-check    não valida Docker antes de buildar
  --dev           sobe o ambiente de desenvolvimento (build + up -d)
  --dev-build     rebuilda apenas as imagens de dev
  --dev-down      derruba o ambiente de dev
  --dev-logs      acompanha os logs de dev (tail -f)
  -h, --help      esta ajuda

O ambiente dev (docker-compose.dev.yml) monta o código local no container e
serve a UI em http://localhost:5173 (Vite HMR) com a API em :7860.

O build padrão gera apenas o placeholder com CLI/UI. Com --runtimes, os pesos
continuam fora da imagem e são baixados em tempo de execução (fetch) para
/data/state; veja Dockerfile.full.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --tag) [ $# -ge 2 ] || { echo "error: --tag exige valor" >&2; exit 2; }; TAG="$2"; shift 2 ;;
    --tag=*) TAG="${1#*=}"; shift ;;
    --runtimes) WITH_RUNTIMES=1; shift ;;
    --no-cache) NO_CACHE=1; shift ;;
    --skip-check) SKIP_CHECK=1; shift ;;
    --dev) DEV_MODE="up"; shift ;;
    --dev-build) DEV_MODE="build"; shift ;;
    --dev-down) DEV_MODE="down"; shift ;;
    --dev-logs) DEV_MODE="logs"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "error: opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

if [ "$SKIP_CHECK" = "0" ]; then
  command -v docker >/dev/null 2>&1 || { echo "error: docker não encontrado" >&2; exit 1; }
fi

COMPOSE_FILE="$ROOT_DIR/docker-compose.dev.yml"

if [ -n "$DEV_MODE" ]; then
  compose() {
    docker compose -f "$COMPOSE_FILE" "$@"
  }
  case "$DEV_MODE" in
    up)
      mkdir -p "$ROOT_DIR/.dev-workspace"
      compose up --build -d
      printf '\ndev no ar:\n'
      printf '  UI (HMR):   http://localhost:5173\n'
      printf '  API direto: http://localhost:7860\n'
      printf '  logs:       %s --dev-logs\n' "$0"
      ;;
    build)
      compose build
      ;;
    down)
      compose down
      ;;
    logs)
      compose logs -f --tail=100
      ;;
  esac
  exit $?
fi

printf '\n==> container placeholder\n'
printf '  imagem: %s\n' "$TAG"
printf '  aviso:  sem runtimes e sem pesos; apenas CLI/UI.\n\n'

if [ "$WITH_RUNTIMES" = "1" ]; then
  if [ ! -d "$ROOT_DIR/.build-aigametools/AppDir/usr/share/aigametools/tools" ]; then
    echo "error: staging ausente; rode ./build-appimage.sh (ou --skip-build) antes de --runtimes" >&2
    exit 2
  fi
  printf '\n==> preparando contexto de runtimes\n'
  rm -rf "$CONTEXT_DIR"
  mkdir -p "$CONTEXT_DIR"
  cp -al "$ROOT_DIR/.build-aigametools/AppDir/usr/share/aigametools/tools" "$CONTEXT_DIR/tools"
  cp -al "$ROOT_DIR/src/cli" "$CONTEXT_DIR/cli"
  cp -al "$ROOT_DIR/src/ui" "$CONTEXT_DIR/ui"
  # Pesos que o fetch baixa em runtime ficam fora da imagem. O skintokensrig
  # mantém os checkpoints embutidos (fetch upstream ainda é TODO).
  rm -rf "$CONTEXT_DIR/tools/acestepmusic/usr/share/acestepmusic/models"
  rm -rf "$CONTEXT_DIR/tools/fluximage/usr/share/fluximage/models"
  rm -rf "$CONTEXT_DIR/tools/mosssfx/usr/share/mosssfx/models"
  rm -rf "$CONTEXT_DIR/tools/trellis2model/usr/share/trellis2model/models"
  rm -rf "$CONTEXT_DIR/tools/pipertts/usr/share/pipertts/voices"
  mkdir -p "$CONTEXT_DIR/tools/acestepmusic/usr/share/acestepmusic" \
           "$CONTEXT_DIR/tools/fluximage/usr/share/fluximage" \
           "$CONTEXT_DIR/tools/mosssfx/usr/share/mosssfx" \
           "$CONTEXT_DIR/tools/trellis2model/usr/share/trellis2model"
  printf '  contexto: %s\n' "$CONTEXT_DIR"
  printf '  tamanho:  %s (hardlinks com o staging; os blocos são compartilhados)\n' \
    "$(du -sh "$CONTEXT_DIR" | awk '{print $1}')"
  args=(-f "$ROOT_DIR/Dockerfile.full" -t "${TAG%-placeholder}full")
  [ "$NO_CACHE" = "1" ] && args+=(--no-cache)
  docker build "${args[@]}" "$CONTEXT_DIR"
  printf '\npronto: %s\n' "${TAG%-placeholder}full"
  printf 'exemplo:\n'
  printf '  docker run --rm -p 7860:7860 -v aigametools-data:/data %s\n' "${TAG%-placeholder}full"
  exit 0
fi

args=(-f "$ROOT_DIR/Dockerfile" -t "$TAG")
[ "$NO_CACHE" = "1" ] && args+=(--no-cache)
docker build "${args[@]}" "$ROOT_DIR"

printf '\npronto: %s\n' "$TAG"
printf 'exemplo:\n'
printf '  docker run --rm -p 7860:7860 -v aigametools-data:/data %s\n' "$TAG"
