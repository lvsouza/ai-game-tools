# SPDX-License-Identifier: GPL-3.0-or-later
"""Retarget animation clips onto a rigged GLB with Blender.

Usage:
    meshtools animation create TARGET.glb --source CLIP.glb -o OUT.glb
    meshtools animation create TARGET.glb --catalog human/walk -o OUT.glb
    meshtools animation catalog list [--rig human] [--query walk]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common as mt  # noqa: E402

NOISE_TOKENS = {
    "bone", "bones", "jnt", "joint", "joints", "def", "deform", "org", "mch",
    "ctrl", "bn", "armature", "b", "j", "skin", "rig", "end", "tip", "leaf",
}
COMPOUND_TOKENS = {
    "upperarm": ["upper", "arm"],
    "lowerarm": ["lower", "arm"],
    "forearm": ["fore", "arm"],
    "upperleg": ["upper", "leg"],
    "lowerleg": ["lower", "leg"],
    "upleg": ["up", "leg"],
    "loleg": ["lo", "leg"],
    "upperchest": ["upper", "chest"],
    "clavicle": ["shoulder"],
}
MESHOPTS = "EXT_meshopt_compression"


def tokenize(name: str) -> list[str]:
    segment = name.split("|")[-1].split(":")[-1]
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", segment)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    spaced = re.sub(r"([A-Za-z])(\d)", r"\1 \2", spaced)
    spaced = re.sub(r"(\d)([A-Za-z])", r"\1 \2", spaced).lower()
    raw = [token for token in re.split(r"[^a-z0-9]+", spaced) if token]
    tokens: list[str] = []
    for token in raw:
        compound = COMPOUND_TOKENS.get(token)
        if compound:
            tokens.extend(compound)
        elif token not in NOISE_TOKENS:
            tokens.append(token)
    return tokens


def is_leaf(name: str) -> bool:
    segment = name.split("|")[-1].split(":")[-1]
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", segment)
    tokens = [token.lower() for token in re.split(r"[^A-Za-z]+", spaced) if token]
    return bool(tokens) and tokens[-1] in {"leaf", "tip", "nub", "end"}


def slot_for_bone(name: str) -> str | None:
    tokens = tokenize(name)
    if not tokens:
        return None

    def has(*values: str) -> bool:
        return any(value in tokens for value in values)

    numbers = [int(token) for token in tokens if token.isdigit()]
    side = "left" if has("left", "l", "lf", "lft") else "right" if has("right", "r", "rt", "rgt") else ""
    if has("hips", "hip", "pelvis"):
        return "hips"
    if has("neck"):
        return "neck"
    if has("head"):
        return "head"
    if has("spine"):
        index = numbers[0] if numbers else None
        if index == 3:
            return "spine3"
        if index == 2:
            return "spine2"
        if index == 1:
            return "spine1"
        return "spine"
    if has("chest"):
        return "spine3" if has("upper") else "spine2"
    if not side:
        return None
    if has("shoulder"):
        return f"{side}_shoulder"
    if has("upper") and has("arm"):
        return f"{side}_upperarm"
    if has("fore", "lower", "lo") and has("arm"):
        return f"{side}_forearm"
    if has("hand") and not has("thumb", "index", "middle", "ring", "pinky", "finger"):
        return f"{side}_hand"
    if has("thigh"):
        return f"{side}_upleg"
    if has("calf", "shin"):
        return f"{side}_leg"
    if has("ball"):
        return f"{side}_toe"
    if has("upper", "up") and has("leg"):
        return f"{side}_upleg"
    if has("lower", "lo") and has("leg"):
        return f"{side}_leg"
    if has("foot"):
        return f"{side}_foot"
    if has("toe"):
        return f"{side}_toe"
    if has("arm"):
        return f"{side}_upperarm"
    if has("leg"):
        return f"{side}_leg"
    return None


def auto_map(source_bones: list[str], target_bones: list[str]) -> dict[str, str]:
    target_by_slot: dict[str, str] = {}
    for bone in target_bones:
        slot = slot_for_bone(bone)
        if slot and slot not in target_by_slot:
            target_by_slot[slot] = bone
    mapping: dict[str, str] = {}
    for bone in source_bones:
        if is_leaf(bone):
            continue
        slot = slot_for_bone(bone)
        if slot and slot in target_by_slot:
            mapping[bone] = target_by_slot[slot]
    return mapping


class Rig:
    def __init__(self, name: str, bones: list[dict], armature: bpy.types.Object | None = None):
        self.name = name
        self.bones = {bone["name"]: bone for bone in bones}
        self.armature = armature
        self.children: dict[str, list[str]] = {}
        for bone in bones:
            parent = bone.get("parent")
            if parent:
                self.children.setdefault(parent, []).append(bone["name"])

    def root(self) -> str | None:
        for bone in self.bones.values():
            if not bone.get("parent"):
                return bone["name"]
        return next(iter(self.bones), None)

    def hips(self) -> str | None:
        current = self.root()
        guard: set[str] = set()
        while current and current not in guard:
            guard.add(current)
            kids = self.children.get(current, [])
            if len(kids) != 1:
                break
            current = kids[0]
        return current

    def head(self) -> str | None:
        named = next(
            (name for name in self.bones if slot_for_bone(name) == "head" and not is_leaf(name)),
            None,
        )
        if named:
            return named
        best = None
        best_z = -math.inf
        for name, bone in self.bones.items():
            z = bone["world"].z
            if z > best_z:
                best_z = z
                best = name
        return best


def target_rig(armature: bpy.types.Object) -> Rig:
    bones = []
    for bone in armature.data.bones:
        if bone.parent:
            rest = bone.parent.matrix_local.inverted() @ bone.matrix_local
        else:
            rest = bone.matrix_local.copy()
        bones.append(
            {
                "name": bone.name,
                "parent": bone.parent.name if bone.parent else None,
                "rest_quat": rest.to_quaternion(),
                "rest_loc": rest.to_translation(),
                "world": armature.matrix_world @ bone.head_local,
            }
        )
    return Rig(armature.name, bones, armature)


def source_empty_rig(objects: list[bpy.types.Object], name: str) -> Rig:
    bones = []
    for obj in objects:
        bones.append(
            {
                "name": obj.name,
                "parent": obj.parent.name if obj.parent and obj.parent in objects else None,
                "rest_quat": obj.matrix_basis.to_quaternion(),
                "rest_loc": obj.matrix_basis.to_translation(),
                "world": obj.matrix_world.translation.copy(),
            }
        )
    return Rig(name, bones)


def source_armature_rig(armature: bpy.types.Object) -> Rig:
    bones = []
    for bone in armature.data.bones:
        if bone.parent:
            rest = bone.parent.matrix_local.inverted() @ bone.matrix_local
        else:
            rest = bone.matrix_local.copy()
        bones.append(
            {
                "name": bone.name,
                "parent": bone.parent.name if bone.parent else None,
                "rest_quat": rest.to_quaternion(),
                "rest_loc": rest.to_translation(),
                "world": armature.matrix_world @ bone.head_local,
            }
        )
    return Rig(armature.name, bones, armature)


def map_position(source: Rig, target: Rig) -> dict[str, str]:
    source_hips = source.hips()
    target_hips = target.hips()
    if not source_hips or not target_hips:
        return {}
    source_hips_pos = source.bones[source_hips]["world"]
    target_hips_pos = target.bones[target_hips]["world"]
    source_head = source.head()
    target_head = target.head()
    if not source_head or not target_head:
        return {}
    source_head_pos = source.bones[source_head]["world"]
    target_head_pos = target.bones[target_head]["world"]
    source_scale = max((source_hips_pos - source_head_pos).length, 1e-6)
    target_scale = max((target_hips_pos - target_head_pos).length, 1e-6)
    left_bone = next(
        (name for name in source.bones if (slot_for_bone(name) or "").startswith("left_")),
        None,
    )
    left_sign = (
        math.copysign(1.0, source.bones[left_bone]["world"].x - source_hips_pos.x)
        if left_bone
        else 1.0
    )

    source_has_head = any(
        slot_for_bone(name) == "head" and not is_leaf(name) for name in source.bones
    )
    reserve_head = target_head if source_has_head else None
    target_entries = [
        {
            "name": name,
            "pos": (bone["world"] - target_hips_pos) / target_scale,
            "parent": bone.get("parent"),
            "leaf": not target.children.get(name),
        }
        for name, bone in target.bones.items()
    ]
    source_entries = []
    for name, bone in source.bones.items():
        if is_leaf(name):
            continue
        slot = slot_for_bone(name)
        if not slot:
            continue
        pos = (bone["world"] - source_hips_pos) / source_scale
        depth = 0
        parent = bone.get("parent")
        while parent:
            depth += 1
            parent = source.bones.get(parent, {}).get("parent")
        source_entries.append({"name": name, "slot": slot, "pos": pos, "depth": depth, "parent": bone.get("parent")})
    source_entries.sort(key=lambda item: (item["depth"], 0 if item["slot"] == "hips" else 1))

    used: set[str] = set()
    mapping: dict[str, str] = {}
    for item in source_entries:
        candidates = [entry for entry in target_entries if entry["name"] not in used]
        if item["slot"].startswith("left_"):
            candidates = [entry for entry in candidates if math.copysign(1.0, entry["pos"].x) == left_sign]
        elif item["slot"].startswith("right_"):
            candidates = [entry for entry in candidates if math.copysign(1.0, entry["pos"].x) == -left_sign]
        if reserve_head:
            if item["slot"] == "head":
                preferred = [entry for entry in candidates if entry["name"] == reserve_head]
                if preferred:
                    mapping[item["name"]] = reserve_head
                    used.add(reserve_head)
                    continue
            else:
                # A target rig may have fewer spine/neck bones than the source:
                # never let an intermediate bone (e.g. Neck2) consume the head.
                without_head = [entry for entry in candidates if entry["name"] != reserve_head]
                if not without_head:
                    continue
                candidates = without_head
        mapped_parent = mapping.get(item["parent"]) if item["parent"] else None
        if mapped_parent:
            strict = [entry for entry in candidates if entry["parent"] == mapped_parent]
            if not strict:
                continue
            candidates = strict
        non_leaf = [entry for entry in candidates if not entry["leaf"]]
        if non_leaf:
            candidates = non_leaf
        best = None
        best_distance = math.inf
        for entry in candidates:
            distance = (item["pos"] - entry["pos"]).length
            if distance < best_distance:
                best_distance = distance
                best = entry
        if best:
            mapping[item["name"]] = best["name"]
            used.add(best["name"])
    return mapping if len(mapping) >= 4 else {}


def parse_bone_map(values: list[str] | None, path: str | None) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values or []:
        for part in value.split(","):
            if "=" in part:
                source, target = part.split("=", 1)
                if source.strip() and target.strip():
                    result[source.strip()] = target.strip()
    if path:
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for source, target in data.items():
                    if isinstance(source, str) and isinstance(target, str):
                        result[source] = target
        except Exception as exc:
            mt.warn(f"mapping file ignored: {exc}")
    return result


def glb_extensions(path: str) -> list[str]:
    try:
        data = Path(path).read_bytes()
        if data[:4] != b"glTF":
            return []
        length = int.from_bytes(data[12:16], "little")
        doc = json.loads(data[20:20 + length])
        return list(doc.get("extensionsUsed") or [])
    except Exception:
        return []


def ensure_uncompressed(path: str) -> None:
    exts = glb_extensions(path)
    if MESHOPTS in exts:
        raise mt.MeshToolsError(
            f"{path} uses EXT_meshopt_compression; Blender cannot import it. "
            "Use the uncompressed catalog (animation-catalog-cli) or an uncompressed GLB."
        )


def import_any(path: str) -> list[bpy.types.Object]:
    before = set(bpy.context.scene.objects)
    ext = Path(path).suffix.lower()
    if ext in (".glb", ".gltf"):
        ensure_uncompressed(path)
        bpy.ops.import_scene.gltf(filepath=path)
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=path)
    else:
        raise mt.MeshToolsError(f"unsupported animation source: {ext}")
    return [obj for obj in bpy.context.scene.objects if obj not in before]


def drop_objects(objects: list[bpy.types.Object]) -> None:
    for obj in objects:
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
        except Exception:
            pass


def drop_actions(actions: list[bpy.types.Action]) -> None:
    for action in actions:
        try:
            bpy.data.actions.remove(action)
        except Exception:
            pass


def source_objects(objects: list[bpy.types.Object]) -> list[bpy.types.Object]:
    keep = []
    for obj in objects:
        if obj.type != "EMPTY":
            continue
        if re.fullmatch(r"(Scene|Armature)(\.\d+)?", obj.name):
            continue
        keep.append(obj)
    return keep


def action_list(objects: list[bpy.types.Object], armature: bpy.types.Object | None) -> list[bpy.types.Action]:
    found: list[bpy.types.Action] = []
    seen: set[str] = set()
    for obj in ([armature] if armature else []) + objects:
        if not obj or not obj.animation_data:
            continue
        action = obj.animation_data.action
        if action and action.name not in seen:
            seen.add(action.name)
            found.append(action)
    return found


def assign_action(objects: list[bpy.types.Object], armature: bpy.types.Object | None, action: bpy.types.Action) -> None:
    targets = [armature] if armature else list(objects)
    for obj in targets:
        if not obj:
            continue
        ad = obj.animation_data or obj.animation_data_create()
        try:
            ad.action = action
        except Exception:
            continue
        slot = next(
            (
                item
                for item in getattr(action, "slots", [])
                if getattr(item, "name_display", None) == obj.name
                or getattr(item, "identifier", None) == f"OB{obj.name}"
            ),
            None,
        )
        if slot is not None:
            try:
                ad.action_slot = slot
            except Exception:
                pass


def rest_source_rig(rest_objects: list[bpy.types.Object]) -> Rig:
    return source_empty_rig(source_objects(rest_objects), "source-rest")


def load_catalog(catalog_dir: str) -> dict:
    path = Path(catalog_dir) / "catalog.json"
    if not path.is_file():
        raise mt.MeshToolsError(f"catalog.json not found in {catalog_dir}")
    return json.loads(path.read_text(encoding="utf-8"))


def catalog_dirs(explicit: str | None) -> list[Path]:
    if explicit:
        return [Path(explicit)]
    home = os.environ.get("AIGAMETOOLS_HOME") or ""
    candidates = []
    if home:
        candidates.extend(
            [
                Path(home) / "ui" / "dist" / "animation-catalog-cli",
                Path(home) / "ui" / "dist" / "animation-catalog",
                Path(home) / "ui" / "web" / "public" / "animation-catalog",
            ]
        )
    return candidates


def find_catalog(explicit: str | None) -> Path:
    for path in catalog_dirs(explicit):
        if (path / "catalog.json").is_file():
            return path
    raise mt.MeshToolsError(
        "animation catalog not found; build it with "
        "src/ui/web/scripts/decompress-animation-catalog.mjs or pass --catalog-dir"
    )


def catalog_clip(catalog: dict, clip_id: str) -> dict:
    for clip in catalog.get("clips", []):
        if clip.get("id") == clip_id:
            return clip
    raise mt.MeshToolsError(f"catalog clip not found: {clip_id}")


def rest_pose_path(catalog_dir: Path, clip: dict) -> Path | None:
    candidate = catalog_dir / clip["rig"] / "animations" / "rest-pose.glb"
    return candidate if candidate.is_file() else None


def filter_actions(actions: list[bpy.types.Action], mode: str) -> list[bpy.types.Action]:
    if not actions or not mode or mode == "none":
        return []
    if mode == "all":
        return actions
    wanted = {part.strip() for part in mode.split(",") if part.strip() and part.strip() != "names"}
    if not wanted:
        return actions
    return [action for action in actions if action.name in wanted]


def target_quaternion(source_delta: Quaternion, source_rest: Quaternion, target_rest: Quaternion, mode: str) -> Quaternion:
    if mode == "simple":
        result = target_rest.inverted() @ source_rest @ source_delta
    else:
        result = source_delta.copy()
    return result.normalized()


def rig_body_scale(rig: Rig) -> float:
    """Distance hips -> head, used to compare the size of two rigs."""
    hips = rig.hips()
    head = rig.head()
    if not hips or not head or hips == head:
        return 0.0
    return (rig.bones[hips]["world"] - rig.bones[head]["world"]).length


def rig_location_scale(source: Rig, target: Rig) -> float:
    source_scale = rig_body_scale(source)
    target_scale = rig_body_scale(target)
    if source_scale <= 1e-6 or target_scale <= 1e-6:
        return 1.0
    return target_scale / source_scale


def create_action(
    armature: bpy.types.Object,
    source_rig: Rig,
    target: Rig,
    mapping: dict[str, str],
    action: bpy.types.Action,
    source_objects_list: list[bpy.types.Object],
    source_armature: bpy.types.Object | None,
    mode: str,
    root_motion: bool,
    clip_name: str,
    track_position_bone: bool = False,
    position_bone_name: str | None = None,
) -> tuple[bpy.types.Action, int]:
    source_is_armature = source_armature is not None
    assign_action(source_objects_list, source_armature, action)
    start, end = action.frame_range
    start_i, end_i = int(math.floor(start)), int(math.ceil(end))
    duration = max(end_i - start_i, 1)
    target_action = bpy.data.actions.new(clip_name)
    target_action.use_fake_user = True
    samples: dict[str, list[tuple[float, Quaternion, Vector | None]]] = {}
    source_root = source_rig.root()
    target_root = mapping.get(source_root) if source_root else None
    source_tracking = None
    target_tracking = None
    if track_position_bone:
        source_tracking = position_bone_name or source_rig.hips()
        if source_tracking:
            target_tracking = mapping.get(source_tracking)
            if target_tracking is None and source_tracking in target.bones:
                target_tracking = source_tracking
            if target_tracking is None:
                target_tracking = target.hips()
    # clip positions are authored at the source size; rescale them to the target
    location_scale = rig_location_scale(source_rig, target) if track_position_bone else 1.0
    for frame in range(start_i, end_i + 1):
        bpy.context.scene.frame_set(frame)
        for source_name, target_name in mapping.items():
            if source_name not in source_rig.bones or target_name not in target.bones:
                continue
            source_bone = source_rig.bones[source_name]
            if source_is_armature:
                pose = source_armature.pose.bones.get(source_name)
                if pose is None:
                    continue
                delta = pose.rotation_quaternion.copy() if pose.rotation_mode == "QUATERNION" else pose.matrix_basis.to_quaternion()
                source_loc_delta = pose.location.copy()
            else:
                obj = next((item for item in source_objects_list if item.name == source_name), None)
                if obj is None:
                    continue
                full = obj.matrix_basis.to_quaternion()
                delta = source_bone["rest_quat"].inverted() @ full
                source_loc_delta = obj.matrix_basis.to_translation() - source_bone["rest_loc"]
            target_rest = target.bones[target_name]["rest_quat"]
            result = target_quaternion(delta, source_bone["rest_quat"], target_rest, mode)
            loc = None
            if source_tracking and target_tracking and source_name == source_tracking and target_name == target_tracking:
                loc = source_loc_delta * location_scale
            elif root_motion and target_root and source_name == source_root and target_name == target_root:
                loc = source_loc_delta * location_scale
            samples.setdefault(target_name, []).append((float(frame - start_i), result, loc))
    count = 0
    for target_name, rows in samples.items():
        pose_bone = armature.pose.bones.get(target_name)
        if pose_bone is not None:
            pose_bone.rotation_mode = "QUATERNION"
        previous: Quaternion | None = None
        curves = []
        for index in range(4):
            curve = target_action.fcurves.new(f'pose.bones["{target_name}"].rotation_quaternion', index=index)
            curve.keyframe_points.clear()
            curves.append(curve)
        for frame, quat, _loc in rows:
            if previous and previous.dot(quat) < 0:
                quat = -quat
            previous = quat
            for index, curve in enumerate(curves):
                point = curve.keyframe_points.insert(frame, quat[index])
                point.interpolation = "LINEAR"
            count += 1
        loc_rows = [(frame, loc) for frame, _quat, loc in rows if loc is not None]
        if loc_rows:
            for index in range(3):
                curve = target_action.fcurves.new(f'pose.bones["{target_name}"].location', index=index)
                curve.keyframe_points.clear()
                for frame, loc in loc_rows:
                    point = curve.keyframe_points.insert(frame, loc[index])
                    point.interpolation = "LINEAR"
    return target_action, count


def export_animation(
    path: Path,
    armature: bpy.types.Object,
    actions: list[bpy.types.Action],
    extra_objects: list[bpy.types.Object] | None = None,
) -> None:
    if actions:
        armature.animation_data_create()
        for action in actions:
            try:
                armature.animation_data.action = action
            except Exception:
                pass
        armature.animation_data.action = actions[0]
    objects = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    objects = [obj for obj in objects if obj.find_armature() == armature] or objects
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    armature.hide_set(False)
    for obj in objects:
        obj.select_set(True)
        obj.hide_set(False)
    for obj in extra_objects or []:
        if obj is None:
            continue
        obj.hide_set(False)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = armature
    path.parent.mkdir(parents=True, exist_ok=True)
    kwargs = dict(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_animations=True,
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


def report_glb(path: Path) -> dict:
    try:
        data = path.read_bytes()
        length = int.from_bytes(data[12:16], "little")
        doc = json.loads(data[20:20 + length])
        return {
            "file": str(path),
            "animations": [item.get("name") for item in doc.get("animations", [])],
            "skins": len(doc.get("skins", [])),
            "nodes": len(doc.get("nodes", [])),
            "extensions": doc.get("extensionsUsed", []),
        }
    except Exception as exc:
        return {"file": str(path), "error": str(exc)}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="meshtools animation", description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create", help="retarget clips onto a rigged GLB")
    create.add_argument("target", help="rigged target GLB/GLTF/FBX")
    create.add_argument("--source", help="animation source GLB/GLTF/FBX")
    create.add_argument("--catalog", action="append", default=[], help="catalog clip id (repeatable)")
    create.add_argument("--catalog-dir")
    create.add_argument("--mode", choices=["retarget", "simple"], default="retarget")
    create.add_argument("--map", choices=["auto", "names", "position"], default="auto")
    create.add_argument("--bone-map", action="append", default=[], help="source=target,...")
    create.add_argument("--mapping-file")
    create.add_argument("--root-motion", action=argparse.BooleanOptionalAction, default=True)
    create.add_argument("--clips", default="all", help="all|first|name,...")
    create.add_argument("--target-clips", default="all", help="all|none|name,...")
    create.add_argument("-o", "--output")
    create.add_argument("--job")
    create.add_argument("--out-dir")
    create.add_argument("--json", action="store_true")
    catalog = sub.add_parser("catalog", help="list/search built-in Mesh2Motion clips")
    catalog.add_argument("action", choices=["list", "search"], nargs="?", default="list")
    catalog.add_argument("query", nargs="?")
    catalog.add_argument("--rig")
    catalog.add_argument("--loop", action="store_true")
    catalog.add_argument("--root-motion", action="store_true")
    catalog.add_argument("--catalog-dir")
    catalog.add_argument("--json", action="store_true")
    inspect = sub.add_parser("inspect", help="report animations in a GLB")
    inspect.add_argument("input")
    inspect.add_argument("--json", action="store_true")
    return ap


def catalog_command(args) -> int:
    catalog_dir = find_catalog(args.catalog_dir)
    catalog = load_catalog(str(catalog_dir))
    query = (args.query or "").lower()
    rows = []
    for clip in catalog.get("clips", []):
        if args.rig and clip.get("rig") != args.rig:
            continue
        if args.loop and not clip.get("loop"):
            continue
        if args.root_motion and not clip.get("rootMotion"):
            continue
        text = " ".join([clip.get("id", ""), clip.get("name", ""), clip.get("rig", ""), " ".join(clip.get("tags") or [])]).lower()
        if query and query not in text:
            continue
        rows.append(clip)
    if args.json:
        print(json.dumps({"catalog": str(catalog_dir), "clips": rows}, indent=1, default=str))
    else:
        print(f"catalog: {catalog_dir} ({len(rows)} clips)")
        for clip in rows:
            print(
                f"  {clip['id']:28s} | {clip['rig']:8s} | {clip['name']:24s} | "
                f"{clip.get('duration', 0):5.2f}s | loop={clip.get('loop')} | root={clip.get('rootMotion')}"
            )
    return 0


def create_command(args) -> int:
    mt.reset_scene()
    mt.report_progress(0.05, "importing target")
    target_actions_before = set(bpy.data.actions)
    target_objects = import_any(args.target)
    target_imported_actions = [action for action in bpy.data.actions if action not in target_actions_before]
    armatures = [obj for obj in target_objects if obj.type == "ARMATURE"]
    if not armatures:
        raise mt.MeshToolsError("target has no armature; rig the mesh first")
    target_arm = armatures[0]
    target = target_rig(target_arm)

    bone_map = parse_bone_map(args.bone_map, args.mapping_file)
    clips: list[tuple[str, str, Path | None]] = []
    if args.source:
        clips.append((Path(args.source).stem, Path(args.source).resolve().as_posix(), None))
    if args.catalog:
        catalog_dir = find_catalog(args.catalog_dir)
        catalog = load_catalog(str(catalog_dir))
        for value in args.catalog:
            for clip_id in (part.strip() for part in value.split(",")):
                if not clip_id:
                    continue
                clip = catalog_clip(catalog, clip_id)
                source = catalog_dir / clip["file"]
                ensure_uncompressed(str(source))
                clips.append((clip.get("name") or clip_id, str(source), rest_pose_path(catalog_dir, clip)))
    if not clips:
        raise mt.MeshToolsError("provide --source and/or --catalog CLIP")

    target_existing = filter_actions(
        target_imported_actions or action_list([], target_arm), args.target_clips
    )
    target_actions: list[bpy.types.Action] = list(target_existing)
    report: dict = {
        "target": str(Path(args.target).resolve()),
        "mode": args.mode,
        "mapping_mode": args.map,
        "root_motion": bool(args.root_motion),
        "clips": [],
        "warnings": [],
        "mapping": {},
    }
    used_names = {action.name for action in target_existing}
    for clip_index, (clip_name, source_path, rest_path) in enumerate(clips, start=1):
        rest_objects: list[bpy.types.Object] = []
        rest_rig = None
        if rest_path:
            rest_before = set(bpy.data.actions)
            rest_objects = import_any(str(rest_path))
            rest_rig = rest_source_rig(rest_objects)
            rest_actions = [action for action in bpy.data.actions if action not in rest_before]
            drop_objects(rest_objects)
            drop_actions(rest_actions)
            rest_objects = []
        source_actions_before = set(bpy.data.actions)
        source_imported = import_any(str(source_path))
        source_imported_actions = [action for action in bpy.data.actions if action not in source_actions_before]
        source_em = source_objects(source_imported)
        source_arm = next((obj for obj in source_imported if obj.type == "ARMATURE"), None)
        if source_arm:
            source = source_armature_rig(source_arm)
        else:
            source = source_empty_rig(source_em, clip_name)
        if rest_rig:
            for name, bone in source.bones.items():
                if name in rest_rig.bones:
                    bone["rest_quat"] = rest_rig.bones[name]["rest_quat"]
                    bone["rest_loc"] = rest_rig.bones[name]["rest_loc"]
        actions = source_imported_actions or action_list(source_em, source_arm)
        if not actions:
            raise mt.MeshToolsError(f"no actions found in {source_path}")
        selected = actions
        if args.clips == "first":
            selected = actions[:1]
        elif args.clips not in ("all", ""):
            wanted = {part.strip() for part in args.clips.split(",") if part.strip()}
            selected = [action for action in actions if action.name in wanted]
        if not selected:
            raise mt.MeshToolsError("no source clip selected")
        mapping = dict(bone_map)
        if not mapping:
            if args.map in ("auto", "names"):
                mapping = auto_map(list(source.bones), list(target.bones))
            if not mapping and args.map in ("auto", "position"):
                mapping = map_position(source, target)
        if not mapping:
            raise mt.MeshToolsError("could not map source bones to target bones")
        source_root = source.root()
        target_root = target.root()
        if target_root:
            mapping = {src: dst for src, dst in mapping.items() if dst != target_root}
        if args.root_motion and source_root and target_root:
            mapping[source_root] = target_root
        report["mapping"] = mapping
        for index, action in enumerate(selected):
            mt.report_progress(
                0.05
                + 0.85 * (clip_index - 1 + (index + 1) / max(1, len(selected))) / len(clips),
                f"{clip_name} {index + 1}/{len(selected)}",
            )
            original_name = action.name or f"{clip_name}-{index + 1}"
            try:
                action.name = f"__retarget_source__{index}_{original_name}"
            except Exception:
                pass
            name = original_name
            if name in used_names:
                name = f"{name}-{index + 1}"
            created, keys = create_action(
                target_arm, source, target, mapping, action,
                source_em, source_arm, args.mode, args.root_motion, name,
            )
            used_names.add(created.name)
            target_actions.append(created)
            report["clips"].append({"name": created.name, "keys": keys, "source": str(source_path)})
        drop_objects(rest_objects + source_imported)
        drop_actions(actions)
        if rest_path:
            drop_actions([action for action in bpy.data.actions if action.name == "Rest_Pose"])

    for action in bpy.data.actions:
        if action not in target_actions:
            try:
                bpy.data.actions.remove(action)
            except Exception:
                pass
    if target_actions:
        target_arm.animation_data_create()
        target_arm.animation_data.action = target_actions[0]
    out_dir = mt.resolve_output_dir(args.job, args.out_dir, args.output)
    output = Path(args.output) if args.output else out_dir / "animation.glb"
    output = output.resolve()
    mt.report_progress(0.92, "exporting")
    export_animation(output, target_arm, target_actions)
    report["output"] = str(output)
    report["glb"] = report_glb(output)
    report_path = output.with_suffix(".report.json")
    report["report"] = str(report_path)
    mt.write_json(report_path, report)
    mt.report_progress(1.0, "done")
    if args.json:
        print(json.dumps(report, indent=1, default=str))
    else:
        mt.log(
            f"done: {len(report['clips'])} clip(s), {len(report['mapping'])} bones mapped -> {output}"
        )
        print(str(output))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "catalog":
        return catalog_command(args)
    if args.command == "inspect":
        report = report_glb(Path(args.input))
        print(json.dumps(report, indent=1, default=str) if args.json else report)
        return 0
    return create_command(args)


if __name__ == "__main__":
    try:
        sys.exit(main(mt.script_args()))
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
