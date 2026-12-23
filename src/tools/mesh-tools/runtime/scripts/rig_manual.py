#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Manual rig with Mesh2Motion skeleton presets, automatic skinning and weight painting.

CLI is headless via Blender. It consumes the same `rig-layout.json` exported by
the UI rig manual workspace. See docs/rig-manual-cli.md for the full guide.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as mt  # noqa: E402
import animation as anim  # noqa: E402

try:
    import numpy as np  # type: ignore
except Exception:  # pragma: no cover
    np = None  # type: ignore

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_RUNTIME = 4

EXTREMITY_KEYWORDS = (
    "hand", "foot", "feet", "toe", "ball", "thumb", "index", "middle", "ring",
    "pinky", "finger", "teeth", "eye", "tongue", "wing", "feather", "leaf",
    "ear", "horn",
)
LIMB_KEYWORDS = (
    "arm", "upperarm", "lowerarm", "forearm", "elbow", "wrist", "nose",
    "shoulder", "clavicle", "ankle", "fin", "head", "chin", "jaw", "mouth",
    "thigh", "calf", "shin", "knee", "leg", "upleg", "lowleg", "neck", "humerus",
)
TORSO_KEYWORDS = (
    "spine", "chest", "hips", "pelvis", "torso", "abdomen", "body", "tail",
    "stomach", "collar", "scapula", "ribcage",
)


def log(message: str) -> None:
    print(f"[rig-manual] {message}", file=sys.stderr, flush=True)


def presets_dirs(explicit: str | None) -> list[Path]:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))
    env = os.environ.get("MESHTOOLS_RIG_PRESETS_DIR") or os.environ.get("AIGAMETOOLS_RIG_PRESETS_DIR")
    if env:
        candidates.append(Path(env))
    payload = Path(__file__).resolve().parent.parent
    candidates.extend([payload / "rig-presets", payload.parent / "rig-presets"])
    # source checkout fallback
    try:
        root = Path(__file__).resolve().parents[5]
        candidates.append(root / "src" / "ui" / "web" / "public" / "rig-presets")
    except Exception:
        pass
    if os.environ.get("AIGAMETOOLS_HOME"):
        home = Path(os.environ["AIGAMETOOLS_HOME"])
        candidates.append(home / "ui" / "dist" / "rig-presets")
    return candidates


def find_presets_dir(explicit: str | None = None) -> Path:
    for path in presets_dirs(explicit):
        if (path / "catalog.json").is_file():
            return path
    raise mt.MeshToolsError(
        "rig presets not found; run build/vendor-mesh2motion-rig-presets.py or pass --preset-dir"
    )


def load_presets(explicit: str | None = None) -> tuple[Path, dict]:
    base = find_presets_dir(explicit)
    return base, json.loads((base / "catalog.json").read_text(encoding="utf-8"))


def y_up_to_blender(point) -> Vector:
    x, y, z = float(point[0]), float(point[1]), float(point[2])
    return Vector((x, -z, y))


def blender_to_y_up(point) -> list[float]:
    x, y, z = float(point.x), float(point.y), float(point.z)
    return [x, z, -y]


def is_leaf_bone(bone) -> bool:
    children = [child for child in bone.children if child.__class__.__name__ == "Bone" or getattr(child, "type", None) == "BONE"]
    if children:
        return False
    name = bone.name.lower()
    return "leaf" in name or "tip" in name


def primary_child(bone):
    children = [child for child in bone.children]
    for child in children:
        if is_leaf_bone(child):
            return child
    return children[0] if children else None


def classify_bone(name: str, is_root: bool) -> str:
    lower = name.lower()
    if any(token in lower for token in EXTREMITY_KEYWORDS):
        return "extremity"
    if any(token in lower for token in LIMB_KEYWORDS):
        return "limb"
    if any(token in lower for token in TORSO_KEYWORDS):
        return "torso"
    if is_root:
        return "root"
    return "other"


def apply_hand_variant(armature, variant: str) -> None:
    if variant == "all-fingers":
        return
    mt.activate(armature)
    bpy.ops.object.mode_set(mode="EDIT")
    ebones = armature.data.edit_bones
    to_remove = []
    for bone in list(ebones):
        name = bone.name.lower()
        if not any(token in name for token in ("hand", "finger", "thumb", "index", "middle", "ring", "pinky")):
            continue
        is_finger = any(token in name for token in ("thumb", "index", "middle", "ring", "pinky", "finger"))
        is_tip = any(token in name for token in ("leaf", "tip", "end"))
        if variant == "simplified-hand":
            if is_tip or "_02" in name or "_03" in name or "_04" in name:
                to_remove.append(bone)
        elif variant == "thumb-and-index":
            if is_finger and "thumb" not in name and "index" not in name:
                to_remove.append(bone)
        elif variant == "single-bone":
            if is_finger and "middle" not in name:
                to_remove.append(bone)
            elif is_tip:
                to_remove.append(bone)
    for bone in to_remove:
        try:
            ebones.remove(bone)
        except Exception:
            pass
    bpy.ops.object.mode_set(mode="OBJECT")


