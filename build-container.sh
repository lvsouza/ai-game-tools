#!/usr/bin/env bash
#
# build-container.sh - build the slim container image.
#
# The image contains only the server/UI, our CLI/installer and the small
# project-owned installer assets. Runtimes, weights and the animation catalog
# are downloaded by the user from upstream repositories through the settings
# screen. The AppImage follows the same on-demand model.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TAG="${AIGAMETOOLS_CONTAINER_TAG:-aigametools:slim}"
VERSION="${AIGAMETOOLS_VERSION:-$(tr -d '[:space:]' < "$ROOT_DIR/VERSION" 2>/dev/null || true)}"
VERSION="${VERSION:-dev}"
REVISION="${AIGAMETOOLS_REVISION:-$(git -C "$ROOT_DIR" rev-parse --short=12 HEAD 2>/dev/null || true)}"
REVISION="${REVISION:-unknown}"
SOURCE_URL="${AIGAMETOOLS_SOURCE:-https://github.com/lvsouza/ai-game-tools}"
NO_CACHE=0
SKIP_CHECK=0
DEV_MODE=""
CONTEXT_DIR="$ROOT_DIR/.build-aigametools/slim-context"

usage() {
  cat <<'EOF'
Usage: ./build-container.sh [options]

Options:
  --tag TAG       image name:tag (default: aigametools:slim)
  --version VER   release version embedded in the image (default: ./VERSION)
  --revision REV  source revision embedded in the image (default: git HEAD)
  --source URL    source repository embedded in the image labels
  --no-cache      docker build --no-cache
  --skip-check    do not validate Docker before building
  --dev           start the development environment (build + up -d)
  --dev-build     rebuild only the dev images
  --dev-down      tear down the dev environment
  --dev-logs      follow the dev logs (tail -f)
  -h, --help      this help

The slim image does not embed runtimes/weights/animations. The build context is
assembled in .build-aigametools/slim-context with:
  lib/         tools.json and shared Python modules
  ui/          server Python modules and compiled dist
  installer/   installer, recipes and manifest
  installers/  only our wrappers/patches/docs

Build the frontend first: (cd src/ui/web && npm ci && npm run build)
The AppImage follows the same slim model: ./build-appimage.sh.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --tag) [ $# -ge 2 ] || { echo "error: --tag requires a value" >&2; exit 2; }; TAG="$2"; shift 2 ;;
    --tag=*) TAG="${1#*=}"; shift ;;
    --version) [ $# -ge 2 ] || { echo "error: --version requires a value" >&2; exit 2; }; VERSION="$2"; shift 2 ;;
    --version=*) VERSION="${1#*=}"; shift ;;
    --revision) [ $# -ge 2 ] || { echo "error: --revision requires a value" >&2; exit 2; }; REVISION="$2"; shift 2 ;;
    --revision=*) REVISION="${1#*=}"; shift ;;
    --source) [ $# -ge 2 ] || { echo "error: --source requires a value" >&2; exit 2; }; SOURCE_URL="$2"; shift 2 ;;
    --source=*) SOURCE_URL="${1#*=}"; shift ;;
    --no-cache) NO_CACHE=1; shift ;;
    --skip-check) SKIP_CHECK=1; shift ;;
    --dev) DEV_MODE="up"; shift ;;
    --dev-build) DEV_MODE="build"; shift ;;
    --dev-down) DEV_MODE="down"; shift ;;
    --dev-logs) DEV_MODE="logs"; shift ;;
    --runtimes)
      printf 'error: --runtimes was removed; the container is slim by default and downloads everything through the UI.\n' >&2
      printf '       For the executable shell on the host use ./build-appimage.sh.\n' >&2
      exit 2
      ;;
    -h|--help) usage; exit 0 ;;
    *) echo "error: unknown option: $1" >&2; exit 2 ;;
  esac
done

