# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared helpers for the meshtools Blender scripts.

Every script is executed as:

    blender --background --factory-startup --python-exit-code 1 \
        --python <script>.py -- <args...>

so user arguments start after the ``--`` separator.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector  # noqa: F401  (kept for scripts importing us)


MESH_EXTS = {".glb", ".gltf", ".obj", ".fbx"}
MESHOPT_EXTENSIONS = ("EXT_meshopt_compression", "KHR_meshopt_compression")
_GLB_JSON_CHUNK_LIMIT = 64 * 1024 * 1024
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


def _json_uses_meshopt(doc: object) -> bool:
    if not isinstance(doc, dict):
        return False
    for key in ("extensionsUsed", "extensionsRequired"):
        values = doc.get(key)
        if isinstance(values, list) and any(value in MESHOPT_EXTENSIONS for value in values):
            return True
    views = doc.get("bufferViews")
    if isinstance(views, list):
        for view in views:
            extensions = view.get("extensions") if isinstance(view, dict) else None
            if isinstance(extensions, dict) and any(
                name in extensions for name in MESHOPT_EXTENSIONS
            ):
                return True
    return False


def uses_meshopt(path: str | Path) -> bool:
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix not in (".glb", ".gltf"):
        return False
    try:
        if suffix == ".glb":
            size = p.stat().st_size
            with p.open("rb") as handle:
                header = handle.read(12)
                if len(header) < 12 or header[:4] != b"glTF":
                    return False
                offset = 12
                while offset + 8 <= size:
                    handle.seek(offset)
                    chunk = handle.read(8)
                    if len(chunk) < 8:
                        return False
                    chunk_len, chunk_type = struct.unpack("<II", chunk)
                    offset += 8
                    if chunk_type == 0x4E4F534A:
                        if chunk_len <= 0 or chunk_len > _GLB_JSON_CHUNK_LIMIT:
                            return False
                        raw = handle.read(chunk_len)
                        if len(raw) < chunk_len:
                            return False
                        return _json_uses_meshopt(
                            json.loads(raw.decode("utf-8").rstrip("\x00 "))
                        )
                    offset += chunk_len
            return False
        return _json_uses_meshopt(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, UnicodeDecodeError, ValueError, struct.error):
        return False


def _meshopt_python() -> str:
    candidates: list[Path] = []
    override = os.environ.get("MESHTOOLS_PYTHON")
    if override:
        candidates.append(Path(override))
    root = os.environ.get("MESHTOOLS_ROOT")
    if root:
        candidates.append(Path(root) / "usr" / "python" / "bin" / "python3")
    script_dir = Path(__file__).resolve().parent
    for base in (script_dir.parent, script_dir.parents[1], script_dir.parents[2]):
        candidates.append(base / "python" / "bin" / "python3")
    for candidate in candidates:
        text = os.fspath(candidate)
        if os.path.isfile(text) and os.access(text, os.X_OK):
            return text
    raise MeshToolsError(
        "meshtools Python runtime with meshopt is missing; "
        "reinstall the meshtools runtime (`aigametools deps install meshtools --parts runtime`)"
    )