def mesh_bounds():
    min_v = Vector((math.inf, math.inf, math.inf))
    max_v = Vector((-math.inf, -math.inf, -math.inf))
    for obj in mt.mesh_objects():
        mat = obj.matrix_world
        for vertex in obj.data.vertices:
            p = mat @ vertex.co
            min_v.x = min(min_v.x, p.x); min_v.y = min(min_v.y, p.y); min_v.z = min(min_v.z, p.z)
            max_v.x = max(max_v.x, p.x); max_v.y = max(max_v.y, p.y); max_v.z = max(max_v.z, p.z)
    return min_v, max_v


def armature_bounds(armature):
    min_v = Vector((math.inf, math.inf, math.inf))
    max_v = Vector((-math.inf, -math.inf, -math.inf))
    mat = armature.matrix_world
    for bone in armature.data.bones:
        for p_local in (bone.head_local, bone.tail_local):
            p = mat @ p_local
            min_v.x = min(min_v.x, p.x); min_v.y = min(min_v.y, p.y); min_v.z = min(min_v.z, p.z)
            max_v.x = max(max_v.x, p.x); max_v.y = max(max_v.y, p.y); max_v.z = max(max_v.z, p.z)
    return min_v, max_v


def apply_armature_transforms(armature) -> None:
    mt.activate(armature)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.context.view_layer.update()


def auto_fit(armature) -> float:
    mm, mx = mesh_bounds()
    sm, sx = armature_bounds(armature)
    model_h = max(mx.z - mm.z, 1e-4)
    skel_h = max(sx.z - sm.z, 1e-4)
    scale = max(0.01, min(100.0, model_h / skel_h))
    armature.scale = (scale, scale, scale)
    bpy.context.view_layer.update()
    sm, sx = armature_bounds(armature)
    model_center = (mm + mx) * 0.5
    skel_center = (sm + sx) * 0.5
    armature.location.x += model_center.x - skel_center.x
    armature.location.y += model_center.y - skel_center.y
    armature.location.z += mm.z - sm.z
    bpy.context.view_layer.update()
    apply_armature_transforms(armature)
    return scale


def apply_layout_bones(armature, layout: dict) -> None:
    skeleton = layout.get("skeleton") or {}
    bones_layout = skeleton.get("bones") or {}
    if not bones_layout:
        return
    apply_armature_transforms(armature)
    mt.activate(armature)
    bpy.ops.object.mode_set(mode="EDIT")
    ebones = armature.data.edit_bones
    updates = {}
    for name, data in bones_layout.items():
        head = data.get("head") if isinstance(data, dict) else None
        if not head or len(head) < 3:
            continue
        updates[name] = y_up_to_blender(head)
    # pass 1: move heads while preserving the vector to the tail
    for name, world_head in updates.items():
        bone = ebones.get(name)
        if bone is None:
            continue
        new_head = world_head
        delta = new_head - bone.head
        bone.head = new_head
        bone.tail = bone.tail + delta
    # pass 2: align the parent tail to the child head when it exists
    for name, world_head in updates.items():
        bone = ebones.get(name)
        if bone is None:
            continue
        child = next((b for b in bone.children if b.name in updates), None)
        if child is not None:
            bone.tail = updates[child.name]
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()


def bones_master(armature):
    result = []
    for bone in armature.data.bones:
        head = armature.matrix_world @ bone.head_local
        child = primary_child(bone)
        if child is not None:
            midpoint = (head + (armature.matrix_world @ child.head_local)) * 0.5
        else:
            midpoint = head.copy()
        parent_is_bone = bone.parent is not None
        result.append({
            "bone": bone,
            "name": bone.name,
            "head": head,
            "midpoint": midpoint,
            "leaf": is_leaf_bone(bone),
            "root": not parent_is_bone,
            "category": classify_bone(bone.name, not parent_is_bone),
            "parent": bone.parent.name if bone.parent else None,
        })
    return result


