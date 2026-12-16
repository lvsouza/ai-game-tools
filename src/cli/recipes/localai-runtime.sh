#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

LLAMA_TAG="${LLAMA_TAG:-b11556}"
LLAMA_ARCHIVE="llama-${LLAMA_TAG}-bin-ubuntu-x64.tar.gz"
LLAMA_URL="https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_TAG}/${LLAMA_ARCHIVE}"
LLAMA_SHA256="348194375ac304784844165b0632e041d312eead817fed7f37ec53afddabe7f4"
LLAMA_SIZE=17716049

step "Nomeador local: llama.cpp $LLAMA_TAG (CPU)"
fetch_file "$LLAMA_URL" "$CACHE/$LLAMA_ARCHIVE" "$LLAMA_SIZE" "$LLAMA_SHA256"

rm -rf "$TARGET/usr/bin"
mkdir -p "$TARGET/usr/bin" "$TARGET/usr/share/doc/localai"
rm -rf "$CACHE/llama-$LLAMA_TAG"
tar -xzf "$CACHE/$LLAMA_ARCHIVE" -C "$CACHE"
SRC="$CACHE/llama-$LLAMA_TAG"
[ -x "$SRC/llama-completion" ] || die "llama-completion ausente em $SRC"

cp -a "$SRC/llama-completion" "$TARGET/usr/bin/llama-completion"
for lib in "$SRC"/lib*.so*; do
  [ -e "$lib" ] || continue
  cp -a "$lib" "$TARGET/usr/bin/"
done
[ -f "$SRC/LICENSE" ] && cp -a "$SRC/LICENSE" "$TARGET/usr/share/doc/localai/LICENSE-llama.cpp"
copy_asset "localai/assetnamer" "$TARGET/usr/bin/assetnamer"
if [ -d "$ASSETS/localai/licenses" ]; then
  cp -a "$ASSETS/localai/licenses/." "$TARGET/usr/share/doc/localai/"
fi
chmod 755 "$TARGET/usr/bin/assetnamer" "$TARGET/usr/bin/llama-completion"

LD_LIBRARY_PATH="$TARGET/usr/bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
  "$TARGET/usr/bin/llama-completion" --version >/dev/null
progress 100 "runtime instalado"
