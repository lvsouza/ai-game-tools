#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=_common.sh
source "$HERE/_common.sh"

BASE="https://huggingface.co/rhasspy/piper-voices/resolve/main"
step "Piper: downloading default voices"
apt_install python3 ca-certificates curl
mkdir -p "$TARGET/voices"

fetch_file "$BASE/pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx" \
  "$TARGET/voices/pt_BR-cadu-medium.onnx" 0 ""
fetch_file "$BASE/pt/pt_BR/cadu/medium/pt_BR-cadu-medium.onnx.json" \
  "$TARGET/voices/pt_BR-cadu-medium.onnx.json" 0 ""
fetch_file "$BASE/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx" \
  "$TARGET/voices/en_US-hfc_female-medium.onnx" 0 ""
fetch_file "$BASE/en/en_US/hfc_female/medium/en_US-hfc_female-medium.onnx.json" \
  "$TARGET/voices/en_US-hfc_female-medium.onnx.json" 0 ""
fetch_file "$BASE/voices.json" "$TARGET/voices.json" 0 ""

step "Piper: generating catalog"
python3 - "$TARGET/voices.json" > "$TARGET/catalog.tsv" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
rows = []
for key, voice in data.items():
    language = voice.get("language", {}) or {}
    files = voice.get("files", {}) or {}
    onnx = next((p for p in files if p.endswith(".onnx")), "")
    config = next((p for p in files if p.endswith(".onnx.json")), "")
    meta = files.get(onnx, {}) or {}
    fields = [
        key, language.get("code", ""), language.get("family", ""),
        language.get("name_english", ""), voice.get("name", ""),
        voice.get("quality", ""), str(meta.get("size_bytes", 0)),
        onnx, config, meta.get("md5_digest", ""),
    ]
    rows.append("\t".join(str(f).replace("\t", " ") for f in fields))
for row in sorted(rows):
    print(row)
PY
progress 100 "voices installed"