def build_adjacency(obj) -> list[set[int]]:
    count = len(obj.data.vertices)
    adjacency = [set() for _ in range(count)]
    for poly in obj.data.polygons:
        verts = list(poly.vertices)
        for i in range(len(verts)):
            a = verts[i]
            b = verts[(i + 1) % len(verts)]
            if a != b:
                adjacency[a].add(b)
                adjacency[b].add(a)
    return adjacency


def normalize_weights(weights: dict[str, float], valid_names: set[str]) -> dict[str, float]:
    filtered = {name: value for name, value in weights.items() if name in valid_names and value > 1e-6}
    if not filtered:
        return {}
    items = sorted(filtered.items(), key=lambda item: item[1], reverse=True)[:4]
    total = sum(value for _, value in items)
    if total <= 1e-8:
        return {}
    return {name: value / total for name, value in items}


def solve_weights(armature, skeleton_type: str, head_plane: float) -> list[dict[int, dict[str, float]]]:
    bones = bones_master(armature)
    valid_names = {b["name"] for b in bones}
    meshes = mt.mesh_objects()
    result: list[dict[int, dict[str, float]]] = []
    for obj in meshes:
        mat = obj.matrix_world
        count = len(obj.data.vertices)
        positions = [mat @ v.co for v in obj.data.vertices]
        active = [b for b in bones if not b["root"] and not b["leaf"]]
        if not active:
            raise mt.MeshToolsError("no usable bone for skinning")
        if np is not None and count > 0:
            verts = np.array([[p.x, p.y, p.z] for p in positions], dtype=float)
            mids = np.array([[b["midpoint"].x, b["midpoint"].y, b["midpoint"].z] for b in active], dtype=float)
            dist = np.linalg.norm(verts[:, None, :] - mids[None, :, :], axis=2)
            # Mesh2Motion heuristic for humans: the pelvis should not capture legs below it
            if skeleton_type == "human":
                for bi, bone in enumerate(active):
                    if "hips" in bone["name"].lower() or "pelvis" in bone["name"].lower():
                        hip_z = bone["head"].z
                        dist[verts[:, 2] < hip_z - 0.02, bi] = 1e9
            nearest = dist.argmin(axis=1)
            primary = [active[int(i)]["name"] for i in nearest]
        else:
            primary = []
            for p in positions:
                best_idx = 0
                best_dist = 1e30
                for bi, bone in enumerate(active):
                    if skeleton_type == "human" and ("hips" in bone["name"].lower() or "pelvis" in bone["name"].lower()) and p.z < bone["head"].z - 0.02:
                        continue
                    d = (p - bone["midpoint"]).length
                    if d < best_dist:
                        best_dist = d
                        best_idx = bi
                primary.append(active[best_idx]["name"])
        weights: list[dict[str, float]] = [{name: 1.0} for name in primary]
        adjacency = build_adjacency(obj)
        cat_by_name = {b["name"]: b["category"] for b in bones}
        parent_by_name = {b["name"]: b["parent"] for b in bones}
        # Boundary smoothing (torso/standard 50/50; limb only on the child side; rigid extremity)
        blended: list[tuple[int, int, str, str, str]] = []
        seen = set()
        for i in range(count):
            for j in adjacency[i]:
                if i >= j or primary[i] == primary[j]:
                    continue
                key = (i, j)
                if key in seen:
                    continue
                seen.add(key)
                a, b = primary[i], primary[j]
                ca, cb = cat_by_name.get(a, "other"), cat_by_name.get(b, "other")
                if ca == "extremity" and cb == "extremity":
                    continue
                if ca == "limb" or cb == "limb":
                    if parent_by_name.get(b) == a:
                        weights[j] = {b: 0.5, a: 0.5}
                    elif parent_by_name.get(a) == b:
                        weights[i] = {a: 0.5, b: 0.5}
                    else:
                        weights[i] = {a: 0.5, b: 0.5}
                        weights[j] = {b: 0.5, a: 0.5}
                else:
                    weights[i] = {a: 0.5, b: 0.5}
                    weights[j] = {b: 0.5, a: 0.5}
        for i in range(count):
            weights[i] = normalize_weights(weights[i], valid_names)
        result.append({i: weights[i] for i in range(count)})
    return result


