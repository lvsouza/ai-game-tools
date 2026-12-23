#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender-side helpers for the cow validation pipeline.

    blender --background --factory-startup --python cow_stage.py -- extract IN.glb OUT.glb --object Cow_LOD0
    blender ... -- render-textured IN.glb OUT.png [--size 768]
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "tools" / "mesh-tools" / "runtime" / "scripts"))

import common as mt  # noqa: E402


def extract(input_path: str, output_path: str, object_name: str) -> None:
    mt.reset_scene()
    mt.import_mesh(input_path)
    keep = next(
        (obj for obj in bpy.data.objects if obj.type == "MESH" and obj.name == object_name),
        None,
    )
    if keep is None:
        raise mt.MeshToolsError(f"object not found: {object_name}")
    world = keep.matrix_world.copy()
    keep.parent = None
    keep.matrix_world = world
    for mod in list(keep.modifiers):
        if mod.type == "ARMATURE":
            keep.modifiers.remove(mod)
    for obj in list(bpy.data.objects):
        if obj is not keep:
            bpy.data.objects.remove(obj, do_unlink=True)
    mt.export_glb(Path(output_path), objects=[keep], animations=False)
    print(str(Path(output_path)))


def render_textured(input_path: str, output_path: str, size: int = 768) -> None:
    mt.reset_scene()
    mt.import_mesh(input_path)
    objects = mt.mesh_objects()
    points = [
        obj.matrix_world @ Vector(corner) for obj in objects for corner in obj.bound_box
    ]
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    center = (low + high) / 2
    span = max((high - low).length, 1e-3)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.film_transparent = False
    scene.render.image_settings.file_format = "PNG"

    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.75, 0.75, 0.78, 1.0)
        bg.inputs[1].default_value = 1.0

    sun_data = bpy.data.lights.new("key", type="SUN")
    sun_data.energy = 3.0
    sun = bpy.data.objects.new("key", sun_data)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(55), 0, math.radians(35))

    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    direction = Vector((0.15, -1.0, 0.25)).normalized()
    cam.location = center + direction * span * 1.9
    cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_data.lens = 55
    scene.camera = cam

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    print(str(out))


ANIM_VIEWS = {
    "front": Vector((0.0, -1.0, 0.15)),
    "side": Vector((1.0, 0.0, 0.15)),
    "three_quarter": Vector((1.0, -1.0, 0.4)),
}


def bone_sticks(armatures: list, color: tuple[float, float, float, float]) -> list:
    """Cylinders between every posed bone head/tail, rebuilt per frame."""
    sticks = []
    for arm in armatures:
        for bone in arm.pose.bones:
            head = arm.matrix_world @ bone.head
            tail = arm.matrix_world @ bone.tail
            vector = tail - head
            length = vector.length
            if length < 1e-6:
                continue
            bpy.ops.mesh.primitive_cylinder_add(
                vertices=6,
                radius=max(length * 0.02, 0.0015),
                depth=length,
                location=(head + tail) / 2,
            )
            stick = bpy.context.object
            stick.rotation_mode = "QUATERNION"
            stick.rotation_quaternion = vector.to_track_quat("Z", "Y")
            stick.color = color
            sticks.append(stick)
    return sticks


def render_animation(
    input_path: str,
    out_dir: str,
    frames: list[int],
    views: list[str],
    size: int = 512,
    object_filter: str | None = None,
    bones: bool = False,
) -> None:
    mt.reset_scene()
    mt.import_mesh(input_path)
    objects = mt.mesh_objects()
    if object_filter:
        import fnmatch

        keep = [obj for obj in objects if fnmatch.fnmatch(obj.name, object_filter)]
        if not keep:
            raise mt.MeshToolsError(f"object filter matched no mesh: {object_filter}")
        for obj in objects:
            if obj not in keep:
                obj.hide_set(True)
        objects = keep
    points = [
        obj.matrix_world @ Vector(corner) for obj in objects for corner in obj.bound_box
    ]
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    center = (low + high) / 2
    span = max((high - low).length, 1e-3)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.image_settings.file_format = "PNG"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "OBJECT" if bones else "SINGLE"
    scene.display.shading.single_color = (0.55, 0.57, 0.62)
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.background_type = "VIEWPORT"
    scene.display.shading.background_color = (0.12, 0.12, 0.14)
    for obj in objects:
        obj.color = (0.55, 0.57, 0.62, 1.0)
    armatures = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]

    cam_data = bpy.data.cameras.new("anim_cam")
    cam = bpy.data.objects.new("anim_cam", cam_data)
    scene.collection.objects.link(cam)
    cam_data.lens = 55
    scene.camera = cam

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for frame in frames:
        scene.frame_set(frame)
        sticks = bone_sticks(armatures, (1.0, 0.15, 0.1, 1.0)) if bones else []
        for view in views:
            direction = ANIM_VIEWS[view].normalized()
            cam.location = center + direction * span * 2.2
            cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
            scene.render.filepath = str(out / f"frame_{frame:03d}_{view}.png")
            bpy.ops.render.render(write_still=True)
        for stick in sticks:
            bpy.data.objects.remove(stick, do_unlink=True)
    print(str(out))


