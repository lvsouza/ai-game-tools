"""TreeGen Studio control from Python (aigametools.vegetation).

Generates procedural trees and plants in the container with the full
ProcThreeTree recipe and headless export operations. One call creates one
job; extra outputs are produced in the same job.

    import aigametools
    job = aigametools.vegetation.tree(
        species="English Oak", seed=42, height=12,
        exports=["glb", "lods", "engine", "maps"],
        options={"lod": {"profile": "game", "count": 3, "collision": "branches"}},
    )
"""

from __future__ import annotations

import json
import os
import urllib.parse
from pathlib import Path
from typing import Any

from . import _client
from ._tools import call_tool

SUPPORTED_EXPORTS = [
    "glb", "gltf", "obj", "obj_mesh", "ptt", "ply", "stl", "fbx", "usdz",
    "shader_wind", "lods", "engine", "maps", "rig", "shader_graph", "leaves",
    "growth", "collision", "atlas", "sprites", "snapshot",
]


def _get(path: str, params: dict[str, Any] | None = None) -> Any:
    clean = {
        str(key): value
        for key, value in (params or {}).items()
        if value is not None and value != ""
    }
    if clean:
        path += "?" + urllib.parse.urlencode(clean, doseq=True)
    return _client.request_json("GET", path)


def _job_recipe_path(job: Any) -> str:
    if isinstance(job, (str, Path)):
        candidate = os.fspath(job)
        if os.path.isfile(candidate):
            return os.path.abspath(candidate)
        raise ValueError(f"recipe file not found: {candidate}")
    if hasattr(job, "artifacts"):
        if getattr(job, "status", "") == "queued":
            try:
                job.refresh()
            except Exception:
                pass
        for artifact in job.artifacts:
            name = str(getattr(artifact, "name", ""))
            path = str(getattr(artifact, "path", ""))
            if (name == "recipe.json" or name.endswith("-recipe.json")) and path:
                return path
        raise ValueError("Job has no recipe.json artifact to reuse")
    raise TypeError("job must be a Job with a recipe.json artifact or a recipe file path")


def _recipe_values(recipe: Any, recipe_file: Any, job: Any) -> dict[str, Any]:
    values: dict[str, Any] = {}
    file_value = recipe_file
    if job is not None and file_value is None and recipe is None:
        file_value = _job_recipe_path(job)
    if isinstance(recipe, (str, os.PathLike)):
        if file_value is not None:
            raise ValueError("Provide recipe as a dict or recipe_file, not both")
        file_value = os.fspath(recipe)
        recipe = None
    if isinstance(recipe, Path):
        file_value = os.fspath(recipe)
        recipe = None
    if file_value is not None:
        values["recipe_file"] = file_value
    if recipe is not None:
        if not isinstance(recipe, dict):
            raise TypeError("recipe must be a dict")
        values["recipe"] = dict(recipe)
    return values


def _controls(overrides: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in overrides.items() if value is not None}


def _submit(
    *,
    recipe: Any = None,
    recipe_file: Any = None,
    job: Any = None,
    exports: Any = None,
    options: dict[str, Any] | None = None,
    controls: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
):
    values = _recipe_values(recipe, recipe_file, job)
    values.update(_controls(controls or {}))
    if exports is not None:
        values["exports"] = list(exports) if isinstance(exports, (list, tuple)) else exports
    if options:
        values["options"] = options
    return call_tool(
        "vegetation.tree",
        wait=wait,
        quiet=quiet,
        timeout=timeout,
        advanced=advanced,
        raise_on_error=raise_on_error,
        pipeline_id=pipeline_id,
        **values,
    )


# --------------------------------------------------------------- discovery
def catalog(
    query: str | dict[str, Any] | None = None,
    *,
    kind: str | None = None,
    variant: str | None = None,
    tags: list[str] | str | None = None,
    scope: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
    **extra: Any,
) -> list[dict[str, Any]]:
    """Search the TreeGen catalog (species, variants, families, tags)."""
    params: dict[str, Any] = {"kind": kind, "variant": variant, "tags": tags, "scope": scope, "limit": limit, "offset": offset}
    if isinstance(query, dict):
        params.update(query)
    elif query:
        params["q"] = str(query)
    params.update(extra)
    data = _get("/api/vegetation/catalog", params)
    if isinstance(data, dict):
        return list(data.get("items") or [])
    return list(data or [])


def schema(species: str | None = None) -> dict[str, Any]:
    """Return TreeGen controls: limits, options, enums, defaults and (with a species) its preset recipe."""
    return _get("/api/vegetation/schema", {"species": species})


