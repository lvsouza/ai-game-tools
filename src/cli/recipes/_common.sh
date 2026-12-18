#!/usr/bin/env bash
# Helpers compartilhados pelas receitas de instalação sob demanda.
set -euo pipefail

: "${TARGET:?TARGET não definido}"
: "${DATA:?DATA não definido}"
: "${CACHE:?CACHE não definido}"
: "${ASSETS:?ASSETS não definido}"
: "${COMMON_ASSETS:?COMMON_ASSETS não definido}"

log() { printf '==> %s\n' "$*"; }
info() { printf '    %s\n' "$*" >&2; }
step() { printf '@@STEP %s\n' "$*"; }
progress() { printf '@@PROGRESS %s %s\n' "${1:-0}" "${2:-}"; }
file_progress() { printf '@@FILE %s %s %s\n' "${1:-0}" "${2:-0}" "${3:-}"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

have() { command -v "$1" >/dev/null 2>&1; }
is_root() { [ "$(id -u)" = "0" ]; }

if is_root && [ -w /var/lib ]; then
  APT_MARKER="/var/lib/aigametools-apt-updated"
else
  APT_MARKER="$CACHE/.apt-updated"
fi

download_url() {
  local url="$1" dest="$2"
  mkdir -p "$(dirname "$dest")"
  rm -f "$dest.part"
  if have curl; then
    curl -fL --retry 5 --retry-delay 3 --connect-timeout 30 -o "$dest.part" "$url"
  elif have wget; then
    wget -q -O "$dest.part" "$url"
  else
    die "curl ou wget é necessário para baixar dependências"
  fi
  mv "$dest.part" "$dest"
}

# ---------------------------------------------------------------------------
# Dependências de sistema vendorizadas em $CACHE/hostdeps (sem root).
# ---------------------------------------------------------------------------
HOSTDEPS_DIR="$CACHE/hostdeps"
MICROMAMBA_VERSION="${MICROMAMBA_VERSION:-2.10.0-0}"
MICROMAMBA_URL="${MICROMAMBA_URL:-https://github.com/mamba-org/micromamba-releases/releases/download/${MICROMAMBA_VERSION}/micromamba-linux-64}"
MICROMAMBA_SHA256="${MICROMAMBA_SHA256:-701f39c06f8e6a670a0e186c8479b9e5c0502a2f0cda6cef65d83bdd2875e8bd}"

hostdep_prefix() { printf '%s\n' "$HOSTDEPS_DIR/prefix"; }

hostdep_paths() {
  local prefix lib
  prefix="$(hostdep_prefix)"
  [ -d "$prefix" ] || return 0
  case ":$PATH:" in
    *":$prefix/bin:"*) ;;
    *) PATH="$prefix/bin:$PATH"; export PATH ;;
  esac
  for lib in "$prefix/lib" "$prefix/lib64"; do
    [ -d "$lib" ] || continue
    case ":${LD_LIBRARY_PATH:-}:" in
      *":$lib:"*) ;;
      *) LD_LIBRARY_PATH="$lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"; export LD_LIBRARY_PATH ;;
    esac
  done
  if [ -d "$prefix/lib/pkgconfig" ]; then
    case ":${PKG_CONFIG_PATH:-}:" in
      *":$prefix/lib/pkgconfig:"*) ;;
      *) PKG_CONFIG_PATH="$prefix/lib/pkgconfig${PKG_CONFIG_PATH:+:$PKG_CONFIG_PATH}"; export PKG_CONFIG_PATH ;;
    esac
  fi
  case ":${CMAKE_PREFIX_PATH:-}:" in
    *":$prefix:"*) ;;
    *) CMAKE_PREFIX_PATH="$prefix${CMAKE_PREFIX_PATH:+:$CMAKE_PREFIX_PATH}"; export CMAKE_PREFIX_PATH ;;
  esac
  if [ -z "${CC:-}" ] && [ -x "$prefix/bin/x86_64-conda-linux-gnu-gcc" ]; then
    export CC="$prefix/bin/x86_64-conda-linux-gnu-gcc"
    export CXX="$prefix/bin/x86_64-conda-linux-gnu-g++"
    export AR="$prefix/bin/x86_64-conda-linux-gnu-ar"
    export RANLIB="$prefix/bin/x86_64-conda-linux-gnu-ranlib"
  fi
}

