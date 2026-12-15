#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

BLENDER_VERSION="${BLENDER_VERSION:-4.5.9}"
BLENDER_SERIES="${BLENDER_SERIES:-4.5}"
BLENDER_SHA256="${BLENDER_SHA256:-dcdc3eca6c9825bb35a8033b689c053f3cb5a9b0cd2a61b2eac2a49436b4ad3d}"
ARCHIVE="$CACHE/blender-$BLENDER_VERSION-linux-x64.tar.xz"
URL="https://download.blender.org/release/Blender$BLENDER_SERIES/blender-$BLENDER_VERSION-linux-x64.tar.xz"

step "Blender: dependências do sistema"
apt_install ca-certificates curl xz-utils tar libx11-6 libxrender1 libxfixes3 \
  libxi6 libxxf86vm1 libxext6 libsm6 libice6 libgl1 libgomp1 libxkbcommon0 \
  libxrandr2 libxinerama1 libxcursor1

step "Blender: baixando $BLENDER_VERSION"
fetch_file "$URL" "$ARCHIVE" 377929956 "$BLENDER_SHA256"

step "Blender: extraindo"
rm -rf "$TARGET/usr/share/meshtools/blender"
mkdir -p "$TARGET/usr/share/meshtools/blender" "$TARGET/usr/bin"
tar -xJf "$ARCHIVE" --strip-components=1 -C "$TARGET/usr/share/meshtools/blender"
[ -x "$TARGET/usr/share/meshtools/blender/blender" ] || die "binário do Blender ausente"
install_wrapper "$TARGET/usr/bin/meshtools"
mkdir -p "$TARGET/usr/share/meshtools/scripts" "$TARGET/usr/share/meshtools/docs"
cp -a "$ASSETS/meshtools/scripts/." "$TARGET/usr/share/meshtools/scripts/"
cp -a "$ASSETS/meshtools/schema.json" "$TARGET/usr/share/meshtools/schema.json"
cp -a "$ASSETS/meshtools/docs/." "$TARGET/usr/share/meshtools/docs/"
if [ -d "$ASSETS/meshtools/rig-presets" ]; then
  cp -a "$ASSETS/meshtools/rig-presets" "$TARGET/usr/share/meshtools/rig-presets"
fi
"$TARGET/usr/share/meshtools/blender/blender" --background --factory-startup --version >/dev/null
progress 100 "runtime instalado"
