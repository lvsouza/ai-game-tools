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
Usage: ./build-appimage.sh [options]

Options:
  --prepare              validate dependencies and show the plan, without building
  --skip-web             do not rebuild the frontend (use existing src/ui/dist)
  --skip-animations      do not check/vendor the animation catalog
  --refresh-animations   re-download/regenerate the Mesh2Motion catalog (network)
  --cpu-limit N          limit mksquashfs to N cores
  --clean                remove .build-aigametools and exit
  --comp zstd|xz|gzip    squashfs compression (default: zstd)
  --output PATH          output AppImage
  --min-free-gb N        minimum free space for the build (default: 5)
  -h, --help             this help

The generated AppImage is a shell: runtimes, weights and catalog are downloaded
from the Settings → Tools screen. No third-party content is embedded.

Everything is generated inside .build-aigametools/, except the final AppImage.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --prepare) PREPARE=1; shift ;;
    --skip-web) SKIP_WEB=1; shift ;;
    --skip-animations) SKIP_ANIMATIONS=1; shift ;;
    --refresh-animations) REFRESH_ANIMATIONS=1; shift ;;
    --cpu-limit) [ $# -ge 2 ] || die "--cpu-limit requires a value"; CPU_LIMIT="$2"; shift 2 ;;
    --cpu-limit=*) CPU_LIMIT="${1#*=}"; shift ;;
    --clean) CLEAN=1; shift ;;
    --comp) [ $# -ge 2 ] || die "--comp requires a value"; COMP="$2"; shift 2 ;;
    --comp=*) COMP="${1#*=}"; shift ;;
    --output) [ $# -ge 2 ] || die "--output requires a value"; OUTPUT="$2"; shift 2 ;;
    --output=*) OUTPUT="${1#*=}"; shift ;;
    --min-free-gb) [ $# -ge 2 ] || die "--min-free-gb requires a value"; MIN_FREE_GB="$2"; shift 2 ;;
    --min-free-gb=*) MIN_FREE_GB="${1#*=}"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) die "unknown option: $1" ;;
  esac
done

