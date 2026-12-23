# SPDX-License-Identifier: GPL-3.0-or-later
"""Retopologize a mesh into a clean quad-dominant GLB.

QuadriFlow rebuilds the topology as quads; the result can be projected back to
the original surface and unwrapped before export. This is the destructive
counterpart of ``cleanup --mode preserve`` (it drops rig/UV/animation on
purpose).

Usage:
    meshtools retopo INPUT.glb [-o OUT.glb] [--target-faces 8000] [options]
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common as mt  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="meshtools retopo", description=__doc__)
    ap.add_argument("input", help="mesh to retopologize (.glb/.gltf/.obj/.fbx)")
    ap.add_argument("-o", "--output", help="output GLB (default: <out-dir>/<name>_retopo.glb)")
    ap.add_argument("--job", help="job directory (UI); alias for --out-dir")
    ap.add_argument("--out-dir", help="output directory")
    ap.add_argument("--target-faces", type=int, default=8000, help="target face count (quads)")
    ap.add_argument("--object", help="only retopologize this object (name glob); default: every mesh")
    ap.add_argument("--seed", type=int, default=0, help="QuadriFlow seed")
    ap.add_argument(
        "--pre-remesh",
        choices=["auto", "always", "never"],
        default="auto",
        help="voxel remesh before QuadriFlow: auto = only when the mesh is not watertight",
    )
    ap.add_argument("--voxel-size", type=float, default=0.0, help="voxel size (0 = auto)")
    ap.add_argument(
        "--pre-smooth",
        type=int,
        default=10,
        help="smoothing iterations after the voxel pre-remesh (0 = off)",
    )
    ap.add_argument(
        "--project",
        type=float,
        default=0.5,
        help="shrinkwrap back to the original surface, 0..1 (0 = off)",
    )
    ap.add_argument(
        "--project-limit",
        type=float,
        default=0.05,
        help="max projection correction as a fraction of the bounding box (0 = no limit)",
    )
    ap.add_argument("--smooth-iterations", type=int, default=0)
    ap.add_argument(
        "--quadriflow-timeout",
        type=int,
        default=300,
        help="kill QuadriFlow after N seconds (0 = no timeout)",
    )
    ap.add_argument("--preserve-sharp", action=argparse.BooleanOptionalAction, default=True)
    # Keeping boundaries is the main cause of QuadriFlow stalls on thin/open
    # meshes, and holes are filled before the remesh anyway.
    ap.add_argument("--preserve-boundary", action=argparse.BooleanOptionalAction, default=False)
    ap.add_argument("--unwrap", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument(
        "--quad-format",
        default="obj,fbx,blend",
        help="comma list of extra quad-preserving exports: obj,fbx,blend (none = only GLB)",
    )
    ap.add_argument(
        "--keep-rig",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="transfer the original skin weights and rebind to the original armature",
    )
    ap.add_argument(
        "--keep-texture",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="rebake the original texture into the new UVs",
    )
    ap.add_argument(
        "--keep-animation",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="export the original animation clips on the resulting rig (needs --keep-rig)",
    )
    ap.add_argument(
        "--transfer-resolution",
        type=int,
        default=2048,
        choices=[512, 1024, 2048, 4096],
        help="rebake texture resolution",
    )
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    return ap


def make_reference(source: bpy.types.Object) -> bpy.types.Object:
    ref = source.copy()
    ref.data = source.data.copy()
    ref.name = "retopo_reference"
    ref.modifiers.clear()
    ref.parent = None
    for collection in source.users_collection:
        collection.objects.link(ref)
    return ref


def surface_error(mesh_obj: bpy.types.Object, reference: bpy.types.Object) -> dict:
    ref_verts = [reference.matrix_world @ v.co for v in reference.data.vertices]
    ref_polys = [tuple(p.vertices) for p in reference.data.polygons]
    if not ref_verts or not ref_polys:
        return {}
    tree = BVHTree.FromPolygons(ref_verts, ref_polys, all_triangles=False)
    distances = []
    for vertex in mesh_obj.data.vertices:
        co = mesh_obj.matrix_world @ vertex.co
        nearest = tree.find_nearest(co)
        if nearest and nearest[0] is not None:
            distances.append((nearest[0] - co).length)
    if not distances:
        return {}
    distances.sort()
    return {
        "mean": sum(distances) / len(distances),
        "max": distances[-1],
        "p95": distances[int(len(distances) * 0.95)],
    }


def quadriflow_child(
    joined: bpy.types.Object,
    *,
    target: int,
    seed: int,
    preserve_sharp: bool,
    preserve_boundary: bool,
    timeout: int,
) -> tuple[Path | None, str]:
    """Run QuadriFlow in a child Blender so a stall can be killed by timeout.

    Returns the quad OBJ path (inside a temp dir the caller removes) or None
    plus the failure reason.
    """
    tmp = Path(tempfile.mkdtemp(prefix="meshtools-retopo-"))
    src = tmp / "input.ply"
    dst = tmp / "quad.obj"
    # PLY without normals/UVs keeps the exact topology (GLB splits vertices on
    # normal seams, which makes QuadriFlow see a non-manifold mesh).
    bpy.ops.object.select_all(action="DESELECT")
    joined.select_set(True)
    bpy.context.view_layer.objects.active = joined
    bpy.ops.wm.ply_export(
        filepath=str(src),
        export_selected_objects=True,
        export_uv=False,
        export_normals=False,
        export_triangulated_mesh=False,
    )
    cmd = [
        bpy.app.binary_path,
        "--background",
        "--factory-startup",
        "--python-exit-code",
        "1",
        "--python",
        str(Path(__file__).resolve().parent / "quadriflow_worker.py"),
        "--",
        str(src),
        str(dst),
        "--target-faces",
        str(target),
        "--seed",
        str(seed),
        "--preserve-sharp" if preserve_sharp else "--no-preserve-sharp",
        "--preserve-boundary" if preserve_boundary else "--no-preserve-boundary",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        shutil.rmtree(tmp, ignore_errors=True)
        return None, f"QuadriFlow timed out after {timeout}s"
    if proc.returncode != 0 or not dst.is_file():
        tail = (proc.stderr or proc.stdout or "")[-600:].strip()
        shutil.rmtree(tmp, ignore_errors=True)
        return None, f"QuadriFlow failed: {tail}"
    return dst, ""


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    started = time.time()

    mt.reset_scene()
    mt.report_progress(0.05, "importing mesh")
    mt.import_mesh(args.input)

    report: dict = {
        "input": str(Path(args.input).resolve()),
        "engine": "quadriflow",
        "target_faces": args.target_faces,
        "project": args.project,
        "warnings": [],
    }
    report["before"] = mt.aggregate_stats()
    report["rig_before"] = mt.has_rig()

    if report["rig_before"]:
        mt.drop_rig()
        if args.keep_rig:
            report["warnings"].append(
                "retopo rebuilds the topology; rig/texture/animation are transferred back after the remesh"
            )
        else:
            report["warnings"].append("retopo removed the armature: quad output does not keep skin")

    targets = mt.filter_objects(mt.mesh_objects(), args.object)
    if not targets:
        raise mt.MeshToolsError(f"object filter matched no mesh: {args.object}")
    report["objects"] = [obj.name for obj in targets]
    mt.apply_transforms(targets)
    joined = mt.join_meshes(targets)
    if joined is None:
        raise mt.MeshToolsError("no mesh to process")
    joined.name = "retopo_mesh"

    reference = make_reference(joined)
    max_dim = mt.object_max_dimension(joined)

    mt.activate(joined)
    mt.report_progress(0.15, "cleaning input")
    mt.cleanup_mesh(
        joined,
        merge_distance=max_dim * 1e-5,
        fill_holes=True,
        remove_interior=True,
        remove_degenerate=True,
        remove_loose=True,
        recalc_normals=True,
    )

    stats = mt.mesh_stats(joined)
    need_remesh = not stats.get("watertight") or stats.get("non_manifold_edges", 0) > 0
    do_remesh = args.pre_remesh == "always" or (args.pre_remesh == "auto" and need_remesh)
    if do_remesh:
        voxel = args.voxel_size if args.voxel_size > 0 else max_dim / 256.0
        report["voxel_size"] = voxel
        mt.log(f"pre-remesh (voxel {voxel:.6f})")
        mt.report_progress(0.25, "pre-remesh")
        mt.voxel_remesh(joined, voxel)
        mt.cleanup_mesh(
            joined,
            merge_distance=0.0,
            fill_holes=False,
            remove_interior=True,
            remove_degenerate=True,
            remove_loose=True,
            recalc_normals=True,
        )
        if args.pre_smooth > 0:
            # Voxel output is stair-stepped; QuadriFlow cancels on it.
            mt.activate(joined)
            mod = joined.modifiers.new(name="retopo_pre_smooth", type="SMOOTH")
            mod.iterations = int(args.pre_smooth)
            mod.factor = 0.5
            bpy.ops.object.modifier_apply(modifier=mod.name)
    report["pre_remeshed"] = do_remesh
    report["pre_smooth"] = args.pre_smooth if do_remesh else 0

    # QuadriFlow can run for hours when asked to upsample; retopology is meant
    # to reduce, so never target more faces than the input has.
    input_faces = len(joined.data.polygons)
    target = max(4, int(args.target_faces))
    if input_faces and target >= input_faces:
        report["warnings"].append(
            f"target {target} >= input {input_faces} faces; capped to {input_faces - 1}"
        )
        target = max(4, input_faces - 1)
    report["effective_target"] = target

    mt.report_progress(0.35, "quadriflow")
    if args.quadriflow_timeout > 0:
        result, reason = quadriflow_child(
            joined,
            target=target,
            seed=args.seed,
            preserve_sharp=bool(args.preserve_sharp),
            preserve_boundary=bool(args.preserve_boundary),
            timeout=args.quadriflow_timeout,
        )
        if result is None and args.preserve_sharp:
            report["warnings"].append(f"{reason}; retrying without sharp preservation")
            result, reason = quadriflow_child(
                joined,
                target=target,
                seed=args.seed,
                preserve_sharp=False,
                preserve_boundary=bool(args.preserve_boundary),
                timeout=args.quadriflow_timeout,
            )
        if result is None:
            raise mt.MeshToolsError(
                f"{reason}. Try a lower --target-faces or --no-preserve-sharp."
            )
        bpy.data.objects.remove(joined, do_unlink=True)
        known = {obj.name for obj in bpy.data.objects}
        mt.import_mesh(str(result))
        fresh = [
            obj for obj in bpy.data.objects if obj.name not in known and obj.type == "MESH"
        ]
        if not fresh:
            raise mt.MeshToolsError("QuadriFlow produced no mesh")
        bpy.ops.object.select_all(action="DESELECT")
        for obj in fresh:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = fresh[0]
        if len(fresh) > 1:
            bpy.ops.object.join()
        joined = fresh[0]
        shutil.rmtree(result.parent, ignore_errors=True)
    else:
        mt.activate(joined)
        try:
            result = bpy.ops.object.quadriflow_remesh(
                use_mesh_symmetry=False,
                use_preserve_sharp=bool(args.preserve_sharp),
                use_preserve_boundary=bool(args.preserve_boundary),
                preserve_attributes=False,
                smooth_normals=True,
                mode="FACES",
                target_faces=target,
                seed=args.seed,
            )
            if "FINISHED" not in result:
                raise mt.MeshToolsError(f"QuadriFlow did not finish: {sorted(result)}")
        except RuntimeError as exc:
            raise mt.MeshToolsError(
                f"QuadriFlow failed: {exc}. Try --pre-remesh always or a lower --target-faces."
            ) from exc

    if args.project > 0:
        mt.report_progress(0.7, "projecting back to the original surface")
        before = [vertex.co.copy() for vertex in joined.data.vertices]
        mod = joined.modifiers.new(name="retopo_project", type="SHRINKWRAP")
        mod.target = reference
        mod.wrap_method = "NEAREST_SURFACEPOINT"
        mod.wrap_mode = "ABOVE_SURFACE"
        mod.offset = 0.0
        mt.activate(joined)
        bpy.ops.object.modifier_apply(modifier=mod.name)
        factor = max(0.0, min(1.0, args.project))
        limit = max_dim * args.project_limit if args.project_limit > 0 else float("inf")
        skipped = 0
        for vertex, old in zip(joined.data.vertices, before):
            projected = old.lerp(vertex.co, factor)
            if (projected - old).length > limit:
                vertex.co = old
                skipped += 1
                continue
            vertex.co = projected
        if skipped:
            report["warnings"].append(
                f"projection skipped on {skipped} vertices farther than {args.project_limit:.0%} of the bbox"
            )

    if args.smooth_iterations > 0:
        mt.report_progress(0.8, "smoothing")
        mt.activate(joined)
        mod = joined.modifiers.new(name="retopo_smooth", type="SMOOTH")
        mod.iterations = int(args.smooth_iterations)
        mod.factor = 0.5
        bpy.ops.object.modifier_apply(modifier=mod.name)

    if args.unwrap:
        mt.report_progress(0.85, "unwrapping")
        mt.ensure_uv(joined)

    out_dir = mt.resolve_output_dir(args.job, args.out_dir, args.output)
    if args.output:
        output = Path(args.output).resolve()
    else:
        output = (out_dir / f"{mt.output_stem(None, args.input)}_retopo.glb").resolve()
    report_path = output.with_suffix(".report.json")

    if args.keep_animation and not args.keep_rig:
        report["warnings"].append(
            "keep animation without keep rig: the clips are exported but the new mesh is not skinned"
        )
    if args.keep_rig or args.keep_texture or args.keep_animation:
        import transfer as tx

        mt.report_progress(0.88, "reattaching original data")
        report["reattach"] = tx.attach(
            args.input,
            [joined],
            weights=bool(args.keep_rig),
            texture=bool(args.keep_texture),
            animation=bool(args.keep_animation),
            resolution=args.transfer_resolution,
            out_dir=out_dir,
            stem=f"{mt.output_stem(None, args.input)}_retopo",
        )
        for warning in report["reattach"].get("warnings", []):
            report["warnings"].append(f"reattach: {warning}")

    mt.report_progress(0.9, "exporting")
    mt.export_glb(output, objects=[joined], animations=bool(args.keep_animation))

    after = mt.mesh_stats(joined)
    quads = sum(1 for poly in joined.data.polygons if len(poly.vertices) == 4)
    error = surface_error(joined, reference)

    quad_files: list[str] = []
    formats = {part.strip().lower() for part in str(args.quad_format).split(",") if part.strip()}
    mt.activate(joined)
    if "obj" in formats:
        path = output.with_suffix(".obj")
        bpy.ops.wm.obj_export(
            filepath=str(path),
            export_selected_objects=True,
            export_triangulated_mesh=False,
            export_uv=True,
            export_normals=True,
            export_materials=True,
        )
        quad_files.append(str(path))
    if "fbx" in formats:
        path = output.with_suffix(".fbx")
        bpy.ops.export_scene.fbx(
            filepath=str(path),
            use_selection=True,
            object_types={"MESH"},
            add_leaf_bones=False,
            bake_anim=False,
            path_mode="AUTO",
        )
        quad_files.append(str(path))
    if "blend" in formats:
        path = output.with_suffix(".blend")
        keep = {joined}
        if args.keep_rig:
            keep |= set(mt.armatures())
        for obj in list(bpy.data.objects):
            if obj not in keep:
                bpy.data.objects.remove(obj, do_unlink=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
        quad_files.append(str(path))

    report.update(
        {
            "output": str(output),
            "report": str(report_path),
            "quad_files": quad_files,
            "after": after,
            "quads": quads,
            "quads_ratio": quads / max(1, after["faces"]),
            "uv": bool(joined.data.uv_layers),
            "error": error,
            "glb": mt.glb_summary(output),
            "seconds": round(time.time() - started, 2),
        }
    )
    if not after.get("watertight"):
        report["warnings"].append("result is not watertight (open input or boundary preserved)")

    mt.write_json(report_path, report)
    mt.report_progress(1.0, "done")

    if args.json:
        import json
        print(json.dumps(report, indent=1, default=str))
    else:
        status = "watertight" if after.get("watertight") else "NOT watertight"
        mt.log(
            f"done: {after['faces']} faces ({quads} quads, {report['quads_ratio']:.0%}), "
            f"{status}, {report['seconds']}s"
        )
        print(str(output))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(mt.script_args()))
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
