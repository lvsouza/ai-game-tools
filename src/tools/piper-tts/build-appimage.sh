#!/usr/bin/env bash
#
# build-appimage.sh - Build the pipertts AppImage with embedded voices.
#
# The AppImage embeds a portable CPython + the piper-tts package (which already
# includes espeak-ng), allowing the current HuggingFace voices to be used. The
# voice catalog is generated from the official voices.json.
#
# Usage:
#   ./build-appimage.sh
#
# Optional variables:
#   PIPER_ARCH         x86_64 | aarch64 (default: detected)
#   PIPER_TTS_VERSION  piper-tts package version (default: 1.9.0)
#   PYTHON_VERSION     portable CPython version (default: 3.12.16)
#   PYTHON_BUILD_TAG   python-build-standalone tag (default: 20261201)
#   PIPER_MODELS       "country|language|voice|quality" list (default: pt_BR cadu + en_US hfc_female)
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
        armv7l|armv7) printf 'armv7l' ;;
        *) uname -m ;;
    esac
}

arch_to_python() {
    case "$1" in
        x86_64|amd64) printf 'x86_64' ;;
        aarch64|arm64) printf 'aarch64' ;;
        *) printf '%s' "$1" ;;
    esac
}

arch_to_appimage() {
    case "$1" in
        x86_64|amd64) printf 'x86_64' ;;
        aarch64|arm64) printf 'aarch64' ;;
        armv7l|armv7|armhf) printf 'armhf' ;;
        *) printf '%s' "$1" ;;
    esac
}

PIPER_ARCH="${PIPER_ARCH:-$(detect_arch)}"
PYTHON_RELEASE_ARCH="$(arch_to_python "$PIPER_ARCH")"
APPIMAGE_ARCH="$(arch_to_appimage "$PIPER_ARCH")"
OUTPUT="$ROOT_DIR/PiperTTS-${PIPER_ARCH}.AppImage"

PIPER_TTS_VERSION="${PIPER_TTS_VERSION:-1.9.0}"
PYTHON_VERSION="${PYTHON_VERSION:-3.12.16}"
PYTHON_BUILD_TAG="${PYTHON_BUILD_TAG:-20261201}"

PYTHON_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PYTHON_BUILD_TAG}/cpython-${PYTHON_VERSION}+${PYTHON_BUILD_TAG}-${PYTHON_RELEASE_ARCH}-unknown-linux-gnu-install_only.tar.gz"
PYTHON_RUNTIME_DIR="$BUILD_DIR/python-${PYTHON_VERSION}-${PYTHON_BUILD_TAG}-${PYTHON_RELEASE_ARCH}"
PYLIB_DIR="$BUILD_DIR/pylib-${PIPER_TTS_VERSION}-${PYTHON_RELEASE_ARCH}"

VOICES_BASE_URL="${VOICES_BASE_URL:-https://huggingface.co/rhasspy/piper-voices/resolve/main}"
VOICES_JSON_URL="${VOICES_BASE_URL}/voices.json"

PIPER_MODELS="${PIPER_MODELS:-pt|pt_BR|cadu|medium en|en_US|hfc_female|medium}"

APPIMAGETOOL_URL="${APPIMAGETOOL_URL:-https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${APPIMAGE_ARCH}.AppImage}"
APPIMAGETOOL="$BUILD_DIR/appimagetool-${APPIMAGE_ARCH}.AppImage"

log() {
    printf '\n==> %s\n' "$*"
}

die() {
    printf 'error: %s\n' "$*" >&2
    exit 1
}

download() {
    local url="$1"
    local dest="$2"

    if [[ -s "$dest" ]]; then
        return 0
    fi

    mkdir -p "$(dirname "$dest")"

    if command -v curl >/dev/null 2>&1; then
        curl -fL --retry 3 --connect-timeout 20 -o "$dest.part" "$url"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$dest.part" "$url"
    else
        die "curl or wget is required"
    fi

    mv "$dest.part" "$dest"
}