def preset(species: str) -> dict[str, Any]:
    """Return the resolved default recipe for a species."""
    data = _get("/api/vegetation/preset", {"species": species})
    if isinstance(data, dict) and isinstance(data.get("preset"), dict):
        return dict(data["preset"])
    if isinstance(data, dict) and isinstance(data.get("recipe"), dict):
        return dict(data["recipe"])
    return dict(data)


# ------------------------------------------------------------- generation
def tree(
    *,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    exports: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Generate a tree/plant with full TreeGen recipe control and exports.

    `controls` are recipe overrides (species, seed, height, variant, growth,
    phenology, epiphytes, deadStubs, branchSketch, rootSite, images, shader,
    paint, leafSource, barkSource, colors, numeric shape controls...).
    `exports` also includes atlas, lods (with impostor system), sprites and
    snapshot; these use headless-gl WebGL2 (TREEGEN_RENDERER=auto|gpu|cpu).
    """
    return _submit(
        recipe=recipe,
        recipe_file=recipe_file,
        job=job,
        exports=exports,
        options=options,
        controls=controls,
        wait=wait,
        quiet=quiet,
        timeout=timeout,
        advanced=advanced,
        raise_on_error=raise_on_error,
        pipeline_id=pipeline_id,
    )


def lods(
    *,
    profile: str = "game",
    count: int = 3,
    system: str = "none",
    thresholds: list[float] | None = None,
    hysteresis: float | None = None,
    collision: str = "none",
    format: str = "glb",
    zip: bool = False,
    impostor: dict[str, Any] | None = None,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Generate a LOD bundle (mesh levels + optional impostor atlas).

    system: none (mesh levels only) or depth/ring/sphere/latitude/nearest/
    billboard/ringBlend (bakes the impostor atlas in the same job).
    impostor: optional impostor settings (grid, tile, supersample, yaw, pitch...).
    """
    merged = dict(options or {})
    lod = dict(merged.get("lod") or {})
    lod.update(
        {
            key: value
            for key, value in {
                **(impostor or {}),
                "profile": profile,
                "count": count,
                "system": system,
                "thresholds": thresholds,
                "hysteresis": hysteresis,
                "collision": collision,
                "format": format,
                "zip": True if zip else None,
            }.items()
            if value is not None
        }
    )
    merged["lod"] = lod
    return _submit(
        recipe=recipe,
        recipe_file=recipe_file,
        job=job,
        exports=["lods"],
        options=merged,
        controls=controls,
        wait=wait,
        quiet=quiet,
        timeout=timeout,
        advanced=advanced,
        raise_on_error=raise_on_error,
        pipeline_id=pipeline_id,
    )


def engine(
    *,
    nanite: bool = False,
    profile: str = "game",
    count: int = 3,
    system: str | None = None,
    thresholds: list[float] | None = None,
    hysteresis: float | None = None,
    collision: str = "branches",
    wind: dict[str, Any] | None = None,
    cutout: bool = False,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Produce a .treegen (TGE1) package: LODs, materials, wind, collision, optional Nanite."""
    merged = dict(options or {})
    engine_opts = dict(merged.get("engine") or {})
    engine_opts.update(
        {
            key: value
            for key, value in {
                "nanite": nanite,
                "profile": profile,
                "count": count,
                "system": system,
                "thresholds": thresholds,
                "hysteresis": hysteresis,
                "collision": collision,
                "wind": wind,
                "cutout": cutout or None,
            }.items()
            if value is not None
        }
    )
    merged["engine"] = engine_opts
    return _submit(
        recipe=recipe,
        recipe_file=recipe_file,
        job=job,
        exports=["engine"],
        options=merged,
        controls=controls,
        wait=wait,
        quiet=quiet,
        timeout=timeout,
        advanced=advanced,
        raise_on_error=raise_on_error,
        pipeline_id=pipeline_id,
    )


def maps(
    *,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Export PBR texture maps (albedo/normal/ORM, channels, height, opacity) as ZIP."""
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["maps"], options=options,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def rig(
    *,
    max_bones: int = 64,
    profile: str = "full",
    format: str = "glb",
    wind_clip: bool = False,
    wind: dict[str, Any] | None = None,
    collision: str = "none",
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Create a skeletal rigged GLB/glTF model with an optional wind animation clip."""
    merged = dict(options or {})
    rig_opts = dict(merged.get("rig") or {})
    rig_opts.update(
        {
            key: value
            for key, value in {
                "max_bones": max_bones,
                "profile": profile,
                "format": format,
                "wind_clip": wind_clip,
                "wind": wind,
                "collision": collision,
            }.items()
            if value is not None
        }
    )
    merged["rig"] = rig_opts
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["rig"], options=merged,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def shader_graph(
    *,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Export the recipe shader graph and GLSL source as a ZIP."""
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["shader_graph"], options=options,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def leaves(
    *,
    profile: str = "full",
    count: int = 1,
    hysteresis: float | None = None,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Export tree-local leaf transforms and IDs per LOD as JSON."""
    merged = dict(options or {})
    opts = dict(merged.get("leaves") or {})
    opts.update(
        {"profile": profile, "count": count, "system": "none"}
        | ({"hysteresis": hysteresis} if hysteresis is not None else {})
    )
    merged["leaves"] = opts
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["leaves"], options=merged,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def growth(
    *,
    history: bool = False,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Run TreeGen growth simulation and export its JSON report."""
    merged = dict(options or {})
    merged["growth"] = {**(merged.get("growth") or {}), "history": bool(history)}
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["growth"], options=merged,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def collision(
    *,
    mode: str = "trunk",
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Export collision capsules JSON (mode: none/trunk/branches)."""
    merged = dict(options or {})
    merged["collision"] = mode
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["collision"], options=merged,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def atlas(
    *,
    impostor: dict[str, Any] | None = None,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Bake and export the TreeGen impostor atlas ZIP (colour/surface/preview)."""
    merged = dict(options or {})
    atlas_opts = dict(merged.get("atlas") or {})
    atlas_opts.update(impostor or {})
    merged["atlas"] = atlas_opts
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["atlas"], options=merged,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def sprites(
    *,
    target: str = "generic",
    mode: str | None = None,
    frame_width: int | None = None,
    frame_height: int | None = None,
    count: int | None = None,
    columns: int | None = None,
    fps: int | None = None,
    azimuth: float | None = None,
    elevation: float | None = None,
    padding: float | None = None,
    style: str | None = None,
    filter: str | None = None,
    pixel_step: int | None = None,
    maps: bool = False,
    particles: bool | None = None,
    effects: list[list[float]] | None = None,
    wind: dict[str, Any] | int | None = None,
    pack: bool = True,
    png: bool = False,
    sprite: dict[str, Any] | None = None,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Export sprite sheet / engine bundle (generic, rpg, godot, gamemaker, phaser, unity, sequence)."""
    merged = dict(options or {})
    sp = dict(merged.get("sprites") or {})
    sp.update(dict(sprite or {}))
    sp.update(
        {
            key: value
            for key, value in {
                "target": target, "mode": mode, "frame_width": frame_width,
                "frame_height": frame_height, "count": count, "columns": columns,
                "fps": fps, "azimuth": azimuth, "elevation": elevation,
                "padding": padding, "style": style, "filter": filter,
                "pixel_step": pixel_step, "maps": True if maps else None,
                "particles": particles, "effects": effects, "wind": wind,
                "pack": pack, "png": True if png else None,
            }.items()
            if value is not None
        }
    )
    merged["sprites"] = sp
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["sprites"], options=merged,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def snapshot(
    *,
    image_width: int = 1024,
    image_height: int | None = None,
    azimuth: float = 0,
    elevation: float = 0,
    padding: float = 5,
    style: str = "lit",
    filter: str = "area",
    pixel_step: int = 1,
    particles: bool = False,
    wind: dict[str, Any] | int | None = None,
    effects: list[list[float]] | None = None,
    background: str | list[int] | None = None,
    recipe: dict[str, Any] | None = None,
    recipe_file: Any = None,
    job: Any = None,
    options: dict[str, Any] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **controls: Any,
):
    """Render a Studio-style PNG snapshot of the tree.

    Use image_width/image_height for the PNG size (height= remains a recipe control).
    """
    merged = dict(options or {})
    snap = dict(merged.get("snapshot") or {})
    snap.update(
        {
            key: value
            for key, value in {
                "width": image_width, "height": image_height, "azimuth": azimuth,
                "elevation": elevation, "padding": padding, "style": style,
                "filter": filter, "pixel_step": pixel_step, "particles": particles,
                "wind": wind, "effects": effects, "background": background,
            }.items()
            if value is not None
        }
    )
    merged["snapshot"] = snap
    return _submit(
        recipe=recipe, recipe_file=recipe_file, job=job, exports=["snapshot"], options=merged,
        controls=controls, wait=wait, quiet=quiet, timeout=timeout, advanced=advanced,
        raise_on_error=raise_on_error, pipeline_id=pipeline_id,
    )


def exports() -> list[str]:
    """List export operations accepted by vegetation.tree."""
    return list(SUPPORTED_EXPORTS)
