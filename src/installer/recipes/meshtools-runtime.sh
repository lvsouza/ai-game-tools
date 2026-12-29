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
MESHOPT_VERSION="${MESHOPT_VERSION:-0.1.1}"
MESHOPT_URL="${MESHOPT_URL:-https://files.pythonhosted.org/packages/8a/db/e147eca62cb5971fbf8f3b9603726a185c0f49016db69206fa29adb36ed6/meshopt-0.1.1-cp312-abi3-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl}"
MESHOPT_SIZE="${MESHOPT_SIZE:-81823}"
MESHOPT_SHA256="${MESHOPT_SHA256:-6cab8aebc6db49f0992048f20e27f6b2b7c658fc021cea4f6f505e0f1d33c095}"
NUMPY_VERSION="${NUMPY_VERSION:-2.5.5}"

step "Blender: system dependencies"
apt_install ca-certificates curl xz-utils tar python3 python3-venv \
  libx11-6 libxrender1 libxfixes3 \
  libxi6 libxxf86vm1 libxext6 libsm6 libice6 libgl1 libgomp1 libxkbcommon0 \
  libxrandr2 libxinerama1 libxcursor1

step "Blender: downloading $BLENDER_VERSION"
fetch_file "$URL" "$ARCHIVE" 377929956 "$BLENDER_SHA256"

step "Blender: extracting"
rm -rf "$TARGET/usr/share/meshtools/blender"
mkdir -p "$TARGET/usr/share/meshtools/blender" "$TARGET/usr/bin"
tar -xJf "$ARCHIVE" --strip-components=1 -C "$TARGET/usr/share/meshtools/blender"
[ -x "$TARGET/usr/share/meshtools/blender/blender" ] || die "Blender binary missing"
mkdir -p "$TARGET/usr/share/meshtools/scripts"
cp -a "$ASSETS/meshtools/scripts/." "$TARGET/usr/share/meshtools/scripts/"
cp -a "$ASSETS/meshtools/schema.json" "$TARGET/usr/share/meshtools/schema.json"
if [ -d "$ASSETS/meshtools/rig-presets" ]; then
  cp -a "$ASSETS/meshtools/rig-presets" "$TARGET/usr/share/meshtools/rig-presets"
fi
[ -f "$TARGET/usr/share/meshtools/scripts/decompress_glb.py" ] || die "decompress_glb.py missing"
"$TARGET/usr/share/meshtools/blender/blender" --background --factory-startup --version >/dev/null

step "Mesh tools: Python 3.12 environment (meshopt decoder)"
python_venv 3.12 "$TARGET/usr/python"
MESHOPT_PY="$TARGET/usr/python/bin/python3"
MESHOPT_WHEEL="$CACHE/meshopt-$MESHOPT_VERSION-cp312-abi3-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
fetch_file "$MESHOPT_URL" "$MESHOPT_WHEEL" "$MESHOPT_SIZE" "$MESHOPT_SHA256"
"$MESHOPT_PY" -m pip install --no-cache-dir --disable-pip-version-check \
  --only-binary=:all: "numpy==$NUMPY_VERSION" "$MESHOPT_WHEEL"
LICENSES="$TARGET/usr/share/meshtools/licenses"
mkdir -p "$LICENSES"
for pkg in meshopt numpy; do
  src="$(find "$TARGET/usr/python" -path "*/site-packages/${pkg}-*.dist-info/licenses" -type d -print -quit)"
  if [ -n "$src" ]; then
    mkdir -p "$LICENSES/$pkg"
    cp -a "$src/." "$LICENSES/$pkg/"
  fi
done

step "Mesh tools: meshopt smoke test"
"$MESHOPT_PY" - "$TARGET/usr/share/meshtools/scripts/decompress_glb.py" <<'PY'
import os
import sys

import meshopt
import numpy as np

sys.path.insert(0, os.path.dirname(sys.argv[1]))
import decompress_glb  # noqa: F401,E402

verts = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32)
data = meshopt.encode_gltf_buffer(verts, "ATTRIBUTES")
rows = meshopt.decode_gltf_buffer(data, len(verts), 12, "ATTRIBUTES")
assert rows.tobytes() == verts.tobytes()
print("meshopt ready")
PY
progress 100 "runtime installed"