check_deps() {
    local missing=()
    local cmd

    for cmd in tar python3; do
        command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd")
    done
    command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || missing+=("curl|wget")

    if (( ${#missing[@]} > 0 )); then
        die "missing dependencies: ${missing[*]}"
    fi

    case "$PIPER_ARCH" in
        x86_64|aarch64) ;;
        *) die "architecture '$PIPER_ARCH' not supported (use x86_64 or aarch64)" ;;
    esac
}

fetch_models() {
    log "downloading embedded voices"
    local model country language voice quality id ext url

    for model in $PIPER_MODELS; do
        IFS='|' read -r country language voice quality <<< "$model"

        [[ -n "${country:-}" && -n "${language:-}" && -n "${voice:-}" && -n "${quality:-}" ]] \
            || die "invalid PIPER_MODELS: '$model' (use country|language|voice|quality)"

        id="${language}-${voice}-${quality}"

        for ext in ".onnx" ".onnx.json"; do
            url="$VOICES_BASE_URL/$country/$language/$voice/$quality/$id$ext"
            download "$url" "$BUILD_DIR/voices/$id$ext"
        done
    done
}

fetch_catalog() {
    log "generating voice catalog"
    download "$VOICES_JSON_URL" "$BUILD_DIR/voices.json"

    python3 - "$BUILD_DIR/voices.json" > "$BUILD_DIR/catalog.tsv" <<'PY'
import json
import sys

path = sys.argv[1]
with open(path, encoding="utf-8") as handle:
    data = json.load(handle)

rows = []
for key, voice in data.items():
    language = voice.get("language", {}) or {}
    files = voice.get("files", {}) or {}
    onnx = next((p for p in files if p.endswith(".onnx")), "")
    config = next((p for p in files if p.endswith(".onnx.json")), "")
    meta = files.get(onnx, {}) or {}
    fields = [
        key,
        language.get("code", ""),
        language.get("family", ""),
        language.get("name_english", ""),
        voice.get("name", ""),
        voice.get("quality", ""),
        str(meta.get("size_bytes", 0)),
        onnx,
        config,
        meta.get("md5_digest", ""),
    ]
    rows.append("\t".join(str(f).replace("\t", " ") for f in fields))

for row in sorted(rows):
    print(row)
PY

    [[ -s "$BUILD_DIR/catalog.tsv" ]] || die "generated catalog is empty"
}

prepare_python_runtime() {
    log "preparing portable CPython ${PYTHON_VERSION}"
    local tarball="$BUILD_DIR/python-${PYTHON_VERSION}-${PYTHON_BUILD_TAG}-${PYTHON_RELEASE_ARCH}.tar.gz"

    download "$PYTHON_URL" "$tarball"

    if [[ ! -x "$PYTHON_RUNTIME_DIR/bin/python3" ]]; then
        rm -rf "$PYTHON_RUNTIME_DIR"
        mkdir -p "$PYTHON_RUNTIME_DIR"
        tar -xzf "$tarball" --strip-components=1 -C "$PYTHON_RUNTIME_DIR"
    fi

    [[ -x "$PYTHON_RUNTIME_DIR/bin/python3" ]] || die "could not extract the portable CPython"
}

prepare_pylib() {
    log "installing piper-tts ${PIPER_TTS_VERSION}"
    local py="$PYTHON_RUNTIME_DIR/bin/python3"

    if [[ ! -d "$PYLIB_DIR/piper_tts" ]]; then
        rm -rf "$PYLIB_DIR"
        mkdir -p "$PYLIB_DIR"

        if ! "$py" -m pip --version >/dev/null 2>&1; then
            "$py" -m ensurepip --upgrade
        fi

        PIP_CONFIG_FILE=/dev/null \
        PIP_NO_INPUT=1 \
        PYTHONDONTWRITEBYTECODE=1 \
            "$py" -m pip install \
                --disable-pip-version-check \
                --no-cache-dir \
                --no-warn-script-location \
                --target "$PYLIB_DIR" \
                "piper-tts==${PIPER_TTS_VERSION}"
    fi

    PYTHONPATH="$PYLIB_DIR" PYTHONDONTWRITEBYTECODE=1 \
        "$py" -c 'import piper_tts, onnxruntime' \
        || die "failed to validate the piper-tts installation"

    PYTHONPATH="$PYLIB_DIR" PYTHONDONTWRITEBYTECODE=1 \
        "$py" -c 'import importlib.metadata as m; print("piper-tts", m.version("piper-tts"))'
}

assemble_appdir() {
    log "assembling AppDir"
    rm -rf "$APPDIR"

    mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/pipertts/voices"

    local model
    for model in "$BUILD_DIR"/voices/*.onnx "$BUILD_DIR"/voices/*.onnx.json; do
        [[ -f "$model" ]] && cp "$model" "$APPDIR/usr/share/pipertts/voices/"
    done

    cp "$BUILD_DIR/catalog.tsv" "$APPDIR/usr/share/pipertts/catalog.tsv"

    cp -a "$PYTHON_RUNTIME_DIR" "$APPDIR/usr/python"
    cp -a "$PYLIB_DIR" "$APPDIR/usr/pylib"

    cp "$APPIMAGE_SRC/AppRun" "$APPDIR/AppRun"
    cp "$APPIMAGE_SRC/pipertts" "$APPDIR/usr/bin/pipertts"
    cp "$APPIMAGE_SRC/pipertts.desktop" "$APPDIR/pipertts.desktop"
    cp "$APPIMAGE_SRC/pipertts.png" "$APPDIR/pipertts.png"

    ln -sf pipertts.png "$APPDIR/.DirIcon"

    chmod +x "$APPDIR/AppRun" "$APPDIR/usr/bin/pipertts"
    chmod +x "$APPDIR/usr/python/bin/"*

    return 0
}

build_appimage() {
    if [[ "${SKIP_APPIMAGE:-0}" == "1" ]]; then
        log "skipping AppImage (SKIP_APPIMAGE=1)"
        return 0
    fi
    log "downloading appimagetool"
    download "$APPIMAGETOOL_URL" "$APPIMAGETOOL"
    chmod +x "$APPIMAGETOOL"

    log "building $OUTPUT"
    rm -f "$OUTPUT"

    ARCH="$APPIMAGE_ARCH" "$APPIMAGETOOL" --appimage-extract-and-run --no-appstream "$APPDIR" "$OUTPUT"

    chmod +x "$OUTPUT"
    log "done: $OUTPUT"
    printf 'size: %s\n' "$(du -h "$OUTPUT" | awk '{print $1}')"
}

main() {
    check_deps
    mkdir -p "$BUILD_DIR"

    fetch_models
    fetch_catalog
    prepare_python_runtime
    prepare_pylib

    assemble_appdir
    build_appimage
}

main "$@"
