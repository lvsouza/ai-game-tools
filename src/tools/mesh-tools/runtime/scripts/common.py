# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared helpers for the meshtools Blender scripts.

Every script is executed as:

    blender --background --factory-startup --python-exit-code 1 \
        --python <script>.py -- <args...>

so user arguments start after the ``--`` separator.
"""
from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector  # noqa: F401  (kept for scripts importing us)


MESH_EXTS = {".glb", ".gltf", ".obj", ".fbx"}
LARGE_COMPONENT_LIMIT = 2_000_000


class MeshToolsError(RuntimeError):
    pass


def log(message: str) -> None:
    print(f"[meshtools] {message}", flush=True)


def report_progress(value: float, text: str = "") -> None:
    """Machine-readable progress line consumed by the aigametools server."""
    try:
        fraction = max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return
    print(f"[progress] {fraction:.3f} {text}".rstrip(), file=sys.stderr, flush=True)


def warn(message: str) -> None:
    print(f"[meshtools] WARNING: {message}", file=sys.stderr, flush=True)


def script_args() -> list[str]:
    argv = sys.argv
    if "--" in argv:
        return argv[argv.index("--") + 1:]
    return []


def reset_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    enable_gltf()


def enable_gltf() -> None:
    try:
        bpy.ops.preferences.addon_enable(module="io_scene_gltf2")
    except Exception:
        pass


def import_mesh(path: str) -> None:
    p = Path(path)
    if not p.is_file():
        raise MeshToolsError(f"input not found: {path}")
    ext = p.suffix.lower()
    if ext not in MESH_EXTS:
        raise MeshToolsError(f"unsupported input format: {ext} (use .glb/.gltf/.obj/.fbx)")
    log(f"importing {path}")
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(p))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(p))
    else:
        bpy.ops.import_scene.fbx(filepath=str(p))
    if not mesh_objects():
        raise MeshToolsError(f"no mesh found in {path}")


def mesh_objects() -> list[bpy.types.Object]:
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]


def armatures() -> list[bpy.types.Object]:
    return [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]


def has_rig() -> bool:
    if armatures():
        return True
    for obj in mesh_objects():
        for mod in obj.modifiers:
            if mod.type == "ARMATURE" and mod.object is not None:
                return True
    return False


def animations() -> int:
    try:
        return len(bpy.data.actions)
    except Exception:
        return 0


def activate(obj: bpy.types.Object) -> None:
    object_mode()
    bpy.ops.object.select_all(action="DESELECT")
    obj.hide_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def object_mode() -> None:
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def apply_transforms(objects: list[bpy.types.Object]) -> None:
    if not objects:
        return
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)


def scene_max_dimension() -> float:
    points: list[Vector] = []
    for obj in mesh_objects():
        for corner in obj.bound_box:
            points.append(obj.matrix_world @ Vector(corner))
    if not points:
        return 1.0
    min_v = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    max_v = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return max((max_v - min_v).length, 1e-6)


def total_faces() -> int:
    return sum(len(obj.data.polygons) for obj in mesh_objects())


def mesh_stats(obj: bpy.types.Object) -> dict:
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    boundary = 0
    excess = 0
    for edge in bm.edges:
        links = len(edge.link_faces)
        if links == 1:
            boundary += 1
        elif links > 2:
            excess += 1

    degenerate = sum(1 for face in bm.faces if face.calc_area() <= 1e-12)
    loose = sum(1 for vert in bm.verts if not vert.link_edges)
    components = _components(bm) if len(bm.faces) <= LARGE_COMPONENT_LIMIT else None

    stats = {
        "vertices": len(bm.verts),
        "edges": len(bm.edges),
        "faces": len(bm.faces),
        "triangles": sum(max(len(face.verts) - 2, 0) for face in bm.faces),
        "boundary_edges": boundary,
        "non_manifold_edges": excess,
        "degenerate_faces": degenerate,
        "loose_vertices": loose,
        "components": components,
        "watertight": bool(len(bm.faces) > 0 and boundary == 0 and excess == 0),
    }
    bm.free()
    return stats


def _components(bm: bmesh.types.BMesh) -> int:
    bm.faces.index_update()
    parent = list(range(len(bm.faces)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for edge in bm.edges:
        faces = edge.link_faces
        for i in range(1, len(faces)):
            union(faces[0].index, faces[i].index)
    return len({find(i) for i in range(len(bm.faces))})


def aggregate_stats(objects: list[bpy.types.Object] | None = None) -> dict:
    objects = list(objects) if objects is not None else mesh_objects()
    rows = [mesh_stats(obj) for obj in objects]
    keys = (
        "vertices", "edges", "faces", "triangles", "boundary_edges",
        "non_manifold_edges", "degenerate_faces", "loose_vertices",
    )
    total = {key: sum(row.get(key, 0) for row in rows) for key in keys}
    total["watertight"] = bool(rows and all(row.get("watertight") for row in rows))
    total["components"] = sum((row.get("components") or 0) for row in rows)
    total["objects"] = len(objects)
    total["bones"] = sum(len(arm.data.bones) for arm in armatures())
    total["animations"] = animations()
    total["materials"] = len({mat.name for obj in objects for mat in obj.data.materials if mat})
    return total


def cleanup_mesh(
    obj: bpy.types.Object,
    *,
    merge_distance: float,
    fill_holes: bool,
    remove_interior: bool,
    remove_degenerate: bool,
    remove_loose: bool,
    recalc_normals: bool,
) -> None:
    activate(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")

    if merge_distance > 0:
        bpy.ops.mesh.remove_doubles(threshold=merge_distance)
    if remove_degenerate:
        bpy.ops.mesh.dissolve_degenerate(threshold=max(merge_distance, 1e-6))
    if remove_loose:
        bpy.ops.mesh.delete_loose(use_verts=True, use_edges=True, use_faces=False)
    if fill_holes:
        bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.mesh.fill_holes(sides=0)
    if remove_interior:
        try:
            bpy.context.tool_settings.mesh_select_mode = (False, False, True)
            bpy.ops.mesh.select_all(action="DESELECT")
            bpy.ops.mesh.select_interior_faces()
            bpy.ops.mesh.delete(type="FACE")
        except Exception as exc:  # interior detection is best effort
            warn(f"select interior faces skipped on {obj.name}: {exc}")
    if recalc_normals:
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.normals_make_consistent(inside=False)

    bpy.ops.object.mode_set(mode="OBJECT")


def decimate_to_ratio(obj: bpy.types.Object, ratio: float) -> None:
    ratio = max(0.0001, min(1.0, float(ratio)))
    if ratio >= 0.9999:
        return
    activate(obj)
    mod = obj.modifiers.new(name="meshtools_decimate", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)


def join_meshes() -> bpy.types.Object | None:
    objects = mesh_objects()
    if not objects:
        return None
    if len(objects) == 1:
        return objects[0]
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    return objects[0]


def drop_rig() -> bool:
    """Detach armatures from meshes (solid mode loses the rig by design)."""
    dropped = False
    for obj in mesh_objects():
        for mod in list(obj.modifiers):
            if mod.type == "ARMATURE":
                obj.modifiers.remove(mod)
                dropped = True
        if obj.parent and obj.parent.type == "ARMATURE":
            world = obj.matrix_world.copy()
            obj.parent = None
            obj.matrix_world = world
            dropped = True
    for arm in armatures():
        bpy.data.objects.remove(arm, do_unlink=True)
        dropped = True
    return dropped


def voxel_remesh(obj: bpy.types.Object, voxel_size: float) -> None:
    activate(obj)
    mod = obj.modifiers.new(name="meshtools_voxel", type="REMESH")
    mod.mode = "VOXEL"
    mod.voxel_size = max(voxel_size, 1e-6)
    mod.use_smooth_shade = True
    bpy.ops.object.modifier_apply(modifier=mod.name)


def ensure_uv(obj: bpy.types.Object) -> None:
    if obj.data.uv_layers:
        return
    activate(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.02)
    bpy.ops.object.mode_set(mode="OBJECT")


def _bsdf_and_output(nodes):
    bsdf = next((node for node in nodes if node.type == "BSDF_PRINCIPLED"), None)
    output = next((node for node in nodes if node.type == "OUTPUT_MATERIAL"), None)
    return bsdf, output


def ensure_normal_material(obj: bpy.types.Object, image: bpy.types.Image):
    mat = obj.active_material
    if mat is None:
        mat = bpy.data.materials.new(f"{obj.name}_lod")
        obj.data.materials.append(mat)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf, output = _bsdf_and_output(tree.nodes)
    if bsdf is None:
        bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    if output is None:
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tex.name = "meshtools_normal_tex"
    normal = tree.nodes.new("ShaderNodeNormalMap")
    normal.name = "meshtools_normal_map"
    tree.links.new(tex.outputs["Color"], normal.inputs["Color"])
    tree.links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    tree.nodes.active = tex
    tex.select = True
    return tex


def bake_normal_pair(
    high: bpy.types.Object,
    low: bpy.types.Object,
    *,
    resolution: int,
    max_dim: float,
    image_path: Path,
) -> bool:
    pose_state: dict[bpy.types.Object, str] = {}
    try:
        # Bake against the bind/rest pose so animations do not leak into the map.
        for mod in high.modifiers:
            if mod.type == "ARMATURE" and mod.object is not None:
                pose_state[mod.object] = mod.object.data.pose_position
                mod.object.data.pose_position = "REST"
        ensure_uv(low)
        scene = bpy.context.scene
        scene.render.engine = "CYCLES"
        try:
            scene.cycles.device = "CPU"
        except Exception:
            pass
        scene.cycles.samples = 16
        scene.cycles.use_denoising = False

        image = bpy.data.images.new(f"{low.name}_normal", resolution, resolution, alpha=False)
        ensure_normal_material(low, image)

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

        log(f"baking normal map {high.name} -> {low.name} ({resolution}px)")
        bpy.ops.object.bake(type="NORMAL", normal_space="TANGENT")

        image.filepath_raw = str(image_path)
        image.file_format = "PNG"
        image.save()
        try:
            image.pack()
        except Exception:
            pass
        return True
    except Exception as exc:
        warn(f"normal bake failed for {low.name}: {exc}")
        return False
    finally:
        for arm, position in pose_state.items():
            try:
                arm.data.pose_position = position
            except Exception:
                pass


def select_for_export(objects: list[bpy.types.Object]) -> list[bpy.types.Object]:
    """Select meshes plus their armatures/parents so skins and clips are exported."""
    bpy.ops.object.select_all(action="DESELECT")
    extra: set[bpy.types.Object] = set()
    for obj in objects:
        obj.hide_set(False)
        obj.select_set(True)
        for mod in obj.modifiers:
            if mod.type == "ARMATURE" and mod.object is not None:
                extra.add(mod.object)
        parent = obj.parent
        while parent is not None:
            extra.add(parent)
            parent = parent.parent
    for obj in extra:
        obj.hide_set(False)
        obj.select_set(True)
    if objects:
        bpy.context.view_layer.objects.active = objects[0]
    return objects + sorted(extra, key=lambda item: item.name)


def export_glb(
    path: Path,
    *,
    objects: list[bpy.types.Object] | None = None,
    animations: bool = True,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    selected = select_for_export(objects) if objects is not None else None
    log(f"exporting {path}")
    kwargs = dict(
        filepath=str(path),
        export_format="GLB",
        use_selection=bool(selected),
        export_apply=True,
        export_yup=True,
        export_animations=bool(animations),
        export_skins=True,
        export_morph=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
    )
    bpy.ops.export_scene.gltf(**kwargs)


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")


def resolve_output_dir(job: str | None, out_dir: str | None, output: str | None) -> Path:
    if job:
        return Path(job)
    if out_dir:
        return Path(out_dir)
    if output:
        return Path(output).resolve().parent
    raise MeshToolsError("missing output: use -o FILE, --job DIR or --out-dir DIR")


def output_stem(output: str | None, source: str) -> str:
    stem = Path(output).stem if output else Path(source).stem
    for suffix in ("_lod0", "-lod0", ".lod0"):
        if stem.endswith(suffix):
            stem = stem[: -len(suffix)]
            break
    return stem
