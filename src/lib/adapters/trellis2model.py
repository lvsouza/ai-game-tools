"""Native adapter for TRELLIS.2 image-to-3D stages."""

from __future__ import annotations

import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, field_args, find_python
from trellis_profiles import WorkPlan, resolve_work_profile


def _field_default(tool_cfg: dict, name: str):
    for field in tool_cfg.get("fields") or []:
        if field.get("name") == name:
            return field.get("default")
    return None


def _effective_value(ctx: AdapterContext, name: str):
    value = ctx.values.get(name)
    if value is None or value == "":
        return _field_default(ctx.tool_cfg, name)
    return value


def _apply_caps(ctx: AdapterContext, plan: WorkPlan) -> dict:
    """Copy of the submitted values with the plan's quality/memory caps applied.

    Only fields whose effective value exceeds a cap are written, so the
    ``current`` plan (and hardware that fits it) keeps the exact argv of old.
    """
    values = dict(ctx.values)

    def cap_number(name: str, cap: int | None) -> None:
        if cap is None:
            return
        effective = _effective_value(ctx, name)
        if effective is None or effective == "":
            return
        try:
            number = int(effective)
        except (TypeError, ValueError):
            return
        if number > cap:
            values[name] = cap

    cap_number("texture_size", plan.texture_cap)
    cap_number("faces", plan.faces_cap)
    cap_number("decimation", plan.faces_cap)
    if plan.pipeline_cap:
        current = str(_effective_value(ctx, "pipeline") or "512")
        if current != plan.pipeline_cap and current in ("512", "1024", "1024_cascade"):
            values["pipeline"] = plan.pipeline_cap
    if plan.resolution_cap:
        current = str(_effective_value(ctx, "resolution") or "1024")
        if current.isdigit() and int(current) > plan.resolution_cap:
            values["resolution"] = str(plan.resolution_cap)
    return values


def _lossless_args(plan: WorkPlan, args: list[str]) -> list[str]:
    out = list(args)

    def set_flag(flag: str, value: object) -> None:
        if flag in out:
            index = out.index(flag)
            if index + 1 < len(out) and not str(out[index + 1]).startswith("--"):
                out[index + 1] = str(value)
            else:
                out.insert(index + 1, str(value))
        else:
            out.extend([flag, str(value)])

    if plan.lossless_tiles:
        set_flag("--decode-tiles", plan.lossless_tiles)
    if plan.decode_tile_voxels:
        set_flag("--decode-tile-voxels", plan.decode_tile_voxels)
    if plan.bvh:
        set_flag("--bvh", plan.bvh)
    return out


def _staged_env(ctx: AdapterContext, plan: WorkPlan) -> dict[str, str]:
    env: dict[str, str] = {}
    tiles = plan.lossless_tiles or ctx.values.get("decode_tiles")
    if tiles and str(tiles) != "auto":
        env["TRELLIS_DECODE_TILES"] = str(tiles)
    voxels = plan.decode_tile_voxels or ctx.values.get("decode_tile_voxels")
    if voxels:
        env["TRELLIS_DECODE_TILE_VOXELS"] = str(int(float(voxels)))
    bvh = plan.bvh or ctx.values.get("bvh")
    # "gpu" is already the runtime default/fallback; only force CPU explicitly.
    if bvh and str(bvh) == "cpu":
        env["TRELLIS_BVH"] = "cpu"
    attn = ctx.values.get("attn")
    if attn:
        env["ATTN_BACKEND"] = str(attn)
        env["SPARSE_ATTN_BACKEND"] = str(attn)
    return env


@register("trellis2model")
class Trellis2modelAdapter(ToolAdapter):
    tool = "trellis2model"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        payload = os.path.join(ctx.runtime.prefix("trellis2model"), "usr", "share", "trellis2model")
        src = os.path.join(payload, "src")
        python = find_python(payload, "python")
        exec_args = [str(arg) for arg in (spec.get("args") or [])]
        action = exec_args[0] if exec_args else "generate"
        all_fields = {
            str(field.get("name")) for field in (ctx.tool_cfg.get("fields") or [])
        }
        selected = set(step.get("fields") or []) or all_fields
        image = str(ctx.value("image") or ctx.value("reference_image") or "")
        plan = resolve_work_profile(ctx.values.get("work_profile"))

        if action == "generate":
            values = _apply_caps(ctx, plan)
            rest = field_args(ctx.tool_cfg, values, selected - {"image"})
            rest = _lossless_args(plan, rest)
            return [ToolCommand([python, os.path.join(src, "generate.py"), image, ctx.output, *rest])]

        if action == "shape":
            values = _apply_caps(ctx, plan)
            rest = field_args(ctx.tool_cfg, values, selected - {"image", "pipeline"})
            skip_background = "--no-background" in rest
            rest = [item for item in rest if item != "--no-background"]
            post_repair = "--post-repair" in rest
            rest = [item for item in rest if item != "--post-repair"]
            pipeline = str(
                values.get("pipeline") or _effective_value(ctx, "pipeline") or "512"
            )
            commands: list[ToolCommand] = []
            if not skip_background:
                commands.append(
                    ToolCommand(
                        [
                            python,
                            "-m",
                            "stages.cli",
                            "background",
                            "birefnet",
                            ctx.job_dir,
                            "--image",
                            image,
                        ]
                    )
                )
            commands.append(
                ToolCommand(
                    [
                        python,
                        "-m",
                        "stages.cli",
                        "shape",
                        f"trellis2_{pipeline}",
                        ctx.job_dir,
                        *rest,
                    ],
                    env=_staged_env(ctx, plan),
                )
            )
            if post_repair:
                # Repairs the saved shape mesh; native texturing still uses
                # state.pt, so chain to texture-mesh to consume this mesh.
                commands.append(
                    ToolCommand(
                        [
                            python,
                            os.path.join(src, "mesh_postprocess.py"),
                            "--job",
                            ctx.job_dir,
                            "--shape-newest",
                            "--repair",
                            "--fill-holes",
                            "0.03",
                        ],
                        cwd=src,
                    )
                )
            return commands

        if action in ("texture", "texture-mesh"):
            values = _apply_caps(ctx, plan)
            if step.get("fields") is not None:
                rest = field_args(ctx.tool_cfg, values, selected)
            else:
                rest = [str(item) for item in args]
            env = _staged_env(ctx, plan)
            model = "trellis2" if action == "texture" else "trellis2_mesh"
            return [ToolCommand([python, "-m", "stages.cli", "texture", model, ctx.job_dir, *rest], env=env)]

        if action == "background":
            rest = field_args(ctx.tool_cfg, ctx.values, selected - {"image"})
            return [
                ToolCommand(
                    [
                        python,
                        "-m",
                        "stages.cli",
                        "background",
                        "birefnet",
                        ctx.job_dir,
                        "--image",
                        image,
                        *rest,
                    ]
                )
            ]

        if action == "postprocess":
            argv = [python, os.path.join(src, "mesh_postprocess.py"), *args]
            job_arg = step.get("job_arg") or ctx.tool_cfg.get("job_arg")
            if job_arg:
                argv.extend([str(job_arg), ctx.job_dir])
            output_cfg = ctx.tool_cfg.get("output") or {}
            if not output_cfg.get("none"):
                argv.extend([str(output_cfg.get("arg") or "-o"), ctx.output])
            return [ToolCommand(argv, cwd=src)]

        return [
            ToolCommand(
                [python, os.path.join(src, "generate.py"), *exec_args, image, ctx.output, *args]
            )
        ]
