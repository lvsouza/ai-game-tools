# SPDX-License-Identifier: GPL-3.0-or-later
"""Clean a generated mesh and (optionally) make it watertight.

Usage:
    meshtools cleanup INPUT.glb [-o OUT.glb] [options]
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
                    help="preserve = keeps rig/UV/animation (solid was replaced by `meshtools retopo`)")
    ap.add_argument("--target-faces", type=int, default=0,
                    help="decimate to this total face count (0 = no decimation)")
    ap.add_argument("--objects", help="only process these objects (comma-separated name globs)")
    ap.add_argument("--skip-objects", help="skip these objects (comma-separated name globs)")
    ap.add_argument("--merge-distance", type=float, default=0.0,
                    help="merge vertices closer than this (0 = automatic from the bounding box)")
    ap.add_argument("--max-hole-sides", type=int, default=64,
                    help="only fill holes up to this many sides (0 = all)")
    ap.add_argument("--repair-mode", choices=["none", "split", "delete"], default="none",
                    help="non-manifold repair: split separates the sheets, delete drops faces")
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
    if args.mode == "solid":
        raise mt.MeshToolsError(
            "solid mode was replaced by `meshtools retopo` (quad remesh with clean topology)"
        )

    mt.reset_scene()
    mt.report_progress(0.05, "importing mesh")
    mt.import_mesh(args.input)
    max_dim = mt.scene_max_dimension()
    merge_distance = args.merge_distance
    if merge_distance <= 0:
        merge_distance = max(max_dim * 1e-5, 1e-7)

    report: dict = {
        "input": str(Path(args.input).resolve()),
        "mode": args.mode,
        "merge_distance": merge_distance,
        "max_hole_sides": args.max_hole_sides,
        "warnings": [],
    }
    report["before"] = mt.aggregate_stats()

    rig_before = mt.has_rig()
    report["rig_before"] = rig_before

    meshes = mt.filter_objects(mt.mesh_objects(), args.objects, args.skip_objects)
    if not meshes:
        raise mt.MeshToolsError("object filter matched no mesh")
    report["objects"] = [obj.name for obj in meshes]
    apply_transforms = bool(args.apply_transforms) and not rig_before
    if apply_transforms:
        mt.apply_transforms(meshes)
    elif args.apply_transforms and rig_before:
        report["warnings"].append("apply transforms skipped to preserve the rig")

    repair_before = {"non_manifold_edges": 0, "boundary_edges": 0}
    for index, obj in enumerate(meshes, start=1):
        mt.report_progress(0.25 + 0.45 * index / max(1, len(meshes)), f"cleaning {obj.name}")
        mt.log(f"cleaning {obj.name} ({len(obj.data.polygons)} faces)")
        info = mt.cleanup_mesh(
            obj,
            merge_distance=merge_distance,
            fill_holes=args.fill_holes,
            remove_interior=args.remove_interior,
            remove_degenerate=args.remove_degenerate,
            remove_loose=args.remove_loose,
            recalc_normals=args.recalc_normals,
            max_hole_sides=args.max_hole_sides,
            repair_mode=args.repair_mode,
        )
        if info:
            for key in repair_before:
                repair_before[key] += int(info.get(key) or 0)

    faces_now = mt.total_faces()
    if args.target_faces and args.target_faces > 0 and faces_now > args.target_faces:
        ratio = args.target_faces / float(faces_now)
        report["decimate_ratio"] = ratio
        mt.log(f"decimating {faces_now} -> {args.target_faces} faces (ratio {ratio:.4f})")
        done = [mt.decimate_to_ratio(obj, ratio) for obj in meshes]
        if not any(done):
            report["warnings"].append("decimation skipped: nothing left to reduce")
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
    if args.repair_mode != "none":
        report["repair"] = {
            "mode": args.repair_mode,
            "non_manifold_before": repair_before["non_manifold_edges"],
            "non_manifold_after": report["after"].get("non_manifold_edges"),
            "boundary_before": repair_before["boundary_edges"],
            "boundary_after": report["after"].get("boundary_edges"),
        }
    report["watertight"] = bool(report["after"].get("watertight"))
    if not report["watertight"]:
        report["warnings"].append(
            "mesh remains open (non-watertight); use `meshtools retopo` for a closed quad remesh"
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