micromamba_bin() {
  local bin="$HOSTDEPS_DIR/micromamba"
  if [ -x "$bin" ]; then
    printf '%s\n' "$bin"
    return 0
  fi
  mkdir -p "$HOSTDEPS_DIR"
  info "baixando micromamba $MICROMAMBA_VERSION"
  download_url "$MICROMAMBA_URL" "$bin"
  if ! printf '%s  %s\n' "$MICROMAMBA_SHA256" "$bin" | sha256sum -c - >/dev/null 2>&1; then
    rm -f "$bin"
    die "sha256 inválido do micromamba"
  fi
  chmod 755 "$bin"
  printf '%s\n' "$bin"
}

hostdep_conda() {
  local wanted=("$@") pkg missing=()
  local list="$HOSTDEPS_DIR/conda-packages.txt"
  for pkg in "${wanted[@]}"; do
    grep -qxF "$pkg" "$list" 2>/dev/null || missing+=("$pkg")
  done
  if [ ${#missing[@]} -eq 0 ]; then
    hostdep_paths
    return 0
  fi
  local mm prefix
  mm="$(micromamba_bin)" || return 1
  prefix="$(hostdep_prefix)"
  mkdir -p "$HOSTDEPS_DIR/mamba" "$HOSTDEPS_DIR/pkgs"
  info "vendorizando: ${missing[*]}"
  if [ -d "$prefix/conda-meta" ]; then
    MAMBA_ROOT_PREFIX="$HOSTDEPS_DIR/mamba" CONDA_PKGS_DIRS="$HOSTDEPS_DIR/pkgs" \
      "$mm" install -y -q -p "$prefix" --override-channels -c conda-forge "${missing[@]}" || return 1
  else
    MAMBA_ROOT_PREFIX="$HOSTDEPS_DIR/mamba" CONDA_PKGS_DIRS="$HOSTDEPS_DIR/pkgs" \
      "$mm" create -y -q -p "$prefix" --override-channels -c conda-forge "${missing[@]}" || return 1
  fi
  printf '%s\n' "${missing[@]}" >> "$list"
  hostdep_paths
}

hostdep_provide() {
  case "$1" in
    python3|python3-venv|python3-dev) return 0 ;;
    build-essential) hostdep_conda gcc_linux-64 gxx_linux-64 make ;;
    cmake) hostdep_conda cmake ;;
    ninja-build) hostdep_conda ninja ;;
    pkg-config) hostdep_conda pkg-config ;;
    git) hostdep_conda git ;;
    curl) hostdep_conda curl ;;
    ca-certificates) hostdep_conda ca-certificates ;;
    tar) hostdep_conda tar ;;
    gzip) hostdep_conda gzip ;;
    xz-utils) hostdep_conda xz ;;
    libjpeg-dev) hostdep_conda jpeg ;;
    zlib1g-dev) hostdep_conda zlib ;;
    libgl1) hostdep_conda libglvnd ;;
    libglib2.0-0) hostdep_conda glib ;;
    libnuma1) hostdep_conda numactl ;;
    libdrm2) hostdep_conda libdrm ;;
    libelf1) hostdep_conda elfutils ;;
    libpciaccess0) hostdep_conda libpciaccess ;;
    libgomp1) hostdep_conda libgomp ;;
    libsndfile1) hostdep_conda libsndfile ;;
    ffmpeg) hostdep_conda ffmpeg ;;
    libvulkan1) hostdep_conda libvulkan-loader ;;
    libvulkan-dev) hostdep_conda libvulkan-loader vulkan-headers ;;
    glslc) hostdep_conda shaderc ;;
    spirv-headers) hostdep_conda spirv-headers ;;
    libstdc++6) hostdep_conda libstdcxx-ng ;;
    libx11-6) hostdep_conda xorg-libx11 ;;
    libxext6) hostdep_conda xorg-libxext ;;
    libxrender1) hostdep_conda xorg-libxrender ;;
    libxfixes3) hostdep_conda xorg-libxfixes ;;
    libxi6) hostdep_conda xorg-libxi ;;
    libxcursor1) hostdep_conda xorg-libxcursor ;;
    libxrandr2) hostdep_conda xorg-libxrandr ;;
    libxinerama1) hostdep_conda xorg-libxinerama ;;
    libxkbcommon0) hostdep_conda libxkbcommon ;;
    libxxf86vm1) hostdep_conda xorg-libxxf86vm ;;
    libsm6) hostdep_conda xorg-libsm ;;
    libice6) hostdep_conda xorg-libice ;;
    libtbb12) hostdep_conda tbb ;;
    libusb-1.0-0) hostdep_conda libusb ;;
    libudev1) hostdep_conda libudev ;;
    libegl1) hostdep_conda libegl ;;
    libgbm1) hostdep_conda libgbm ;;
    *) return 1 ;;
  esac
}

