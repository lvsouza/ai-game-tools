"""Apply an ARDY motion (NPZ) onto a rigged target, or merge timeline clips.

Runs inside Blender through the aigametools meshtools runtime:

    blender --background --factory-startup --python ardy_motion.py -- \
        --motion motion.npz --target character.glb --output output.glb
    blender ... -- --timeline timeline.json --target character.glb --output merged.glb

The NPZ is produced by ardy_generate.py and carries the joint names, the
parent hierarchy and the rest joints, so the ARDY skeleton can be rebuilt and
its global poses retargeted with the same mapping code as animation.py.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

import mesh_tools as mt
import animation as anim

AXIS_CHANGE = {
    "y": Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))),
    "z": Matrix.Identity(3),
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="ardy_motion", description=__doc__)
    ap.add_argument("--motion", help="ARDY NPZ with the generated motion")
    ap.add_argument("--timeline", help="Timeline JSON with clips to merge")
    ap.add_argument("--target", required=True, help="Rigged target GLB/GLTF/FBX")
    ap.add_argument("--mode", choices=["retarget", "simple"], default="retarget")
    ap.add_argument("--map", choices=["auto", "names", "position"], default="auto")
    ap.add_argument("--bone-map", action="append", default=[])
    ap.add_argument("--root-motion", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--fps", type=float, default=0.0, help="Timeline fps (default: target/timeline)")
    ap.add_argument("--up-axis", choices=["y", "z"], default="y", help="ARDY world up axis")
    ap.add_argument("--output", required=True)
    ap.add_argument("--json", action="store_true")
    return ap.parse_args(mt.script_args(argv))


def convert_point(point, up: str) -> Vector:
    value = np.asarray(point, dtype=float).reshape(3)
    if up == "y":
        return Vector((value[0], -value[2], value[1]))
    return Vector(value.tolist())


def convert_rotation(rows, up: str) -> Matrix:
    rot = Matrix([list(map(float, row)) for row in np.asarray(rows).reshape(3, 3)])
    change = AXIS_CHANGE[up]
    return change @ rot @ change.transposed()


def build_source_armature(npz, up: str):
    names = [str(name) for name in json.loads(str(npz["joint_names"]))]
    parents = [int(parent) for parent in npz["parents"].tolist()]
    rest = npz["rest_joints"]
    collection = bpy.context.scene.collection
    armature_data = bpy.data.armatures.new("ARDY")
    armature = bpy.data.objects.new("ARDY", armature_data)
    collection.objects.link(armature)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = []
    for index, name in enumerate(names):
        bone = armature_data.edit_bones.new(name)
        bone.head = convert_point(rest[index], up)
        bone.tail = bone.head + Vector((0.0, 0.1, 0.0))
        if parents[index] >= 0:
            bone.parent = armature_data.edit_bones[names[parents[index]]]
        edit_bones.append(bone)
    for bone in edit_bones:
        children = list(bone.children)
        if children:
            candidate = children[0].head
            if (candidate - bone.head).length > 1e-4:
                bone.tail = candidate
    bpy.ops.object.mode_set(mode="OBJECT")
    return armature, names


def bake_motion(armature, npz, names: list[str], up: str):
    posed = npz["posed_joints"]
    rotations = npz["global_rot_mats"]
    frames = int(posed.shape[0])
    action = bpy.data.actions.new("ARDY-motion")
    armature.animation_data_create()
    armature.animation_data.action = action
    samples: dict[tuple[str, str, int], list[tuple[int, float]]] = {}
    previous: dict[str, Quaternion] = {}
    poses: dict[str, Matrix] = {}
    for frame in range(frames):
        for index, name in enumerate(names):
            pose_bone = armature.pose.bones[name]
            matrix = Matrix.Translation(convert_point(posed[frame][index], up)) @ convert_rotation(
                rotations[frame][index], up
            ).to_4x4()
            rest = pose_bone.bone.matrix_local
            if pose_bone.parent:
                rest_parent = pose_bone.parent.bone.matrix_local
                basis = rest.inverted() @ rest_parent @ poses[pose_bone.parent.name].inverted() @ matrix
            else:
                basis = rest.inverted() @ matrix
            poses[name] = matrix
            location, quaternion, _scale = basis.decompose()
            last = previous.get(name)
            if last is not None and last.dot(quaternion) < 0:
                quaternion = -quaternion
            previous[name] = quaternion
            for axis in range(3):
                samples.setdefault((name, "location", axis), []).append((frame + 1, location[axis]))
            for axis in range(4):
                samples.setdefault((name, "rotation_quaternion", axis), []).append(
                    (frame + 1, quaternion[axis])
                )
    for (name, prop, axis), rows in samples.items():
        curve = action.fcurves.new(f'pose.bones["{name}"].{prop}', index=axis, action_group=name)
        for frame, value in rows:
            point = curve.keyframe_points.insert(frame, value)
            point.interpolation = "LINEAR"
    return action, frames


def retarget(ns, source_armature, target_armature, source_action, report: dict) -> list:
    target = anim.target_rig(target_armature)
    source = anim.source_armature_rig(source_armature)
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
    report["mapping"] = mapping
    created, keys = anim.create_action(
        target_armature,
        source,
        target,
        mapping,
        source_action,
        [],
        source_armature,
        ns.mode,
        ns.root_motion,
        source_action.name,
    )
    report["clips"].append({"name": created.name, "keys": keys})
    return [created]


def merge_timeline(ns, target_armature, report: dict) -> list:
    timeline = json.loads(Path(ns.timeline).read_text(encoding="utf-8"))
    fps = float(ns.fps or timeline.get("fps") or 30.0)
    merged = bpy.data.actions.new("Timeline")
    entries = timeline.get("clips") or []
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
        actions = anim.action_list([obj for obj in imported if obj.type != "ARMATURE"], armature)
        if not actions:
            mt.warn(f"clip ignored (no action): {path}")
            anim.drop_objects(imported)
            continue
        source = actions[0]
        copied = 0
        for curve in source.fcurves:
            target = merged.fcurves.find(curve.data_path, index=curve.array_index)
            if target is None:
                target = merged.fcurves.new(curve.data_path, index=curve.array_index)
            for point in curve.keyframe_points:
                local = point.co.x - trim_in
                if local < -1e-6:
                    continue
                if trim_out_frames is not None and point.co.x > trim_out_frames + 1e-6:
                    continue
                target.keyframe_points.insert(start + local, point.co.y)
                copied += 1
        report["clips"].append({"name": source.name, "source": path, "keys": copied})
        anim.drop_objects(imported)
        anim.drop_actions(actions)
    return [merged] if entries else []


def main(argv: list[str] | None = None) -> int:
    ns = parse_args(argv)
    mt.reset_scene()
    report: dict = {
        "target": str(Path(ns.target).resolve()),
        "mode": ns.mode,
        "mapping_mode": ns.map,
        "root_motion": bool(ns.root_motion),
        "clips": [],
        "warnings": [],
    }
    mt.report_progress(0.02, "importing target")
    target_objects = anim.import_any(ns.target)
    armatures = [obj for obj in target_objects if obj.type == "ARMATURE"]
    if not armatures:
        raise mt.MeshToolsError("target has no armature; rig the mesh first")
    target_armature = armatures[0]

    actions: list = []
    if ns.motion and Path(ns.motion).is_file():
        mt.report_progress(0.08, "rebuilding ARDY skeleton")
        npz = np.load(ns.motion, allow_pickle=False)
        source_armature, names = build_source_armature(npz, ns.up_axis)
        mt.report_progress(0.15, "baking ARDY motion")
        source_action, frames = bake_motion(source_armature, npz, names, ns.up_axis)
        report["source_frames"] = frames
        report["source_bones"] = len(names)
        mt.report_progress(0.35, "retargeting")
        actions.extend(retarget(ns, source_armature, target_armature, source_action, report))

    if ns.timeline:
        mt.report_progress(0.55, "merging timeline")
        actions.extend(merge_timeline(ns, target_armature, report))

    if not actions:
        raise mt.MeshToolsError("nothing to do: provide --motion and/or --timeline")

    output = Path(ns.output).resolve()
    mt.report_progress(0.9, "exporting")
    anim.export_animation(output, target_armature, actions)
    report["output"] = str(output)
    report["glb"] = anim.report_glb(output)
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
