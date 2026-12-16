#!/usr/bin/env bash
#
# build-appimage.sh - Build the FluxImage AppImage (FLUX.2 Klein 4B).
#
# The AppImage bundles a Vulkan build of stable-diffusion.cpp (sd-cli), the
# fluximage CLI, and the Q8 model files for the distilled and base profiles.
#
# Usage:
#   ./build-appimage.sh
#
# Optional environment variables:
#   FLUXIMAGE_ARCH     x86_64 | aarch64 (default: detected; only x86_64 tested)
#   SDCPP_REF          stable-diffusion.cpp commit/tag (default: pinned)
#   SDCLI_BIN          prebuilt sd-cli path (skips the Docker build)
#   MODELS_BASE_URL    override the Hugging Face base URL
#   APPIMAGETOOL_URL   override the appimagetool download URL
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-appimage"
APPDIR="${APPDIR:-$ROOT_DIR/AppDir}"

detect_arch() {
    case "$(uname -m)" in
        x86_64|amd64) printf 'x86_64' ;;
        aarch64|arm64) printf 'aarch64' ;;
        *) uname -m ;;
    esac
}

arch_to_appimage() {
    case "$1" in
        x86_64|amd64) printf 'x86_64' ;;
        aarch64|arm64) printf 'aarch64' ;;
        *) printf '%s' "$1" ;;
    esac
}

FLUXIMAGE_ARCH="${FLUXIMAGE_ARCH:-$(detect_arch)}"
APPIMAGE_ARCH="$(arch_to_appimage "$FLUXIMAGE_ARCH")"
OUTPUT="$ROOT_DIR/FluxImage-${FLUXIMAGE_ARCH}.AppImage"

SDCPP_REF="${SDCPP_REF:-da1c031c0b1b0d3c4ee1a8fdfaa124be8eb8c723}"
SDCLI_BIN="${SDCLI_BIN:-}"
SDCLI="$BUILD_DIR/sd-cli"
MODELS_DIR="$BUILD_DIR/models"

APPIMAGETOOL_URL="${APPIMAGETOOL_URL:-https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${APPIMAGE_ARCH}.AppImage}"
APPIMAGETOOL="$BUILD_DIR/appimagetool-${APPIMAGE_ARCH}.AppImage"

# name|url|sha256|size
MODEL_SPECS=(
    "flux-2-klein-4b-Q8_0.gguf|https://huggingface.co/leejet/FLUX.2-klein-4B-GGUF/resolve/main/flux-2-klein-4b-Q8_0.gguf|0bba6951258ec8f92d51114a8fa13e66828297bfff58a738f52729b3ef66fa28|4300629440|models/diffusion_models"
    "flux-2-klein-base-4b-Q8_0.gguf|https://huggingface.co/leejet/FLUX.2-klein-base-4B-GGUF/resolve/main/flux-2-klein-base-4b-Q8_0.gguf|197fbc64147d4f0a0ddf4c9e667b05a3790a73ed12f92d391f0f4d286ee30fe8|4300629440|models/diffusion_models"
    "Qwen3-4B-Q8_0.gguf|https://huggingface.co/unsloth/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q8_0.gguf|eed555233267a33c7e8ee31682762cc7751b3f6d224039086e0e846f05fffa5d|4280405792|models/text_encoders"
    "flux2-vae.safetensors|https://huggingface.co/Comfy-Org/flux2-dev/resolve/main/split_files/vae/flux2-vae.safetensors|d64f3a68e1cc4f9f4e29b6e0da38a0204fe9a49f2d4053f0ec1fa1ca02f9c4b5|336213556|models/vae"
)

log() {
    printf '\n==> %s\n' "$*"
}

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

docker_build() {
  local -a limit_args=()
  local cpu_limit="${AIGAMETOOLS_DOCKER_CPU_LIMIT:-${AIGAMETOOLS_CPU_LIMIT:-}}"
  case "$cpu_limit" in ''|*[!0-9]*) cpu_limit="" ;; esac
  if [ -n "$cpu_limit" ] && [ "$cpu_limit" -gt 0 ]; then
    limit_args=(
      --resource cpu-period=100000
      --resource "cpu-quota=$((cpu_limit * 100000))"
      --resource cpu-shares=128
    )
  fi
  docker build "${limit_args[@]}" "$@"
}

download() {
    local url="$1"
    local dest="$2"
    [[ -s "$dest" ]] && return 0
    mkdir -p "$(dirname "$dest")"
    if command -v curl >/dev/null 2>&1; then
        curl -fL --retry 5 --retry-delay 3 --connect-timeout 20 -C - -o "$dest.part" "$url"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -c -O "$dest.part" "$url"
    else
        die "curl or wget is required"
    fi
    mv "$dest.part" "$dest"
}

verify_file() {
    local path="$1" sha="$2" size="$3"
    [[ -f "$path" ]] || return 1
    [[ "$(stat -c %s "$path" 2>/dev/null || echo 0)" == "$size" ]] || return 1
    printf '%s  %s\n' "$sha" "$path" | sha256sum -c - >/dev/null 2>&1
}

