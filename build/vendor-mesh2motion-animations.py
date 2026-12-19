#!/usr/bin/env python3
"""Vendor Mesh2Motion animations (CC0) into the UI catalog.

Download the animation GLBs from the pinned commit and assemble `catalog.json`.
Then call `src/ui/web/scripts/render-mesh2motion-thumbs.mjs`, which uses
three's GLTFLoader + MeshoptDecoder to:
  - read the real duration of each clip (some GLBs use EXT_meshopt_compression);
  - draw an SVG thumbnail (skeleton silhouette) at the expressive frame.

The generated assets (GLBs, catalog.json, thumbs) are versioned in the repository.

Usage:
    python3 build/vendor-mesh2motion-animations.py
    python3 build/vendor-mesh2motion-animations.py --force
    python3 build/vendor-mesh2motion-animations.py --only human,fox
    python3 build/vendor-mesh2motion-animations.py --verify
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = "Mesh2Motion/mesh2motion-app"
COMMIT = "342da14956893dab0d2a4687588c2ce09f423e01"
RAW = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}"
MANIFEST_URL = f"{RAW}/static/assets/manifest.json"
LICENSE_URL = f"{RAW}/LICENSE-CC0.MD"

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "src" / "ui" / "web" / "public" / "animation-catalog"
WEB = ROOT / "src" / "ui" / "web"
NODE_SCRIPT = WEB / "scripts" / "render-mesh2motion-thumbs.mjs"

RIG_LABELS = {
    "human": "Human",
    "fox": "Fox",
    "bird": "Bird",
    "dragon": "Dragon",
    "horse": "Horse",
    "kaiju": "Kaiju",
    "shark": "Fish",
    "snake": "Snake",
    "spider": "Spider",
}


def log(message: str) -> None:
    print(message, flush=True)


def http_get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "aigametools-vendor"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read()


def download_file(url: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    data = http_get(url)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, target)


def thumb_path(rig: str, rel: str) -> str:
    stem = Path(rel).stem
    return f"/animation-catalog/thumbs/{rig}/{stem}.svg"


def main() -> int:
    parser = argparse.ArgumentParser(description="Vendor Mesh2Motion animations")
    parser.add_argument("--force", action="store_true", help="re-download/regenerate everything")
    parser.add_argument("--only", default="", help="comma-separated rigs")
    parser.add_argument("--verify", action="store_true", help="only validate existing files")
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--no-thumbs", action="store_true", help="do not call the Node renderer")
    args = parser.parse_args()

    only = {item.strip() for item in args.only.split(",") if item.strip()}
    OUT.mkdir(parents=True, exist_ok=True)

    log(f"manifest: {MANIFEST_URL}")
    manifest = json.loads(http_get(MANIFEST_URL))
    rigs_manifest = manifest.get("rigs", {})

    tasks = []
    for rig, info in rigs_manifest.items():
        if only and rig not in only:
            continue
        for animation in info.get("animations", []):
            rel = animation["file"]  # e.g.: human/animations/walk.glb
            tasks.append((rig, animation, rel, OUT / rel))

    if args.verify:
        missing = 0
        for rig, animation, rel, target in tasks:
            thumb = OUT / thumb_path(rig, rel).removeprefix("/animation-catalog/")
            if not target.is_file():
                log(f"MISSING glb: {rel}")
                missing += 1
            if not thumb.is_file():
                log(f"MISSING thumb: {thumb.relative_to(OUT)}")
                missing += 1
        catalog_path = OUT / "catalog.json"
        total = 0
        if catalog_path.is_file():
            total = len(json.loads(catalog_path.read_text(encoding="utf-8")).get("clips", []))
        log(f"verification: {len(tasks)} expected clips, {total} in catalog.json, {missing} missing")
        return 1 if missing or total != len(tasks) else 0

    pending = [t for t in tasks if args.force or not t[3].is_file()]
    log(f"clips: {len(tasks)} | to download: {len(pending)}")

    def fetch(task):
        _rig, _animation, rel, target = task
        try:
            download_file(f"{RAW}/static/assets/{rel}", target)
            return None
        except Exception as exc:  # noqa: BLE001
            return f"{rel}: {exc}"

    if pending:
        with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            for index, error in enumerate(pool.map(fetch, pending), 1):
                if error:
                    log(f"error downloading {error}")
                elif index % 25 == 0 or index == len(pending):
                    log(f"  downloaded {index}/{len(pending)}")

    clips = []
    rig_list = []
    for rig, info in rigs_manifest.items():
        if only and rig not in only:
            continue
        fps = float(info.get("fps") or 24)
        count = 0
        for animation in info.get("animations", []):
            rel = animation["file"]
            target = OUT / rel
            if not target.is_file():
                log(f"skipping (missing): {rel}")
                continue
            stem = Path(rel).stem
            clips.append(
                {
                    "id": f"{rig}/{stem}",
                    "name": animation.get("name") or stem,
                    "rig": rig,
                    "file": rel,
                    "url": f"/animation-catalog/{rel}",
                    "thumbnail": thumb_path(rig, rel),
                    "tags": [str(tag) for tag in (animation.get("tags") or [])],
                    "loop": bool(animation.get("loop")),
                    "rootMotion": bool(animation.get("root_motion")),
                    "duration": 0.0,
                    "frameCount": 0,
                    "size": target.stat().st_size,
                }
            )
            count += 1
        rig_list.append(
            {
                "id": rig,
                "label": RIG_LABELS.get(rig, rig.title()),
                "fps": int(fps),
                "count": count,
            }
        )
        log(f"  {rig}: {count} clips")

    catalog = {
        "version": 1,
        "source": f"https://github.com/{REPO}",
        "commit": COMMIT,
        "license": "CC0-1.0",
        "generated": manifest.get("generated"),
        "rigs": rig_list,
        "clips": clips,
    }
    catalog_path = OUT / "catalog.json"
    catalog_path.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"catalog.json: {len(clips)} clips")

    license_path = OUT / "LICENSE-CC0.MD"
    if args.force or not license_path.is_file():
        try:
            license_path.write_bytes(http_get(LICENSE_URL))
        except Exception as exc:  # noqa: BLE001
            log(f"warning: could not download LICENSE-CC0.MD: {exc}")

    if not args.no_thumbs:
        if NODE_SCRIPT.is_file() and (WEB / "node_modules").is_dir():
            log("generating thumbnails/durations (three + MeshoptDecoder)…")
            result = subprocess.run(
                ["node", str(NODE_SCRIPT), str(catalog_path), str(OUT)],
                cwd=str(WEB),
                check=False,
            )
            if result.returncode != 0:
                log(f"warning: renderer returned {result.returncode}")
        else:
            log("warning: node_modules/three missing; thumbnails not generated (run npm ci)")

    log("done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
