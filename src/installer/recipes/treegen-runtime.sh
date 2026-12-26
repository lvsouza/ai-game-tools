#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

TREEGEN_VERSION="${TREEGEN_VERSION:-2.22.0}"
PROC_URL="${PROC_URL:-https://github.com/SamG-Coder/ProcThreeTree/archive/refs/tags/v${TREEGEN_VERSION}.tar.gz}"
PROC_SIZE="${PROC_SIZE:-105680177}"
PROC_SHA256="${PROC_SHA256:-e506b12f34ad61dcaeee58ca3019e39044d1c39113b76f1472a449977cfd88b6}"
THREE_URL="${THREE_URL:-https://registry.npmjs.org/three/-/three-0.187.0.tgz}"
THREE_SIZE="${THREE_SIZE:-4795351}"
THREE_SHA256="${THREE_SHA256:-ff540832ded0cfe919764d24a3d88f3e2a05f23303f876423e4f893841e90728}"
FFLATE_URL="${FFLATE_URL:-https://registry.npmjs.org/fflate/-/fflate-0.8.2.tgz}"
FFLATE_SIZE="${FFLATE_SIZE:-168507}"
FFLATE_SHA256="${FFLATE_SHA256:-61fd5061e2fc8e5e3e3129f7f2fec7bd78a313e1bf4becbf1cc1cc9998d141dc}"
ESBUILD_URL="${ESBUILD_URL:-https://registry.npmjs.org/@esbuild/linux-x64/-/linux-x64-0.28.2.tgz}"
ESBUILD_SIZE="${ESBUILD_SIZE:-4741809}"
ESBUILD_SHA256="${ESBUILD_SHA256:-9573bb2233aab0f9ea7647d5cca9726113cc1768de61d66b17267f4db84488f6}"
FBX_URL="${FBX_URL:-https://registry.npmjs.org/@comfyorg/fbx-exporter-three/-/fbx-exporter-three-1.0.2.tgz}"
FBX_SIZE="${FBX_SIZE:-94203}"
FBX_SHA256="${FBX_SHA256:-3cc566a65b8115666c021341a51481b79be198af87a71f454e6c4e3bc6769efd}"
GL_VERSION="${GL_VERSION:-10.0.0-rc.3}"
GL_PREBUILT_URL="${GL_PREBUILT_URL:-https://github.com/stackgl/headless-gl/releases/download/v${GL_VERSION}/gl-v${GL_VERSION}-node-v137-linux-x64.tar.gz}"
GL_PREBUILT_SIZE="${GL_PREBUILT_SIZE:-4764804}"
GL_PREBUILT_SHA256="${GL_PREBUILT_SHA256:-f993baf053403fb0a0182ebde22f02958ba451a013970bfe19d4b0a545af9b4a}"

PAYLOAD="$TARGET/usr/share/treegen"
PY="$TARGET/usr/python"
NODE_DIR="$PAYLOAD/node"
WORK="$CACHE/treegen-work"
RUNTIMES_DIR="${AIGAMETOOLS_RUNTIMES_DIR:-$(dirname "$TARGET")}"
NODE_HOME="$RUNTIMES_DIR/nodejs"
NODE="$NODE_HOME/usr/bin/node"
NPM_CLI="$NODE_HOME/usr/lib/node_modules/npm/bin/npm-cli.js"
if [ ! -x "$NODE" ] || [ ! -f "$NPM_CLI" ]; then
  die "nodejs runtime is not installed (install the shared nodejs dependency first)"
fi

step "TreeGen: system dependencies"
apt_install python3 python3-venv ca-certificates curl tar xz-utils \
  libx11-6 libxext6 libxcb1 libegl1 libgles2 libgl1-mesa-dri libgbm1 libvulkan1

step "TreeGen: Python 3.12 orchestrator (stdlib only)"
python_venv 3.12 "$PY"