def decompress_meshopt(path: str | Path) -> Path:
    source = Path(path).resolve()
    helper = Path(__file__).resolve().with_name("decompress_glb.py")
    if not helper.is_file():
        raise MeshToolsError(f"meshopt helper not found: {helper}")
    python = _meshopt_python()
    try:
        handle, temp_name = tempfile.mkstemp(
            dir=source.parent, prefix=f".{source.stem}.meshopt-", suffix=".glb"
        )
        os.close(handle)
    except OSError:
        handle, temp_name = tempfile.mkstemp(
            prefix=f"{source.stem}.meshopt-", suffix=".glb"
        )
        os.close(handle)
    output = Path(temp_name)
    log(f"decompressing meshopt bufferViews in {source}")
    try:
        result = subprocess.run(
            [python, os.fspath(helper), os.fspath(source), os.fspath(output)],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        output.unlink(missing_ok=True)
        raise MeshToolsError(f"could not run meshopt helper: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        output.unlink(missing_ok=True)
        raise MeshToolsError(
            f"failed to decompress meshopt in {source}: "
            f"{detail or f'helper exited with code {result.returncode}'}"
        )
    if not output.is_file() or output.stat().st_size == 0:
        output.unlink(missing_ok=True)
        raise MeshToolsError(f"meshopt helper produced no output for {source}")
    return output


@contextlib.contextmanager
def importable_path(path: str | Path):
    p = Path(path)
    if p.suffix.lower() in (".glb", ".gltf") and uses_meshopt(p):
        temporary = decompress_meshopt(p)
        try:
            yield temporary
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
    else:
        yield p


def import_scene_gltf(path: str | Path) -> None:
    with importable_path(path) as source:
        bpy.ops.import_scene.gltf(filepath=str(source))


def import_mesh(path: str) -> None:
    p = Path(path)
    if not p.is_file():
        raise MeshToolsError(f"input not found: {path}")
    ext = p.suffix.lower()
    if ext not in MESH_EXTS:
        raise MeshToolsError(f"unsupported input format: {ext} (use .glb/.gltf/.obj/.fbx)")
    log(f"importing {path}")
    if ext in (".glb", ".gltf"):
        import_scene_gltf(p)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(p))
    else:
        bpy.ops.import_scene.fbx(filepath=str(p))
    if not mesh_objects():
        raise MeshToolsError(f"no mesh found in {path}")


def mesh_objects() -> list[bpy.types.Object]:
    return [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]


def filter_objects(
    objects: list[bpy.types.Object],
    include: str | None = None,
    exclude: str | None = None,
) -> list[bpy.types.Object]:
    """Keep objects matching the comma-separated name globs."""
    import fnmatch

    def matches(name: str, patterns: str | None) -> bool:
        if not patterns:
            return False
        return any(
            fnmatch.fnmatch(name, pattern.strip())
            for pattern in patterns.split(",")
            if pattern.strip()
        )

    selected = []
    for obj in objects:
        if include and not matches(obj.name, include):
            continue
        if exclude and matches(obj.name, exclude):
            continue
        selected.append(obj)
    return selected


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


def weld_objects(
    objects: list[bpy.types.Object] | None = None,
    threshold: float | None = None,
) -> float:
    """Merge the vertices that glTF splits on normal/UV seams.

    Returns the threshold used (0 when nothing was done).
    """
    objects = list(objects) if objects is not None else mesh_objects()
    if not objects:
        return 0.0
    if threshold is None:
        max_dim = max(object_max_dimension(obj) for obj in objects)
        threshold = max(max_dim * 1e-6, 1e-7)
    if threshold <= 0:
        return 0.0
    for obj in objects:
        activate(obj)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.remove_doubles(threshold=threshold)
        bpy.ops.mesh.normals_make_consistent(inside=False)
        bpy.ops.object.mode_set(mode="OBJECT")
    return threshold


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


def object_max_dimension(obj: bpy.types.Object) -> float:
    points = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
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
    max_hole_sides: int = 0,
    repair_mode: str = "none",
) -> dict | None:
    repair_before = None
    activate(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")

    if merge_distance > 0:
        bpy.ops.mesh.remove_doubles(threshold=merge_distance)
    if remove_degenerate:
        bpy.ops.mesh.dissolve_degenerate(threshold=max(merge_distance, 1e-6))
    if remove_loose:
        bpy.ops.mesh.delete_loose(use_verts=True, use_edges=True, use_faces=False)
    if repair_mode in ("split", "delete"):
        # Measure the welded mesh before repairing (the raw glTF index buffer
        # splits vertices, so its non-manifold count is meaningless).
        bpy.ops.object.mode_set(mode="OBJECT")
        measured = mesh_stats(obj)
        repair_before = {
            "non_manifold_edges": measured["non_manifold_edges"],
            "boundary_edges": measured["boundary_edges"],
        }
        bpy.ops.object.mode_set(mode="EDIT")
        # Non-manifold edges only: boundaries are handled by fill_holes.
        bpy.context.tool_settings.mesh_select_mode = (False, True, False)
        bpy.ops.mesh.select_all(action="DESELECT")
        bpy.ops.mesh.select_non_manifold(
            extend=False,
            use_wire=True,
            use_boundary=False,
            use_multi_face=True,
            use_non_contiguous=True,
            use_verts=True,
        )
        if repair_mode == "delete":
            bpy.ops.mesh.delete(type="FACE")
        else:
            bpy.ops.mesh.edge_split(type="EDGE")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.delete_loose(use_verts=True, use_edges=True, use_faces=False)
    if fill_holes:
        # fill_holes only acts on selected boundary edges.
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.fill_holes(sides=max(0, int(max_hole_sides)))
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
    return repair_before


def decimate_to_ratio(obj: bpy.types.Object, ratio: float, min_faces: int = 8) -> bool:
    """Decimate the base mesh, keeping the modifier stack (rig) untouched.

    The decimate modifier is inserted at the top of the stack and applied there,
    so an Armature modifier is never evaluated/baked into the result.
    Returns True when the object was decimated.
    """
    ratio = max(0.0001, min(1.0, float(ratio)))
    faces = len(obj.data.polygons)
    if faces <= min_faces:
        return False
    if ratio >= 0.9999:
        return False
    ratio = max(ratio, min_faces / float(faces))
    activate(obj)
    mod = obj.modifiers.new(name="meshtools_decimate", type="DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    try:
        bpy.ops.object.modifier_move_to_index(modifier=mod.name, index=0)
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except RuntimeError as exc:
        warn(f"decimate skipped on {obj.name}: {exc}")
        try:
            obj.modifiers.remove(mod)
        except Exception:
            pass
        return False
    return True


def normalize_weights(obj: bpy.types.Object, max_influences: int = 4) -> None:
    """Normalize and cap the bone influences (game engines usually allow 4)."""
    if not obj.vertex_groups:
        return
    activate(obj)
    try:
        bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    except RuntimeError as exc:
        warn(f"weight normalize skipped on {obj.name}: {exc}")
    try:
        bpy.ops.object.vertex_group_limit_total(limit=max(1, int(max_influences)))
    except RuntimeError as exc:
        warn(f"weight limit skipped on {obj.name}: {exc}")
    try:
        bpy.ops.object.vertex_group_normalize_all(lock_active=False)
    except RuntimeError:
        pass


def join_meshes(objects: list[bpy.types.Object] | None = None) -> bpy.types.Object | None:
    objects = list(objects) if objects is not None else mesh_objects()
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
    """Detach armatures from meshes (retopo/pre-remesh loses the rig by design)."""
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
    # The material datablock is shared between the source and the LOD copies:
    # duplicate it so a LOD normal map never leaks into LOD0 or another level.
    if obj.data.materials:
        for index, mat in enumerate(obj.data.materials):
            if mat is not None:
                obj.data.materials[index] = mat.copy()
    mat = obj.active_material
    if mat is None:
        mat = bpy.data.materials.new(f"{obj.name}_lod")
        obj.data.materials.append(mat)
    mat.name = f"{obj.name}_lod"
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf, output = _bsdf_and_output(tree.nodes)
    if bsdf is None:
        bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    if output is None:
        output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])
    for stale in list(tree.nodes):
        if stale.name in ("meshtools_normal_tex", "meshtools_normal_map"):
            tree.nodes.remove(stale)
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

        pair_dim = max(object_max_dimension(high), object_max_dimension(low), 1e-6)
        bake = scene.render.bake
        bake.use_selected_to_active = True
        bake.use_clear = True
        bake.cage_extrusion = pair_dim * 0.05
        bake.max_ray_distance = pair_dim * 0.10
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
        export_animation_mode="ACTIONS",
        export_anim_single_armature=True,
        export_optimize_animation_size=False,
        export_skins=True,
        export_morph=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_cameras=False,
        export_lights=False,
        export_extras=False,
    )
    try:
        bpy.ops.export_scene.gltf(**kwargs)
    except TypeError:
        for key in ("export_animation_mode", "export_anim_single_armature",
                    "export_optimize_animation_size", "export_extras",
                    "export_cameras", "export_lights", "export_tangents"):
            kwargs.pop(key, None)
        bpy.ops.export_scene.gltf(**kwargs)


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")


def glb_summary(path: Path) -> dict:
    """Read the JSON chunk of a GLB and summarize what was actually exported."""
    import struct

    try:
        data = Path(path).read_bytes()
    except OSError:
        return {"valid": False}
    if len(data) < 20 or data[:4] != b"glTF":
        return {"valid": False}
    total = struct.unpack_from("<I", data, 8)[0]
    offset = 12
    doc = None
    while offset + 8 <= min(len(data), total + 8):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk = data[offset:offset + chunk_len]
        offset += chunk_len
        if chunk_type == 0x4E4F534A:
            doc = json.loads(chunk.decode("utf-8").rstrip("\x00 "))
            break
    if not isinstance(doc, dict):
        return {"valid": False}
    materials = doc.get("materials") or []
    return {
        "valid": True,
        "meshes": len(doc.get("meshes") or []),
        "nodes": len(doc.get("nodes") or []),
        "materials": len(materials),
        "images": len(doc.get("images") or []),
        "animations": len(doc.get("animations") or []),
        "skins": len(doc.get("skins") or []),
        "has_normal_texture": any(bool(mat.get("normalTexture")) for mat in materials),
    }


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
