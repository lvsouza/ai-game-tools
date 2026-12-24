"""Apply an ARDY motion (NPZ) onto a rigged target, or merge timeline clips.

Runs inside Blender through the aigametools meshtools runtime:

    blender --background --factory-startup --python ardy_motion.py -- \
        --motion motion.npz --target character.glb --output output.glb
    blender ... -- --timeline timeline.json --target character.glb --output merged.glb

The NPZ is produced by ardy_generate.py and carries the joint names, the parent
hierarchy and the rest joints, so the ARDY skeleton can be rebuilt and its global
poses retargeted with the same bone-mapping code as animation.py.

ARDY poses are global rotations relative to the T-pose (identity at rest). The
target rig (e.g. SkinTokens on an A-pose mesh) has different rest frames, so the
retargeter aligns each bone's rest direction before applying the source rotation
delta, then converts the result back to local pose-bone quaternions.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common as mt  # noqa: E402
import animation as anim  # noqa: E402

AXIS_CHANGE = {
    "y": Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))),
    "z": Matrix.Identity(3),
}
IDENTITY_Q = Quaternion()


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="ardy_motion", description=__doc__)
    ap.add_argument("--motion", help="ARDY NPZ with the generated motion")
    ap.add_argument("--timeline", help="Timeline JSON with clips to merge")
    ap.add_argument("--batch", help="Manifest JSON from batch generation (draft clips)")
    ap.add_argument("--target", required=True, help="Rigged target GLB/GLTF/FBX")
    ap.add_argument("--mode", choices=["retarget", "simple"], default="retarget")
    ap.add_argument("--map", choices=["auto", "names", "position"], default="auto")
    ap.add_argument("--bone-map", action="append", default=[])
    ap.add_argument("--root-motion", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--loop", action="store_true", help="trim to one gait cycle and keep the root in place")
    ap.add_argument(
        "--in-place",
        action="store_true",
        help="remove horizontal root translation while preserving vertical motion and rotations",
    )
    ap.add_argument(
        "--align-ground",
        action="store_true",
        help="align the model with the lowest mesh point on the ground plane",
    )
    ap.add_argument("--fps", type=float, default=0.0, help="Timeline fps (default: target/timeline)")
    ap.add_argument("--up-axis", choices=["y", "z"], default="y", help="ARDY world up axis")
    ap.add_argument("--output", required=True)
    ap.add_argument("--json", action="store_true")
    return ap.parse_args(mt.script_args())


def convert_point(point, up: str) -> Vector:
    value = np.asarray(point, dtype=float).reshape(3)
    if up == "y":
        return Vector((value[0], -value[2], value[1]))
    return Vector(value.tolist())


def convert_rotation(rows, up: str) -> Matrix:
    rot = Matrix([list(map(float, row)) for row in np.asarray(rows).reshape(3, 3)])
    change = AXIS_CHANGE[up]
    return change @ rot @ change.transposed()


def _unbatch(value):
    arr = np.asarray(value)
    if arr.ndim >= 3 and arr.shape[0] == 1:
        return arr[0]
    return arr


def loop_bounds(foot_contacts) -> tuple[int, int] | None:
    contacts = _unbatch(foot_contacts)
    if contacts.ndim != 2 or contacts.shape[0] < 4:
        return None
    half = contacts.shape[1] // 2
    left = contacts[:, :half].max(axis=1) > 0.5
    right = contacts[:, half:].max(axis=1) > 0.5
    for signal in (left, right):
        starts = [index for index in range(1, len(signal)) if signal[index] and not signal[index - 1]]
        if len(starts) >= 2:
            return starts[0], starts[1]
    return None


def make_loop(arrays: dict) -> tuple[dict, dict]:
    """Trim the motion to one gait cycle and remove the root XZ drift (treadmill loop)."""
    posed = _unbatch(arrays["posed_joints"])
    bounds = loop_bounds(arrays.get("foot_contacts"))
    if bounds is None:
        mt.warn("loop: gait cycle not detected; keeping the full clip")
        start, end = 0, posed.shape[0] - 1
    else:
        start, end = bounds
    out: dict = {}
    for key, value in arrays.items():
        arr = _unbatch(value)
        if arr.ndim >= 1 and arr.shape[0] == posed.shape[0]:
            arr = arr[start : end + 1]
        out[key] = arr
    root_idx = int(np.asarray(arrays.get("root_idx", 0)).reshape(-1)[0])
    posed = np.array(out["posed_joints"], dtype=np.float32, copy=True)
    origin_x, origin_z = float(posed[0, root_idx, 0]), float(posed[0, root_idx, 2])
    for frame in range(posed.shape[0]):
        posed[frame, :, 0] -= posed[frame, root_idx, 0] - origin_x
        posed[frame, :, 2] -= posed[frame, root_idx, 2] - origin_z
    out["posed_joints"] = posed
    if "root_positions" in out:
        root_positions = np.array(out["root_positions"], dtype=np.float32, copy=True)
        root_positions[:, 0] -= root_positions[:, 0] - origin_x
        root_positions[:, 2] -= root_positions[:, 2] - origin_z
        out["root_positions"] = root_positions
    mt.log(f"loop: frames {start}..{end} ({end - start + 1} frames, in place)")
    info = {
        "detected": bounds is not None,
        "start": start,
        "end": end,
        "frames": end - start + 1,
        "in_place": True,
    }
    return out, info


def array_names(arrays: dict) -> tuple[list[str], list[int]]:
    names = [str(name) for name in json.loads(str(arrays["joint_names"]))]
    parents = [int(parent) for parent in np.asarray(arrays["parents"]).reshape(-1).tolist()]
    return names, parents


def source_rig(arrays: dict, up: str) -> anim.Rig:
    names, parents = array_names(arrays)
    rest = np.asarray(arrays["rest_joints"]).reshape(len(names), 3)
    bones = []
    for index, name in enumerate(names):
        bones.append(
            {
                "name": name,
                "parent": names[parents[index]] if parents[index] >= 0 else None,
                "rest_quat": Quaternion(),
                "rest_loc": Vector(),
                "world": convert_point(rest[index], up),
            }
        )
    return anim.Rig("ARDY", bones)


def armature_rig(armature: bpy.types.Object) -> anim.Rig:
    """Rig in armature space (for rest rotations and local directions)."""
    bones = []
    for bone in armature.data.bones:
        rest = (
            bone.parent.matrix_local.inverted() @ bone.matrix_local
            if bone.parent
            else bone.matrix_local.copy()
        )
        bones.append(
            {
                "name": bone.name,
                "parent": bone.parent.name if bone.parent else None,
                "rest_quat": rest.to_quaternion(),
                "rest_loc": rest.to_translation(),
                "world": bone.head_local.copy(),
            }
        )
    return anim.Rig(armature.name, bones, armature)


def rest_direction(rig: anim.Rig, name: str) -> Vector:
    """Direction of the bone along its primary child (or the incoming direction)."""
    bone = rig.bones[name]
    pos = bone["world"]
    kids = rig.children.get(name, [])
    parent = bone.get("parent")
    incoming = None
    if parent in rig.bones:
        delta = pos - rig.bones[parent]["world"]
        if delta.length > 1e-6:
            incoming = delta.normalized()
    if kids:
        scored = []
        for kid in kids:
            vector = rig.bones[kid]["world"] - pos
            if vector.length < 1e-6:
                continue
            direction = vector.normalized()
            score = direction.dot(incoming) if incoming is not None else direction.z
            scored.append((score, direction))
        if scored:
            scored.sort(key=lambda item: item[0], reverse=True)
            return scored[0][1]
    if incoming is not None:
        return incoming
    return Vector((0.0, 0.0, 1.0))


def build_mapping(ns, source: anim.Rig, target: anim.Rig) -> tuple[dict[str, str], str | None, str | None]:
    mapping = dict(anim.parse_bone_map(ns.bone_map, None))
    if not mapping:
        if ns.map in ("auto", "names"):
            mapping = anim.auto_map(list(source.bones), list(target.bones))
        if not mapping and ns.map in ("auto", "position"):
            mapping = anim.map_position(source, target)
    if not mapping:
        raise mt.MeshToolsError("could not map ARDY bones to the target rig")
    source_root = source.root()
    target_root = target.root()
    if target_root:
        mapping = {src: dst for src, dst in mapping.items() if dst != target_root}
    if ns.root_motion and source_root and target_root:
        mapping[source_root] = target_root
    return mapping, source_root, target_root


def apply_motion(
    ns,
    target_armature: bpy.types.Object,
    target_world: anim.Rig,
    source: anim.Rig,
    mapping: dict[str, str],
    arrays: dict,
    report: dict,
    clip_name: str | None = None,
    in_place: bool | None = None,
) -> list:
    names, _parents = array_names(arrays)
    name_index = {name: index for index, name in enumerate(names)}
    posed = _unbatch(arrays["posed_joints"])
    rotations = _unbatch(arrays["global_rot_mats"])
    frames = int(posed.shape[0])
    root_idx = int(np.asarray(arrays.get("root_idx", 0)).reshape(-1)[0])
    up = ns.up_axis

    target_local = armature_rig(target_armature)
    arm_world = target_armature.matrix_world.to_quaternion().to_matrix()
    arm_inv = arm_world.transposed()
    data_bones = target_armature.data.bones
    rest_global = {bone.name: bone.matrix_local.to_quaternion() for bone in data_bones}
    parent_of = {bone.name: bone.parent.name if bone.parent else None for bone in data_bones}

    prepared = []
    mapped_targets = []
    for src_name, tgt_name in mapping.items():
        if src_name not in name_index or tgt_name not in target_local.bones:
            continue
        source_dir = (arm_inv @ rest_direction(source, src_name)).normalized()
        target_dir = rest_direction(target_local, tgt_name).normalized()
        align = IDENTITY_Q.copy() if ns.mode == "simple" else target_dir.rotation_difference(source_dir)
        prepared.append((name_index[src_name], tgt_name, align, rest_global[tgt_name]))
        mapped_targets.append(tgt_name)
    if not prepared:
        raise mt.MeshToolsError("mapping has no usable bones for the motion")

    samples: dict[str, list[Quaternion]] = {name: [] for name in mapped_targets}
    previous: dict[str, Quaternion] = {}
    root_samples: list[Vector] = []

    source_root_name = names[root_idx]
    target_root = mapping.get(source_root_name) if ns.root_motion else None
    if target_root not in target_local.bones:
        target_root = None
    root_rest = rest_global.get(target_root) if target_root else None
    root_base = convert_point(posed[0, root_idx], up)
    location_scale = anim.rig_location_scale(source, target_world)
    strip_horizontal = bool(ns.in_place if in_place is None else in_place)

    for frame in range(frames):
        desired: dict[str, Quaternion] = {}
        for source_index, tgt_name, align, rest_rot in prepared:
            rotation = (arm_inv @ convert_rotation(rotations[frame, source_index], up) @ arm_world).to_quaternion()
            desired[tgt_name] = (rotation @ align) @ rest_rot

        cache: dict[str, Quaternion] = {}

        def pose_global(name: str) -> Quaternion:
            if name in cache:
                return cache[name]
            parent = parent_of.get(name)
            relative = (
                rest_global[parent].inverted() @ rest_global[name]
                if parent
                else rest_global[name]
            )
            parent_pose = pose_global(parent) if parent else IDENTITY_Q.copy()
            if name in desired:
                basis = (parent_pose @ relative).inverted() @ desired[name]
            else:
                basis = IDENTITY_Q.copy()
            cache[name] = parent_pose @ relative @ basis
            return cache[name]

        for name in mapped_targets:
            parent = parent_of.get(name)
            relative = (
                rest_global[parent].inverted() @ rest_global[name]
                if parent
                else rest_global[name]
            )
            parent_pose = pose_global(parent) if parent else IDENTITY_Q.copy()
            quaternion = ((parent_pose @ relative).inverted() @ desired[name]).normalized()
            previous_q = previous.get(name)
            if previous_q is not None and previous_q.dot(quaternion) < 0:
                quaternion = -quaternion
            previous[name] = quaternion
            samples[name].append(quaternion)

        if root_rest is not None:
            world_delta = convert_point(posed[frame, root_idx], up) - root_base
            if strip_horizontal:
                # Blender world is Z-up; drop ground-plane drift and keep height.
                world_delta.x = 0.0
                world_delta.y = 0.0
            delta_arm = (arm_inv @ world_delta) * location_scale
            root_samples.append(root_rest.inverted() @ delta_arm)

    action = bpy.data.actions.new(clip_name or "ARDY-motion")
    target_armature.animation_data_create()
    target_armature.animation_data.action = action
    keys = 0
    for name, quaternions in samples.items():
        pose_bone = target_armature.pose.bones.get(name)
        if pose_bone is not None:
            pose_bone.rotation_mode = "QUATERNION"
        for axis in range(4):
            curve = action.fcurves.new(
                f'pose.bones["{name}"].rotation_quaternion', index=axis, action_group=name
            )
            for offset, quaternion in enumerate(quaternions):
                point = curve.keyframe_points.insert(offset + 1, quaternion[axis])
                point.interpolation = "LINEAR"
                keys += 1
    if root_samples and target_root is not None:
        for axis in range(3):
            curve = action.fcurves.new(
                f'pose.bones["{target_root}"].location', index=axis, action_group=target_root
            )
            for offset, location in enumerate(root_samples):
                point = curve.keyframe_points.insert(offset + 1, location[axis])
                point.interpolation = "LINEAR"
                keys += 1

    report["clips"].append({"name": action.name, "keys": keys})
    return [action]


def unique_action_name(name: str | None, used: set[str]) -> str:
    raw = "".join(
        char if (char.isalnum() or char in "._-") else "_"
        for char in str(name or "").strip()
    ).strip(" ._-")
    base = (raw or "clip")[:64]
    candidate = base
    suffix = 2
    while candidate.lower() in used:
        candidate = f"{base}_{suffix}"
        suffix += 1
    used.add(candidate.lower())
    return candidate


def _copy_action_curves(source, target, trim_in: float, trim_out: float | None, offset: float = 0.0) -> int:
    copied = 0
    for curve in source.fcurves:
        target_curve = target.fcurves.find(curve.data_path, index=curve.array_index)
        if target_curve is None:
            target_curve = target.fcurves.new(curve.data_path, index=curve.array_index)
        for point in curve.keyframe_points:
            source_x = float(point.co.x)
            if source_x < trim_in - 1e-6:
                continue
            if trim_out is not None and source_x > trim_out + 1e-6:
                continue
            target_curve.keyframe_points.insert(
                offset + source_x - trim_in, point.co.y
            )
            copied += 1
    return copied


def _import_clip_action(path: str, wanted: str | None, index_hint: int | None):
    before = set(bpy.data.actions)
    imported = anim.import_any(path)
    imported_actions = [action for action in bpy.data.actions if action not in before]
    chosen = None
    normalized = lambda value: str(value or "").strip().lower()
    if wanted:
        target = normalized(wanted)
        chosen = next(
            (action for action in imported_actions if normalized(action.name) == target),
            None,
        )
        if chosen is None:
            chosen = next(
                (
                    action
                    for action in imported_actions
                    if target in normalized(action.name)
                    or normalized(action.name) in target
                ),
                None,
            )
    if chosen is None and isinstance(index_hint, int) and 0 <= index_hint < len(imported_actions):
        chosen = imported_actions[index_hint]
    if chosen is None and len(imported_actions) == 1:
        chosen = imported_actions[0]
    return imported, imported_actions, chosen


def merge_timeline(ns, target_armature, report: dict) -> list:
    timeline = json.loads(Path(ns.timeline).read_text(encoding="utf-8"))
    fps = float(ns.fps or timeline.get("fps") or 30.0)
    entries = timeline.get("clips") or []
    if not entries:
        return []
    version = int(timeline.get("version") or 1)
    report["ground_align"] = bool(
        timeline.get("ground_align") or timeline.get("groundAlign")
    )
    named = version >= 2 or any(
        isinstance(entry, dict) and (entry.get("name") or entry.get("action") or entry.get("action_index") is not None)
        for entry in entries
    )
    if named:
        actions: list = []
        used: set[str] = set()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            path = str(entry.get("path") or "")
            if not path or not Path(path).is_file():
                mt.warn(f"clip ignored (missing file): {path}")
                continue
            trim_in = float(entry.get("trim_in") or 0.0) * fps
            trim_out_value = entry.get("trim_out")
            trim_out_frames = (
                float(trim_out_value) * fps if trim_out_value not in (None, "") else None
            )
            index_hint = entry.get("action_index")
            imported, imported_actions, source = _import_clip_action(
                path,
                entry.get("action") or entry.get("gltf_animation"),
                int(index_hint) if isinstance(index_hint, (int, float)) else None,
            )
            if source is None:
                mt.warn(f"clip ignored (action not found): {path}")
                anim.drop_objects(imported)
                anim.drop_actions(imported_actions)
                continue
            name = unique_action_name(entry.get("name") or source.name, used)
            source_action_name = source.name
            final = bpy.data.actions.new(f"__ardy_final_{name}")
            copied = _copy_action_curves(source, final, trim_in, trim_out_frames, 0.0)
            anim.drop_objects(imported)
            anim.drop_actions([action for action in imported_actions if action != final])
            final.name = name
            report["clips"].append(
                {
                    "name": final.name,
                    "source": path,
                    "action": source_action_name,
                    "keys": copied,
                }
            )
            actions.append(final)
        return actions

    # Legacy v1: one combined "Timeline" action with clips placed at `start`.
    merged = bpy.data.actions.new("Timeline")
    used = {"timeline"}
    for entry in entries:
        path = str(entry.get("path") or "")
        if not path or not Path(path).is_file():
            mt.warn(f"clip ignored (missing file): {path}")
            continue
        start = float(entry.get("start") or 0.0) * fps
        trim_in = float(entry.get("trim_in") or 0.0) * fps
        trim_out = entry.get("trim_out")
        trim_out_frames = float(trim_out) * fps if trim_out not in (None, "") else None
        imported = anim.import_any(path)
        armature = next((obj for obj in imported if obj.type == "ARMATURE"), None)
        source_actions = anim.action_list([obj for obj in imported if obj.type != "ARMATURE"], armature)
        if not source_actions:
            mt.warn(f"clip ignored (no action): {path}")
            anim.drop_objects(imported)
            continue
        source = source_actions[0]
        copied = _copy_action_curves(source, merged, trim_in, trim_out_frames, start)
        report["clips"].append({"name": source.name, "source": path, "keys": copied})
        anim.drop_objects(imported)
        anim.drop_actions(source_actions)
    return [merged]


def align_model_to_ground(target_objects: list, report: dict):
    """Align the imported model under an origin-anchored ground wrapper.

    The glTF exporter converts Blender Z-up to Y-up, so the lowest bind-pose
    point becomes minY=0 in the exported GLB while the wrapper node/pivot stays
    at (0, 0, 0). Returns the wrapper object so the exporter can select it.
    """
    meshes = [obj for obj in target_objects if obj.type == "MESH"]
    if not meshes:
        return None
    min_z = None
    for obj in meshes:
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            min_z = float(world.z) if min_z is None else min(min_z, float(world.z))
    if min_z is None:
        return None
    offset = -min_z
    roots = [obj for obj in target_objects if obj.parent not in target_objects]
    wrapper = bpy.data.objects.new("ARDY_GroundedModel", None)
    bpy.context.scene.collection.objects.link(wrapper)
    wrapper.location = (0.0, 0.0, 0.0)
    bpy.context.view_layer.update()
    for obj in roots:
        matrix = obj.matrix_world.copy()
        matrix.translation.z += offset
        obj.parent = wrapper
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_world = matrix
    bpy.context.view_layer.update()
    report["ground_alignment"] = {
        "enabled": True,
        "offset_z": offset,
        "min_z": min_z,
        "pivot": [0.0, 0.0, 0.0],
    }
    return wrapper


def main() -> int:
    ns = parse_args()
    mt.reset_scene()
    report: dict = {
        "target": str(Path(ns.target).resolve()),
        "mode": ns.mode,
        "mapping_mode": ns.map,
        "root_motion": bool(ns.root_motion),
        "in_place": bool(ns.in_place),
        "ground_align": bool(ns.align_ground),
        "clips": [],
        "warnings": [],
    }
    mt.report_progress(0.02, "importing target")
    target_objects = anim.import_any(ns.target)
    armatures = [obj for obj in target_objects if obj.type == "ARMATURE"]
    if not armatures:
        raise mt.MeshToolsError("target has no armature; rig the mesh first")
    target_armature = armatures[0]
    target_world = anim.target_rig(target_armature)

    actions: list = []
    if ns.batch:
        manifest_path = Path(ns.batch)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = manifest.get("clips") or []
        report["fps"] = manifest.get("fps")
        used_names: set[str] = set()
        for index, entry in enumerate(entries):
            npz_path = str(entry.get("npz") or "")
            if not npz_path or not Path(npz_path).is_file():
                raise mt.MeshToolsError(f"batch clip motion not found: {npz_path}")
            mt.report_progress(0.1 + 0.55 * (index / max(1, len(entries))), f"retargeting clip {index + 1}/{len(entries)}")
            data = np.load(npz_path, allow_pickle=False)
            arrays = {key: data[key] for key in data.files}
            source = source_rig(arrays, ns.up_axis)
            mapping, _source_root, _target_root = build_mapping(ns, source, target_world)
            display_name = str(entry.get("name") or entry.get("id") or f"clip-{index + 1}")
            action_name = unique_action_name(display_name, used_names)
            produced = apply_motion(
                ns,
                target_armature,
                target_world,
                source,
                mapping,
                arrays,
                report,
                clip_name=action_name,
                in_place=bool(ns.in_place or entry.get("in_place")),
            )
            actions.extend(produced)
            frames = int(_unbatch(arrays["posed_joints"]).shape[0])
            clip_report = report["clips"][-1]
            clip_report.update(
                {
                    "id": entry.get("id"),
                    "index": entry.get("index", index),
                    "name": display_name,
                    "action": produced[0].name,
                    "npz": str(Path(npz_path).resolve()),
                    "frames": frames,
                    "fps": float(entry.get("fps") or manifest.get("fps") or arrays.get("fps", 30.0)),
                    "in_place": bool(ns.in_place or entry.get("in_place")),
                    "mapping": mapping,
                }
            )

    if ns.motion and Path(ns.motion).is_file():
        mt.report_progress(0.08, "reading ARDY motion")
        data = np.load(ns.motion, allow_pickle=False)
        arrays = {key: data[key] for key in data.files}
        loop_info = None
        if ns.loop:
            arrays, loop_info = make_loop(arrays)
        report["source_frames"] = int(_unbatch(arrays["posed_joints"]).shape[0])
        if loop_info:
            report["loop"] = loop_info
        source = source_rig(arrays, ns.up_axis)
        report["source_bones"] = len(source.bones)
        mt.report_progress(0.25, "mapping bones")
        mapping, _source_root, _target_root = build_mapping(ns, source, target_world)
        report["mapping"] = mapping
        mt.report_progress(0.45, "retargeting")
        actions.extend(
            apply_motion(ns, target_armature, target_world, source, mapping, arrays, report)
        )

    if ns.timeline:
        mt.report_progress(0.7, "merging timeline")
        actions.extend(merge_timeline(ns, target_armature, report))

    if not actions:
        raise mt.MeshToolsError("nothing to do: provide --motion, --batch and/or --timeline")

    extra_export_objects: list = []
    if ns.align_ground or report.get("ground_align"):
        wrapper = align_model_to_ground(target_objects, report)
        if wrapper is not None:
            extra_export_objects.append(wrapper)

    # The glTF exporter (ACTIONS mode) also exports leftover source actions
    # (imported timeline clips), so keep only the final ones.
    for action in list(bpy.data.actions):
        if action in actions:
            continue
        try:
            bpy.data.actions.remove(action)
        except Exception:
            pass

    output = Path(ns.output).resolve()
    mt.report_progress(0.9, "exporting")
    anim.export_animation(
        output, target_armature, actions, extra_objects=extra_export_objects
    )
    report["output"] = str(output)
    report["glb"] = anim.report_glb(output)
    gltf_names = (report.get("glb") or {}).get("animations") or []
    if len(gltf_names) == len(report.get("clips") or []):
        for clip_entry, gltf_name in zip(report["clips"], gltf_names):
            clip_entry["gltf_animation"] = gltf_name
    report_path = output.with_suffix(".report.json")
    report["report"] = str(report_path)
    mt.write_json(report_path, report)
    mt.report_progress(1.0, "done")
    if ns.json:
        print(json.dumps(report, indent=1, default=str))
    else:
        mt.log(f"done: {len(report['clips'])} clip(s) -> {output}")
        print(str(output))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