if [ -n "$CPU_LIMIT" ]; then
  case "$CPU_LIMIT" in
    ''|*[!0-9]*) die "--cpu-limit must be a positive integer" ;;
  esac
  [ "$CPU_LIMIT" -gt 0 ] || die "--cpu-limit must be greater than zero"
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
  printf 'removed: %s\n' "$BUILD_DIR"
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
    check_cmd "$cmd" || blockers+=("missing command: $cmd")
  done
  if ! check_cmd curl && ! check_cmd wget; then
    blockers+=("curl or wget is required")
  fi
  if [ "$SKIP_WEB" = "0" ] && ! check_cmd npm; then
    if [ -f "$SRC_DIR/ui/dist/index.html" ]; then
      warn "npm missing; using existing src/ui/dist"
    else
      blockers+=("npm is required to build the frontend (or generate src/ui/dist beforehand)")
    fi
  fi

  if [ "$available" -lt "$MIN_FREE_GB" ]; then
    blockers+=("insufficient free space: ${available} GiB < ${MIN_FREE_GB} GiB")
  fi

  printf '\n==> prerequisites\n'
  printf '  free space:   %s GiB (minimum: %s GiB)\n' "$available" "$MIN_FREE_GB"
  printf '  npm:          %s\n' "$(check_cmd npm && printf ok || printf missing)"
  printf '  python3:      %s\n' "$(check_cmd python3 && printf ok || printf missing)"
  printf '  frontend:     %s\n' "$SRC_DIR/ui/dist"
  printf '  output:       %s\n' "$OUTPUT"

  if [ ${#blockers[@]} -gt 0 ]; then
    printf '\nBlockers/warnings:\n'
    printf '  - %s\n' "${blockers[@]}"
    if [ "$strict" = "1" ] && [ "$PREPARE" != "1" ]; then
      die "fix the blockers above before building"
    fi
  fi
}

print_plan() {
  printf '\n==> build plan\n'
  printf '  content:     shell (CLI + UI + installer + recipes + assets)\n'
  printf '  frontend:    %s\n' "$([ "$SKIP_WEB" = "1" ] && printf 'reuse dist' || printf 'build (npm run build)')"
  printf '  animations:  %s\n' "$([ "$SKIP_ANIMATIONS" = "1" ] && printf 'skip' || printf 'check/vendor metadata')"
  printf '  compression: %s\n' "$COMP"
  if [ -n "$CPU_LIMIT" ]; then
    printf '  CPU limit:   %s cores\n' "$CPU_LIMIT"
  else
    printf '  CPU limit:   none\n'
  fi
  printf '\n  (--prepare mode: nothing will be built)\n'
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
    log "skipping animation catalog (--skip-animations)"
    return 0
  fi
  if [ "$REFRESH_ANIMATIONS" = "1" ]; then
    log "updating animation catalog (Mesh2Motion)…"
    vendor_animations --force || die "failed to update the animation catalog"
    return 0
  fi
  if [ -f "$catalog" ] && [ -d "$thumbs" ]; then
    local count
    count="$(find "$thumbs" -name '*.svg' | wc -l | tr -d ' ')"
    if [ "$count" -gt 0 ]; then
      log "animation catalog: ok ($count thumbnails)"
      return 0
    fi
  fi
  log "animation catalog missing; vendoring (Mesh2Motion)…"
  vendor_animations || die "failed to vendor the animation catalog"
}

build_web() {
  log "build: frontend (React/Vite)"
  if ! check_cmd npm; then
    if [ -f "$SRC_DIR/ui/dist/index.html" ]; then
      warn "npm missing; reusing existing src/ui/dist"
      return 0
    fi
    die "npm is required to build the frontend (or generate src/ui/dist before the build)"
  fi
  (
    cd "$SRC_DIR/ui/web"
    [ -d node_modules ] || npm ci --no-fund --no-audit
    npm run build
  )
}

stage_installer_assets() {
  log "staging: installer assets"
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
  log "assembling AppDir"
  [ -f "$SRC_DIR/ui/server.py" ] || die "UI server missing: $SRC_DIR/ui/server.py"
  [ -f "$SRC_DIR/ui/dist/index.html" ] || die "frontend not built: $SRC_DIR/ui/dist/index.html"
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
  install -m 644 "$SRC_DIR/ui/server.py" "$SRC_DIR/ui/tools.json" "$SRC_DIR/ui/tools.pt-BR.json" "$ui_dest/"
  cp -a "$SRC_DIR/ui/dist" "$ui_dest/dist"
  prune_animation_payloads "$ui_dest/dist"

  chmod +x "$FINAL_APPDIR/AppRun" "$FINAL_APPDIR/usr/bin/aigametools"
  chmod -R a+rX "$FINAL_APPDIR"
  log "content: cli $(du -sh "$cli_dest" | awk '{print $1}'), ui $(du -sh "$ui_dest" | awk '{print $1}')"
  log "AppDir size: $(du -sh "$FINAL_APPDIR" | awk '{print $1}')"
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
  log "generating $OUTPUT"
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
  printf 'done: %s (%s)\n' "$OUTPUT" "$(du -h "$OUTPUT" | awk '{print $1}')"
}

main() {
  check_prereqs "$([ "$PREPARE" = "1" ] && printf 0 || printf 1)"
  print_plan
  if [ "$PREPARE" = "1" ]; then
    printf '\nPrerequisites verified. Nothing was built.\n'
    return 0
  fi

  mkdir -p "$BUILD_DIR/tmp"

  ensure_animations

  if [ "$SKIP_WEB" = "0" ]; then
    build_web
  else
    log "skipping frontend build (--skip-web)"
    [ -f "$SRC_DIR/ui/dist/index.html" ] || die "src/ui/dist missing; run without --skip-web"
  fi

  stage_installer_assets
  assemble
  build_image
}

main "$@"
