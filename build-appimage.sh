#!/usr/bin/env bash
#
# build-appimage.sh - build the AIGameTools AppImage (CLI shell only).
#
# The AppImage contains only the compiled Rust client and the AppRun entry.
# All generation happens in the Docker container managed by `aigametools setup`.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLI_DIR="$ROOT_DIR/src/cli"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-aigametools"
FINAL_APPDIR="$BUILD_DIR/AppDir"
VERSION="$(tr -d '[:space:]' < "$ROOT_DIR/VERSION")"
OUTPUT="${AIGAMETOOLS_OUTPUT:-$ROOT_DIR/dist/aigametools-${VERSION}-linux-x86_64.AppImage}"
APPIMAGETOOL_URL="${APPIMAGETOOL_URL:-https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage}"
APPIMAGETOOL="$BUILD_DIR/appimagetool-x86_64.AppImage"
MUSL_TARGET="x86_64-unknown-linux-musl"

export TMPDIR="$BUILD_DIR/tmp"
mkdir -p "$TMPDIR"
cleanup_tmp() { rm -rf "$TMPDIR"/appimage_extracted_* 2>/dev/null || true; }
trap cleanup_tmp EXIT

PREPARE=0
SKIP_CLI=0
CLEAN=0
MIN_FREE_GB="${AIGAMETOOLS_MIN_FREE_GB:-2}"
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
  --prepare          validate dependencies and show the plan, without building
  --skip-cli         reuse the already compiled Rust binary
  --cpu-limit N      limit mksquashfs to N cores
  --clean            remove .build-aigametools and exit
  --comp zstd|xz|gzip squashfs compression (default: zstd)
  --output PATH      output AppImage (default: dist/aigametools-<version>-linux-x86_64.AppImage)
  --min-free-gb N    minimum free space for the build (default: 2)
  -h, --help         this help

The AppImage is a thin CLI: it talks to the container API created by
`aigametools setup`. The binary embeds tools.json at compile time.
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --prepare) PREPARE=1; shift ;;
    --skip-cli) SKIP_CLI=1; shift ;;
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

cargo_available() {
  if check_cmd cargo; then
    return 0
  fi
  [ -f "$HOME/.cargo/env" ] || return 1
  # shellcheck disable=SC1091
  . "$HOME/.cargo/env"
  check_cmd cargo
}

musl_available() {
  cargo_available || return 1
  rustup target list --installed 2>/dev/null | grep -qx "$MUSL_TARGET"
}

check_prereqs() {
  local strict="$1"
  local blockers=()
  local available
  available="$(available_gb)"

  for cmd in bash tar sha256sum; do
    check_cmd "$cmd" || blockers+=("missing command: $cmd")
  done
  if ! check_cmd curl && ! check_cmd wget; then
    blockers+=("curl or wget is required")
  fi
  if [ "$SKIP_CLI" = "0" ] && ! cargo_available; then
    blockers+=("cargo is required to build the CLI (or use --skip-cli)")
  fi

  if [ "$available" -lt "$MIN_FREE_GB" ]; then
    blockers+=("insufficient free space: ${available} GiB < ${MIN_FREE_GB} GiB")
  fi

  printf '\n==> prerequisites\n'
  printf '  free space: %s GiB (minimum: %s GiB)\n' "$available" "$MIN_FREE_GB"
  printf '  cargo:      %s\n' "$(cargo_available && printf ok || printf missing)"
  printf '  target:     %s\n' "$(musl_available && printf '%s' "$MUSL_TARGET" || printf 'host (musl target not installed)')"
  printf '  output:     %s\n' "$OUTPUT"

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
  printf '  content:     CLI shell (Rust binary + AppRun)\n'
  printf '  rust:        %s\n' "$([ "$SKIP_CLI" = "1" ] && printf 'reuse existing binary' || printf 'cargo build --release')"
  printf '  compression: %s\n' "$COMP"
  if [ -n "$CPU_LIMIT" ]; then
    printf '  CPU limit:   %s cores\n' "$CPU_LIMIT"
  else
    printf '  CPU limit:   none\n'
  fi
  if [ "$PREPARE" = "1" ]; then
    printf '\n  (--prepare mode: nothing will be built)\n'
  fi
}

build_cli() {
  log "build: Rust CLI"
  cargo_available || die "cargo not found; install Rust or use --skip-cli"
  local -a target_args=()
  if musl_available; then
    target_args=(--target "$MUSL_TARGET")
  else
    warn "musl target not installed; building for the host target"
  fi
  ( cd "$CLI_DIR" && cargo build --release "${target_args[@]}" )
}

cli_binary() {
  if musl_available; then
    printf '%s\n' "$CLI_DIR/target/$MUSL_TARGET/release/aigametools"
  else
    printf '%s\n' "$CLI_DIR/target/release/aigametools"
  fi
}

assemble() {
  log "assembling AppDir"
  local bin
  bin="$(cli_binary)"
  [ -x "$bin" ] || die "CLI binary not found: $bin (run without --skip-cli)"
  rm -rf "$FINAL_APPDIR"
  mkdir -p "$FINAL_APPDIR/usr/bin"
  install -m 755 "$APPIMAGE_SRC/AppRun" "$FINAL_APPDIR/AppRun"
  install -m 755 "$bin" "$FINAL_APPDIR/usr/bin/aigametools"
  install -m 644 "$APPIMAGE_SRC/aigametools.desktop" "$FINAL_APPDIR/aigametools.desktop"
  install -m 644 "$APPIMAGE_SRC/aigametools.png" "$FINAL_APPDIR/aigametools.png"
  ln -sfn aigametools.png "$FINAL_APPDIR/.DirIcon"
  chmod -R a+rX "$FINAL_APPDIR"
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
  mkdir -p "$(dirname "$OUTPUT")"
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
  (
    cd "$(dirname "$OUTPUT")"
    sha256sum "$(basename "$OUTPUT")" > "$(basename "$OUTPUT").sha256"
  )
  printf 'done: %s (%s)\n' "$OUTPUT" "$(du -h "$OUTPUT" | awk '{print $1}')"
}

main() {
  check_prereqs "$([ "$PREPARE" = "1" ] && printf 0 || printf 1)"
  print_plan
  if [ "$PREPARE" = "1" ]; then
    printf '\nPrerequisites verified. Nothing was built.\n'
    return 0
  fi
  if [ "$SKIP_CLI" = "0" ]; then
    build_cli
  else
    log "skipping CLI build (--skip-cli)"
  fi
  assemble
  build_image
}

main "$@"