def renormalize_vertex(current: dict[str, float], bone_name: str, target: float, parent_map: dict[str, str | None], valid: set[str]) -> dict[str, float]:
    target = max(0.0, min(1.0, target))
    if target >= 1 - 1e-6:
        return {bone_name: 1.0}
    others = [(name, value) for name, value in current.items() if name != bone_name and value > 0]
    other_sum = sum(value for _, value in others)
    if other_sum <= 1e-8:
        fallback = parent_map.get(bone_name)
        if fallback and fallback != "root" and fallback in valid:
            others.append((fallback, 1.0))
            other_sum = 1.0
        elif target <= 1e-6:
            return {}
    out: dict[str, float] = {}
    if target > 1e-6:
        out[bone_name] = target
    remaining = 1.0 - target
    if other_sum > 0:
        for name, value in others:
            out[name] = (value / other_sum) * remaining
    return normalize_weights(out, valid)


def apply_overrides(
    weights_by_mesh: list[dict[int, dict[str, float]]],
    overrides: dict,
    meshes: list,
    valid_names: set[str],
) -> int:
    changed = 0
    if not isinstance(overrides, dict):
        return 0
    for mesh_key, vertices in overrides.items():
        try:
            mesh_index = int(mesh_key)
        except Exception:
            continue
        if mesh_index < 0 or mesh_index >= len(weights_by_mesh):
            log(f"warning: override for geometry {mesh_key} ignored (out of range)")
            continue
        if not isinstance(vertices, dict):
            continue
        mesh_weights = weights_by_mesh[mesh_index]
        for vertex_key, influences in vertices.items():
            try:
                vertex_index = int(vertex_key)
            except Exception:
                continue
            if vertex_index not in mesh_weights or not isinstance(influences, list):
                continue
            incoming = {}
            for item in influences:
                if isinstance(item, dict) and item.get("bone"):
                    incoming[str(item["bone"])] = float(item.get("weight") or 0)
            mesh_weights[vertex_index] = normalize_weights(incoming, valid_names)
            changed += 1
    return changed


def apply_paint_script(
    weights_by_mesh: list[dict[int, dict[str, float]]],
    script: dict,
    meshes: list,
    armature,
) -> int:
    operations = script.get("operations") if isinstance(script, dict) else None
    if not isinstance(operations, list):
        return 0
    bones = bones_master(armature)
    valid = {b["name"] for b in bones}
    parent_map = {b["name"]: b["parent"] for b in bones}
    changed = 0
    for op in operations:
        if not isinstance(op, dict):
            continue
        mode = str(op.get("mode") or "add").lower()
        bone = str(op.get("bone") or "")
        strength = max(0.0, min(1.0, float(op.get("strength") if op.get("strength") is not None else 0.5)))
        mesh_filter = op.get("mesh")
        for mesh_index, obj in enumerate(meshes):
            if mesh_filter is not None and int(mesh_filter) != mesh_index:
                continue
            weights = weights_by_mesh[mesh_index]
            mat = obj.matrix_world
            targets: dict[int, float] = {}
            if isinstance(op.get("vertices"), list):
                for item in op["vertices"]:
                    if isinstance(item, int):
                        targets[item] = 1.0
                    elif isinstance(item, dict) and item.get("index") is not None:
                        targets[int(item["index"])] = float(item.get("falloff") if item.get("falloff") is not None else 1.0)
            elif op.get("center") and op.get("radius"):
                center = y_up_to_blender(op["center"])
                radius = max(float(op["radius"]), 1e-6)
                for vi, v in enumerate(obj.data.vertices):
                    p = mat @ v.co
                    dist = (p - center).length
                    if dist <= radius:
                        t = 1.0 - dist / radius
                        targets[vi] = t * t * (3 - 2 * t)
            if not targets:
                continue
            if mode == "smooth":
                adjacency = build_adjacency(obj)
                snapshot = {vi: dict(weights.get(vi, {})) for vi in targets}
                for vi, falloff in targets.items():
                    neighbors = adjacency[vi] if vi < len(adjacency) else []
                    if not neighbors:
                        continue
                    average: dict[str, float] = {}
                    for nb in neighbors:
                        for name, value in weights.get(nb, {}).items():
                            average[name] = average.get(name, 0.0) + value
                    if not average:
                        continue
                    for name in list(average):
                        average[name] /= len(neighbors)
                    amount = strength * falloff
                    blended: dict[str, float] = {}
                    for name, value in snapshot.get(vi, {}).items():
                        blended[name] = value * (1 - amount)
                    for name, value in average.items():
                        blended[name] = blended.get(name, 0.0) + value * amount
                    weights[vi] = normalize_weights(blended, valid)
                    changed += 1
                continue
            if not bone or bone not in valid:
                continue
            for vi, falloff in targets.items():
                if vi not in weights:
                    continue
                amount = max(0.0, min(1.0, strength * falloff))
                current = weights.get(vi, {})
                current_weight = current.get(bone, 0.0)
                if mode == "subtract":
                    target = current_weight * (1.0 - amount)
                else:
                    target = current_weight + (1.0 - current_weight) * amount
                weights[vi] = renormalize_vertex(current, bone, target, parent_map, valid)
                changed += 1
    return changed


