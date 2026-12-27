"""Parse and validate character tool values into a resolved GNM recipe."""

from __future__ import annotations

import copy
import json
import os
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT_NAMES = ("glb", "obj", "ply")
BOOL_KEYS = ("materials", "rig", "helper_joints")
BONE_NAMING_OPTIONS = ("gnm", "canonical")


def _load_json(name: str) -> dict[str, Any]:
    with open(os.path.join(HERE, name), encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError(f"{name} must contain a JSON object")
    return data


def load_metadata() -> tuple[dict[str, Any], dict[str, Any]]:
    return _load_json("catalog.json"), _load_json("presets.json")


def _parse_json(value: Any, label: str) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {label}: {exc}") from exc


def _as_bool(value: Any, label: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in ("true", "1", "yes", "on"):
            return True
        if lowered in ("false", "0", "no", "off"):
            return False
    if isinstance(value, (int, float)):
        return bool(value)
    raise ValueError(f"{label} must be a boolean")


def _as_float(value: Any, label: str, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc
    if not (low <= number <= high):
        raise ValueError(f"{label} must be between {low} and {high}")
    return number


def _as_int(value: Any, label: str, low: int, high: int) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be an integer")
    try:
        number = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be an integer") from exc
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"{label} must be an integer")
    if not (low <= number <= high):
        raise ValueError(f"{label} must be between {low} and {high}")
    return number


def parse_exports(value: Any) -> list[str]:
    fallback = ["glb"]
    if value is None or value == "":
        return fallback
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return fallback
        if text.startswith("["):
            parsed = _parse_json(text, "exports")
            if not isinstance(parsed, list):
                raise ValueError("exports must be a list")
            items = [str(item).strip().lower() for item in parsed if str(item).strip()]
        else:
            items = [part.strip().lower() for part in text.split(",") if part.strip()]
    elif isinstance(value, (list, tuple)):
        items = [str(item).strip().lower() for item in value if str(item).strip()]
    else:
        raise ValueError("exports must be a list of export names")
    if not items:
        return fallback
    unknown = [item for item in items if item not in EXPORT_NAMES]
    if unknown:
        raise ValueError(
            f"Unsupported export(s): {', '.join(unknown)} (available: {', '.join(EXPORT_NAMES)})"
        )
    return list(dict.fromkeys(items))


def _load_recipe_file(path: str) -> dict[str, Any]:
    if not os.path.isfile(path):
        raise ValueError(f"recipe_file not found: {path}")
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid recipe JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("recipe_file must contain a JSON object")
    kind = data.get("kind")
    if kind and kind != "character-gnm":
        raise ValueError(f"Unsupported recipe kind: {kind}")
    return dict(data)


def _preset_map(presets: dict[str, Any]) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for item in presets.get("presets") or []:
        if isinstance(item, dict) and item.get("id"):
            result[str(item["id"])] = item
    return result


def _option_ids(items: Any) -> set[str]:
    return {
        str(item.get("id"))
        for item in (items or [])
        if isinstance(item, dict) and item.get("id")
    }


def _override_identity(value: Any, variant: dict[str, Any]) -> dict[str, float] | list[float] | None:
    if value is None or value == "":
        return None
    parsed = _parse_json(value, "identity")
    if parsed is None:
        return None
    if isinstance(parsed, list):
        if len(parsed) != int(variant["identity_dim"]):
            raise ValueError(
                f"identity must have {variant['identity_dim']} values for {variant.get('label', 'variant')}"
            )
        return [float(item) for item in parsed]
    if isinstance(parsed, dict):
        names = set(str(name) for name in variant.get("identity_names") or [])
        result: dict[str, float] = {}
        for name, item in parsed.items():
            key = str(name)
            if key not in names:
                raise ValueError(f"Unknown identity control: {key}")
            result[key] = float(item)
        return result
    raise ValueError("identity must be a list or an object keyed by control name")


def _expression_override(value: Any, variant: dict[str, Any]) -> dict[str, float] | list[float] | None:
    if value is None or value == "":
        return None
    parsed = _parse_json(value, "expression_vector")
    if parsed is None:
        return None
    if isinstance(parsed, list):
        if len(parsed) != int(variant["expression_dim"]):
            raise ValueError(
                f"expression_vector must have {variant['expression_dim']} values"
            )
        return [float(item) for item in parsed]
    if isinstance(parsed, dict):
        names = set(str(name) for name in variant.get("expression_names") or [])
        result: dict[str, float] = {}
        for name, item in parsed.items():
            key = str(name)
            if key not in names:
                raise ValueError(f"Unknown expression control: {key}")
            result[key] = float(item)
        return result
    raise ValueError("expression_vector must be a list or an object keyed by control name")


def _pose_override(value: Any, variant: dict[str, Any]) -> list[list[float]] | dict[str, list[float]] | None:
    if value is None or value == "":
        return None
    parsed = _parse_json(value, "pose")
    if parsed is None:
        return None
    joints = int(variant["joints"])
    if isinstance(parsed, list):
        if len(parsed) == joints:
            rows = parsed
        elif len(parsed) == joints * 3 and all(isinstance(item, (int, float)) for item in parsed):
            rows = [parsed[index * 3:index * 3 + 3] for index in range(joints)]
        else:
            raise ValueError(f"pose must contain {joints} joint rotations")
        result: list[list[float]] = []
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) != 3:
                raise ValueError("Each pose row must contain 3 axis-angle values")
            result.append([float(item) for item in row])
        return result
    if isinstance(parsed, dict):
        names = set(str(name) for name in variant.get("joint_names") or [])
        result_dict: dict[str, list[float]] = {}
        for name, row in parsed.items():
            key = str(name)
            if key not in names:
                raise ValueError(f"Unknown joint: {key}")
            if not isinstance(row, (list, tuple)) or len(row) != 3:
                raise ValueError(f"Pose for {key} must contain 3 axis-angle values")
            result_dict[key] = [float(item) for item in row]
        return result_dict
    raise ValueError("pose must be a list of joint rotations or an object keyed by joint name")


def _translation_override(value: Any) -> list[float] | None:
    if value is None or value == "":
        return None
    parsed = _parse_json(value, "translation")
    if parsed is None:
        return None
    if not isinstance(parsed, (list, tuple)) or len(parsed) != 3:
        raise ValueError("translation must contain 3 numbers")
    return [float(item) for item in parsed]


def _clean_inline(values: dict[str, Any], presets: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in values.items():
        if key in ("wait", "quiet", "timeout", "advanced", "pipeline_id", "raise_on_error", "output", "job_dir", "values"):
            continue
        if value is None or value == "":
            continue
        result[key] = value
    for key in BOOL_KEYS:
        if key in values:
            result[key] = values[key]
    return result


def build_spec(
    values: dict[str, Any],
    catalog: dict[str, Any] | None = None,
    presets: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(values, dict):
        raise ValueError("Tool values must be an object")
    if catalog is None or presets is None:
        loaded_catalog, loaded_presets = load_metadata()
        catalog = catalog or loaded_catalog
        presets = presets or loaded_presets

    defaults = copy.deepcopy(presets.get("defaults") or {})
    inline = _clean_inline(values, presets)
    recipe_file = values.get("recipe_file")
    file_data = _load_recipe_file(str(recipe_file)) if recipe_file else {}

    preset_id = str(
        inline.get("preset")
        or file_data.get("preset")
        or defaults.get("preset")
        or "neutral"
    )
    available_presets = _preset_map(presets)
    if preset_id not in available_presets:
        raise ValueError(
            f"Unknown preset: {preset_id} (available: {', '.join(sorted(available_presets))})"
        )

    merged: dict[str, Any] = copy.deepcopy(defaults)
    merged["preset"] = preset_id
    merged.update(copy.deepcopy(available_presets[preset_id].get("recipe") or {}))
    for key, value in file_data.items():
        if key in ("kind", "version", "name", "resolved"):
            continue
        merged[key] = copy.deepcopy(value)
    merged.update(inline)

    variant_id = str(merged.get("variant") or "body").strip().lower()
    variants = catalog.get("variants") or {}
    if variant_id not in variants:
        raise ValueError(
            f"Unknown variant: {variant_id} (available: {', '.join(sorted(variants))})"
        )
    variant = variants[variant_id]

    seed = _as_int(merged.get("seed", defaults.get("seed", 42)), "seed", 0, 2147483647)
    height = _as_float(merged.get("height", 1.7), "height", 1.45, 2.1)
    build = _as_float(merged.get("build", 1.0), "build", 0.0, 2.0)
    face = _as_float(merged.get("face", 1.0), "face", 0.0, 2.0)
    expression_strength = _as_float(
        merged.get("expression_strength", 1.0), "expression_strength", 0.0, 2.0
    )

    expression_ids = {str(item.get("id")) for item in catalog.get("expressions") or []}
    expression = str(merged.get("expression") or "neutral").strip().lower()
    if expression not in expression_ids:
        raise ValueError(
            f"Unknown expression: {expression} (available: {', '.join(sorted(expression_ids))})"
        )

    skin_tones = _option_ids(presets.get("skin_tones"))
    skin_tone = str(merged.get("skin_tone") or "medium").strip().lower()
    if skin_tone not in skin_tones:
        raise ValueError(
            f"Unknown skin_tone: {skin_tone} (available: {', '.join(sorted(skin_tones))})"
        )
    eye_colors = _option_ids(presets.get("eye_colors"))
    eye_color = str(merged.get("eye_color") or "brown").strip().lower()
    if eye_color not in eye_colors:
        raise ValueError(
            f"Unknown eye_color: {eye_color} (available: {', '.join(sorted(eye_colors))})"
        )

    genders = _option_ids(catalog.get("gender"))
    gender = str(merged.get("gender") or "female").strip().lower()
    if gender not in genders:
        raise ValueError(f"Unknown gender: {gender} (available: {', '.join(sorted(genders))})")
    ethnicities = _option_ids(catalog.get("ethnicity"))
    ethnicity = str(merged.get("ethnicity") or "white").strip().lower()
    if ethnicity not in ethnicities:
        raise ValueError(
            f"Unknown ethnicity: {ethnicity} (available: {', '.join(sorted(ethnicities))})"
        )

    booleans = {
        key: _as_bool(merged.get(key, defaults.get(key, True)), key) for key in BOOL_KEYS
    }
    bone_naming = str(merged.get("bone_naming") or defaults.get("bone_naming") or "gnm").strip().lower()
    if bone_naming not in BONE_NAMING_OPTIONS:
        raise ValueError(
            f"Unknown bone_naming: {bone_naming} (available: {', '.join(BONE_NAMING_OPTIONS)})"
        )
    exports = parse_exports(merged.get("exports", defaults.get("exports")))
    identity = _override_identity(merged.get("identity"), variant)
    expression_vector = _expression_override(merged.get("expression_vector"), variant)
    pose = _pose_override(merged.get("pose"), variant)
    translation = _translation_override(merged.get("translation"))

    return {
        "kind": "character-gnm",
        "version": 1,
        "preset": preset_id,
        "seed": seed,
        "variant": variant_id,
        "height": height,
        "build": build,
        "face": face,
        "expression": expression,
        "expression_strength": expression_strength,
        "skin_tone": skin_tone,
        "eye_color": eye_color,
        "gender": gender,
        "ethnicity": ethnicity,
        "materials": booleans["materials"],
        "rig": booleans["rig"],
        "helper_joints": booleans["helper_joints"],
        "bone_naming": bone_naming,
        "exports": exports,
        "identity": identity,
        "expression_vector": expression_vector,
        "pose": pose,
        "translation": translation,
    }


def parse_recipe_file(path: str) -> dict[str, Any]:
    return _load_recipe_file(path)


def canonical_bone_name(name: str) -> str:
    """Convert a GNM joint name to the app's Mesh2Motion-style canonical name."""
    import re

    raw = str(name)
    if raw == "hips":
        return "pelvis"
    if raw in ("left_eye", "right_eye"):
        return "eye_" + ("l" if raw.startswith("left") else "r")
    spine = re.fullmatch(r"spine_([1-9]\d*)", raw)
    if spine:
        return f"spine_{int(spine.group(1)):02d}"
    if raw == "neck":
        return "neck_01"
    if raw == "head":
        return "head"
    twist = re.fullmatch(r"(left|right)_(arm|elbow|leg|knee)_twist_(\d+)", raw)
    if twist:
        side = "l" if twist.group(1) == "left" else "r"
        part = {
            "arm": "upperarm",
            "elbow": "lowerarm",
            "leg": "thigh",
            "knee": "calf",
        }[twist.group(2)]
        return f"{part}_twist_{int(twist.group(3)):02d}_{side}"
    finger = re.fullmatch(
        r"(left|right)_hand_(thumb|index|middle|ring|pinky)_(\d+)", raw
    )
    if finger:
        side = "l" if finger.group(1) == "left" else "r"
        return f"{finger.group(2)}_{int(finger.group(3)):02d}_{side}"
    simple = {
        "left_shoulder": "clavicle_l",
        "right_shoulder": "clavicle_r",
        "left_arm": "upperarm_l",
        "right_arm": "upperarm_r",
        "left_elbow": "lowerarm_l",
        "right_elbow": "lowerarm_r",
        "left_hand": "hand_l",
        "right_hand": "hand_r",
        "left_leg": "thigh_l",
        "right_leg": "thigh_r",
        "left_knee": "calf_l",
        "right_knee": "calf_r",
        "left_foot": "foot_l",
        "right_foot": "foot_r",
        "left_toe_base": "ball_l",
        "right_toe_base": "ball_r",
    }
    return simple.get(raw, raw)
