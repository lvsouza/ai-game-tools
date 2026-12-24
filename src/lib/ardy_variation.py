"""Helpers shared by the server adapter and CLI for ARDY editor variations."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

_ANIMATION_DURATION_RE = re.compile(r"@\s*([0-9]+(?:\.[0-9]+)?)\s*s?\s*$")


def model_fps(model: str | None) -> int:
    key = str(model or "").strip().lower()
    if key.startswith("core"):
        return 20
    if key.startswith("g1"):
        return 25
    return 30


def _slug_id(index: int) -> str:
    return f"anim-{index + 1}"


def parse_animation_specs(
    specs: list[str],
    default_duration: float,
    fps: int,
    max_seconds: float = 10.0,
) -> list[dict[str, Any]]:
    max_prompt = float(max_seconds or 10.0)
    animations: list[dict[str, Any]] = []
    for index, raw in enumerate(specs):
        spec = str(raw or "").strip()
        if not spec:
            continue
        if "=" in spec:
            name_part, body = spec.split("=", 1)
            name = name_part.strip() or f"Animation {index + 1}"
        else:
            name = f"Animation {index + 1}"
            body = spec
        prompts: list[dict[str, Any]] = []
        start = 0
        for raw_prompt in body.split("|"):
            text = raw_prompt.strip()
            if not text:
                continue
            duration = float(default_duration)
            match = _ANIMATION_DURATION_RE.search(text)
            if match:
                duration = float(match.group(1))
                text = text[: match.start()].strip()
            if not text:
                continue
            if not 0.5 <= duration <= max_prompt + 1e-6:
                raise ValueError(
                    f"animation {name!r}: prompt duration must be between 0.5s and {max_prompt:g}s"
                )
            frames = max(1, int(round(duration * fps)))
            prompts.append(
                {
                    "startFrame": start,
                    "endFrame": start + frames,
                    "text": text,
                }
            )
            start += frames
        if not prompts:
            raise ValueError(f"animation {name!r} has no prompts")
        animations.append(
            {
                "id": _slug_id(index),
                "name": name,
                "fps": fps,
                "frames": start,
                "prompts": prompts,
                "markers": [],
            }
        )
    if not animations:
        raise ValueError("no --animation specs were provided")
    return animations


def _manifest_from_editor_file(
    path: str, fps: int, max_seconds: float | None = None
) -> dict[str, Any]:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as error:
        raise ValueError(f"invalid ARDY editor manifest: {error}")
    if not isinstance(data, dict):
        raise ValueError("invalid ARDY editor manifest: expected an object")
    kind = str(data.get("kind") or "generate")
    if kind == "export":
        return {
            "version": 2,
            "kind": "export",
            "timeline": data.get("timeline") or {},
            "final": True,
        }
    raw_max = data.get("maxPromptSeconds", data.get("max_prompt_seconds"))
    limit_value = max_seconds if max_seconds is not None else (raw_max or 10.0)
    limit = max(1.0, min(60.0, float(limit_value or 10.0)))
    animations = [item for item in (data.get("animations") or []) if isinstance(item, dict)]
    if not animations:
        raise ValueError("ARDY editor manifest has no animations")
    normalized: list[dict[str, Any]] = []
    for index, item in enumerate(animations):
        item_fps = int(item.get("fps") or fps) or fps
        item_name = str(item.get("name") or f"Animation {index + 1}")
        prompts: list[dict[str, Any]] = []
        for prompt in item.get("prompts") or []:
            if not isinstance(prompt, dict):
                continue
            text = str(prompt.get("text") or "").strip()
            if not text:
                continue
            start = int(round(float(prompt.get("startFrame", 0))))
            end = int(round(float(prompt.get("endFrame", 0))))
            if end > start and (end - start) / max(1, item_fps) > limit + 1e-6:
                raise ValueError(
                    f"animation {item_name!r}: prompt duration must be between 0.5s and {limit:g}s"
                )
            prompts.append(
                {
                    "startFrame": start,
                    "endFrame": end,
                    "text": text,
                }
            )
        if not prompts:
            continue
        frames = int(item.get("frames") or max(p["endFrame"] for p in prompts))
        normalized.append(
            {
                "id": str(item.get("id") or _slug_id(index)),
                "name": item_name,
                "fps": item_fps,
                "frames": max(1, frames),
                "inPlace": bool(item.get("inPlace") or item.get("in_place")),
                "prompts": prompts,
                "markers": item.get("markers") or [],
            }
        )
    if not normalized:
        raise ValueError("ARDY editor manifest has no non-empty prompts")
    requested = [item["id"] for item in normalized]
    return {
        "version": 2,
        "kind": "generate",
        "animationId": requested[0],
        "requested": requested,
        "fps": fps,
        "maxPromptSeconds": limit,
        "animations": normalized,
        "final": True,
    }


def build_cli_variation(
    values: dict[str, Any],
    folder: str,
    *,
    final: bool = True,
    single_animation: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Build and write a variation manifest from CLI fields.

    Returns ``(values_with_variation_path, manifest)`` or ``None`` when the
    values do not use the CLI animation/editor-manifest fields.
    """
    if values.get("variation"):
        return None
    editor_file = values.get("editor_manifest")
    animation_values = values.get("animation")
    if not editor_file and not animation_values:
        return None
    fps = model_fps(str(values.get("model") or "soma"))
    raw_max = values.get("max_prompt_seconds")
    max_seconds = None
    if raw_max not in (None, ""):
        try:
            max_seconds = max(1.0, min(60.0, float(raw_max)))
        except (TypeError, ValueError):
            raise ValueError("max_prompt_seconds must be a number between 1 and 60")
    if editor_file:
        manifest = _manifest_from_editor_file(str(editor_file), fps, max_seconds)
    else:
        specs = (
            [str(item) for item in animation_values]
            if isinstance(animation_values, (list, tuple))
            else [str(animation_values)]
        )
        duration = float(values.get("duration") or 5.0)
        limit = max_seconds if max_seconds is not None else 10.0
        animations = parse_animation_specs(specs, duration, fps, limit)
        in_place = bool(values.get("in_place") or values.get("inPlace"))
        for animation in animations:
            animation["inPlace"] = in_place
        requested = [item["id"] for item in animations]
        manifest = {
            "version": 2,
            "kind": "generate",
            "animationId": requested[0],
            "requested": requested,
            "fps": fps,
            "maxPromptSeconds": limit,
            "animations": animations,
        }
    if single_animation:
        requested = manifest.get("requested")
        if isinstance(requested, list) and len(requested) > 1:
            raise ValueError("--append-job accepts one animation per variation")
    if manifest.get("kind") == "generate":
        manifest["final"] = bool(final)
        if max_seconds is not None:
            manifest["maxPromptSeconds"] = max_seconds
        if values.get("in_place") or values.get("inPlace"):
            for animation in manifest.get("animations") or []:
                if isinstance(animation, dict):
                    animation["inPlace"] = True
    os.makedirs(folder, exist_ok=True)
    manifest_path = os.path.join(folder, "cli-variation.json")
    Path(manifest_path).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    next_values = dict(values)
    next_values["variation"] = manifest_path
    return next_values, manifest