def assign_skin(armature, weights_by_mesh: list[dict[int, dict[str, float]]]) -> None:
    meshes = mt.mesh_objects()
    for mesh_index, obj in enumerate(meshes):
        weights = weights_by_mesh[mesh_index]
        # limpa grupos antigos
        for group in list(obj.vertex_groups):
            obj.vertex_groups.remove(group)
        groups: dict[str, object] = {}
        for vi, influences in weights.items():
            for bone_name, weight in influences.items():
                if weight <= 1e-6:
                    continue
                group = groups.get(bone_name)
                if group is None:
                    group = obj.vertex_groups.new(name=bone_name)
                    groups[bone_name] = group
                group.add([vi], weight, "REPLACE")
        for mod in list(obj.modifiers):
            if mod.type == "ARMATURE":
                obj.modifiers.remove(mod)
        mod = obj.modifiers.new(name="Armature", type="ARMATURE")
        mod.object = armature
        obj.parent = armature
        obj.matrix_parent_inverse = armature.matrix_world.inverted()


def import_clips(armature, preset_id: str, clip_spec: str | None, catalog_dir: str | None, layout: dict, position_bone: str | None = None) -> list[bpy.types.Action]:
    if clip_spec is None:
        clips = layout.get("clips") if isinstance(layout, dict) else None
        if not clips:
            return []
        wanted = [str(item) for item in clips]
    else:
        spec = clip_spec.strip()
        if not spec or spec == "none":
            return []
        base_dir = anim.find_catalog(catalog_dir)
        catalog = anim.load_catalog(str(base_dir))
        if spec == "all":
            wanted = [clip["id"] for clip in catalog.get("clips", []) if clip.get("rig") == preset_id]
        else:
            wanted = [part.strip() for part in spec.split(",") if part.strip()]
    base_dir = anim.find_catalog(catalog_dir)
    catalog = anim.load_catalog(str(base_dir))
    target = anim.target_rig(armature)
    created_actions: list[bpy.types.Action] = []
    used_names = {action.name for action in bpy.data.actions}
    for clip_id in wanted:
        clip = anim.catalog_clip(catalog, clip_id)
        source_path = base_dir / clip["file"]
        anim.ensure_uncompressed(str(source_path))
        source_actions_before = set(bpy.data.actions)
        source_imported = anim.import_any(str(source_path))
        source_new_actions = [action for action in bpy.data.actions if action not in source_actions_before]
        source_em = anim.source_objects(source_imported)
        source_arm = next((obj for obj in source_imported if obj.type == "ARMATURE"), None)
        if source_arm:
            source = anim.source_armature_rig(source_arm)
        else:
            source = anim.source_empty_rig(source_em, clip.get("name") or clip_id)
        actions = source_new_actions or anim.action_list(source_em, source_arm)
        if not actions:
            log(f"warning: clip without actions: {clip_id}")
            continue
        mapping = anim.auto_map(list(source.bones), list(target.bones))
        if not mapping:
            mapping = anim.map_position(source, target)
        source_root = source.root()
        target_root = target.root()
        if target_root and source_root and mapping.get(source_root) != target_root:
            mapping = {src: dst for src, dst in mapping.items() if dst != target_root}
            if source_root:
                mapping[source_root] = target_root
        for index, action in enumerate(actions):
            original_name = action.name or f"{clip.get('name') or clip_id}-{index + 1}"
            name = original_name
            if name in used_names:
                name = f"{name}-{index + 1}"
            try:
                action.name = f"__rig_src__{index}_{original_name}"
            except Exception:
                pass
            created, _keys = anim.create_action(
                armature, source, target, mapping, action,
                source_em, source_arm, "retarget", True, name,
                track_position_bone=True, position_bone_name=position_bone,
            )
            try:
                created.use_fake_user = True
            except Exception:
                pass
            created_actions.append(created)
            used_names.add(created.name)
            log(f"clipe importado: {clip_id} -> {created.name}")
        for obj in source_imported:
            try:
                bpy.data.objects.remove(obj, do_unlink=True)
            except Exception:
                pass
        try:
            for action in source_new_actions:
                bpy.data.actions.remove(action)
        except Exception:
            pass
    return created_actions

