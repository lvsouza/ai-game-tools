#!/usr/bin/env python3
"""Generate a bundle manifest for a future slim/container distribution.

No bundles are hosted right now. This helper scans dist/bundles for
<tool>-runtime.tar.zst and <tool>-models.tar.zst and writes dist/manifest.json.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundles-dir", default="dist/bundles")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--out", default="dist/manifest.json")
    args = parser.parse_args()

    bundles = Path(args.bundles_dir)
    if not bundles.is_dir():
        print(f"nenhum diretório de bundles: {bundles}")
        return 0

    tools: dict[str, dict[str, object]] = {}
    for path in sorted(bundles.glob("*.tar.zst")):
        name = path.name
        if name.endswith("-runtime.tar.zst"):
            tool = name[: -len("-runtime.tar.zst")]
            key = "runtime"
        elif name.endswith("-models.tar.zst"):
            tool = name[: -len("-models.tar.zst")]
            key = "models"
        else:
            continue
        entry = tools.setdefault(tool, {})
        entry[key] = {
            "file": f"bundles/{name}",
            "url": f"{args.base_url.rstrip('/')}/bundles/{name}" if args.base_url else f"bundles/{name}",
            "size": path.stat().st_size,
            "sha256": sha256(path),
        }

    manifest = {
        "schema_version": 1,
        "version": "0.0.0-placeholder",
        "base_url": args.base_url,
        "note": "Gerado por build/manifest.py; nenhum bundle está hospedado ainda.",
        "tools": tools,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1, ensure_ascii=False)
    print(f"manifest: {out} ({len(tools)} tools)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
