"""Native adapter for TRELLIS.2 image-to-3D stages."""

from __future__ import annotations

import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, field_args, find_python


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
        selected = set(step.get("fields") or [])
        image = str(ctx.value("image") or ctx.value("reference_image") or "")

        if action == "generate":
            rest = field_args(ctx.tool_cfg, ctx.values, selected - {"image"})
            return [ToolCommand([python, os.path.join(src, "generate.py"), image, ctx.output, *rest])]

        if action == "shape":
            rest = field_args(ctx.tool_cfg, ctx.values, selected - {"image", "pipeline"})
            skip_background = "--no-background" in rest
            rest = [item for item in rest if item != "--no-background"]
            post_repair = "--post-repair" in rest
            rest = [item for item in rest if item != "--post-repair"]
            pipeline = str(ctx.value("pipeline", "512"))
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
                    ]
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

        if action == "texture":
            return [
                ToolCommand(
                    [python, "-m", "stages.cli", "texture", "trellis2", ctx.job_dir, *args]
                )
            ]

        if action == "texture-mesh":
            return [
                ToolCommand(
                    [
                        python,
                        "-m",
                        "stages.cli",
                        "texture",
                        "trellis2_mesh",
                        ctx.job_dir,
                        *args,
                    ]
                )
            ]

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