def texture_transfer(
    high_path: str,
    low_path: str,
    output_path: str,
    resolution: int = 2048,
    bake_normal: bool = True,
) -> None:
    """Bake the high-poly texture (and normal) onto the retopologized mesh."""
    mt.reset_scene()
    mt.import_mesh(high_path)
    high = mt.join_meshes()
    if high is None:
        raise mt.MeshToolsError("no high-poly mesh")
    known = {obj.name for obj in bpy.data.objects}
    mt.import_mesh(low_path)
    low = next(obj for obj in bpy.data.objects if obj.name not in known and obj.type == "MESH")
    mt.apply_transforms([high, low])
    max_dim = max(mt.object_max_dimension(high), mt.object_max_dimension(low))
    mt.ensure_uv(low)

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    try:
        scene.cycles.device = "CPU"
    except Exception:
        pass
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False

    base_image = bpy.data.images.new(f"{low.name}_basecolor", resolution, resolution, alpha=False)
    normal_image = None
    normal_tex = None
    low.data.materials.clear()
    material = bpy.data.materials.new(f"{low.name}_baked")
    material.use_nodes = True
    low.data.materials.append(material)
    tree = material.node_tree
    bsdf, output = mt._bsdf_and_output(tree.nodes)
    if bsdf is None:
        bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    if output is None:
        output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])

    base_tex = tree.nodes.new("ShaderNodeTexImage")
    base_tex.image = base_image
    base_tex.name = "baked_basecolor"
    tree.links.new(base_tex.outputs["Color"], bsdf.inputs["Base Color"])
    tree.nodes.active = base_tex
    base_tex.select = True
    if bake_normal:
        normal_image = bpy.data.images.new(f"{low.name}_normal", resolution, resolution, alpha=False)
        normal_tex = tree.nodes.new("ShaderNodeTexImage")
        normal_tex.image = normal_image
        normal_tex.name = "baked_normal"
        normal_map = tree.nodes.new("ShaderNodeNormalMap")
        tree.links.new(normal_tex.outputs["Color"], normal_map.inputs["Color"])
        tree.links.new(normal_map.outputs["Normal"], bsdf.inputs["Normal"])

    bake = scene.render.bake
    bake.use_selected_to_active = True
    bake.use_clear = True
    bake.cage_extrusion = max_dim * 0.05
    bake.max_ray_distance = max_dim * 0.10
    bake.margin = 8
    try:
        bake.margin_type = "EXTEND"
    except Exception:
        pass

    bpy.ops.object.select_all(action="DESELECT")
    high.hide_set(False)
    high.select_set(True)
    low.hide_set(False)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low

    mt.log("baking base color")
    tree.nodes.active = base_tex
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, use_clear=True)
    if normal_image is not None:
        mt.log("baking normal")
        tree.nodes.active = normal_tex
        bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT", use_clear=True)

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    for image, suffix in ((base_image, "basecolor"), (normal_image, "normal")):
        if image is None:
            continue
        image.filepath_raw = str(out.with_name(f"{out.stem}_{suffix}.png"))
        image.file_format = "PNG"
        image.save()
        try:
            image.pack()
        except Exception:
            pass
    mt.export_glb(out, objects=[low], animations=False)
    print(str(out))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="cow_stage")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("extract")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--object", required=True)
    p = sub.add_parser("render-textured")
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--size", type=int, default=768)
    p = sub.add_parser("texture-transfer")
    p.add_argument("high")
    p.add_argument("low")
    p.add_argument("output")
    p.add_argument("--resolution", type=int, default=2048)
    p.add_argument("--normal", action=argparse.BooleanOptionalAction, default=True)
    p = sub.add_parser("render-animation")
    p.add_argument("input")
    p.add_argument("out_dir")
    p.add_argument("--frames", default="1,10,20")
    p.add_argument("--views", default="front,side,three_quarter")
    p.add_argument("--size", type=int, default=512)
    p.add_argument("--object", help="only render this mesh (name glob)")
    p.add_argument("--bones", action="store_true", help="overlay posed bones")
    args = ap.parse_args(argv if argv is not None else mt.script_args())

    if args.command == "extract":
        extract(args.input, args.output, args.object)
    elif args.command == "render-textured":
        render_textured(args.input, args.output, args.size)
    elif args.command == "texture-transfer":
        texture_transfer(
            args.high, args.low, args.output, args.resolution, args.normal
        )
    elif args.command == "render-animation":
        views = [view.strip() for view in args.views.split(",") if view.strip()]
        unknown = set(views) - set(ANIM_VIEWS)
        if unknown:
            ap.error(f"unknown views: {sorted(unknown)}")
        render_animation(
            args.input,
            args.out_dir,
            [int(frame) for frame in args.frames.split(",") if frame.strip()],
            views,
            args.size,
            args.object,
            args.bones,
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