def export_rig(output: Path, armature, actions: list[bpy.types.Action]) -> None:
    if actions:
        armature.animation_data_create()
        for action in actions:
            try:
                armature.animation_data.action = action
            except Exception:
                pass
        armature.animation_data.action = actions[0]
    meshes = [obj for obj in mt.mesh_objects() if obj.find_armature() == armature] or mt.mesh_objects()
    bpy.ops.object.select_all(action="DESELECT")
    armature.hide_set(False)
    armature.select_set(True)
    for obj in meshes:
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = armature
    output.parent.mkdir(parents=True, exist_ok=True)
    kwargs = dict(
        filepath=str(output),
        export_format="GLB",
        use_selection=True,
        export_animations=bool(actions),
        export_animation_mode="ACTIONS",
        export_skins=True,
        export_materials="EXPORT",
        export_texcoords=True,
        export_normals=True,
        export_yup=True,
        export_apply=False,
    )
    try:
        bpy.ops.export_scene.gltf(**kwargs)
    except TypeError:
        kwargs.pop("export_animation_mode", None)
        bpy.ops.export_scene.gltf(**kwargs)


def list_presets(args) -> int:
    base, catalog = load_presets(args.preset_dir)
    rigs = catalog.get("rigs", [])
    if args.json:
        print(json.dumps({"presets_dir": str(base), "rigs": rigs}, indent=1, ensure_ascii=False))
    else:
        print(f"presets: {base} ({len(rigs)})")
        for rig in rigs:
            hands = ",".join(rig.get("hand_variants") or []) or "-"
            print(f"  {rig['id']:10s} | {rig.get('label',''):18s} | {rig.get('kind',''):10s} | hands: {hands}")
    return 0


