#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender-side helpers for the retopology comparison harness.

Run through Blender (the orchestrator ``compare_retopo.py`` does it):

    blender --background --factory-startup --python retopo_bench.py -- fixtures OUT
    blender ... -- baseline IN.glb OUT.glb --target-faces 4000
    blender ... -- preview IN.glb OUT.png [--wire]
    blender ... -- stats IN.glb
    blender ... -- to-obj IN.glb OUT.obj
    blender ... -- from-obj IN.obj OUT.glb
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "tools" / "mesh-tools" / "runtime" / "scripts"))

import common as mt  # noqa: E402


def export_glb(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB")


def make_fixtures(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    # 1. hard-surface prop: beveled cube with a drilled hole (sharp edges)
    mt.reset_scene()
    bpy.ops.mesh.primitive_cube_add(size=1.0)
    prop = bpy.context.object
    prop.name = "HardSurfaceProp"
    bevel = prop.modifiers.new("bevel", "BEVEL")
    bevel.width = 0.04
    bevel.segments = 2
    bpy.ops.object.modifier_apply(modifier=bevel.name)
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.28, depth=2.0, rotation=(math.pi / 2, 0, 0))
    cutter = bpy.context.object
    boolean = prop.modifiers.new("hole", "BOOLEAN")
    boolean.operation = "DIFFERENCE"
    boolean.object = cutter
    bpy.context.view_layer.objects.active = prop
    bpy.ops.object.modifier_apply(modifier=boolean.name)
    bpy.data.objects.remove(cutter, do_unlink=True)
    path = out_dir / "hard_surface_prop.glb"
    export_glb(path)
    written.append(path)

    # 2. organic character-ish blob: stretched sphere + subsurf + displacement
    mt.reset_scene()
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, radius=1.0)
    body = bpy.context.object
    body.name = "OrganicBlob"
    body.scale = (0.6, 0.45, 1.2)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    sub = body.modifiers.new("sub", "SUBSURF")
    sub.levels = 2
    disp = body.modifiers.new("disp", "DISPLACE")
    tex = bpy.data.textures.new("noise", type="CLOUDS")
    tex.noise_scale = 0.35
    disp.texture = tex
    disp.strength = 0.12
    bpy.ops.object.modifier_apply(modifier=sub.name)
    bpy.ops.object.modifier_apply(modifier=disp.name)
    path = out_dir / "organic_blob.glb"
    export_glb(path)
    written.append(path)

    # 3. thin surface: subdivided plane with solidify and a bend
    mt.reset_scene()
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=24, y_subdivisions=24, size=1.5)
    cloth = bpy.context.object
    cloth.name = "ThinCloth"
    sol = cloth.modifiers.new("sol", "SOLIDIFY")
    sol.thickness = 0.02
    bend = cloth.modifiers.new("bend", "SIMPLE_DEFORM")
    bend.deform_method = "BEND"
    bend.angle = math.radians(55)
    bend.deform_axis = "X"
    bpy.ops.object.modifier_apply(modifier=sol.name)
    bpy.ops.object.modifier_apply(modifier=bend.name)
    path = out_dir / "thin_cloth.glb"
    export_glb(path)
    written.append(path)

    return written


def baseline(input_path: str, output_path: str, target_faces: int) -> dict:
    """Old solid-mode behaviour, kept only as a comparison baseline."""
    started = time.time()
    mt.reset_scene()
    mt.import_mesh(input_path)
    mt.apply_transforms(mt.mesh_objects())
    joined = mt.join_meshes()
    if joined is None:
        raise mt.MeshToolsError("no mesh")
    max_dim = mt.object_max_dimension(joined)
    mt.voxel_remesh(joined, max_dim / 256.0)
    faces = len(joined.data.polygons)
    if target_faces > 0 and faces > target_faces:
        mt.decimate_to_ratio(joined, target_faces / float(faces))
    out = Path(output_path)
    mt.export_glb(out, objects=mt.mesh_objects(), animations=True)
    return {"seconds": round(time.time() - started, 2), "output": str(out)}


def weld_objects() -> None:
    """GLB splits vertices on normal/UV seams; weld before measuring topology."""
    for obj in mt.mesh_objects():
        mt.activate(obj)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.remove_doubles(
            threshold=max(mt.object_max_dimension(obj) * 1e-6, 1e-7)
        )
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode="OBJECT")