if [ "$SKIP_CHECK" = "0" ]; then
  command -v docker >/dev/null 2>&1 || { echo "error: docker not found" >&2; exit 1; }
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
      printf '\ndev running:\n'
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
printf '  image:    %s\n' "$TAG"
printf '  version:  %s\n' "$VERSION"
printf '  revision: %s\n' "$REVISION"

if [ ! -f "$ROOT_DIR/src/ui/dist/index.html" ]; then
  echo "error: src/ui/dist not found; build the frontend first:" >&2
  echo "       (cd src/ui/web && npm ci && npm run build)" >&2
  exit 2
fi

printf '\n==> preparando contexto em %s\n' "$CONTEXT_DIR"
rm -rf "$CONTEXT_DIR"
mkdir -p "$CONTEXT_DIR/lib" "$CONTEXT_DIR/sdk" "$CONTEXT_DIR/ui" "$CONTEXT_DIR/installer" "$CONTEXT_DIR/installers"
printf '%s\n' "$VERSION" > "$CONTEXT_DIR/VERSION"
cp -a "$ROOT_DIR/src/lib/." "$CONTEXT_DIR/lib/"
cp -a "$ROOT_DIR/src/sdk/." "$CONTEXT_DIR/sdk/"
find "$ROOT_DIR/src/ui" -maxdepth 1 -name '*.py' ! -name 'test_*.py' -exec cp {} "$CONTEXT_DIR/ui/" \;
cp -a "$ROOT_DIR/src/ui/dist" "$CONTEXT_DIR/ui/dist"
cp -a "$ROOT_DIR/src/installer/." "$CONTEXT_DIR/installer/"
rm -rf "$CONTEXT_DIR/installer/__pycache__" "$CONTEXT_DIR/installer/recipes/__pycache__"
# The animation catalog (CC0 GLBs) does NOT go into the image: the user downloads
# it from the settings screen. We keep only the metadata/thumbnails generated by us.
find "$CONTEXT_DIR/ui/dist/animation-catalog" -path '*/animations/*.glb' -delete 2>/dev/null || true
find "$CONTEXT_DIR/ui/dist/animation-catalog" -type d -name animations -empty -delete 2>/dev/null || true
rm -f "$CONTEXT_DIR/ui/dist/animation-catalog/catalog.json"
python3 "$ROOT_DIR/build/stage-installer-assets.py" "$CONTEXT_DIR/installers" >/dev/null

printf '  lib:          %s\n' "$(du -sh "$CONTEXT_DIR/lib" | awk '{print $1}')"
printf '  sdk:          %s\n' "$(du -sh "$CONTEXT_DIR/sdk" | awk '{print $1}')"
printf '  installer:    %s\n' "$(du -sh "$CONTEXT_DIR/installer" | awk '{print $1}')"
printf '  ui/dist:      %s\n' "$(du -sh "$CONTEXT_DIR/ui/dist" | awk '{print $1}')"
printf '  installers:   %s\n' "$(du -sh "$CONTEXT_DIR/installers" | awk '{print $1}')"
printf '\n==> docker build\n'

args=(
  -f "$ROOT_DIR/Dockerfile"
  -t "$TAG"
  --build-arg "AIGAMETOOLS_VERSION=$VERSION"
  --build-arg "AIGAMETOOLS_REVISION=$REVISION"
  --build-arg "AIGAMETOOLS_SOURCE=$SOURCE_URL"
)
[ "$NO_CACHE" = "1" ] && args+=(--no-cache)
docker build "${args[@]}" "$CONTEXT_DIR"

printf '\ndone: %s\n' "$TAG"
printf 'example (AMD/ROCm GPU + Vulkan):\n'
printf '  docker run --rm -p 7860:7860 \\\n'
printf '    --device=/dev/kfd --device=/dev/dri --group-add video --group-add render \\\n'
printf '    -v aigametools-data:/data %s\n' "$TAG"
printf '\nThe Settings → Tools screen downloads runtimes/weights on demand.\n'
