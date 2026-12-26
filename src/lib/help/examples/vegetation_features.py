"""Generate Python examples for the advanced TreeGen single-object features.

Covers branch sketches (trunk/branches), bark/leaf texture paint, projected
3D paint layers, shader graphs, full rock exports and scenic ground tiles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import aigametools
from aigametools.vegetation import BranchSketch, PaintSet, ShaderGraph


def digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_glb(path: str) -> None:
    with open(path, "rb") as handle:
        if handle.read(4) != b"glTF":
            raise RuntimeError(f"invalid GLB: {path}")


def check_png(path: str) -> None:
    with open(path, "rb") as handle:
        if handle.read(8) != b"\x89PNG\r\n\x1a\n":
            raise RuntimeError(f"invalid PNG: {path}")


def save_artifact(artifact, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    download = getattr(artifact, "download", None)
    if callable(download):
        try:
            download(str(destination))
            return
        except Exception:
            pass
    shutil.copy2(str(artifact.path), destination)


def copy_artifacts(job, target_dir: Path, expect_suffixes=(".glb", ".zip", ".png", ".json")):
    target_dir.mkdir(parents=True, exist_ok=True)
    copied = []
    for artifact in job.artifacts:
        name = str(getattr(artifact, "name", ""))
        if not name or not any(name.lower().endswith(suffix) for suffix in expect_suffixes):
            continue
        dest = target_dir / name
        try:
            save_artifact(artifact, dest)
        except Exception:
            continue
        if name.lower().endswith(".glb"):
            check_glb(str(dest))
        elif name.lower().endswith(".png"):
            check_png(str(dest))
        copied.append({"name": name, "path": str(dest), "bytes": dest.stat().st_size, "sha256": digest(str(dest))})
    return copied


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default=os.environ.get("AIGAMETOOLS_EXAMPLES_DIR", "validation-results/vegetation-examples"))
    parser.add_argument("--only", action="append", help="branch, paint, projection, shader, rock, ground")
    parser.add_argument("--no-install", action="store_true")
    args = parser.parse_args()
    if not args.no_install:
        aigametools.deps.ensure("treegen", parts="runtime")
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    only = {item.lower() for item in (args.only or [])}
    run_all = not only

    manifest_path = out_dir / "features-manifest.json"
    manifest = {}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}
    failures = []

    def run(name: str, job, subdir: str):
        if only and name not in only and not run_all:
            return
        print(f"[{name}] running ...", flush=True)
        if job.status != "done":
            failures.append(f"{name}: {job.error}")
            print(f"[{name}] FAILED: {job.error}")
            return
        copied = copy_artifacts(job, out_dir / subdir)
        if not copied:
            failures.append(f"{name}: no copied artifacts")
            print(f"[{name}] FAILED: no artifacts")
            return
        manifest[name] = {"job_id": job.id, "status": job.status, "artifacts": copied}
        print(f"[{name}] OK {len(copied)} artifacts")

    if run_all or "branch" in only:
        sketch = BranchSketch()
        sketch.trunk([(0, 0, 0), (0, 0.28, 0.03), (0, 0.55, -0.04)], width=1.0, taper=0.08)
        sketch.branch(
            parent=0,
            t=0.42,
            points=[(0.06, 0.02, 0), (0.24, 0.12, 0.05), (0.42, 0.22, 0.12)],
            width=0.55,
            taper=0.05,
            shoots=2,
        )
        job = aigametools.vegetation.create(
            species="Silver Birch",
            seed=11,
            height=10,
            recipe=sketch.to_recipe(),
            exports=["glb", "snapshot"],
            options={"snapshot": {"width": 256, "height": 256}},
            quiet=True,
            raise_on_error=False,
        )
        run("branch", job, "features/branch")

    if run_all or "paint" in only:
        paint = PaintSet()
        bark = paint.texture("bark", "Moss wash", fill="#6d7a52", opacity=0.35)
        bark.brush([(120, 220), (420, 310), (760, 520), (860, 700)], "#91ad52", radius=72, alpha=0.75)
        leaf = paint.texture("leaf", "Sunlit leaves", fill="#d9c46a", opacity=0.2)
        leaf.brush([(200, 360), (520, 280), (760, 420)], "#f3e39a", radius=80, alpha=0.55)
        job = aigametools.vegetation.create(
            species="English Oak",
            seed=12,
            height=11,
            recipe=paint.to_recipe(),
            exports=["glb", "maps", "snapshot"],
            options={"snapshot": {"width": 256, "height": 256}},
            quiet=True,
            raise_on_error=False,
        )
        run("paint", job, "features/paint")

    if run_all or "projection" in only:
        paint = PaintSet()
        depth = bytes([128, 0]) * (1024 * 1024)
        layer = paint.projection(
            "bark",
            "Projected warm tint",
            matrix=[0.15, 0, 0, 0, 0, 0.15, 0, 0, 0, 0, 0.15, 0, 0, -0.75, 0, 1],
            bias=60,
            depth=depth,
            fill="#b97a45",
            opacity=0.35,
        )
        layer.brush([(420, 420), (512, 512), (600, 600)], "#e7b26a", radius=90, alpha=0.7)
        job = aigametools.vegetation.create(
            species="Silver Birch",
            seed=13,
            height=10,
            recipe=paint.to_recipe(),
            exports=["glb", "maps"],
            quiet=True,
            raise_on_error=False,
        )
        run("projection", job, "features/projection")

    if run_all or "shader" in only:
        graph = ShaderGraph.preset("anime")
        job = aigametools.vegetation.create(
            species="English Oak",
            seed=14,
            height=11,
            recipe=graph.to_recipe(),
            exports=["glb", "maps", "shader_graph", "snapshot"],
            options={"snapshot": {"width": 256, "height": 256}},
            quiet=True,
            raise_on_error=False,
        )
        run("shader", job, "features/shader")

    if run_all or "rock" in only:
        job = aigametools.vegetation.create(
            kind="rock",
            species="Granite Boulder",
            seed=15,
            width=1.4,
            depth=1.1,
            roundness=0.6,
            exports=["glb", "maps", "lods", "atlas", "sprites", "snapshot"],
            options={
                "lod": {"profile": "game", "count": 2, "system": "none"},
                "atlas": {"grid": 3, "tile": 64, "supersample": 1},
                "sprites": {"target": "generic", "frame_width": 128, "frame_height": 128, "count": 2},
                "snapshot": {"width": 256, "height": 256},
            },
            quiet=True,
            raise_on_error=False,
        )
        run("rock", job, "features/rock")

    if run_all or "ground" in only:
        job = aigametools.vegetation.ground(
            preset="meadow", seed=734, size=4, resolution=256,
            quiet=True, raise_on_error=False,
        )
        run("ground", job, "features/ground")

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"manifest: {manifest_path}")
    if failures:
        print("FAILURES:")
        for failure in failures:
            print(" -", failure)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
