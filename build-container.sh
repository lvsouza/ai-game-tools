#!/usr/bin/env bash
#
# build-container.sh - build the PLACEHOLDER container image.
#
# This image only contains the unified CLI/UI. Runtimes and weights are not
# included yet; see Dockerfile for the planned layout.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TAG="${AIGAMETOOLS_CONTAINER_TAG:-aigametools:placeholder}"
NO_CACHE=0
SKIP_CHECK=0
DEV_MODE=""

usage() {
  cat <<'EOF'
Uso: ./build-container.sh [opções]

Opções:
  --tag TAG       nome:tag da imagem (default: aigametools:placeholder)
  --no-cache      docker build --no-cache
  --skip-check    não valida Docker antes de buildar
  --dev           sobe o ambiente de desenvolvimento (build + up -d)
  --dev-build     rebuilda apenas as imagens de dev
  --dev-down      derruba o ambiente de dev
  --dev-logs      acompanha os logs de dev (tail -f)
  -h, --help      esta ajuda

O ambiente dev (docker-compose.dev.yml) monta o código local no container e
serve a UI em http://localhost:5173 (Vite HMR) com a API em :7860.

Este build gera apenas o placeholder com CLI/UI. Runtimes e pesos ainda não
fazem parte da imagem.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --tag) [ $# -ge 2 ] || { echo "error: --tag exige valor" >&2; exit 2; }; TAG="$2"; shift 2 ;;
    --tag=*) TAG="${1#*=}"; shift ;;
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

args=(-f "$ROOT_DIR/Dockerfile" -t "$TAG")
[ "$NO_CACHE" = "1" ] && args+=(--no-cache)
docker build "${args[@]}" "$ROOT_DIR"

printf '\npronto: %s\n' "$TAG"
printf 'exemplo:\n'
printf '  docker run --rm -p 7860:7860 -v aigametools-data:/data %s\n' "$TAG"
