#!/usr/bin/env bash
#
# build-appimage.sh - stage the lightweight local naming runtime (Bonsai 2 2B).
#
# Bundles a pinned CPU build of llama.cpp (upstream b11556, which supports the
# ternary Q2_0 Bonsai weights) and the Ternary-Bonsai-2-2B-Q2_0.gguf model.
# The runtime is CPU-only and does not need the vision projector.
#
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPIMAGE_SRC="$ROOT_DIR/appimage"
BUILD_DIR="$ROOT_DIR/.build-appimage"
APPDIR="${APPDIR:-$ROOT_DIR/AppDir}"

LLAMA_TAG="${LLAMA_TAG:-b11556}"
LLAMA_ARCHIVE="llama-${LLAMA_TAG}-bin-ubuntu-x64.tar.gz"
LLAMA_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_TAG}/${LLAMA_ARCHIVE}"
LLAMA_SHA256="348194375ac304784844165b0632e041d312eead817fed7f37ec53afddabe7f4"
LLAMA_SIZE=17716049

MODEL_NAME="Ternary-Bonsai-2-2B-Q2_0.gguf"
MODEL_URL="https://huggingface.co/prism-ml/Ternary-Bonsai-2-2B-gguf/resolve/main/${MODEL_NAME}"
MODEL_SHA256="c2893fa6f951daee8b7263d5f49b455e57989ef56417a22125b03566dc560650"
MODEL_SIZE=546689504

MODELS_DIR="${LOCALAI_MODELS_DIR:-$ROOT_DIR/models}"
MODEL_PATH="$MODELS_DIR/$MODEL_NAME"

log() { printf '\n==> %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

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
        die "curl ou wget é necessário"
    fi
    mv "$dest.part" "$dest"
}

verify_file() {
    local path="$1" sha="$2" size="$3"
    [[ -f "$path" ]] || return 1
    [[ "$(stat -c %s "$path" 2>/dev/null || echo 0)" == "$size" ]] || return 1
    printf '%s  %s\n' "$sha" "$path" | sha256sum -c - >/dev/null 2>&1
}

fetch_llama() {
    local archive="$BUILD_DIR/$LLAMA_ARCHIVE"
    mkdir -p "$BUILD_DIR"
    if verify_file "$archive" "$LLAMA_SHA256" "$LLAMA_SIZE"; then
        log "[ok] $LLAMA_ARCHIVE"
        return 0
    fi
    log "[download] $LLAMA_ARCHIVE"
    download "$LLAMA_URL" "$archive"
    verify_file "$archive" "$LLAMA_SHA256" "$LLAMA_SIZE" || {
        rm -f "$archive"
        die "checksum/tamanho inválido para $LLAMA_ARCHIVE"
    }
    log "[ok] $LLAMA_ARCHIVE"
}

fetch_model() {
    mkdir -p "$MODELS_DIR"
    if verify_file "$MODEL_PATH" "$MODEL_SHA256" "$MODEL_SIZE"; then
        log "[ok] $MODEL_NAME"
        return 0
    fi
    log "[download] $MODEL_NAME"
    download "$MODEL_URL" "$MODEL_PATH"
    verify_file "$MODEL_PATH" "$MODEL_SHA256" "$MODEL_SIZE" || {
        rm -f "$MODEL_PATH"
        die "checksum/tamanho inválido para $MODEL_NAME"
    }
    log "[ok] $MODEL_NAME"
}

assemble_appdir() {
    log "assembling AppDir"
    rm -rf "$APPDIR"
    mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/localai/models" "$APPDIR/usr/share/doc/localai"

    local extract="$BUILD_DIR/llama-extract"
    rm -rf "$extract"
    mkdir -p "$extract"
    tar -xzf "$BUILD_DIR/$LLAMA_ARCHIVE" -C "$extract"
    local src="$extract/llama-$LLAMA_TAG"
    [[ -x "$src/llama-completion" ]] || die "llama-completion ausente no arquivo do llama.cpp"

    cp -a "$src/llama-completion" "$APPDIR/usr/bin/llama-completion"
    local lib
    for lib in "$src"/lib*.so*; do
        [[ -e "$lib" ]] || continue
        cp -a "$lib" "$APPDIR/usr/bin/"
    done
    cp -f "$APPIMAGE_SRC/assetnamer" "$APPDIR/usr/bin/assetnamer"
    chmod +x "$APPDIR/usr/bin/assetnamer" "$APPDIR/usr/bin/llama-completion"
    cp -f "$src/LICENSE" "$APPDIR/usr/share/doc/localai/LICENSE-llama.cpp" 2>/dev/null || true
    cp -f "$ROOT_DIR/licenses/LICENSE-Bonsai-Apache-2.0.txt" "$APPDIR/usr/share/doc/localai/"
    cp -f "$ROOT_DIR/licenses/NOTICE-Bonsai.txt" "$APPDIR/usr/share/doc/localai/"
    cp -l "$MODEL_PATH" "$APPDIR/usr/share/localai/models/$MODEL_NAME" 2>/dev/null \
        || cp -f "$MODEL_PATH" "$APPDIR/usr/share/localai/models/$MODEL_NAME"

    log "AppDir size: $(du -sh "$APPDIR" | awk '{print $1}')"
}

main() {
    mkdir -p "$BUILD_DIR"
    fetch_llama
    fetch_model
    assemble_appdir
}

main "$@"
