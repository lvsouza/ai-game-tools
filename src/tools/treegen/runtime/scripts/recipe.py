"""Build the TreeGen JS spec from tool values.

The SDK passes recipe controls either inline (`recipe`), through a JSON file
(`recipe_file`, used for large recipes with embedded textures/paint), or as
loose top-level overrides. Exports and options are separate objects.
"""

from __future__ import annotations

import json
import os
from typing import Any

CONTROL_KEYS = {
    "recipe",
    "recipe_file",
    "kind",
    "mode",
    "exports",
    "options",
    "output_format",
    "source_job",
    "wait",
    "quiet",
    "timeout",
    "advanced",
    "pipeline_id",
    "raise_on_error",
}

OPTION_KEYS = {
    "lod",
    "engine",
    "rig",
    "shader_wind",
    "leaves",
    "growth",
    "wind",
    "collision",
    "cutout",
    "maps",
    "shader_graph",
    "atlas",
    "sprites",
    "snapshot",
    "impostor",
}

DEFAULT_EXPORTS = ["glb"]
GROUND_EXPORTS = ["glb", "maps", "ground_json"]
PROJECT_KEYS = {"kind", "version", "name", "lod"}
GROUND_FIELDS = {
    "preset",
    "soil",
    "quality",
    "seed",
    "size",
    "density",
    "height",
    "width",
    "bend",
    "patchiness",
    "dryness",
    "variation",
    "wind",
    "green",
    "tips",
}


def _parse_json(value: Any, label: str, *, required: bool = True) -> Any:
    if not isinstance(value, str):
        return value
    text = value.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        if not required and not text.startswith(("{", "[")):
            return value
        raise ValueError(f"Invalid JSON in {label}: {exc}") from exc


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
    if isinstance(data.get("recipe"), dict):
        data = data["recipe"]
    return data


def _file_lod(path: str) -> dict[str, Any] | None:
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return None
    lod = data.get("lod") if isinstance(data, dict) else None
    return dict(lod) if isinstance(lod, dict) else None


def _clean_recipe(data: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any] | None]:
    cleaned = dict(data)
    lod = cleaned.pop("lod", None)
    for key in ("kind", "version", "name"):
        cleaned.pop(key, None)
    return cleaned, dict(lod) if isinstance(lod, dict) else None


def _parse_exports(value: Any, default: list[str] | None = None) -> list[str]:
    fallback = list(default or DEFAULT_EXPORTS)
    if value is None or value == "":
        return fallback
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            parsed = _parse_json(text, "exports")
            if not isinstance(parsed, list):
                raise ValueError("exports must be a list of export names")
            return [str(item) for item in parsed] or fallback
        return [part.strip() for part in text.split(",") if part.strip()] or fallback
    if isinstance(value, (list, tuple)):
        names = [str(item).strip() for item in value if str(item).strip()]
        return names or fallback
    raise ValueError("exports must be a list of export names")


def _parse_options(value: Any) -> dict[str, Any]:
    if value is None or value == "":
        return {}
    parsed = _parse_json(value, "options")
    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise ValueError("options must be a JSON object")
    return dict(parsed)


def _build_ground_spec(values: dict[str, Any]) -> dict[str, Any]:
    ground: dict[str, Any] = {}
    for key in GROUND_FIELDS:
        value = values.get(key)
        if value is None or value == "":
            continue
        if key in {"seed", "density"}:
            ground[key] = int(value)
        elif key in {"size", "height", "width", "bend", "patchiness", "dryness", "variation", "wind"}:
            ground[key] = float(value)
        else:
            ground[key] = str(value)
    raw_options = _parse_options(values.get("options"))
    resolution = values.get("resolution", raw_options.get("resolution", 512))
    try:
        resolution = int(resolution)
    except (TypeError, ValueError) as exc:
        raise ValueError("resolution must be an integer") from exc
    options = {k: v for k, v in raw_options.items() if k != "resolution"}
    options["resolution"] = resolution
    exports = _parse_exports(values.get("exports"), GROUND_EXPORTS)
    exports = ["glb" if item == "tile" else item for item in exports]
    return {"mode": "ground", "ground": ground, "exports": exports, "options": options}


def build_spec(values: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(values, dict):
        raise ValueError("Tool values must be an object")
    if str(values.get("mode") or "").strip().lower() in {"ground", "grass", "grass_tile", "ground_tile"}:
        return _build_ground_spec(values)
    recipe: dict[str, Any] = {}
    recipe_file = values.get("recipe_file")
    file_lod = _file_lod(str(recipe_file)) if recipe_file else None
    if recipe_file:
        cleaned, lod = _clean_recipe(_load_recipe_file(str(recipe_file)))
        recipe.update(cleaned)
        if lod and file_lod is None:
            file_lod = lod
    inline = _parse_json(values.get("recipe"), "recipe")
    inline_lod = None
    if inline:
        if not isinstance(inline, dict):
            raise ValueError("recipe must be a JSON object")
        cleaned, inline_lod = _clean_recipe(inline)
        recipe.update(cleaned)

    options = _parse_options(values.get("options"))
    lod = file_lod or inline_lod
    if lod and "lod" not in options:
        options["lod"] = lod
    for key, value in values.items():
        if key in CONTROL_KEYS:
            continue
        if value is None:
            continue
        if key in OPTION_KEYS and key != "growth":
            parsed = _parse_json(value, key, required=False)
            if key == "collision" or key == "cutout":
                options[key] = parsed
            elif isinstance(parsed, dict) and isinstance(options.get(key), dict):
                options[key] = {**options[key], **parsed}
            else:
                options[key] = parsed
            continue
        recipe[key] = value

    if not recipe.get("species"):
        raise ValueError("Recipe requires a species (e.g. species='English Oak')")
    exports = _parse_exports(values.get("exports"))
    return {"recipe": recipe, "exports": exports, "options": options}


def build_data_spec(values: dict[str, Any]) -> dict[str, Any]:
    """Normalize values stored in a previous recipe.json project file."""
    if not isinstance(values, dict):
        raise ValueError("Recipe must be a JSON object")
    cleaned = {key: value for key, value in values.items() if key not in CONTROL_KEYS}
    return {"recipe": cleaned}
