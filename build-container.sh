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

usage() {
  cat <<'EOF'
Uso: ./build-container.sh [opções]

Opções:
  --tag TAG       nome:tag da imagem (default: aigametools:placeholder)
  --no-cache      docker build --no-cache
  --skip-check    não valida Docker antes de buildar
  -h, --help      esta ajuda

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
    -h|--help) usage; exit 0 ;;
    *) echo "error: opção desconhecida: $1" >&2; exit 2 ;;
  esac
done

if [ "$SKIP_CHECK" = "0" ]; then
  command -v docker >/dev/null 2>&1 || { echo "error: docker não encontrado" >&2; exit 1; }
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
