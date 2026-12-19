#!/usr/bin/env python3
"""Vendor Mesh2Motion skeleton presets (manual rig) (CC0).

Download the `skeleton.glb` files and reference images from the pinned commit
and generate `src/ui/web/public/rig-presets/catalog.json`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

REPO = "Mesh2Motion/mesh2motion-app"
COMMIT = "342da14956893dab0d2a4687588c2ce09f423e01"
RAW = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "ui" / "web" / "public" / "rig-presets"

RIGS = [
    {"id": "human", "label": "Human", "kind": "humanoid", "position_bone": "pelvis"},
    {"id": "fox", "label": "Fox / Canine", "kind": "quadruped", "position_bone": "hips"},
    {"id": "bird", "label": "Bird", "kind": "bird", "position_bone": "hips"},
    {"id": "dragon", "label": "Dragon", "kind": "other", "position_bone": "hips"},
    {"id": "kaiju", "label": "Kaiju", "kind": "quadruped", "position_bone": "hips"},
    {"id": "spider", "label": "Spider", "kind": "other", "position_bone": "hips"},
    {"id": "snake", "label": "Snake", "kind": "other", "position_bone": "head"},
    {"id": "shark", "label": "Fish / Shark", "kind": "other", "position_bone": "pelvis"},
    {"id": "horse", "label": "Horse", "kind": "quadruped", "position_bone": "hips"},
]


def fetch(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "aigametools-vendor"})
    with urllib.request.urlopen(req, timeout=60) as response:
        data = response.read()
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    entries = []
    missing = 0
    for rig in RIGS:
        rid = rig["id"]
        skeleton = OUT / rid / "skeleton.glb"
        reference = OUT / rid / "reference.png"
        for rel, target, url in [
            (f"{rid}/skeleton.glb", skeleton, f"{RAW}/static/assets/{rid}/skeleton.glb"),
            (f"{rid}/reference.png", reference, f"{RAW}/static/rig-reference/{rid}.png"),
        ]:
            if args.verify:
                if not target.is_file():
                    print(f"MISSING: {rel}")
                    missing += 1
                continue
            if args.force or not target.is_file():
                fetch(url, target)
                print(f"downloaded: {rel}")
        entries.append({
            **rig,
            "skeleton": f"/rig-presets/{rid}/skeleton.glb",
            "reference": f"/rig-presets/{rid}/reference.png",
            "hand_variants": ["all-fingers", "thumb-and-index", "simplified-hand", "single-bone"] if rid == "human" else [],
        })
    if args.verify:
        return 1 if missing else 0
    catalog = {"version": 1, "source": f"https://github.com/{REPO}", "commit": COMMIT,
               "license": "CC0-1.0", "rigs": entries}
    (OUT / "catalog.json").write_text(json.dumps(catalog, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"catalog.json: {len(entries)} presets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
