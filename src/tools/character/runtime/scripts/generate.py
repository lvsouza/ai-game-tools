#!/usr/bin/env python3
"""Headless GNM character generator for AIGameTools."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
PAYLOAD = os.path.dirname(HERE)
PYLIB = os.path.join(PAYLOAD, "pylib")
if os.path.isdir(PYLIB) and PYLIB not in sys.path:
    sys.path.insert(0, PYLIB)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from exporters import (  # noqa: E402
    classify_triangles,
    export_glb,
    material_palette,
    pack_uvs,
    rounded_array,
    write_json,
    write_obj,
    write_ply,
)
from recipe import build_spec, canonical_bone_name, load_metadata  # noqa: E402


def _read_values(path: str | None) -> dict[str, Any]:
    if path:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    else:
        data = json.load(sys.stdin)
    if isinstance(data, dict) and isinstance(data.get("values"), dict):
        return dict(data["values"])
    if not isinstance(data, dict):
        raise ValueError("Values payload must be a JSON object")
    return data


def _models_dir(explicit: str | None) -> str:
    for candidate in (
        explicit,
        os.environ.get("CHARACTER_MODELS_DIR"),
        os.path.join(os.environ.get("CHARACTER_DATA_DIR", ""), "models")
        if os.environ.get("CHARACTER_DATA_DIR")
        else None,
    ):
        if candidate:
            return os.path.abspath(candidate)
    return os.path.abspath(os.path.join(HERE, "..", "..", "models"))


def _import_gnm():
    try:
        from gnm.shape import gnm_common, gnm_deformation_rig, gnm_numpy, semantic_sampler
    except ImportError as exc:
        raise RuntimeError(
            "GNM Python package is not available in this runtime "
            "(reinstall the Character dependency in Settings -> Tools)"
        ) from exc
    return gnm_numpy, gnm_common, gnm_deformation_rig, semantic_sampler


def _load_model(models_dir: str, variant: str):
    gnm_numpy, _, _, _ = _import_gnm()
    filename = "gnm_body.npz" if variant == "body" else "gnm_head.npz"
    path = os.path.join(models_dir, filename)
    if not os.path.isfile(path):
        raise RuntimeError(
            f"GNM model not found: {path}. Install the Character weights in Settings -> Tools."
        )
    return gnm_numpy.GNM.from_custom_file(path)


def _variant_catalog(catalog: dict[str, Any], variant: str) -> dict[str, Any]:
    item = (catalog.get("variants") or {}).get(variant)
    if not isinstance(item, dict):
        raise ValueError(f"Unknown GNM variant: {variant}")
    return item


def _sample_body_identity(model: Any, spec: dict[str, Any]) -> tuple[Any, float]:
    import numpy as np

    names = [str(name) for name in model.identity_names]
    groups = {
        "skel": np.asarray([index for index, name in enumerate(names) if name.startswith("skel_")], dtype=np.int64),
        "body": np.asarray([index for index, name in enumerate(names) if name.startswith("body_")], dtype=np.int64),
        "face": np.asarray([index for index, name in enumerate(names) if name.startswith("face_")], dtype=np.int64),
        "hand": np.asarray([index for index, name in enumerate(names) if name.startswith("hand_")], dtype=np.int64),
    }
    rng = np.random.default_rng(int(spec["seed"]))
    identity = np.zeros(int(model.identity_dim), dtype=np.float32)
    if len(groups["skel"]):
        latents = rng.standard_normal(len(groups["skel"])).astype(np.float32)
        identity[groups["skel"]] = latents @ np.asarray(model.skeletal_pca_mapping, dtype=np.float32)
    build = float(spec["build"])
    face = float(spec["face"])
    if len(groups["body"]):
        identity[groups["body"]] = rng.standard_normal(len(groups["body"])).astype(np.float32) * build
    if len(groups["face"]):
        identity[groups["face"]] = rng.standard_normal(len(groups["face"])).astype(np.float32) * face
    if len(groups["hand"]):
        identity[groups["hand"]] = rng.standard_normal(len(groups["hand"])).astype(np.float32) * max(0.5, min(build, 1.5))

    def height(candidate: Any) -> float:
        vertices = np.asarray(model(identity=candidate), dtype=np.float64)
        return float(vertices[:, 1].max() - vertices[:, 1].min())

    target = float(spec["height"])
    skel = groups["skel"]
    if len(skel):
        low, high = -0.45, 0.45
        for _ in range(18):
            middle = (low + high) / 2.0
            candidate = identity.copy()
            candidate[skel] += middle
            if height(candidate) < target:
                low = middle
            else:
                high = middle
        identity[skel] += (low + high) / 2.0
    measured = height(identity)
    return identity, measured


def _sample_head_identity(model: Any, spec: dict[str, Any], semantic_sampler: Any) -> Any:
    import numpy as np

    gender_map = {"female": semantic_sampler.Gender.FEMALE, "male": semantic_sampler.Gender.MALE}
    ethnicity_map = {
        "middle_eastern": semantic_sampler.Ethnicity.MIDDLE_EASTERN,
        "asian": semantic_sampler.Ethnicity.ASIAN,
        "white": semantic_sampler.Ethnicity.WHITE,
        "black": semantic_sampler.Ethnicity.BLACK,
    }
    gender = gender_map.get(str(spec["gender"]))
    ethnicity = ethnicity_map.get(str(spec["ethnicity"]))
    if gender is None or ethnicity is None:
        raise ValueError("Unsupported gender or ethnicity for the head variant")
    sampler = semantic_sampler.IdentitySampler(verbose=False)
    rng = np.random.default_rng(int(spec["seed"]))
    sampled = np.asarray(sampler.sample_identity(gender, ethnicity, num_samples=1, rng=rng)[0], dtype=np.float32)
    if sampled.shape[0] != int(model.identity_dim):
        raise RuntimeError(
            f"Semantic identity sampler produced {sampled.shape[0]} values, expected {model.identity_dim}"
        )
    return sampled


def _apply_vector_override(base: Any, override: Any, names: list[str]) -> Any:
    import numpy as np

    if override is None:
        return base
    if isinstance(override, list):
        values = np.asarray(override, dtype=np.float32)
        if values.shape != base.shape:
            raise ValueError(f"Vector override has shape {values.shape}, expected {base.shape}")
        return values
    if isinstance(override, dict):
        lookup = {name: index for index, name in enumerate(names)}
        values = np.asarray(base, dtype=np.float32).copy()
        for name, value in override.items():
            index = lookup.get(str(name))
            if index is None:
                raise ValueError(f"Unknown control: {name}")
            values[index] = float(value)
        return values
    raise ValueError("Vector override must be a list or an object keyed by control name")


def _resolve_identity(model: Any, spec: dict[str, Any], catalog: dict[str, Any], semantic_sampler: Any) -> tuple[Any, float]:
    import numpy as np

    names = [str(name) for name in model.identity_names]
    if isinstance(spec.get("identity"), list):
        identity = np.asarray(spec["identity"], dtype=np.float32)
    else:
        if spec["variant"] == "body":
            identity, _ = _sample_body_identity(model, spec)
        else:
            identity = _sample_head_identity(model, spec, semantic_sampler)
        identity = _apply_vector_override(identity, spec.get("identity"), names)
    vertices = np.asarray(model(identity=identity), dtype=np.float64)
    measured = float(vertices[:, 1].max() - vertices[:, 1].min())
    return identity, measured


def _resolve_expression(model: Any, spec: dict[str, Any], semantic_sampler: Any) -> Any:
    import numpy as np

    names = [str(name) for name in model.expression_names]
    base = np.zeros(int(model.expression_dim), dtype=np.float32)
    if spec["expression"] != "neutral":
        sampler = semantic_sampler.ExpressionSampler(verbose=False)
        labels = {str(label).lower(): index for index, label in sampler.expression_label_mapping.items()}
        index = labels.get(str(spec["expression"]).lower())
        if index is None:
            raise ValueError(f"Unsupported semantic expression: {spec['expression']}")
        rng = np.random.default_rng(int(spec["seed"]) ^ 0x5EED)
        sampled = sampler.sample_expression(
            semantic_sampler.Expression(index), num_samples=1, rng=rng
        )[0]
        base = np.asarray(sampled, dtype=np.float32).reshape(-1) * float(spec["expression_strength"])
        if base.shape[0] != int(model.expression_dim):
            raise RuntimeError(
                f"Expression sampler produced {base.shape[0]} values, expected {model.expression_dim}"
            )
    result = _apply_vector_override(base, spec.get("expression_vector"), names)
    if result.shape[0] != int(model.expression_dim):
        raise ValueError("Expression vector size does not match the GNM model")
    return np.asarray(result, dtype=np.float32)


def _resolve_pose(model: Any, spec: dict[str, Any]) -> Any:
    import numpy as np

    joints = int(model.num_joints)
    values = np.zeros((joints, 3), dtype=np.float32)
    pose = spec.get("pose")
    if pose is None:
        return values
    if isinstance(pose, list):
        rows = np.asarray(pose, dtype=np.float32)
        if rows.shape != (joints, 3):
            raise ValueError(f"pose must have shape ({joints}, 3), got {rows.shape}")
        return rows
    if isinstance(pose, dict):
        names = [str(name) for name in model.joint_names]
        lookup = {name: index for index, name in enumerate(names)}
        for name, row in pose.items():
            index = lookup.get(str(name))
            if index is None:
                raise ValueError(f"Unknown joint: {name}")
            values[index] = np.asarray(row, dtype=np.float32)
        return values
    raise ValueError("pose must be a list of joint rotations or an object keyed by joint name")


def _rigid_inverse(matrix: Any) -> Any:
    import numpy as np

    matrix = np.asarray(matrix, dtype=np.float64)
    rotation = matrix[:3, :3]
    translation = matrix[:3, 3]
    result = np.eye(4, dtype=np.float64)
    result[:3, :3] = rotation.T
    result[:3, 3] = -rotation.T @ translation
    return result


def _skeleton(model: Any, identity: Any, rotations: Any, translation: Any, spec: dict[str, Any], gnm_common: Any, gnm_deformation_rig: Any, gnm_numpy: Any) -> dict[str, Any]:
    import numpy as np

    rig = getattr(model, "deformation_rig", None)
    use_helpers = bool(spec["helper_joints"]) and rig is not None and bool(getattr(rig, "has_helper_joints", False))
    joints_bind = np.asarray(model.joint_positions_bind_pose(identity), dtype=np.float64)
    parents = [int(value) for value in model.joint_parent_indices]
    if use_helpers:
        weights = np.asarray(rig.skinning_weights, dtype=np.float32)
        joint_names = [str(name) for name in rig.joint_names]
        rest_indices = np.asarray(rig.control_joint_indices, dtype=np.int64)
        for index in range(int(rig.num_control_joints), int(rig.num_deformation_joints)):
            parents.append(int(rest_indices[index]))
    else:
        weights = np.asarray(model.skinning_weights, dtype=np.float32)
        joint_names = [str(name) for name in model.joint_names]
        rest_indices = np.arange(int(model.num_joints), dtype=np.int64)

    bone_name_map: dict[str, str] = {}
    if spec.get("bone_naming") == "canonical":
        bone_name_map = {name: canonical_bone_name(name) for name in joint_names}
        joint_names = [bone_name_map[name] for name in joint_names]

    rotation_frame = getattr(gnm_numpy, "JointRotationFrame", None)
    if rotation_frame is not None and getattr(model, "rotation_frame", None) == rotation_frame.BONE_ALIGNED:
        world_rotations = model.bone_aligned_to_world_aligned_rotations(rotations)
    else:
        world_rotations = rotations
    control_world = np.asarray(
        gnm_common.joint_transforms_world(
            joints=joints_bind,
            rotations=world_rotations,
            translation=translation,
            joint_parent_indices=model.joint_parent_indices,
        ),
        dtype=np.float64,
    )
    if use_helpers:
        world = np.asarray(
            gnm_deformation_rig.deformation_joint_transforms_world(
                joint_transforms=control_world,
                rotations=world_rotations,
                bone_aligned_template_joint_orientations=model.bone_aligned_template_joint_orientations,
                deformation_rig=rig,
            ),
            dtype=np.float64,
        )
    else:
        world = control_world
    rest_positions = joints_bind[rest_indices]
    count = len(joint_names)
    inverse_bind = np.zeros((count, 4, 4), dtype=np.float64)
    for index in range(count):
        inverse_bind[index] = np.eye(4, dtype=np.float64)
        inverse_bind[index][:3, 3] = -rest_positions[index]
    local = np.zeros((count, 4, 4), dtype=np.float64)
    for index in range(count):
        parent = parents[index] if index < len(parents) else -1
        if parent < 0 or parent >= count:
            local[index] = world[index]
        else:
            local[index] = _rigid_inverse(world[parent]) @ world[index]
    return {
        "joint_names": joint_names,
        "parents": parents,
        "local_matrices": local,
        "inverse_bind_matrices": inverse_bind,
        "weights": weights,
        "bone_name_map": bone_name_map,
    }


def _build_catalog(models_dir: str) -> dict[str, Any]:
    import numpy as np

    gnm_numpy, _, _, semantic_sampler = _import_gnm()
    output: dict[str, Any] = {"kind": "character-gnm", "version": 1, "gnm_version": "4.0", "variants": {}}
    for variant in ("body", "head"):
        model = gnm_numpy.GNM.from_custom_file(
            os.path.join(models_dir, "gnm_body.npz" if variant == "body" else "gnm_head.npz")
        )
        names = [str(name) for name in model.identity_names]
        expression_names = [str(name) for name in model.expression_names]
        joint_names = [str(name) for name in model.joint_names]
        groups = {key: [] for key in ("skel", "body", "face", "teeth", "hand", "eyes")}
        for name in names:
            for key in groups:
                if name.startswith(key + "_"):
                    groups[key].append(name)
                    break
        expression_groups: dict[str, list[str]] = {}
        for name in expression_names:
            expression_groups.setdefault(name.rsplit("_", 1)[0], []).append(name)
        rig = model.deformation_rig
        deformation_names = [str(name) for name in rig.joint_names] if rig is not None else joint_names
        if rig is not None:
            deformation_parents = [
                index if index < int(rig.num_control_joints) else int(rig.control_joint_indices[index])
                for index in range(int(rig.num_deformation_joints))
            ]
        else:
            deformation_parents = [int(parent) for parent in model.joint_parent_indices]
        template = np.asarray(model.template_vertex_positions, dtype=np.float64)
        output["variants"][variant] = {
            "label": "Body" if variant == "body" else "Head",
            "vertices": int(model.num_vertices),
            "quads": int(np.asarray(model.quads).shape[0]),
            "triangles": int(np.asarray(model.triangles).shape[0]),
            "identity_dim": int(model.identity_dim),
            "expression_dim": int(model.expression_dim),
            "joints": int(model.num_joints),
            "deformation_joints": int(len(deformation_names)),
            "identity_groups": groups,
            "identity_names": names,
            "expression_groups": expression_groups,
            "expression_names": expression_names,
            "joint_names": joint_names,
            "joint_parents": [int(parent) for parent in model.joint_parent_indices],
            "deformation_joint_names": deformation_names,
            "deformation_joint_parents": deformation_parents,
            "mesh_components": [str(name) for name in model.mesh_component_names],
            "vertex_groups": [str(name) for name in model.vertex_group_names],
            "uv_tiles": [1001, 1002, 1003, 1004, 1005, 1006, 1007],
            "template_height": float(template[:, 1].max() - template[:, 1].min()),
        }
    labels = semantic_sampler.ExpressionSampler(verbose=False).expression_label_mapping
    preferred = [
        ("neutral", "Neutral"),
        ("happy", "Happy"),
        ("smile_wide", "Smile wide"),
        ("surprise", "Surprise"),
        ("squint", "Squint"),
        ("wink_left", "Wink left"),
        ("wink_right", "Wink right"),
        ("corners_down", "Sad"),
        ("pucker", "Pucker"),
        ("disgust", "Disgust"),
        ("snarl", "Snarl"),
        ("tongue_center", "Tongue out"),
    ]
    valid = {str(label).lower() for label in labels.values()}
    output["expressions"] = [
        {"id": key, "label": label}
        for key, label in preferred
        if key == "neutral" or key in valid
    ]
    output["semantic_expressions"] = {str(label): int(index) for index, label in labels.items()}
    output["gender"] = [
        {"id": "female", "label": "Female"},
        {"id": "male", "label": "Male"},
    ]
    output["ethnicity"] = [
        {"id": "middle_eastern", "label": "Middle Eastern"},
        {"id": "asian", "label": "Asian"},
        {"id": "white", "label": "White"},
        {"id": "black", "label": "Black"},
    ]
    output["exports"] = ["glb", "obj", "ply"]
    output["atlas"] = {"columns": 4, "rows": 2}
    return output


def generate(values: dict[str, Any], job_dir: str, models_dir: str) -> dict[str, Any]:
    import numpy as np

    started = time.time()
    catalog, presets = load_metadata()
    spec = build_spec(values, catalog, presets)
    gnm_numpy, gnm_common, gnm_deformation_rig, semantic_sampler = _import_gnm()
    variant_info = _variant_catalog(catalog, spec["variant"])
    model = _load_model(models_dir, spec["variant"])
    if int(model.identity_dim) != int(variant_info["identity_dim"]):
        raise RuntimeError("Installed GNM model does not match the runtime catalog")

    warnings: list[str] = []
    defaults = presets.get("defaults") or {}
    if spec["variant"] == "head":
        if abs(float(spec["height"]) - float(defaults.get("height", 1.7))) > 1e-9:
            warnings.append("height is ignored by the head variant")
        if abs(float(spec["build"]) - float(defaults.get("build", 1.0))) > 1e-9:
            warnings.append("build is ignored by the head variant")
        if abs(float(spec["face"]) - float(defaults.get("face", 1.0))) > 1e-9:
            warnings.append("face is ignored by the head variant")

    identity, measured_height = _resolve_identity(model, spec, catalog, semantic_sampler)
    expression = _resolve_expression(model, spec, semantic_sampler)
    pose = _resolve_pose(model, spec)
    translation = (
        np.asarray(spec["translation"], dtype=np.float32)
        if spec.get("translation") is not None
        else np.zeros(3, dtype=np.float32)
    )
    rotations = pose
    zero_rotations = np.zeros_like(rotations)

    bind_positions = np.asarray(
        model(identity=identity, expression=expression, rotations=zero_rotations, translation=np.zeros(3, dtype=np.float32)),
        dtype=np.float64,
    )
    posed_positions = np.asarray(
        model(identity=identity, expression=expression, rotations=rotations, translation=translation),
        dtype=np.float64,
    )
    triangles = np.asarray(model.triangles, dtype=np.int64)
    labels = classify_triangles(model, triangles)
    uvs, atlas_meta = pack_uvs(model, triangles, catalog.get("atlas"))
    palette = material_palette(spec, presets)
    exports = set(spec["exports"])
    os.makedirs(job_dir, exist_ok=True)
    files: list[str] = []

    skeleton = None
    if "glb" in exports and bool(spec["rig"]):
        skeleton = _skeleton(
            model,
            identity,
            rotations,
            translation,
            spec,
            gnm_common,
            gnm_deformation_rig,
            gnm_numpy,
        )

    if "glb" in exports:
        if skeleton is not None:
            glb = export_glb(
                triangles=triangles,
                bind_positions=bind_positions,
                labels=labels,
                uvs=uvs,
                palette=palette,
                skeleton=skeleton,
                use_materials=bool(spec["materials"]),
            )
        else:
            glb = export_glb(
                triangles=triangles,
                bind_positions=posed_positions,
                labels=labels,
                uvs=uvs,
                palette=palette,
                skeleton=None,
                use_materials=bool(spec["materials"]),
            )
        path = os.path.join(job_dir, "model.glb")
        with open(path, "wb") as handle:
            handle.write(glb)
        files.append("model.glb")

    if "obj" in exports:
        write_obj(
            os.path.join(job_dir, "model.obj"),
            triangles=triangles,
            positions=posed_positions,
            uvs=uvs,
            labels=labels,
        )
        files.append("model.obj")

    if "ply" in exports:
        write_ply(
            os.path.join(job_dir, "model.ply"),
            triangles=triangles,
            positions=posed_positions,
            uvs=uvs,
        )
        files.append("model.ply")

    recipe_payload = {
        "kind": "character-gnm",
        "version": 1,
        "preset": spec["preset"],
        "seed": spec["seed"],
        "variant": spec["variant"],
        "height": spec["height"],
        "build": spec["build"],
        "face": spec["face"],
        "expression": spec["expression"],
        "expression_strength": spec["expression_strength"],
        "skin_tone": spec["skin_tone"],
        "eye_color": spec["eye_color"],
        "gender": spec["gender"],
        "ethnicity": spec["ethnicity"],
        "materials": spec["materials"],
        "rig": spec["rig"],
        "helper_joints": spec["helper_joints"],
        "bone_naming": spec["bone_naming"],
        "exports": spec["exports"],
        "identity": rounded_array(identity, 6),
        "expression": rounded_array(expression, 6),
        "pose": rounded_array(rotations, 6),
        "translation": rounded_array(translation, 6),
        "resolved": {
            "gnm_version": str(getattr(model, "version", "")),
            "measured_height": round(measured_height, 5),
        },
    }
    write_json(os.path.join(job_dir, "recipe.json"), recipe_payload)

    joint_count = len(skeleton["joint_names"]) if skeleton is not None else 0
    used_materials = (
        [str(label) for label in dict.fromkeys(labels.tolist())]
        if spec["materials"]
        else ["default"]
    )
    summary = {
        "generator": "aigametools-character",
        "gnm_version": str(getattr(model, "version", "")),
        "variant": spec["variant"],
        "preset": spec["preset"],
        "seed": spec["seed"],
        "measured_height_m": round(measured_height, 5),
        "bounds": {
            "min": rounded_array(posed_positions.min(axis=0), 5),
            "max": rounded_array(posed_positions.max(axis=0), 5),
        },
        "vertices": int(model.num_vertices),
        "triangles": int(len(triangles)),
        "joints": joint_count,
        "helper_joints": bool(spec["helper_joints"]),
        "bone_naming": spec["bone_naming"],
        "bone_name_map": skeleton.get("bone_name_map", {}) if skeleton is not None else {},
        "rigged": bool(spec["rig"]),
        "materials": used_materials,
        "skin_tone": spec["skin_tone"],
        "eye_color": spec["eye_color"],
        "expression": spec["expression"],
        "atlas": atlas_meta,
        "exports": exports and sorted(exports) or [],
        "files": files + ["recipe.json", "summary.json"],
        "warnings": warnings,
        "elapsed_seconds": round(time.time() - started, 3),
    }
    write_json(os.path.join(job_dir, "summary.json"), summary)
    print(
        f"character: {spec['variant']} preset={spec['preset']} height={measured_height:.3f}m "
        f"triangles={len(triangles)} joints={joint_count} exports={','.join(sorted(exports))}"
    )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Headless GNM character generator")
    parser.add_argument("--job-dir")
    parser.add_argument("--output")
    parser.add_argument("--values")
    parser.add_argument("--models-dir")
    parser.add_argument("--catalog", action="store_true")
    parser.add_argument("--presets", action="store_true")
    parser.add_argument("--build-data", metavar="OUT_DIR")
    parser.add_argument("--smoke", metavar="OUT_DIR")
    args, _unknown = parser.parse_known_args(argv)
    try:
        if args.catalog:
            catalog, _ = load_metadata()
            print(json.dumps(catalog, ensure_ascii=False))
            return 0
        if args.presets:
            _, presets = load_metadata()
            print(json.dumps(presets, ensure_ascii=False))
            return 0
        models_dir = _models_dir(args.models_dir)
        if args.build_data:
            catalog = _build_catalog(models_dir)
            os.makedirs(args.build_data, exist_ok=True)
            write_json(os.path.join(args.build_data, "catalog.json"), catalog)
            print(os.path.join(args.build_data, "catalog.json"))
            return 0
        if args.smoke:
            values = _read_values(args.values) if args.values else {}
            generate(values, args.smoke, models_dir)
            return 0
        if not args.job_dir:
            raise ValueError("--job-dir is required")
        values = _read_values(args.values)
        generate(values, args.job_dir, models_dir)
        return 0
    except Exception as exc:
        print(f"character: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
