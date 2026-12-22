# SPDX-License-Identifier: GPL-3.0-or-later
"""Clean a generated mesh and (optionally) make it watertight.

Usage:
    meshtools cleanup INPUT.glb [-o OUT.glb] [--mode preserve|solid] [options]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common as mt  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="meshtools cleanup", description=__doc__)
    ap.add_argument("input", help="mesh to clean (.glb/.gltf/.obj/.fbx)")
    ap.add_argument("-o", "--output", help="output GLB (default: <out-dir>/<name>_clean.glb)")
    ap.add_argument("--job", help="job directory (UI); alias for --out-dir")
    ap.add_argument("--out-dir", help="output directory")
    ap.add_argument("--mode", choices=["preserve", "solid"], default="preserve",
                    help="preserve = keeps rig/UV/animation; solid = voxel remesh (destructive)")
    ap.add_argument("--target-faces", type=int, default=0,
                    help="decimate to this total face count (0 = no decimation)")
    ap.add_argument("--merge-distance", type=float, default=1e-4)
    ap.add_argument("--voxel-size", type=float, default=0.0,
                    help="voxel size for solid mode (0 = auto from bounding box)")
    ap.add_argument("--fill-holes", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--remove-interior", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--remove-degenerate", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--remove-loose", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--recalc-normals", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--apply-transforms", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    mt.reset_scene()
    mt.report_progress(0.05, "importing mesh")
    mt.import_mesh(args.input)
    max_dim = mt.scene_max_dimension()

    report: dict = {"input": str(Path(args.input).resolve()), "mode": args.mode, "warnings": []}
    report["before"] = mt.aggregate_stats()

    rig_before = mt.has_rig()
    report["rig_before"] = rig_before

    meshes = mt.mesh_objects()
    apply_transforms = bool(args.apply_transforms) and not (rig_before and args.mode == "preserve")
    if apply_transforms:
        mt.apply_transforms(meshes)
    elif args.apply_transforms and rig_before:
        report["warnings"].append("apply transforms skipped to preserve the rig")

    if args.mode == "solid":
        joined = mt.join_meshes()
        if joined is None:
            raise mt.MeshToolsError("no mesh to process")
        if rig_before:
            mt.drop_rig()
            report["rig_lost"] = True
            report["warnings"].append("solid mode removed the armature; watertight meshes do not keep skin")
        voxel = args.voxel_size if args.voxel_size > 0 else max_dim / 256.0
        report["voxel_size"] = voxel
        mt.log(f"voxel remesh (size {voxel:.5f})")
        mt.report_progress(0.2, "voxel remesh")
        mt.voxel_remesh(joined, voxel)
        meshes = mt.mesh_objects()

    for index, obj in enumerate(meshes, start=1):
        mt.report_progress(0.25 + 0.45 * index / max(1, len(meshes)), f"cleaning {obj.name}")
        mt.log(f"cleaning {obj.name} ({len(obj.data.polygons)} faces)")
        mt.cleanup_mesh(
            obj,
            merge_distance=args.merge_distance,
            fill_holes=args.fill_holes,
            remove_interior=args.remove_interior,
            remove_degenerate=args.remove_degenerate,
            remove_loose=args.remove_loose,
            recalc_normals=args.recalc_normals,
        )

    faces_now = mt.total_faces()
    if args.target_faces and args.target_faces > 0 and faces_now > args.target_faces:
        ratio = args.target_faces / float(faces_now)
        report["decimate_ratio"] = ratio
        mt.log(f"decimating {faces_now} -> {args.target_faces} faces (ratio {ratio:.4f})")
        for obj in mt.mesh_objects():
            mt.decimate_to_ratio(obj, ratio)
    elif args.target_faces and args.target_faces > 0:
        report["warnings"].append(
            f"target_faces {args.target_faces} >= current {faces_now}; no decimation applied"
        )

    out_dir = mt.resolve_output_dir(args.job, args.out_dir, args.output)
    source = args.input
    if args.output:
        output = Path(args.output)
    else:
        output = out_dir / f"{mt.output_stem(None, source)}_clean.glb"
    output = output.resolve()
    report_path = output.with_suffix(".report.json")

    mt.report_progress(0.9, "exporting")
    mt.export_glb(output, objects=mt.mesh_objects(), animations=True)

    report["output"] = str(output)
    report["report"] = str(report_path)
    report["after"] = mt.aggregate_stats()
    report["rig_after"] = mt.has_rig()
    report["watertight"] = bool(report["after"].get("watertight"))
    if not report["watertight"] and args.mode == "preserve":
        report["warnings"].append(
            "mesh remains open (non-watertight); use --mode solid for a guaranteed closed solid"
        )

    mt.write_json(report_path, report)
    mt.report_progress(1.0, "done")

    if args.json:
        import json
        print(json.dumps(report, indent=1, default=str))
    else:
        after = report["after"]
        status = "watertight" if report["watertight"] else "NOT watertight"
        mt.log(
            f"done: {after['faces']} faces, {after['vertices']} vertices, {status} "
            f"({after['boundary_edges']} boundary, {after['non_manifold_edges']} non-manifold)"
        )
        print(str(output))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(mt.script_args()))
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
