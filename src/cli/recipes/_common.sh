#!/usr/bin/env bash
# Helpers compartilhados pelas receitas de instalação sob demanda.
set -euo pipefail

: "${TARGET:?TARGET não definido}"
: "${DATA:?DATA não definido}"
: "${CACHE:?CACHE não definido}"
: "${ASSETS:?ASSETS não definido}"
: "${COMMON_ASSETS:?COMMON_ASSETS não definido}"

log() { printf '==> %s\n' "$*"; }
info() { printf '    %s\n' "$*"; }
step() { printf '@@STEP %s\n' "$*"; }
progress() { printf '@@PROGRESS %s %s\n' "${1:-0}" "${2:-}"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

have() { command -v "$1" >/dev/null 2>&1; }
is_root() { [ "$(id -u)" = "0" ]; }

if is_root && [ -w /var/lib ]; then
  APT_MARKER="/var/lib/aigametools-apt-updated"
else
  APT_MARKER="$CACHE/.apt-updated"
fi

apt_install() {
  local packages=("$@")
  local missing=()
  local pkg
  for pkg in "${packages[@]}"; do
    dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q "install ok installed" || missing+=("$pkg")
  done
  [ ${#missing[@]} -eq 0 ] && return 0
  is_root || die "pacotes de sistema ausentes (${missing[*]}); execute o container como root"
  export DEBIAN_FRONTEND=noninteractive
  if [ ! -f "$APT_MARKER" ]; then
    echo "==> apt-get update"
    apt-get update -qq
    touch "$APT_MARKER"
  fi
  echo "==> apt-get install: ${missing[*]}"
  apt-get install -y -qq --no-install-recommends "${missing[@]}"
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
  rm -f "$tmp"
  info "baixando $(basename "$dest")"
  curl -fL --retry 5 --retry-delay 3 --connect-timeout 30 -o "$tmp" "$url"
  if [ "$size" != "0" ] && [ "$(stat -c %s "$tmp")" != "$size" ]; then
    rm -f "$tmp"
    die "tamanho inesperado para $(basename "$dest")"
  fi
  if [ -n "$sha" ] && [ "$(sha256_of "$tmp")" != "$sha" ]; then
    rm -f "$tmp"
    die "sha256 inválido para $(basename "$dest")"
  fi
  mv "$tmp" "$dest"
  info "ok: $(basename "$dest")"
}

ensure_python() {
  apt_install python3 python3-venv ca-certificates curl
}

uv_bin() {
  local venv="$CACHE/uv-venv"
  if [ ! -x "$venv/bin/uv" ]; then
    ensure_python
    python3 -m venv "$venv"
    "$venv/bin/pip" install --no-cache-dir -q "uv>=0.8"
  fi
  printf '%s\n' "$venv/bin/uv"
}

python_venv() {
  local version="$1" dest="$2"
  local uv
  uv="$(uv_bin)"
  export UV_PYTHON_INSTALL_DIR="$CACHE/uv-python"
  export UV_CACHE_DIR="$CACHE/uv-cache"
  [ -x "$dest/bin/python3" ] || "$uv" venv --seed --python "$version" "$dest"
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
    ensure_python
    python3 -m venv "$venv"
    "$venv/bin/pip" install --no-cache-dir -q "huggingface_hub[hf_transfer]>=0.30"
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
