#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

AUTOREMESHER_COMMIT="${AUTOREMESHER_COMMIT:-1068b15b6297fe530ff4f86a403e1b1365be322e}"
WORK="$CACHE/autoremesher-work"
SRC="$WORK/src"

step "AutoRemesher: build dependencies"
apt_install git build-essential qtbase5-dev qttools5-dev-tools libqt5svg5-dev \
  libqt5opengl5-dev libtbb-dev libgl1-mesa-dev

step "AutoRemesher: source @ $AUTOREMESHER_COMMIT"
mkdir -p "$WORK"
if [ ! -d "$SRC/.git" ]; then
  rm -rf "$SRC"
  git clone --quiet https://github.com/huxingyi/autoremesher.git "$SRC"
fi
git -C "$SRC" checkout -q "$AUTOREMESHER_COMMIT"

step "AutoRemesher: build"
JOBS="$(nproc 2>/dev/null || echo 4)"
(cd "$SRC" && qmake && make -j"$JOBS")

step "AutoRemesher: install"
BIN="$(find "$SRC" -maxdepth 4 -type f -name autoremesher -perm -u+x | head -1)"
[ -n "$BIN" ] || die "autoremesher binary not found after build"
mkdir -p "$TARGET/usr/bin"
install -m 0755 "$BIN" "$TARGET/usr/bin/autoremesher"
if QT_QPA_PLATFORM=offscreen timeout 30 "$TARGET/usr/bin/autoremesher" --help >/dev/null 2>&1; then
  info "headless smoke test ok"
else
  info "warning: headless smoke test failed (Qt/OpenGL); binary installed anyway"
fi
progress 100 "runtime installed"
