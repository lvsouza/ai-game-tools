#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$HERE/_common.sh"

GNM_COMMIT="${GNM_COMMIT:-69a73d4e70c0daacdb2af9e71cc8e52260868781}"
GNM_URL="${GNM_URL:-https://github.com/google/GNM/archive/${GNM_COMMIT}.tar.gz}"
GNM_SIZE="${GNM_SIZE:-52586351}"
GNM_SHA256="${GNM_SHA256:-4fb955a2d3c6edce8423be16e42759c9a57017f3cf335ccf965ee6c8d520cb48}"

step "Character: Python 3.12 environment"
apt_install python3 python3-venv ca-certificates curl tar
python_venv 3.12 "$TARGET/usr/python"
PY="$TARGET/usr/python/bin/python3"

step "Character: GNM runtime dependencies"
"$PY" -m pip install --no-cache-dir --disable-pip-version-check \
  "numpy==2.5.5" "scipy==1.18.1" "absl-py==2.5.1" "etils==1.15.0" \
  "immutabledict==4.3.1" "jaxtyping==0.3.11" "typing_extensions==4.16.0"

step "Character: GNM $GNM_COMMIT"
mkdir -p "$CACHE"
ARCHIVE="$CACHE/gnm-$GNM_COMMIT.tar.gz"
fetch_file "$GNM_URL" "$ARCHIVE" "$GNM_SIZE" "$GNM_SHA256"
WORK="$CACHE/character-work"
rm -rf "$WORK"
mkdir -p "$WORK"
tar xzf "$ARCHIVE" -C "$WORK"
UPSTREAM="$WORK/GNM-$GNM_COMMIT"
[ -d "$UPSTREAM/gnm" ] || die "GNM package directory missing in archive"

PAYLOAD="$TARGET/usr/share/character"
mkdir -p "$PAYLOAD/pylib" "$PAYLOAD/scripts" "$PAYLOAD/licenses"
cp -a "$UPSTREAM/gnm" "$PAYLOAD/pylib/gnm"
cp -a "$UPSTREAM/LICENSE" "$PAYLOAD/licenses/GNM-LICENSE.txt"
if [ -f "$UPSTREAM/README.md" ]; then
  cp -a "$UPSTREAM/README.md" "$PAYLOAD/licenses/GNM-README.md"
fi
copy_asset "character/scripts/." "$PAYLOAD/scripts/"
[ -f "$PAYLOAD/scripts/generate.py" ] || die "character generate.py missing"
[ -f "$PAYLOAD/scripts/catalog.json" ] || die "character catalog.json missing"
[ -f "$PAYLOAD/scripts/presets.json" ] || die "character presets.json missing"

step "Character: import smoke test"
PYTHONPATH="$PAYLOAD/pylib" "$PY" - "$PAYLOAD/scripts" <<'PY'
import json, sys
sys.path.insert(0, sys.argv[1])
import gnm
from gnm.shape import gnm_numpy
import recipe
catalog, presets = recipe.load_metadata()
assert catalog["variants"]["body"]["identity_dim"] == 352
assert presets["defaults"]["preset"]
print("gnm ready", catalog["gnm_version"])
PY

rm -rf "$WORK"
progress 100 "runtime installed"