def surface_error(target: bpy.types.Object, reference_path: str) -> dict:
    from mathutils.bvhtree import BVHTree

    known = {obj.name for obj in bpy.data.objects}
    mt.import_mesh(reference_path)
    refs = [obj for obj in bpy.data.objects if obj.name not in known and obj.type == "MESH"]
    vertices: list[Vector] = []
    polygons: list[tuple[int, ...]] = []
    for obj in refs:
        base = len(vertices)
        vertices.extend(obj.matrix_world @ vertex.co for vertex in obj.data.vertices)
        polygons.extend(tuple(base + index for index in poly.vertices) for poly in obj.data.polygons)
    if not vertices or not polygons:
        return {}
    tree = BVHTree.FromPolygons(vertices, polygons, all_triangles=False)
    distances = []
    for vertex in target.data.vertices:
        co = target.matrix_world @ vertex.co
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


def mesh_stats(path: str, reference: str | None = None) -> dict:
    mt.reset_scene()
    mt.import_mesh(path)
    weld_objects()
    target = mt.mesh_objects()[0]
    stats = mt.aggregate_stats()
    quads = sum(
        1 for obj in mt.mesh_objects() for poly in obj.data.polygons if len(poly.vertices) == 4
    )
    stats["quads"] = quads
    stats["quads_ratio"] = quads / max(1, stats.get("faces", 0))
    stats["glb"] = mt.glb_summary(Path(path))
    if reference:
        stats["error"] = surface_error(target, reference)
    return stats


def preview(input_path: str, output_path: str, wire: bool = False) -> None:
    mt.reset_scene()
    mt.import_mesh(input_path)
    objects = mt.mesh_objects()
    if wire:
        for obj in objects:
            mt.activate(obj)
            mod = obj.modifiers.new("wire", "WIREFRAME")
            mod.thickness = 0.01
            mod.use_replace = True
    points = [
        obj.matrix_world @ Vector(corner)
        for obj in objects
        for corner in obj.bound_box
    ]
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    center = (low + high) / 2
    size = max((high - low).length, 1e-3)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = 640
    scene.render.resolution_y = 640
    scene.render.resolution_percentage = 100
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "SINGLE"
    scene.display.shading.single_color = (0.55, 0.57, 0.62)
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = "BOTH"
    scene.display.shading.background_type = "VIEWPORT"
    scene.display.shading.background_color = (0.92, 0.92, 0.94) if wire else (0.12, 0.12, 0.14)

    cam_data = bpy.data.cameras.new("preview_cam")
    cam = bpy.data.objects.new("preview_cam", cam_data)
    scene.collection.objects.link(cam)
    direction = Vector((1.0, -1.2, 0.7)).normalized()
    cam.location = center + direction * size * 2.2
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.lens = 55
    scene.camera = cam

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out)
    scene.render.image_settings.file_format = "PNG"
    bpy.ops.render.render(write_still=True)


def to_obj(input_path: str, output_path: str) -> None:
    mt.reset_scene()
    mt.import_mesh(input_path)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.obj_export(filepath=str(out), export_selected_objects=False)


def from_obj(input_path: str, output_path: str) -> None:
    mt.reset_scene()
    bpy.ops.wm.obj_import(filepath=str(input_path))
    export_glb(Path(output_path))


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="retopo_bench")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("fixtures")
    p.add_argument("out_dir")

    p = sub.add_parser("baseline")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--target-faces", type=int, default=0)

    p = sub.add_parser("preview")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--wire", action="store_true")

    p = sub.add_parser("stats")
    p.add_argument("input")
    p.add_argument("--reference", help="original GLB for surface-error metrics")

    p = sub.add_parser("to-obj")
    p.add_argument("input")
    p.add_argument("output")

    p = sub.add_parser("from-obj")
    p.add_argument("input")
    p.add_argument("output")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "fixtures":
        written = make_fixtures(Path(args.out_dir))
        print(json.dumps([str(path) for path in written]))
    elif args.command == "baseline":
        print(json.dumps(baseline(args.input, args.output, args.target_faces)))
    elif args.command == "preview":
        preview(args.input, args.output, wire=args.wire)
    elif args.command == "stats":
        print(json.dumps(mesh_stats(args.input, args.reference), default=str))
    elif args.command == "to-obj":
        to_obj(args.input, args.output)
    elif args.command == "from-obj":
        from_obj(args.input, args.output)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(mt.script_args()))
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