def create_command(args) -> int:
    preset_dir, catalog = load_presets(args.preset_dir)
    rigs = {rig["id"]: rig for rig in catalog.get("rigs", [])}
    layout: dict = {}
    if args.layout:
        layout_path = Path(args.layout)
        if not layout_path.is_file():
            raise mt.MeshToolsError(f"layout not found: {args.layout}")
        layout = json.loads(layout_path.read_text(encoding="utf-8"))
    preset_id = args.preset or layout.get("preset")
    if not preset_id:
        raise mt.MeshToolsError("provide --preset (or use --layout with a preset)")
    if preset_id not in rigs:
        raise mt.MeshToolsError(f"unknown preset: {preset_id} (use list-presets)")
    rig = rigs[preset_id]
    hand = args.hand or layout.get("hand_variant") or "all-fingers"
    if args.scale is not None:
        scale_arg = str(args.scale)
    else:
        scale_arg = "auto"
    mt.reset_scene()
    mt.report_progress(0.1, "importing mesh")
    mt.import_mesh(args.model)
    meshes = mt.mesh_objects()
    mt.activate(meshes[0])
    for obj in meshes:
        obj.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.context.view_layer.update()

    before_objects = set(bpy.data.objects)
    skeleton_path = preset_dir / preset_id / "skeleton.glb"
    if not skeleton_path.is_file():
        raise mt.MeshToolsError(f"skeleton.glb missing for preset {preset_id}: {skeleton_path}")
    bpy.ops.import_scene.gltf(filepath=str(skeleton_path))
    imported = [obj for obj in bpy.data.objects if obj not in before_objects]
    armatures = [obj for obj in imported if obj.type == "ARMATURE"]
    if not armatures:
        armatures = mt.armatures()
    if not armatures:
        raise mt.MeshToolsError("preset has no armature")
    armature = armatures[0]
    apply_hand_variant(armature, hand)

    if layout.get("skeleton", {}).get("bones"):
        apply_layout_bones(armature, layout)
        applied_scale = float(layout.get("skeleton", {}).get("scale") or 1.0)
    elif scale_arg == "auto":
        applied_scale = auto_fit(armature)
    else:
        applied_scale = float(scale_arg)
        for bone in armature.data.bones:
            pass
        armature.scale = (applied_scale, applied_scale, applied_scale)
        bpy.context.view_layer.update()
        apply_armature_transforms(armature)
        auto_fit_center_only(armature)

    if args.skeleton_offset:
        parts = [float(x) for x in args.skeleton_offset.split(",")]
        if len(parts) == 3:
            offset = y_up_to_blender(parts)
            armature.location += offset
            bpy.context.view_layer.update()
    if args.skeleton_rotation:
        parts = [float(x) for x in args.skeleton_rotation.split(",")]
        if len(parts) == 3:
            armature.rotation_euler.x += math.radians(parts[0])
            armature.rotation_euler.y += math.radians(parts[1])
            armature.rotation_euler.z += math.radians(parts[2])
            bpy.context.view_layer.update()
    if args.bone_pos:
        mt.activate(armature)
        bpy.ops.object.mode_set(mode="EDIT")
        for spec in args.bone_pos:
            if "=" not in spec:
                continue
            name, coords = spec.split("=", 1)
            parts = [float(x) for x in coords.split(",")]
            if len(parts) != 3:
                continue
            bone = armature.data.edit_bones.get(name.strip())
            if bone is None:
                continue
            world = y_up_to_blender(parts)
            local = armature.matrix_world.inverted() @ world
            delta = local - bone.head
            bone.head = local
            bone.tail = bone.tail + delta
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.update()
    if args.bone_rot:
        mt.activate(armature)
        bpy.ops.object.mode_set(mode="POSE")
        for spec in args.bone_rot:
            if "=" not in spec:
                continue
            name, coords = spec.split("=", 1)
            parts = [float(x) for x in coords.split(",")]
            if len(parts) != 3:
                continue
            pbone = armature.pose.bones.get(name.strip())
            if pbone is None:
                continue
            pbone.rotation_mode = "XYZ"
            pbone.rotation_euler.x += math.radians(parts[0])
            pbone.rotation_euler.y += math.radians(parts[1])
            pbone.rotation_euler.z += math.radians(parts[2])
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.update()

    if args.bone_quat:
        mt.activate(armature)
        bpy.ops.object.mode_set(mode="POSE")
        for spec in args.bone_quat:
            if "=" not in spec:
                continue
            name, coords = spec.split("=", 1)
            parts = [float(x) for x in coords.split(",")]
            if len(parts) != 4:
                continue
            pbone = armature.pose.bones.get(name.strip())
            if pbone is None:
                continue
            pbone.rotation_mode = "QUATERNION"
            pbone.rotation_quaternion = (parts[0], parts[1], parts[2], parts[3])
        bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.update()

    # skinning
    skin_cfg = layout.get("skinning") if isinstance(layout.get("skinning"), dict) else {}
    head_correction = bool(args.head_correction or skin_cfg.get("head_correction"))
    head_plane = float(args.head_plane if args.head_plane is not None else skin_cfg.get("head_plane_height") or 1.4)
    if args.auto_weights is False:
        weights_by_mesh = [
            {vi: {} for vi in range(len(obj.data.vertices))} for obj in meshes
        ]
    else:
        weights_by_mesh = solve_weights(armature, preset_id, head_plane)
    # head correction for humans: reassign vertices above the arm-bone plane to the head
    if args.auto_weights is not False and head_correction and preset_id == "human":
        bones = bones_master(armature)
        head_bone = next((b for b in bones if b["name"].lower() == "head"), None)
        if head_bone:
            arm_names = {b["name"] for b in bones if any(k in b["name"].lower() for k in ("arm", "shoulder", "hand", "finger", "thumb", "index", "middle", "ring", "pinky"))}
            # plane in Y-up coordinates; Blender z = y_up
            plane_z = head_plane
            for mesh_index, obj in enumerate(meshes):
                mat = obj.matrix_world
                for vi, vertex in enumerate(obj.data.vertices):
                    p = mat @ vertex.co
                    if p.z <= plane_z:
                        continue
                    w = weights_by_mesh[mesh_index].get(vi, {})
                    if not w:
                        continue
                    changed = {k: v for k, v in w.items() if k not in arm_names}
                    if sum(changed.values()) < 0.5:
                        weights_by_mesh[mesh_index][vi] = {head_bone["name"]: 1.0}
    overrides = layout.get("weight_overrides") if isinstance(layout.get("weight_overrides"), dict) else {}
    if args.weights:
        weights_path = Path(args.weights)
        if not weights_path.is_file():
            raise mt.MeshToolsError(f"weights json not found: {args.weights}")
        loaded = json.loads(weights_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and "weight_overrides" in loaded:
            loaded = loaded["weight_overrides"]
        if isinstance(loaded, dict):
            overrides = {**overrides, **loaded}
    valid_names = {b.name for b in armature.data.bones}
    overrides_applied = apply_overrides(weights_by_mesh, overrides, meshes, valid_names)
    paint_applied = 0
    if args.paint_script:
        paint_path = Path(args.paint_script)
        if not paint_path.is_file():
            raise mt.MeshToolsError(f"paint script not found: {args.paint_script}")
        paint_applied = apply_paint_script(
            weights_by_mesh, json.loads(paint_path.read_text(encoding="utf-8")), meshes, armature
        )
    if args.auto_weights is False:
        log("--no-auto-weights: using only the layout overrides")
    mt.report_progress(0.7, "assigning skin weights")
    assign_skin(armature, weights_by_mesh)

    clip_spec = args.clips
    if clip_spec is None and args.clips_all:
        clip_spec = "all"
    mt.report_progress(0.8, "importing clips")
    actions = import_clips(armature, preset_id, clip_spec, args.catalog_dir, layout, rig.get("position_bone"))

    out_dir = Path(args.out_dir) if args.out_dir else None
    if args.job:
        out_dir = Path(args.job)
    if args.output:
        output = Path(args.output)
    elif out_dir:
        output = out_dir / "rig-manual.glb"
    else:
        output = Path(args.model).with_name(Path(args.model).stem + "-rigged.glb")
    mt.report_progress(0.9, "exporting")
    export_rig(output, armature, actions)
    mt.report_progress(1.0, "done")
    report = {
        "output": str(output.resolve()),
        "preset": preset_id,
        "hand_variant": hand,
        "skeleton_scale": applied_scale,
        "meshes": len(meshes),
        "bones": len(armature.data.bones),
        "head_correction": head_correction,
        "weight_overrides": overrides_applied,
        "paint_operations_applied": paint_applied,
        "clips": [a.name for a in actions],
        "weights_source": "layout/weights" if (overrides or paint_applied) else "auto",
    }
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(output)
    return EXIT_OK


def auto_fit_center_only(armature) -> None:
    mm, mx = mesh_bounds()
    sm, sx = armature_bounds(armature)
    model_center = (mm + mx) * 0.5
    skel_center = (sm + sx) * 0.5
    armature.location.x += model_center.x - skel_center.x
    armature.location.y += model_center.y - skel_center.y
    armature.location.z += mm.z - sm.z
    bpy.context.view_layer.update()
    apply_armature_transforms(armature)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="meshtools rig", description="Manual rig with Mesh2Motion presets")
    sub = ap.add_subparsers(dest="command")

    lp = sub.add_parser("list-presets", aliases=["presets", "list"], help="list available skeleton presets")
    lp.add_argument("--preset-dir")
    lp.add_argument("--json", action="store_true")

    create = sub.add_parser("create", help="create manual rig/skinning and export GLB")
    create.add_argument("model", help="input mesh (.glb/.gltf/.obj/.fbx)")
    create.add_argument("-o", "--output")
    create.add_argument("--job")
    create.add_argument("--out-dir")
    create.add_argument("--preset")
    create.add_argument("--hand", choices=["all-fingers", "thumb-and-index", "simplified-hand", "single-bone"], default=None)
    create.add_argument("--preset-dir")
    create.add_argument("--layout")
    create.add_argument("--weights")
    create.add_argument("--paint-script")
    create.add_argument("--scale", default=None, help="auto or a number")
    create.add_argument("--head-correction", action=argparse.BooleanOptionalAction, default=None)
    create.add_argument("--head-plane", type=float, default=None)
    create.add_argument("--auto-weights", action=argparse.BooleanOptionalAction, default=True)
    create.add_argument("--skeleton-offset", help="x,y,z (Y-up)")
    create.add_argument("--skeleton-rotation", help="rx,ry,rz degrees (Y-up)")
    create.add_argument("--bone-pos", action="append", default=[], help="Bone=x,y,z (Y-up; repeatable)")
    create.add_argument("--bone-rot", action="append", default=[], help="Bone=rx,ry,rz degrees (repeatable)")
    create.add_argument("--bone-quat", action="append", default=[], help="Bone=x,y,z,w (repeatable)")
    create.add_argument("--clips", default=None, help="all|none|id,id")
    create.add_argument("--clips-all", action="store_true", help="alias for --clips all")
    create.add_argument("--catalog-dir")
    create.add_argument("--json", action="store_true")
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv if argv is not None else mt.script_args())
    if args.command in ("list-presets", "presets", "list"):
        return list_presets(args)
    if args.command == "create":
        return create_command(args)
    ap.print_help()
    return EXIT_USAGE


if __name__ == "__main__":
    try:
        sys.exit(main())
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(EXIT_USAGE)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(EXIT_RUNTIME)
