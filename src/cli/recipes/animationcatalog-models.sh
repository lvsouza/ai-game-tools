#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

apt_install ca-certificates curl python3
COMMIT="${MESH2MOTION_COMMIT:-342da14956893dab0d2a4687588c2ce09f423e01}"
RAW="https://raw.githubusercontent.com/Mesh2Motion/mesh2motion-app/$COMMIT/static/assets"
CDN="https://cdn.jsdelivr.net/gh/Mesh2Motion/mesh2motion-app@$COMMIT/static/assets"

cp -a "$ASSETS/animationcatalog/catalog.json" "$TARGET/catalog.json"
cp -a "$ASSETS/animationcatalog/LICENSE-CC0.MD" "$TARGET/LICENSE-CC0.MD"

python3 - "$TARGET/catalog.json" > "$CACHE/animation-files.tsv" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
for clip in data.get("clips", []):
    print(f"{clip['file']}\t{clip.get('size', 0)}")
PY

total="$(wc -l < "$CACHE/animation-files.tsv" | tr -d '[:space:]')"
done_count=0
step "Animações: baixando $total clipes CC0"
while IFS=$'\t' read -r file size; do
  [ -n "$file" ] || continue
  dest="$TARGET/$file"
  if [ -f "$dest" ] && { [ "$size" = "0" ] || [ "$(stat -c %s "$dest")" = "$size" ]; }; then
    done_count=$((done_count + 1))
    continue
  fi
  mkdir -p "$(dirname "$dest")"
  tmp="$dest.part"
  rm -f "$tmp"
  if ! curl -fL --retry 4 --retry-delay 2 --connect-timeout 30 -o "$tmp" "$RAW/$file"; then
    curl -fL --retry 4 --retry-delay 2 --connect-timeout 30 -o "$tmp" "$CDN/$file"
  fi
  if [ "$size" != "0" ] && [ "$(stat -c %s "$tmp")" != "$size" ]; then
    rm -f "$tmp"
    die "tamanho inesperado: $file"
  fi
  mv "$tmp" "$dest"
  done_count=$((done_count + 1))
  if [ $((done_count % 20)) -eq 0 ]; then
    progress "$((done_count * 100 / total))" "$done_count/$total"
  fi
done < "$CACHE/animation-files.tsv"
progress 100 "animações instaladas"
