#!/usr/bin/env bash
#
# download-weights.sh - legacy weight downloader for development.
#
# The AppImage/container download runtimes and weights on demand from the UI;
# this helper stays available to pre-populate the per-tool caches described in
# build/weights.json. Uses a tiny Docker image with huggingface_hub.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE="${AIGAMETOOLS_DOWNLOADER_IMAGE:-aigametools-downloader:latest}"
REBUILD=0
DOCKER_ARGS=()

usage() {
  cat <<'EOF'
Usage: ./download-weights.sh [options] [-- download_weights.py options]

Wrapper options:
  --rebuild            rebuild the aigametools-downloader image
  --image TAG          downloader image (default: aigametools-downloader:latest)
  -h, --help           this help

Options passed through to download_weights.py:
  --all                download all tools
  --only LIST          comma-separated tools (ace,moss,skin,trellis,flux,piper,localai)
  --force              force re-download
  --dry-run            show the plan without downloading
  --verify             only verify existing files
  --json               final report as JSON
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --rebuild) REBUILD=1; shift ;;
    --image) [ $# -ge 2 ] || { echo "error: --image requires a value" >&2; exit 2; }; IMAGE="$2"; shift 2 ;;
    --image=*) IMAGE="${1#*=}"; shift ;;
    -h|--help) usage; exit 0 ;;
    --) shift; DOCKER_ARGS+=("$@"); break ;;
    *) DOCKER_ARGS+=("$1"); shift ;;
  esac
done

command -v docker >/dev/null 2>&1 || { echo "error: docker not found" >&2; exit 1; }

mkdir -p "$ROOT_DIR/.build-aigametools/container-home" \
         "$ROOT_DIR/.build-aigametools/tmp" \
         "$ROOT_DIR/.build-aigametools/hf-meta" \
         "$ROOT_DIR/.build-aigametools/logs" \
         "$ROOT_DIR/.build-aigametools/markers"

if [ "$REBUILD" = "1" ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  printf '\n==> building the downloader image\n'
  docker build -f "$ROOT_DIR/Dockerfile.download" -t "$IMAGE" "$ROOT_DIR"
fi

printf '\n==> downloads (image %s)\n' "$IMAGE"
printf '  project: %s\n' "$ROOT_DIR"
printf '  logs:    %s\n\n' "$ROOT_DIR/.build-aigametools/logs"

exec docker run --rm \
  -v "$ROOT_DIR:/work" \
  -w /work \
  --user "$(id -u):$(id -g)" \
  -e HOME=/work/.build-aigametools/container-home \
  -e HF_HOME=/work/.build-aigametools/hf-meta \
  -e HF_HUB_ENABLE_HF_TRANSFER=1 \
  -e HF_HUB_DISABLE_TELEMETRY=1 \
  -e TMPDIR=/work/.build-aigametools/tmp \
  -e PYTHONUNBUFFERED=1 \
  "$IMAGE" "${DOCKER_ARGS[@]}"