step "TreeGen: pinned sources (ProcThreeTree v$TREEGEN_VERSION)"
mkdir -p "$CACHE"
fetch_file "$PROC_URL" "$CACHE/procthree-$TREEGEN_VERSION.tar.gz" "$PROC_SIZE" "$PROC_SHA256"
fetch_file "$THREE_URL" "$CACHE/three-0.187.0.tgz" "$THREE_SIZE" "$THREE_SHA256"
fetch_file "$FFLATE_URL" "$CACHE/fflate-0.8.2.tgz" "$FFLATE_SIZE" "$FFLATE_SHA256"
fetch_file "$ESBUILD_URL" "$CACHE/esbuild-linux-x64-0.28.2.tgz" "$ESBUILD_SIZE" "$ESBUILD_SHA256"
fetch_file "$FBX_URL" "$CACHE/fbx-exporter-three-1.0.2.tgz" "$FBX_SIZE" "$FBX_SHA256"
fetch_file "$GL_PREBUILT_URL" "$CACHE/gl-v$GL_VERSION-node-v137-linux-x64.tar.gz" "$GL_PREBUILT_SIZE" "$GL_PREBUILT_SHA256"

step "TreeGen: Node dependencies (headless-gl $GL_VERSION)"
rm -rf "$WORK"
mkdir -p "$WORK/.upstream" \
  "$WORK/node_modules/three" "$WORK/node_modules/fflate" \
  "$WORK/node_modules/@comfyorg/fbx-exporter-three" "$WORK/esbuild"
tar xzf "$CACHE/procthree-$TREEGEN_VERSION.tar.gz" -C "$WORK/.upstream"
mv "$WORK/.upstream/ProcThreeTree-$TREEGEN_VERSION" "$WORK/.upstream/v$TREEGEN_VERSION"
tar xzf "$CACHE/three-0.187.0.tgz" -C "$WORK/node_modules/three" --strip-components=1
tar xzf "$CACHE/fflate-0.8.2.tgz" -C "$WORK/node_modules/fflate" --strip-components=1
tar xzf "$CACHE/fbx-exporter-three-1.0.2.tgz" \
  -C "$WORK/node_modules/@comfyorg/fbx-exporter-three" --strip-components=1
tar xzf "$CACHE/esbuild-linux-x64-0.28.2.tgz" -C "$WORK/esbuild" --strip-components=1
chmod +x "$WORK/esbuild/bin/esbuild"
cp -a "$ASSETS/treegen/bundle/." "$WORK/"
cp "$WORK/.upstream/v$TREEGEN_VERSION/src/wind.js" "$WORK/wind-source.txt"

mkdir -p "$NODE_DIR"
cp -a "$ASSETS/treegen/node/package.json" "$ASSETS/treegen/node/package-lock.json" "$NODE_DIR/"
(
  cd "$NODE_DIR"
  PATH="$NODE_HOME/usr/bin:$PATH" npm_config_cache="$CACHE/npm" \
    "$NODE" "$NPM_CLI" ci --omit=dev --ignore-scripts --no-audit --no-fund >/dev/null
)
mkdir -p "$NODE_DIR/node_modules/gl/build"
tar xzf "$CACHE/gl-v$GL_VERSION-node-v137-linux-x64.tar.gz" -C "$NODE_DIR/node_modules/gl"
[ -f "$NODE_DIR/node_modules/gl/build/Release/webgl.node" ] || die "headless-gl prebuilt binary missing"

step "TreeGen: esbuild Node host bundle"
(cd "$WORK" && ./esbuild/bin/esbuild host.mjs \
  --bundle --format=esm --platform=node --external:gl \
  --loader:.txt=text --loader:.glsl=text --loader:.css=empty \
  --outfile="$NODE_DIR/host.mjs") >/dev/null
[ -s "$NODE_DIR/host.mjs" ] || die "TreeGen node host missing"

step "TreeGen: runtime scripts and catalog/schema"
mkdir -p "$PAYLOAD/scripts"
cp -a "$ASSETS/treegen/scripts/." "$PAYLOAD/scripts/"
"$PY/bin/python3" "$PAYLOAD/scripts/generate.py" \
  --node "$NODE" --host "$NODE_DIR/host.mjs" --build-data "$PAYLOAD" >/dev/null

step "TreeGen: smoke test (SwiftShader)"
rm -rf "$CACHE/treegen-smoke"
TREEGEN_RENDERER=cpu "$PY/bin/python3" "$PAYLOAD/scripts/generate.py" \
  --node "$NODE" --host "$NODE_DIR/host.mjs" --smoke "$CACHE/treegen-smoke" >/dev/null
rm -rf "$WORK" "$CACHE/treegen-smoke"

progress 100 "runtime installed"