check_deps() {
    local missing=()
    local cmd
    for cmd in tar sha256sum; do
        command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd")
    done
    command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || missing+=("curl|wget")
    if (( ${#missing[@]} > 0 )); then
        die "missing dependencies: ${missing[*]}"
    fi
    case "$FLUXIMAGE_ARCH" in
        x86_64) ;;
        *) die "architecture '$FLUXIMAGE_ARCH' is not supported (use x86_64)" ;;
    esac
}

build_sdcli() {
    if [[ -n "$SDCLI_BIN" ]]; then
        log "using prebuilt sd-cli: $SDCLI_BIN"
        [[ -f "$SDCLI_BIN" ]] || die "SDCLI_BIN not found: $SDCLI_BIN"
        cp -f "$SDCLI_BIN" "$SDCLI"
        chmod +x "$SDCLI"
        return 0
    fi

    if [[ -x "$SDCLI" ]]; then
        log "reusing existing sd-cli: $SDCLI"
        return 0
    fi

    command -v docker >/dev/null 2>&1 || die "docker is required to build sd-cli (or set SDCLI_BIN)"

    log "building stable-diffusion.cpp (Vulkan) at $SDCPP_REF"
    docker_build -f "$APPIMAGE_SRC/Dockerfile.sdcli" -t fluximage-sdcli \
        --build-arg "SDCPP_REF=$SDCPP_REF" \
        --build-arg "MAX_JOBS=${MAX_JOBS:-8}" "$APPIMAGE_SRC"

    log "extracting sd-cli"
    docker run --rm -v "$BUILD_DIR:/host" fluximage-sdcli \
        sh -c "cp /src/build/bin/sd-cli /host/sd-cli && chmod 755 /host/sd-cli && chown $(id -u):$(id -g) /host/sd-cli"
    [[ -x "$SDCLI" ]] || die "failed to extract sd-cli"
}

fetch_models() {
    log "preparing models (Q8)"
    mkdir -p "$MODELS_DIR"

    local spec name url sha size subpath src dest
    for spec in "${MODEL_SPECS[@]}"; do
        IFS='|' read -r name url sha size subpath <<< "$spec"
        dest="$MODELS_DIR/$name"
        src="$ROOT_DIR/$subpath/$name"

        if verify_file "$dest" "$sha" "$size"; then
            log "[ok] $name"
            continue
        fi

        if verify_file "$src" "$sha" "$size"; then
            log "[link] $name (from $subpath)"
            ln -f "$src" "$dest" 2>/dev/null || cp "$src" "$dest"
        else
            log "[download] $name"
            download "$url" "$dest"
            verify_file "$dest" "$sha" "$size" || {
                rm -f "$dest"
                die "checksum/size mismatch for $name"
            }
            log "[ok] $name"
        fi
    done
}

assemble_appdir() {
    log "assembling AppDir"
    rm -rf "$APPDIR"
    mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/fluximage/models"

    cp -f "$SDCLI" "$APPDIR/usr/bin/sd-cli"
    cp -f "$APPIMAGE_SRC/fluximage" "$APPDIR/usr/bin/fluximage"
    cp -f "$APPIMAGE_SRC/AppRun" "$APPDIR/AppRun"
    cp -f "$APPIMAGE_SRC/fluximage.desktop" "$APPDIR/fluximage.desktop"
    cp -f "$APPIMAGE_SRC/fluximage.png" "$APPDIR/fluximage.png"
    cp -f "$APPIMAGE_SRC/schema.json" "$APPDIR/usr/share/fluximage/schema.json"

    local spec name url sha size subpath
    for spec in "${MODEL_SPECS[@]}"; do
        IFS='|' read -r name url sha size subpath <<< "$spec"
        cp -l "$MODELS_DIR/$name" "$APPDIR/usr/share/fluximage/models/$name" 2>/dev/null \
            || cp "$MODELS_DIR/$name" "$APPDIR/usr/share/fluximage/models/$name"
    done

    ln -sf fluximage.png "$APPDIR/.DirIcon"
    chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/fluximage" "$APPDIR/usr/bin/sd-cli"

    log "AppDir size: $(du -sh "$APPDIR" | awk '{print $1}')"
}

build_appimage() {
    if [[ "${SKIP_APPIMAGE:-0}" == "1" ]]; then
        log "skipping AppImage (SKIP_APPIMAGE=1)"
        return 0
    fi
    log "fetching appimagetool"
    download "$APPIMAGETOOL_URL" "$APPIMAGETOOL"
    chmod +x "$APPIMAGETOOL"

    log "building $OUTPUT"
    rm -f "$OUTPUT"
    ARCH="$APPIMAGE_ARCH" "$APPIMAGETOOL" --appimage-extract-and-run --no-appstream \
        "$APPDIR" "$OUTPUT"
    chmod +x "$OUTPUT"
    log "done: $OUTPUT"
    printf 'size: %s\n' "$(du -h "$OUTPUT" | awk '{print $1}')"
}

main() {
    check_deps
    mkdir -p "$BUILD_DIR"
    build_sdcli
    fetch_models
    assemble_appdir
    build_appimage
}

main "$@"