dpkg_is_installed() {
  case "$1" in
    ca-certificates) [ -f /etc/ssl/certs/ca-certificates.crt ] && return 0 ;;
  esac
  if have "$1"; then
    return 0
  fi
  have dpkg-query || return 1
  dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q "install ok installed"
}

apt_get_install() {
  local packages=("$@")
  export DEBIAN_FRONTEND=noninteractive
  if [ ! -f "$APT_MARKER" ]; then
    echo "==> apt-get update"
    apt-get update -qq
    touch "$APT_MARKER"
  fi
  echo "==> apt-get install: ${packages[*]}"
  apt-get install -y -qq --no-install-recommends "${packages[@]}"
}

apt_install() {
  local packages=("$@")
  local missing=()
  local pkg
  for pkg in "${packages[@]}"; do
    dpkg_is_installed "$pkg" || missing+=("$pkg")
  done
  [ ${#missing[@]} -eq 0 ] && return 0
  if is_root; then
    apt_get_install "${missing[@]}"
    return 0
  fi
  local unresolved=()
  for pkg in "${missing[@]}"; do
    hostdep_provide "$pkg" || unresolved+=("$pkg")
  done
  if [ ${#unresolved[@]} -gt 0 ]; then
    die "dependências de sistema ausentes: ${unresolved[*]}; instale com: sudo apt-get install -y ${unresolved[*]}"
  fi
}

sha256_of() {
  sha256sum "$1" | awk '{print $1}'
}

fetch_file() {
  local url="$1" dest="$2" size="${3:-0}" sha="${4:-}"
  if [ -f "$dest" ]; then
    if { [ "$size" = "0" ] || [ "$(stat -c %s "$dest")" = "$size" ]; } &&
       { [ -z "$sha" ] || [ "$(sha256_of "$dest")" = "$sha" ]; }; then
      info "ok: $(basename "$dest")"
      return 0
    fi
  fi
  mkdir -p "$(dirname "$dest")"
  local tmp="$dest.part"
  local name
  name="$(basename "$dest")"
  local attempt=0 rc=0
  while [ "$attempt" -lt 3 ]; do
    attempt=$((attempt + 1))
    local -a resume=()
    if [ -s "$tmp" ]; then
      info "retomando $name"
      resume=(-C -)
    fi
    if have curl; then
      curl -fsSL --retry 5 --retry-delay 3 --connect-timeout 30 "${resume[@]}" -o "$tmp" "$url" &
    elif have wget; then
      wget -q -c -O "$tmp" "$url" &
    else
      die "curl ou wget é necessário para baixar $name"
    fi
    local pid=$!
    (
      while kill -0 "$pid" 2>/dev/null; do
        if [ -f "$tmp" ]; then
          file_progress "$(stat -c %s "$tmp" 2>/dev/null || echo 0)" "$size" "$name"
        fi
        sleep 2
      done
    ) &
    local poller=$!
    rc=0
    wait "$pid" || rc=$?
    kill "$poller" 2>/dev/null || true
    wait "$poller" 2>/dev/null || true
    if [ "$rc" -eq 0 ] && [ -f "$tmp" ]; then
      if { [ "$size" = "0" ] || [ "$(stat -c %s "$tmp")" = "$size" ]; } &&
         { [ -z "$sha" ] || [ "$(sha256_of "$tmp")" = "$sha" ]; }; then
        mv "$tmp" "$dest"
        info "ok: $name"
        return 0
      fi
      if [ -n "$sha" ] && [ "$(sha256_of "$tmp")" != "$sha" ]; then
        rm -f "$tmp"
      fi
    elif [ "$rc" -eq 33 ]; then
      rm -f "$tmp"
    fi
    sleep 2
  done
  die "falha ao baixar $name"
}

UV_VERSION="${UV_VERSION:-0.14.0}"
UV_URL="${UV_URL:-https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/uv-x86_64-unknown-linux-gnu.tar.gz}"
UV_SHA256="${UV_SHA256:-5ef099434875a9c9178db4c6d058b829f9b0619aaf9258ee38dec848acc216b9}"

uv_bin() {
  local bin="$CACHE/tools/uv/uv"
  if [ ! -x "$bin" ]; then
    local archive="$CACHE/tools/uv-$UV_VERSION.tar.gz"
    local extract="$CACHE/tools/uv-extract"
    mkdir -p "$CACHE/tools"
    [ -f "$archive" ] || download_url "$UV_URL" "$archive"
    if ! printf '%s  %s\n' "$UV_SHA256" "$archive" | sha256sum -c - >/dev/null 2>&1; then
      rm -f "$archive"
      die "sha256 inválido do uv"
    fi
    rm -rf "$extract"
    mkdir -p "$extract"
    tar -xzf "$archive" -C "$extract"
    local found
    found="$(find "$extract" -type f -name uv -perm -u+x | head -n1)"
    [ -n "$found" ] || die "binário uv não encontrado no pacote"
    mkdir -p "$(dirname "$bin")"
    cp -a "$found" "$bin"
    chmod 755 "$bin"
    rm -rf "$extract"
  fi
  printf '%s\n' "$bin"
}

python_venv() {
  local version="$1" dest="$2"
  local uv
  uv="$(uv_bin)"
  export UV_PYTHON_INSTALL_DIR="$CACHE/uv-python"
  export UV_CACHE_DIR="$CACHE/uv-cache"
  [ -x "$dest/bin/python3" ] || "$uv" venv --seed --python "$version" "$dest"
}

# ---------------------------------------------------------------------------
# GPU: PyTorch por vendor (AMD/ROCm ou NVIDIA/CUDA)
# ---------------------------------------------------------------------------
TORCH_BASE_VERSION="${TORCH_BASE_VERSION:-2.14.0}"
TORCHVISION_BASE_VERSION="${TORCHVISION_BASE_VERSION:-0.29.2}"
TORCHAUDIO_BASE_VERSION="${TORCHAUDIO_BASE_VERSION:-2.11.1}"
CUDA_VERSION="${CUDA_VERSION:-12.8}"

gpu_vendor() {
  printf '%s\n' "${AIGAMETOOLS_GPU_VENDOR:-amd}"
}

torch_index_url() {
  case "$(gpu_vendor)" in
    nvidia) printf '%s\n' "${AIGAMETOOLS_CUDA_INDEX_URL:-https://download.pytorch.org/whl/cu128}" ;;
    *) printf '%s\n' "${AIGAMETOOLS_ROCM_INDEX_URL:-https://stable.repo.amd.com/rocm/whl-next/}" ;;
  esac
}

install_torch() {
  local py="$1"
  shift
  "$py" -m pip install --no-cache-dir \
    --index-url "$(torch_index_url)" \
    --extra-index-url https://pypi.org/simple "$@"
}

torch_assert_gpu() {
  local py="$1"
  "$py" - <<'PY'
import os
import torch
vendor = os.environ.get("AIGAMETOOLS_GPU_VENDOR", "amd")
if vendor == "nvidia" and not torch.version.cuda:
    raise SystemExit("PyTorch instalado sem CUDA (wheel errado?)")
if vendor == "amd" and not torch.version.hip:
    raise SystemExit("PyTorch instalado sem ROCm (wheel errado?)")
if not torch.cuda.is_available():
    raise SystemExit("GPU não visível pelo PyTorch")
backend = "ROCm" if torch.version.hip else ("CUDA" if torch.version.cuda else "CPU")
props = torch.cuda.get_device_properties(0)
arch = getattr(props, "gcnArchName", None) or "%d.%d" % torch.cuda.get_device_capability(0)
print(f"torch {torch.__version__} | {backend} | {torch.cuda.get_device_name(0)} ({arch})")
PY
}

cuda_toolkit() {
  local with_blas=0
  [ "${1:-}" = "--blas" ] && with_blas=1
  local -a specs=(cuda-nvcc cuda-cudart-dev cuda-cccl "cuda-version=${CUDA_VERSION}")
  [ "$with_blas" = "1" ] && specs+=(libcublas-dev)
  hostdep_conda "${specs[@]}" || return 1
  local prefix
  prefix="$(hostdep_prefix)"
  export CUDA_HOME="$prefix" CUDA_PATH="$prefix"
  export PATH="$prefix/bin:$PATH"
  export TORCH_CUDA_ARCH_LIST="${TORCH_CUDA_ARCH_LIST:-${GPU_ARCH:-8.9}}"
  if [ -n "${CC:-}" ]; then
    export NVCC_PREPEND_FLAGS="${NVCC_PREPEND_FLAGS:--ccbin $CC}"
  fi
  printf '%s\n' "$prefix"
}

cuda_cmake_architectures() {
  local list="${TORCH_CUDA_ARCH_LIST:-${GPU_ARCH:-8.9}}"
  list="${list//;/ }"
  local out="" item arch
  for item in $list; do
    arch="${item%%+*}"
    arch="${arch//./}"
    [ -n "$out" ] && out="$out;"
    out="$out$arch"
  done
  printf '%s\n' "$out"
}

hf_python() {
  local candidate="${PY:-}"
  if [ -n "$candidate" ] && [ -x "$candidate" ] &&
     "$candidate" -c "import huggingface_hub" >/dev/null 2>&1; then
    printf '%s\n' "$candidate"
    return 0
  fi
  local venv="$CACHE/hf-venv"
  if [ ! -x "$venv/bin/python3" ]; then
    local uv
    uv="$(uv_bin)"
    export UV_PYTHON_INSTALL_DIR="$CACHE/uv-python"
    export UV_CACHE_DIR="$CACHE/uv-cache"
    "$uv" venv --seed --python 3.12 "$venv"
    "$venv/bin/python3" -m pip install --no-cache-dir -q "huggingface_hub[hf_transfer]>=0.30"
  fi
  printf '%s\n' "$venv/bin/python3"
}

hf_snapshot() {
  local repo="$1" dest="$2" revision="${3:-}"
  local py
  py="$(hf_python)"
  mkdir -p "$dest"
  info "snapshot HF: $repo -> $dest"
  HF_HUB_ENABLE_HF_TRANSFER=1 "$py" - "$repo" "$dest" "$revision" <<'PY'
import os, sys
from huggingface_hub import snapshot_download
repo, dest, revision = sys.argv[1], sys.argv[2], sys.argv[3] or None
snapshot_download(
    repo_id=repo,
    local_dir=dest,
    revision=revision,
    token=os.environ.get("HF_TOKEN") or None,
)
PY
}

hf_cache() {
  local repo="$1" hub="$2" revision="${3:-}"
  local py
  py="$(hf_python)"
  mkdir -p "$hub"
  info "cache HF: $repo"
  HF_HUB_ENABLE_HF_TRANSFER=1 "$py" - "$repo" "$hub" "$revision" <<'PY'
import os, sys
from huggingface_hub import snapshot_download
repo, hub, revision = sys.argv[1], sys.argv[2], sys.argv[3] or None
snapshot_download(
    repo_id=repo,
    cache_dir=hub,
    revision=revision,
    token=os.environ.get("HF_TOKEN") or None,
)
PY
}

hf_cache_mirror() {
  local mirror="$1" official="$2" hub="$3"
  local py
  py="$(hf_python)"
  mkdir -p "$hub"
  info "cache HF (espelho): $mirror -> $official"
  "$py" - "$mirror" "$official" "$hub" <<'PY'
import os, shutil, sys
from huggingface_hub import snapshot_download
mirror, official, hub = sys.argv[1:4]
snapshot_download(repo_id=mirror, cache_dir=hub, token=os.environ.get("HF_TOKEN") or None)
mirror_dir = os.path.join(hub, "models--" + mirror.replace("/", "--"))
official_dir = os.path.join(hub, "models--" + official.replace("/", "--"))
if os.path.isdir(official_dir):
    shutil.rmtree(official_dir)
if not os.path.isdir(mirror_dir):
    raise SystemExit(f"mirror cache não encontrado: {mirror_dir}")
os.replace(mirror_dir, official_dir)
PY
}

hf_file() {
  local repo="$1" filename="$2" dest="$3" revision="${4:-}"
  local py
  py="$(hf_python)"
  mkdir -p "$(dirname "$dest")"
  info "arquivo HF: $repo/$filename"
  HF_HUB_ENABLE_HF_TRANSFER=1 "$py" - "$repo" "$filename" "$dest" "$revision" <<'PY'
import os, shutil, sys
from huggingface_hub import hf_hub_download
repo, filename, dest, revision = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] or None
path = hf_hub_download(
    repo_id=repo,
    filename=filename,
    revision=revision,
    token=os.environ.get("HF_TOKEN") or None,
)
os.makedirs(os.path.dirname(dest), exist_ok=True)
tmp = dest + ".part"
shutil.copy2(path, tmp)
os.replace(tmp, dest)
PY
}

copy_asset() {
  local rel="$1" dest="$2"
  [ -e "$ASSETS/$rel" ] || die "asset ausente: $ASSETS/$rel"
  mkdir -p "$(dirname "$dest")"
  cp -a "$ASSETS/$rel" "$dest"
}

install_wrapper() {
  local dest="$1"
  mkdir -p "$(dirname "$dest")"
  cp -a "$ASSETS/$TOOL_ID/$TOOL_ID" "$dest" 2>/dev/null || cp -a "$ASSETS/$TOOL_ID" "$dest"
  chmod 755 "$dest"
}

write_marker() {
  local py="$1"
  "$py" - "$TARGET" "$TOOL_ID" "$PART" <<'PY'
import json, sys, time
target, tool, part = sys.argv[1:4]
data = {"tool": tool, "part": part, "target": target, "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
with open(target + "/.installed.json", "w", encoding="utf-8") as handle:
    json.dump(data, handle, indent=1, ensure_ascii=False)
PY
}
