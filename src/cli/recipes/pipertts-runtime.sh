#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

PIPER_VERSION="${PIPER_TTS_VERSION:-1.9.0}"
step "Piper: Python + piper-tts $PIPER_VERSION"
apt_install python3 python3-venv ca-certificates curl
python_venv 3.12 "$TARGET/usr/python"
PY="$TARGET/usr/python/bin/python3"
mkdir -p "$TARGET/usr/pylib" "$TARGET/usr/bin"
"$PY" -m pip install --no-cache-dir --disable-pip-version-check --target "$TARGET/usr/pylib" "piper-tts==$PIPER_VERSION"
install_wrapper "$TARGET/usr/bin/pipertts"
progress 100 "runtime instalado"
