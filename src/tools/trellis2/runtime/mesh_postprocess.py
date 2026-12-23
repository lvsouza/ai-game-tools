#!/usr/bin/env python3
"""Repair, clean and simplify a mesh GLB with CuMesh on the GPU.

Runs inside the TRELLIS.2 runtime (torch + cumesh + trimesh), so no model
weights are needed:

    python mesh_postprocess.py INPUT.glb -o OUT.glb --repair --fill-holes 0.03
    python mesh_postprocess.py INPUT.glb --job DIR --simplify 20000 --unwrap
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
import trimesh

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cumesh as CuMesh  # noqa: E402


def load_mesh(path: str) -> trimesh.Trimesh:
    loaded = trimesh.load(path, force="mesh", process=False)
    if isinstance(loaded, trimesh.Scene):
        meshes = [item for item in loaded.geometry.values() if isinstance(item, trimesh.Trimesh)]
        if not meshes:
            raise SystemExit(f"no mesh in {path}")
        loaded = trimesh.util.concatenate(meshes)
    if not isinstance(loaded, trimesh.Trimesh) or not len(loaded.faces):
        raise SystemExit(f"no mesh in {path}")
    # glTF splits vertices on normal/UV seams; weld them before topo repair.
    # UV/normal attributes are discarded by this tool anyway.
    loaded.merge_vertices(merge_tex=True, merge_norm=True)
    return loaded


def stats(mesh: trimesh.Trimesh) -> dict:
    edges = np.sort(mesh.edges, axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    return {
        "vertices": int(len(mesh.vertices)),
        "faces": int(len(mesh.faces)),
        "boundary_edges": int((counts == 1).sum()),
        "non_manifold_edges": int((counts > 2).sum()),
        "components": int(len(mesh.split(only_watertight=False))),
        "watertight": bool(mesh.is_watertight),
    }


def parse_options(items: list[str]) -> dict:
    options = {}
    for item in items:
        for part in item.split(","):
            key, _, value = part.partition("=")
            if not key.strip():
                continue
            key, value = key.strip(), value.strip()
            for conv in (int, float):
                try:
                    options[key] = conv(value)
                    break
                except ValueError:
                    pass
            else:
                options[key] = {"true": True, "false": False}.get(value.lower(), value)
    return options


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="mesh_postprocess", description=__doc__)
    ap.add_argument("input", nargs="?", help="input mesh (.glb/.gltf/.obj/.ply)")
    ap.add_argument("-o", "--output", help="output GLB (default: <out-dir>/<name>_post.glb)")
    ap.add_argument("--job", help="job directory; writes <name>_post.glb and the report there")
    ap.add_argument("--out-dir")
    ap.add_argument("--shape-newest", action="store_true",
                    help="use the newest shape/*/mesh.glb under --job and write mesh_repaired.glb there")
    ap.add_argument("--repair", action=argparse.BooleanOptionalAction, default=True,
                    help="repair non-manifold edges by splitting vertices")
    ap.add_argument("--drop-non-manifold-faces", action="store_true",
                    help="also delete faces on non-manifold edges (destructive)")
    ap.add_argument("--fill-holes", type=float, default=0.03,
                    help="max hole perimeter as a fraction of the bbox diagonal (0 = off)")
    ap.add_argument("--remove-small", type=float, default=0.0,
                    help="drop components smaller than this fraction of the bbox diagonal (0 = off)")
    ap.add_argument("--simplify", type=int, default=0,
                    help="target face count after the repair (0 = keep)")
    ap.add_argument("--simplify-opt", action="append", default=[], metavar="NAME=VALUE",
                    help="CuMesh simplify option (repeatable), e.g. lambda_curvature=0.05")
    ap.add_argument("--unwrap", action=argparse.BooleanOptionalAction, default=False,
                    help="create a new UV atlas with xatlas")
    ap.add_argument("--texture-size", type=int, default=2048)
    ap.add_argument("--json", action="store_true")
    return ap


def newest_shape(job_dir: str) -> Path:
    candidates = [
        path
        for path in (Path(job_dir) / "shape").glob("*/mesh.glb")
        if path.is_file()
    ]
    if not candidates:
        raise SystemExit(f"no shape/*/mesh.glb under {job_dir}")
    return max(candidates, key=lambda path: path.stat().st_mtime)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    started = time.time()

    if args.shape_newest:
        if not args.job:
            raise SystemExit("--shape-newest requires --job")
        input_path = newest_shape(args.job)
        if not args.output:
            args.output = str(input_path.with_name("mesh_repaired.glb"))
        args.input = str(input_path)
    if not args.input:
        raise SystemExit("input is required (or use --shape-newest with --job)")

    source = load_mesh(args.input)
    before = stats(source)
    diag = float(np.linalg.norm(source.bounds[1] - source.bounds[0])) or 1.0

    mesh = CuMesh.CuMesh()
    mesh.init(
        torch.from_numpy(np.asarray(source.vertices, dtype=np.float32)).cuda(),
        torch.from_numpy(np.asarray(source.faces, dtype=np.int32)).cuda(),
    )
    operations: list[str] = []

    def do(name: str, fn, *fn_args, **fn_kwargs) -> None:
        try:
            fn(*fn_args, **fn_kwargs)
            operations.append(name)
        except Exception as exc:  # one failing step must not lose the rest
            print(f"warning: {name} failed: {exc}", file=sys.stderr)

    do("remove-duplicate-faces", mesh.remove_duplicate_faces)
    do("remove-degenerate-faces", mesh.remove_degenerate_faces)
    if args.repair:
        do("repair-non-manifold-edges", mesh.repair_non_manifold_edges)
    if args.drop_non_manifold_faces:
        do("remove-non-manifold-faces", mesh.remove_non_manifold_faces)
    if args.remove_small > 0:
        do("remove-small-components", mesh.remove_small_connected_components,
           (diag * args.remove_small) ** 2)
    do("unify-face-orientations", mesh.unify_face_orientations)
    if args.fill_holes > 0:
        do("fill-holes-before-simplify", mesh.fill_holes, max_hole_perimeter=diag * args.fill_holes)
    if args.simplify > 0:
        do("simplify", mesh.simplify, args.simplify, options=parse_options(args.simplify_opt))
        if args.fill_holes > 0:
            do("fill-holes-after-simplify", mesh.fill_holes, max_hole_perimeter=diag * args.fill_holes)

    vertices, faces = mesh.read()
    geometry = trimesh.Trimesh(
        vertices=vertices.detach().cpu().numpy(),
        faces=faces.detach().cpu().numpy(),
        process=False,
    )
    # Measure the repaired geometry before UV unwrapping: xatlas splits
    # vertices on chart seams, so the unwrapped mesh always looks fragmented.
    after = stats(geometry)

    result = geometry
    uv = None
    if args.unwrap:
        try:
            vertices, faces, uv = mesh.uv_unwrap(verbose=False)
            operations.append("uv-unwrap")
            result = trimesh.Trimesh(
                vertices=vertices.detach().cpu().numpy(),
                faces=faces.detach().cpu().numpy(),
                process=False,
            )
        except Exception as exc:
            print(f"warning: uv-unwrap failed: {exc}", file=sys.stderr)
    if uv is not None:
        uv_np = uv.detach().cpu().numpy()
        from PIL import Image
        material = trimesh.visual.material.PBRMaterial(
            baseColorTexture=Image.new("RGB", (args.texture_size, args.texture_size), (190, 190, 195))
        )
        result.visual = trimesh.visual.TextureVisuals(uv=uv_np, material=material)

    if args.output:
        output = Path(args.output).resolve()
    else:
        out_dir = Path(args.job or args.out_dir or ".").resolve()
        output = out_dir / f"{Path(args.input).stem}_post.glb"
    output.parent.mkdir(parents=True, exist_ok=True)
    result.export(output)
    report_path = output.with_suffix(".report.json")

    report = {
        "input": str(Path(args.input).resolve()),
        "output": str(output),
        "report": str(report_path),
        "bbox_diagonal": diag,
        "operations": operations,
        "before": before,
        "after": after,
        "after_unwrap": stats(result) if uv is not None else None,
        "uv": uv is not None,
        "seconds": round(time.time() - started, 2),
    }
    report_path.write_text(json.dumps(report, indent=1), encoding="utf-8")
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        after = report["after"]
        print(
            f"done: {after['faces']} faces, {after['components']} components, "
            f"{after['boundary_edges']} boundary, {after['non_manifold_edges']} non-manifold, "
            f"{report['seconds']}s"
        )
        print(str(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
