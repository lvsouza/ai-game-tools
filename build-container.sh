#!/usr/bin/env bash
#
# build-container.sh - build the slim container image.
#
# The image contains only the server/UI, our CLI/installer and the small
# project-owned installer assets. Runtimes, weights and the animation catalog
# are downloaded by the user from upstream repositories through the settings
# screen. The AppImage remains the full, offline artifact.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TAG="${AIGAMETOOLS_CONTAINER_TAG:-aigametools:slim}"
NO_CACHE=0
SKIP_CHECK=0
DEV_MODE=""
CONTEXT_DIR="$ROOT_DIR/.build-aigametools/slim-context"

usage() {
  cat <<'EOF'
Uso: ./build-container.sh [opções]

Opções:
  --tag TAG       nome:tag da imagem (default: aigametools:slim)
  --no-cache      docker build --no-cache
  --skip-check    não valida Docker antes de buildar
  --dev           sobe o ambiente de desenvolvimento (build + up -d)
  --dev-build     rebuilda apenas as imagens de dev
  --dev-down      derruba o ambiente de dev
  --dev-logs      acompanha os logs de dev (tail -f)
  -h, --help      esta ajuda

A imagem slim não embute runtimes/pesos/animações. O contexto de build é
montado em .build-aigametools/slim-context com:
  cli/         dispatcher, instalador, receitas e manifesto
  ui/          server.py, tools.json e dist compilado
  installers/  apenas wrappers/patches/docs nossos

Compile o frontend antes: (cd src/ui/web && npm ci && npm run build)
O AppImage continua sendo o artefato completo/offline: ./build-appimage.sh.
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
    --runtimes)
      printf 'error: --runtimes foi removido; o container é slim por padrão e baixa tudo pela UI.\n' >&2
      printf '       Para o artefato completo/offline use ./build-appimage.sh.\n' >&2
      exit 2
      ;;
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
    up|build)
      mkdir -p "$ROOT_DIR/.build-aigametools"
      python3 "$ROOT_DIR/build/stage-installer-assets.py" "$ROOT_DIR/.build-aigametools/installers" >/dev/null
      ;;
  esac
  case "$DEV_MODE" in
    up)
      mkdir -p "$ROOT_DIR/.dev-workspace"
      compose up --build --force-recreate -d
      printf '\ndev no ar:\n'
      printf '  UI (HMR):   http://localhost:7860\n'
      printf '  API direto: http://localhost:7861\n'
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

printf '\n==> container slim (server + interface)\n'
printf '  imagem: %s\n' "$TAG"

if [ ! -f "$ROOT_DIR/src/ui/dist/index.html" ]; then
  echo "error: src/ui/dist não encontrado; compile o frontend antes:" >&2
  echo "       (cd src/ui/web && npm ci && npm run build)" >&2
  exit 2
fi

printf '\n==> preparando contexto em %s\n' "$CONTEXT_DIR"
rm -rf "$CONTEXT_DIR"
mkdir -p "$CONTEXT_DIR/cli" "$CONTEXT_DIR/ui" "$CONTEXT_DIR/installers"
cp -a "$ROOT_DIR/src/cli/." "$CONTEXT_DIR/cli/"
rm -rf "$CONTEXT_DIR/cli/__pycache__" "$CONTEXT_DIR/cli/.aigametools"
cp "$ROOT_DIR/src/ui/server.py" "$ROOT_DIR/src/ui/tools.json" "$CONTEXT_DIR/ui/"
cp -a "$ROOT_DIR/src/ui/dist" "$CONTEXT_DIR/ui/dist"
# O catálogo de animações (GLBs CC0) NÃO entra na imagem: o usuário baixa pela
# tela de configurações. Mantemos só os metadados/thumbnails gerados por nós.
find "$CONTEXT_DIR/ui/dist/animation-catalog" -path '*/animations/*.glb' -delete 2>/dev/null || true
find "$CONTEXT_DIR/ui/dist/animation-catalog" -type d -name animations -empty -delete 2>/dev/null || true
rm -f "$CONTEXT_DIR/ui/dist/animation-catalog/catalog.json"
python3 "$ROOT_DIR/build/stage-installer-assets.py" "$CONTEXT_DIR/installers" >/dev/null

printf '  cli:          %s\n' "$(du -sh "$CONTEXT_DIR/cli" | awk '{print $1}')"
printf '  ui/dist:      %s\n' "$(du -sh "$CONTEXT_DIR/ui/dist" | awk '{print $1}')"
printf '  installers:   %s\n' "$(du -sh "$CONTEXT_DIR/installers" | awk '{print $1}')"
printf '\n==> docker build\n'

args=(-f "$ROOT_DIR/Dockerfile" -t "$TAG")
[ "$NO_CACHE" = "1" ] && args+=(--no-cache)
docker build "${args[@]}" "$CONTEXT_DIR"

printf '\npronto: %s\n' "$TAG"
printf 'exemplo (GPU AMD/ROCm + Vulkan):\n'
printf '  docker run --rm -p 7860:7860 \\\n'
printf '    --device=/dev/kfd --device=/dev/dri --group-add video --group-add render \\\n'
printf '    -v aigametools-data:/data %s\n' "$TAG"
printf '\nA tela Configurações → Ferramentas baixa runtimes/pesos sob demanda.\n'
