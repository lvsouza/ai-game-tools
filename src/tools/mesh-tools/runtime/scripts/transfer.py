# SPDX-License-Identifier: GPL-3.0-or-later
"""Reattach texture, skin weights and animation from a source GLB to a new mesh.

The topology-changing tools (retopo, postprocess) rebuild the mesh and lose the
data produced by earlier stages. This script transfers it back from the
original asset so the chain keeps working:

    meshtools transfer SOURCE.glb TARGET.glb -o REATTACHED.glb \
        [--weights] [--texture] [--animation] [--resolution 2048]

SOURCE is the asset with the data (textured/rigged/animated); TARGET is the new
topology. Weights are transferred by nearest surface, the texture is rebaked
from SOURCE into TARGET's UVs and the armature/actions of SOURCE are reused for
the animation export.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common as mt  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="meshtools transfer", description=__doc__)
    ap.add_argument("source", help="asset with texture/rig/animation (.glb/.gltf/.obj/.fbx)")
    ap.add_argument("target", help="new-topology mesh to receive the data")
    ap.add_argument("-o", "--output", help="output GLB (default: <out-dir>/<name>_reattach.glb)")
    ap.add_argument("--job", help="job directory (UI); alias for --out-dir")
    ap.add_argument("--out-dir", help="output directory")
    ap.add_argument("--weights", action=argparse.BooleanOptionalAction, default=True,
                    help="transfer skin weights and bind to the source armature")
    ap.add_argument("--texture", action=argparse.BooleanOptionalAction, default=True,
                    help="rebake the source texture into the target UVs")
    ap.add_argument("--animation", action=argparse.BooleanOptionalAction, default=True,
                    help="export the source animation clips on the resulting rig")
    ap.add_argument("--resolution", type=int, default=2048, choices=[512, 1024, 2048, 4096],
                    help="baked texture resolution")
    ap.add_argument("--max-influences", type=int, default=4,
                    help="max bone influences per vertex after the transfer")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    return ap


def import_fresh(path: str, kind: str) -> tuple[list, list]:
    """Import a file and return the (meshes, armatures) it added to the scene."""
    before = set(bpy.data.objects)
    mt.import_mesh(path)
    added = [obj for obj in bpy.data.objects if obj not in before]
    meshes = [obj for obj in added if obj.type == "MESH"]
    arms = [obj for obj in added if obj.type == "ARMATURE"]
    mt.log(f"imported {kind}: {len(meshes)} mesh, {len(arms)} armature")
    return meshes, arms


def bbox_center(obj: bpy.types.Object) -> Vector:
    corners = [obj.matrix_world @ Vector(corner) for corner in obj.bound_box]
    if not corners:
        return obj.matrix_world.translation.copy()
    return sum(corners, Vector()) / len(corners)


def nearest_source(target: bpy.types.Object, sources: list) -> bpy.types.Object | None:
    if not sources:
        return None
    center = bbox_center(target)
    return min(sources, key=lambda source: (bbox_center(source) - center).length)


def armature_for(mesh: bpy.types.Object, arms: list) -> bpy.types.Object | None:
    for mod in mesh.modifiers:
        if mod.type == "ARMATURE" and mod.object is not None:
            return mod.object
    if mesh.parent and mesh.parent.type == "ARMATURE":
        return mesh.parent
    return arms[0] if arms else None


def transfer_weights(
    source: bpy.types.Object,
    target: bpy.types.Object,
    armature: bpy.types.Object | None,
    max_influences: int,
) -> dict:
    result = {"groups": 0, "armature": armature.name if armature else None, "bound": False}
    if not source.vertex_groups:
        mt.warn(f"source {source.name} has no vertex groups; weights not transferred")
        return result
    for group in source.vertex_groups:
        if group.name not in target.vertex_groups:
            target.vertex_groups.new(name=group.name)
    mod = target.modifiers.new(name="meshtools_weight_transfer", type="DATA_TRANSFER")
    mod.object = source
    mod.use_vert_data = True
    mod.data_types_verts = {"VGROUP_WEIGHTS"}
    mod.vert_mapping = "POLYINTERP_NEAREST"
    mod.layers_vgroup_select_src = "ALL"
    mod.layers_vgroup_select_dst = "NAME"
    mt.activate(target)
    try:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    except RuntimeError as exc:
        mt.warn(f"weight transfer failed on {target.name}: {exc}")
        try:
            target.modifiers.remove(mod)
        except Exception:
            pass
        return result

    mt.normalize_weights(target, max_influences)

    if armature is not None:
        for stale in list(target.modifiers):
            if stale.type == "ARMATURE":
                target.modifiers.remove(stale)
        bind = target.modifiers.new(name="Armature", type="ARMATURE")
        bind.object = armature
        world = target.matrix_world.copy()
        target.parent = armature
        target.matrix_parent_inverse = armature.matrix_world.inverted()
        target.matrix_world = world
        result["bound"] = True

    result["groups"] = len(target.vertex_groups)
    return result


def _principled(mat: bpy.types.Material):
    if not mat or not mat.use_nodes:
        return None, None
    tree = mat.node_tree
    bsdf = next((node for node in tree.nodes if node.type == "BSDF_PRINCIPLED"), None)
    output = next((node for node in tree.nodes if node.type == "OUTPUT_MATERIAL"), None)
    return bsdf, output


def _bake_pass(
    source: bpy.types.Object,
    target: bpy.types.Object,
    image: bpy.types.Image,
    bake_type: str,
    pass_filter: set[str] | None = None,
    non_color: bool = False,
) -> bool:
    mt.ensure_uv(target)
    if non_color:
        try:
            image.colorspace_settings.name = "Non-Color"
        except Exception:
            pass
    mat = target.active_material
    if mat is None or not mat.use_nodes:
        return False
    tree = mat.node_tree
    node = tree.nodes.get("meshtools_bake_tex")
    if node is None:
        node = tree.nodes.new("ShaderNodeTexImage")
        node.name = "meshtools_bake_tex"
    node.image = image
    tree.nodes.active = node
    node.select = True

    scene = bpy.context.scene
    bake = scene.render.bake
    bake.use_selected_to_active = True
    bake.use_clear = True
    pair_dim = max(mt.object_max_dimension(source), mt.object_max_dimension(target), 1e-6)
    bake.cage_extrusion = pair_dim * 0.05
    bake.max_ray_distance = pair_dim * 0.10
    bake.margin = 8
    try:
        bake.margin_type = "EXTEND"
    except Exception:
        pass

    bpy.ops.object.select_all(action="DESELECT")
    source.hide_set(False)
    source.select_set(True)
    target.hide_set(False)
    target.select_set(True)
    bpy.context.view_layer.objects.active = target

    kwargs: dict = {"type": bake_type}
    if pass_filter is not None:
        kwargs["pass_filter"] = pass_filter
    try:
        bpy.ops.object.bake(**kwargs)
        return True
    except Exception as exc:
        mt.warn(f"{bake_type} bake failed on {target.name}: {exc}")
        return False


def _save_image(image: bpy.types.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.filepath_raw = str(path)
    image.file_format = "PNG"
    image.save()
    try:
        image.pack()
    except Exception:
        pass


def bake_texture(
    source: bpy.types.Object,
    target: bpy.types.Object,
    *,
    resolution: int,
    out_dir: Path,
    stem: str,
) -> dict:
    """Rebake base color, normal and roughness from source into target UVs."""
    result = {"base_color": None, "normal": None, "roughness": None, "resolution": resolution, "uv": False}
    source_bsdf, _ = _principled(source.active_material)
    if target.active_material is None:
        target.data.materials.append(bpy.data.materials.new(f"{target.name}_baked"))
    mat = target.active_material
    if mat is None:
        mt.warn(f"{target.name}: could not create a bake material")
        return result
    mat.use_nodes = True
    tree = mat.node_tree
    target_bsdf, output = _principled(mat)
    if target_bsdf is None:
        target_bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
    if output is None:
        output = tree.nodes.new("ShaderNodeOutputMaterial")
    tree.links.new(target_bsdf.outputs["BSDF"], output.inputs["Surface"])

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    try:
        scene.cycles.device = "CPU"
    except Exception:
        pass
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False

    pose_state: dict = {}
    for obj in (source, target):
        for mod in obj.modifiers:
            if mod.type == "ARMATURE" and mod.object is not None:
                arm = mod.object
                pose_state[arm] = arm.data.pose_position
                arm.data.pose_position = "REST"

    try:
        mt.report_progress(0.4, "baking base color")
        base = bpy.data.images.new(f"{stem}_basecolor", resolution, resolution, alpha=False)
        if _bake_pass(source, target, base, "DIFFUSE", pass_filter={"COLOR"}):
            path = out_dir / f"{stem}_basecolor.png"
            _save_image(base, path)
            result["base_color"] = str(path)
            node = tree.nodes.new("ShaderNodeTexImage")
            node.image = base
            tree.links.new(node.outputs["Color"], target_bsdf.inputs["Base Color"])

        mt.report_progress(0.6, "baking normal")
        normal = bpy.data.images.new(f"{stem}_normal", resolution, resolution, alpha=False)
        if _bake_pass(source, target, normal, "NORMAL", non_color=True):
            path = out_dir / f"{stem}_normal.png"
            _save_image(normal, path)
            result["normal"] = str(path)
            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = normal
            norm = tree.nodes.new("ShaderNodeNormalMap")
            tree.links.new(tex.outputs["Color"], norm.inputs["Color"])
            tree.links.new(norm.outputs["Normal"], target_bsdf.inputs["Normal"])

        mt.report_progress(0.75, "baking roughness")
        rough = bpy.data.images.new(f"{stem}_roughness", resolution, resolution, alpha=False)
        if _bake_pass(source, target, rough, "ROUGHNESS", non_color=True):
            path = out_dir / f"{stem}_roughness.png"
            _save_image(rough, path)
            result["roughness"] = str(path)
            tex = tree.nodes.new("ShaderNodeTexImage")
            tex.image = rough
            tree.links.new(tex.outputs["Color"], target_bsdf.inputs["Roughness"])

        if source_bsdf is not None:
            for socket in ("Metallic", "Alpha"):
                if socket in target_bsdf.inputs and socket in source_bsdf.inputs:
                    try:
                        target_bsdf.inputs[socket].default_value = source_bsdf.inputs[socket].default_value
                    except Exception:
                        pass
        result["uv"] = bool(target.data.uv_layers)
    finally:
        for arm, position in pose_state.items():
            try:
                arm.data.pose_position = position
            except Exception:
                pass
    return result


def attach(
    source_path: str,
    targets: list,
    *,
    weights: bool,
    texture: bool,
    animation: bool,
    resolution: int,
    out_dir: Path,
    stem: str,
    max_influences: int = 4,
) -> dict:
    """Import `source_path` and transfer its data into `targets` (in the scene)."""
    report: dict = {"warnings": [], "pairs": []}
    sources, arms = import_fresh(source_path, "source")
    if not sources:
        report["warnings"].append("source has no mesh")
        return report
    for target in targets:
        source = nearest_source(target, sources)
        if source is None:
            continue
        armature = armature_for(source, arms)
        pair: dict = {"target": target.name, "source": source.name}
        if weights:
            pair["weights"] = transfer_weights(source, target, armature, max_influences)
            if pair["weights"]["groups"] == 0:
                report["warnings"].append(f"{target.name}: no weights transferred")
        if texture:
            pair["texture"] = bake_texture(
                source, target, resolution=resolution, out_dir=out_dir, stem=f"{stem}_{target.name}"
            )
            if not pair["texture"]["base_color"]:
                report["warnings"].append(f"{target.name}: base color bake failed")
        if animation and armature is None:
            report["warnings"].append(f"{target.name}: no armature for the animation")
        report["pairs"].append(pair)
    report["armatures"] = [arm.name for arm in arms]
    report["actions"] = mt.animations()
    if animation and not weights:
        report["warnings"].append(
            "animation without weights: the armature is not bound to the target"
        )
    if animation and not arms:
        report["warnings"].append("source has no armature; animation not exported")
    return report


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    started = time.time()

    mt.reset_scene()
    mt.report_progress(0.05, "importing target")
    targets, _ = import_fresh(args.target, "target")
    if not targets:
        raise mt.MeshToolsError("target has no mesh")

    out_dir = mt.resolve_output_dir(args.job, args.out_dir, args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.output:
        output = Path(args.output).resolve()
    else:
        output = (out_dir / f"{mt.output_stem(None, args.target)}_reattach.glb").resolve()
    stem = output.stem

    mt.report_progress(0.15, "transferring data")
    report = attach(
        args.source,
        targets,
        weights=args.weights,
        texture=args.texture,
        animation=args.animation,
        resolution=args.resolution,
        out_dir=out_dir,
        stem=stem,
        max_influences=args.max_influences,
    )

    mt.report_progress(0.9, "exporting")
    mt.export_glb(output, objects=targets, animations=bool(args.animation))

    summary = mt.glb_summary(output)
    if args.texture and summary.get("images", 0) == 0:
        report["warnings"].append("exported GLB has no embedded texture")
    if args.weights and summary.get("skins", 0) == 0:
        report["warnings"].append("exported GLB has no skin")
    if args.animation and report.get("actions", 0) > 0 and summary.get("animations", 0) == 0:
        report["warnings"].append("source has actions but the exported GLB has no animation")

    report.update(
        {
            "source": str(Path(args.source).resolve()),
            "target": str(Path(args.target).resolve()),
            "output": str(output),
            "report": str(output.with_suffix(".report.json")),
            "glb": summary,
            "seconds": round(time.time() - started, 2),
        }
    )
    mt.write_json(output.with_suffix(".report.json"), report)
    mt.report_progress(1.0, "done")
    if args.json:
        print(json.dumps(report, indent=1, default=str))
    else:
        for warning in report["warnings"]:
            mt.warn(warning)
        mt.log(
            f"done: {summary.get('skins', 0)} skin(s), {summary.get('animations', 0)} animation(s), "
            f"{summary.get('images', 0)} texture(s), {report['seconds']}s"
        )
        print(str(output))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(mt.script_args()))
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
