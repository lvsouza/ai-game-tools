# SPDX-License-Identifier: GPL-3.0-or-later
"""Run QuadriFlow on a prepared GLB.

Child process spawned by retopo.py so a QuadriFlow stall can be killed by a
timeout instead of hanging the whole job.

Usage (internal):
    blender --background --factory-startup --python quadriflow_worker.py -- \
        INPUT.glb OUTPUT.glb --target-faces 8000 [--preserve-sharp] [--preserve-boundary]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common as mt  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="quadriflow_worker")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--target-faces", type=int, required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--preserve-sharp", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--preserve-boundary", action=argparse.BooleanOptionalAction, default=False)
    args = ap.parse_args(argv if argv is not None else mt.script_args())

    mt.reset_scene()
    if Path(args.input).suffix.lower() == ".ply":
        bpy.ops.wm.ply_import(filepath=args.input)
    else:
        mt.import_mesh(args.input)
    obj = mt.join_meshes()
    if obj is None:
        raise mt.MeshToolsError("no mesh to remesh")
    # The GLB round-trip splits vertices on normal/UV seams; weld them back so
    # QuadriFlow sees the same manifold surface the parent had.
    mt.activate(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=max(mt.object_max_dimension(obj) * 1e-6, 1e-7))
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    result = bpy.ops.object.quadriflow_remesh(
        use_mesh_symmetry=False,
        use_preserve_sharp=bool(args.preserve_sharp),
        use_preserve_boundary=bool(args.preserve_boundary),
        preserve_attributes=False,
        smooth_normals=True,
        mode="FACES",
        target_faces=max(4, int(args.target_faces)),
        seed=args.seed,
    )
    if "FINISHED" not in result:
        raise mt.MeshToolsError(f"QuadriFlow did not finish: {sorted(result)}")
    out = Path(args.output)
    if out.suffix.lower() == ".obj":
        # GLB only stores triangles; OBJ keeps the quad topology intact.
        bpy.ops.wm.obj_export(
            filepath=str(out),
            export_selected_objects=False,
            export_triangulated_mesh=False,
            export_materials=False,
        )
    else:
        mt.export_glb(out, objects=[obj], animations=False)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
