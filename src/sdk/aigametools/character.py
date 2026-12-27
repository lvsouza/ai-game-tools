"""Character generation from Python (aigametools.character).

Experimental parametric human characters powered by Google GNM 4.0
(Apache-2.0). The complete engine surface is available from Python: presets,
all identity/expression/pose controls, materials, exports and reusable recipes.
The tool is available in the web UI and Python SDK.

Quick start::

    import aigametools

    aigametools.deps.ensure("character")
    job = aigametools.character.create(
        preset="athletic",
        seed=7,
        height=1.82,
        expression="happy",
        exports=["glb", "obj"],
    )
    print(job.status, [(a.name, a.path, a.capabilities) for a in job.artifacts])

Discover the installed engine::

    catalog = aigametools.character.catalog()
    print(catalog["gnm_version"], catalog["variants"].keys())
    print([item["id"] for item in aigametools.character.presets()])
    print(len(aigametools.character.identity_names()))      # 352 (body)
    print(len(aigametools.character.expression_names()))    # 383
    print(aigametools.character.joint_names())              # 64 control joints

Variants:

- ``body`` (default): unified full body, head and hands; 37,105 vertices,
  74,000 triangles, 352 identity controls (61 skeletal, 100 body, 100 face,
  80 teeth, 8 hands, 3 eyes), 383 expression controls, 64 control joints
  (195 pose DoF). With ``helper_joints=True`` the exported skeleton has 88
  deformation joints (64 controls + 24 twist helpers).
- ``head``: standalone head; 17,821 vertices, 35,324 triangles, 253 identity
  controls sampled with ``gender``/``ethnicity``, 383 expression controls and
  4 joints (neck/head/eyes). ``height``, ``build`` and ``face`` are
  ignored by this variant.

Parameter precedence::

    engine defaults < preset recipe < recipe_file < explicit arguments

``create()`` only sends arguments that were explicitly provided, so a
``recipe_file`` keeps its stored values unless a keyword overrides them.
Defaults are listed below for convenience and match ``presets.json``.

Outputs: ``model.glb`` (primary; rigged when ``rig=True``), optional
``model.obj``/``model.ply``, ``recipe.json`` (reusable input for
``recipe_file``) and ``summary.json``. Expressions are baked into the geometry
(no morph targets/blendshapes); rigged GLBs store bind-pose vertices with skin
weights and carry the pose on the skeleton node transforms. GNM outputs
geometry only; skin tones and eye colors are basic PBR material presets (no
skin textures, hair or clothing).

Full guide: ``docs/character-python.md`` in the source repository and the
offline topic ``aigametools.help("character")``.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from . import _client
from ._tools import call_tool

DEFAULT_VARIANT = "body"

DEFAULTS: dict[str, Any] = {
    "preset": "neutral",
    "seed": 42,
    "variant": "body",
    "height": 1.7,
    "build": 1.0,
    "face": 1.0,
    "expression": "neutral",
    "expression_strength": 1.0,
    "skin_tone": "medium",
    "eye_color": "brown",
    "materials": True,
    "rig": True,
    "helper_joints": True,
    "bone_naming": "gnm",
    "exports": ["glb"],
    "gender": "female",
    "ethnicity": "white",
}

RANGES: dict[str, tuple[float, float]] = {
    "seed": (0, 2147483647),
    "height": (1.45, 2.1),
    "build": (0.0, 2.0),
    "face": (0.0, 2.0),
    "expression_strength": (0.0, 2.0),
}


def catalog() -> dict[str, Any]:
    """Return the installed GNM catalog, presets, colors and options.

    Requires the Character runtime metadata to be installed (for example with
    ``aigametools.deps.ensure("character")``).

    Returns:
        dict[str, Any]: Merged backend payload with ``kind``, ``version``,
        ``gnm_version``, ``variants`` (each with dimensions, identity and
        expression names/groups, joint names/parents, deformation joints,
        mesh components, vertex groups, UV tiles and template height),
        ``expressions``, ``semantic_expressions``, ``gender``, ``ethnicity``,
        ``exports``, ``atlas``, ``presets``, ``skin_tones``, ``eye_colors``,
        ``material_colors``, ``defaults`` and ``installed``.

    Raises:
        aigametools.ApiError: If the API is unreachable or the runtime
            metadata is not installed.
    """
    return _client.request_json("GET", "/api/character/catalog")


def presets() -> list[dict[str, Any]]:
    """Return ready character presets.

    Each item has ``id``, ``label``, ``description`` and ``recipe`` (the
    seed/height/build/face/expression/color values applied by the preset).

    Returns:
        list[dict[str, Any]]: Built-in presets in catalog order.
    """
    return list(catalog().get("presets") or [])


def _variant(variant: str = DEFAULT_VARIANT) -> dict[str, Any]:
    data = catalog()
    variants = data.get("variants") or {}
    if variant not in variants:
        raise ValueError(
            f"Unknown variant: {variant} (available: {', '.join(sorted(variants))})"
        )
    return dict(variants[variant])


def controls(kind: str | None = None, variant: str = DEFAULT_VARIANT) -> dict[str, Any]:
    """Return GNM control metadata for a variant.

    Args:
        kind: ``"identity"``, ``"expression"``, ``"pose"`` or ``None`` for all.
        variant: ``"body"`` (default) or ``"head"``.

    Returns:
        dict[str, Any]: Always includes ``variant``. Sections:

        - identity: ``identity`` (ordered names), ``identity_groups``
          (``skel``, ``body``, ``face``, ``teeth``, ``hand``, ``eyes``),
          ``identity_dim``;
        - expression: ``expression`` (ordered names), ``expression_groups``
          (``left_eye_region``, ``right_eye_region``, ``lower_face_region``,
          ``tongue``, ``pupils``), ``expression_dim``;
        - pose: ``joints`` (control joints), ``joint_parents``,
          ``deformation_joints``, ``deformation_joint_parents``,
          ``joint_count``.

    Raises:
        ValueError: If ``variant`` or ``kind`` is unknown.
        aigametools.ApiError: If the runtime metadata is unavailable.

    Example:
        >>> pose = controls("pose", "body")
        >>> pose["joints"][:4]
        ['hips', 'spine_1', 'spine_2', 'spine_3']
    """
    info = _variant(variant)
    result: dict[str, Any] = {"variant": variant}
    if kind in (None, "identity"):
        result["identity"] = list(info.get("identity_names") or [])
        result["identity_groups"] = dict(info.get("identity_groups") or {})
        result["identity_dim"] = int(info.get("identity_dim") or 0)
    if kind in (None, "expression"):
        result["expression"] = list(info.get("expression_names") or [])
        result["expression_groups"] = dict(info.get("expression_groups") or {})
        result["expression_dim"] = int(info.get("expression_dim") or 0)
    if kind in (None, "pose"):
        result["joints"] = list(info.get("joint_names") or [])
        result["joint_parents"] = list(info.get("joint_parents") or [])
        result["deformation_joints"] = list(info.get("deformation_joint_names") or [])
        result["deformation_joint_parents"] = list(info.get("deformation_joint_parents") or [])
        result["joint_count"] = int(info.get("joints") or 0)
    if kind not in (None, "identity", "expression", "pose"):
        raise ValueError(f"Unknown control kind: {kind}")
    return result


def identity_names(variant: str = DEFAULT_VARIANT) -> list[str]:
    """Return the ordered identity control names for a variant.

    Body has 352 names grouped as ``skel_*`` (61), ``body_*`` (100),
    ``face_*`` (100), ``teeth_*`` (80), ``hand_*`` (8) and ``eyes_*`` (3).
    Head has 253 names (teeth 80, eyes 3 and head/face modes).
    """
    return list(controls("identity", variant)["identity"])


def expression_names(variant: str = DEFAULT_VARIANT) -> list[str]:
    """Return the ordered 383 expression control names for a variant."""
    return list(controls("expression", variant)["expression"])


def joint_names(variant: str = DEFAULT_VARIANT) -> list[str]:
    """Return the ordered control joint names for a variant.

    Body has 64 control joints (pose rotations are ``(64, 3)``); head has 4.
    The exported skeleton uses 88 deformation joints when helper joints are
    enabled.
    """
    return list(controls("pose", variant)["joints"])


def options() -> dict[str, Any]:
    """Return available expressions, skin tones, eye colors and exports.

    Returns:
        dict[str, Any]: ``expressions`` (id/label dicts), ``skin_tones`` and
        ``eye_colors`` (id/label/color dicts), ``exports`` (``glb``, ``obj``,
        ``ply``) and ``variants`` (``body``, ``head``).
    """
    data = catalog()
    return {
        "expressions": list(data.get("expressions") or []),
        "skin_tones": list(data.get("skin_tones") or []),
        "eye_colors": list(data.get("eye_colors") or []),
        "exports": list(data.get("exports") or []),
        "variants": list((data.get("variants") or {}).keys()),
    }


def _path_value(value: Any) -> Any:
    if isinstance(value, Path):
        return os.path.abspath(str(value))
    return value


def _resolve_values(
    *,
    preset: str | None = None,
    seed: int | None = None,
    variant: str | None = None,
    height: float | None = None,
    build: float | None = None,
    face: float | None = None,
    expression: str | None = None,
    expression_strength: float | None = None,
    skin_tone: str | None = None,
    eye_color: str | None = None,
    materials: bool | None = None,
    rig: bool | None = None,
    helper_joints: bool | None = None,
    bone_naming: str | None = None,
    exports: list[str] | tuple[str, ...] | str | None = None,
    gender: str | None = None,
    ethnicity: str | None = None,
    identity: dict[str, float] | list[float] | str | None = None,
    expression_vector: dict[str, float] | list[float] | str | None = None,
    pose: list[list[float]] | dict[str, list[float]] | str | None = None,
    translation: list[float] | tuple[float, float, float] | str | None = None,
    recipe_file: str | os.PathLike[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "preset": preset,
        "seed": seed,
        "variant": variant,
        "height": height,
        "build": build,
        "face": face,
        "expression": expression,
        "expression_strength": expression_strength,
        "skin_tone": skin_tone,
        "eye_color": eye_color,
        "materials": materials,
        "rig": rig,
        "helper_joints": helper_joints,
        "bone_naming": bone_naming,
        "gender": gender,
        "ethnicity": ethnicity,
        "identity": identity,
        "expression_vector": expression_vector,
        "pose": pose,
        "translation": translation,
    }
    values = {name: value for name, value in fields.items() if value is not None}
    if exports is not None:
        values["exports"] = list(exports) if isinstance(exports, (list, tuple)) else exports
    if recipe_file is not None:
        values["recipe_file"] = _path_value(recipe_file)
    if extra:
        values.update(extra)
    return values


def create(
    *,
    preset: str | None = None,
    seed: int | None = None,
    variant: str | None = None,
    height: float | None = None,
    build: float | None = None,
    face: float | None = None,
    expression: str | None = None,
    expression_strength: float | None = None,
    skin_tone: str | None = None,
    eye_color: str | None = None,
    materials: bool | None = None,
    rig: bool | None = None,
    helper_joints: bool | None = None,
    bone_naming: str | None = None,
    exports: list[str] | tuple[str, ...] | str | None = None,
    gender: str | None = None,
    ethnicity: str | None = None,
    identity: dict[str, float] | list[float] | str | None = None,
    expression_vector: dict[str, float] | list[float] | str | None = None,
    pose: list[list[float]] | dict[str, list[float]] | str | None = None,
    translation: list[float] | tuple[float, float, float] | str | None = None,
    recipe_file: str | os.PathLike[str] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    advanced: str | None = None,
    raise_on_error: bool = True,
    pipeline_id: str | None = None,
    **extra: Any,
):
    """Create a rigged character with Google GNM 4.0.

    Every argument is optional. Omitted arguments keep their engine/preset/
    ``recipe_file`` values; only explicitly provided arguments override them.
    Effective defaults when nothing else is provided: ``preset='neutral'``,
    ``seed=42``, ``variant='body'``, ``height=1.70``, ``build=1.0``,
    ``face=1.0``, ``expression='neutral'``, ``expression_strength=1.0``,
    ``skin_tone='medium'``, ``eye_color='brown'``, ``materials=True``,
    ``rig=True``, ``helper_joints=True``, ``bone_naming='gnm'``,
    ``exports=['glb']``, ``gender='female'``, ``ethnicity='white'``.

    Args:
        preset: Ready preset id (``neutral``, ``slim``, ``athletic``,
            ``robust``, ``compact``, ``tall``, ``classic``, ``expressive``).
            Presets set seed/height/build/face/expression/colors; explicit
            arguments override them.
        seed: Integer 0..2147483647. Deterministic identity/expression
            sampling for body and head variants.
        variant: ``"body"`` (full character, default) or ``"head"`` (standalone
            head; uses ``gender``/``ethnicity``; ignores height/build/face).
        height: Target standing height in metres, 1.45..2.10 (body only).
            Solved through GNM skeletal proportions.
        build: Body soft-tissue variation strength, 0..2 (0 slim, 1 natural,
            2 robust; body only).
        face: Facial identity variation strength around the average face,
            0..2 (body only).
        expression: Semantic expression id: ``neutral``, ``happy``,
            ``smile_wide``, ``surprise``, ``squint``, ``wink_left``,
            ``wink_right``, ``corners_down``, ``pucker``, ``disgust``,
            ``snarl`` or ``tongue_center``.
        expression_strength: Multiplier applied to the sampled expression
            vector, 0..2 (default 1).
        skin_tone: Skin material preset: ``light``, ``medium``, ``olive``,
            ``brown`` or ``dark``.
        eye_color: Iris material preset: ``brown``, ``blue``, ``green``,
            ``hazel`` or ``gray``.
        materials: Emit PBR materials split by region (skin, eyes, teeth,
            gums, tongue, mouth). Default True.
        rig: Emit skeleton, inverse bind matrices and skin weights in GLB.
            Default True. When False the GLB is a static posed mesh.
        helper_joints: Use the 88-joint deformation rig (64 control + 24 twist
            helpers) when True (default); False exports 64 control joints.
        bone_naming: ``"gnm"`` (default) keeps GNM joint names in the GLB;
            ``"canonical"`` exports Mesh2Motion-style canonical names
            (``pelvis``, ``spine_01..03``, ``clavicle_l``, ``upperarm_l``,
            ``lowerarm_l``, ``hand_l``, ``thigh_l``, ``calf_l``, ``foot_l``,
            ``ball_l`` and finger/twist names). Pose/recipe controls still use
            GNM names and ``summary.json`` records ``bone_name_map``.
        exports: Export list/CSV/JSON string. Supported: ``glb``, ``obj``,
            ``ply``. ``recipe.json`` and ``summary.json`` are always written.
        gender: Head-variant identity class: ``female`` (default) or ``male``.
        ethnicity: Head-variant identity class: ``middle_eastern``, ``asian``,
            ``white`` (default) or ``black``.
        identity: Identity overrides. A list replaces the sampled identity
            (352 values for body, 253 for head); a dict sets named controls
            on top of the sampled identity. Names come from
            ``identity_names(variant)``.
        expression_vector: Expression overrides. A list replaces the full
            383-value expression; a dict overrides named values on top of the
            semantic expression/base vector. Names come from
            ``expression_names(variant)``.
        pose: Joint rotations as a ``(joints, 3)`` list or dict
            ``{joint_name: [x, y, z]}`` in bone-aligned axis-angle radians
            (body 64 joints, head 4; default zeros = A-pose). With
            ``rig=True`` the pose is carried by skeleton node transforms; OBJ,
            PLY and ``rig=False`` GLB bake it into vertices.
        translation: Root translation ``[x, y, z]`` in metres.
        recipe_file: Path to a ``recipe.json`` artifact from a previous job
            (or a compatible dict file). Values in the file are used as the
            base; explicit keyword arguments override them.
        wait: Wait for completion (default True). With ``wait=False`` the
            returned Job is queued and you can call ``job.wait()`` later.
        quiet: Suppress job log forwarding to stderr.
        timeout: Wait timeout in seconds.
        advanced: Raw engine flags appended to the command (rarely needed).
        raise_on_error: Raise ``JobError``/``JobCancelled`` on failure
            (default True). Set False to inspect ``job.status``/``job.error``.
        pipeline_id: Explicit grouping id; defaults to the current script run.
        **extra: Additional job payload values forwarded unchanged (for
            example test hooks such as ``mock_sleep``). Prefer documented
            fields; unknown keys are ignored by the engine unless supported
            by the server/testing layer.

    Returns:
        aigametools.Job: Completed (or queued when ``wait=False``) job. Inspect
        ``job.status``, ``job.error`` and ``job.artifacts``. The primary GLB
        artifact has capabilities ``["model", "rigged"]`` when ``rig=True``.
        ``recipe.json`` and ``summary.json`` are available as JSON artifacts
        (internal in the assets panel, downloadable through the SDK).

    Raises:
        aigametools.ApiError: Validation/runtime/HTTP error before or around
            the request (unknown preset/control/expression, out-of-range
            value, missing runtime or weights).
        aigametools.JobError: The job failed while waiting (unless
            ``raise_on_error=False``).
        aigametools.JobCancelled: The job was canceled while waiting.

    Example:
        >>> job = create(preset="slim", seed=19, exports=["glb", "obj"])
        >>> [(a.name, a.capabilities) for a in job.artifacts]  # doctest: +SKIP
        [('slim.glb', ['model', 'rigged']), ...]

    Recipe reuse::

        recipe = next(a for a in job.artifacts if a.name.endswith("recipe.json"))
        job2 = create(recipe_file=recipe.path, expression="neutral")
    """
    values = _resolve_values(
        preset=preset,
        seed=seed,
        variant=variant,
        height=height,
        build=build,
        face=face,
        expression=expression,
        expression_strength=expression_strength,
        skin_tone=skin_tone,
        eye_color=eye_color,
        materials=materials,
        rig=rig,
        helper_joints=helper_joints,
        bone_naming=bone_naming,
        exports=exports,
        gender=gender,
        ethnicity=ethnicity,
        identity=identity,
        expression_vector=expression_vector,
        pose=pose,
        translation=translation,
        recipe_file=recipe_file,
        extra=extra,
    )
    return call_tool(
        "character.create",
        wait=wait,
        quiet=quiet,
        timeout=timeout,
        advanced=advanced,
        raise_on_error=raise_on_error,
        pipeline_id=pipeline_id,
        **values,
    )
