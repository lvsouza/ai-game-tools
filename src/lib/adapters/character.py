"""Native adapter for the headless GNM character runtime."""

from __future__ import annotations

import json
import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, find_python


@register("character")
class CharacterAdapter(ToolAdapter):
    tool = "character"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        prefix = ctx.runtime.prefix("character")
        payload = ctx.runtime.payload("character")
        python = find_python(prefix, "usr/python")
        script = os.path.join(payload, "scripts", "generate.py")
        models = os.path.join(ctx.runtime.data_dir_for("character"), "models")
        if not (os.access(python, os.X_OK) and os.path.isfile(script)):
            raise RuntimeError(
                "character runtime is not installed "
                "(open Settings -> Tools and download Character)"
            )
        if not (
            os.path.isfile(os.path.join(models, "gnm_body.npz"))
            and os.path.isfile(os.path.join(models, "gnm_head.npz"))
        ):
            raise RuntimeError(
                "character weights are not installed "
                "(open Settings -> Tools and download Character)"
            )
        env = {
            "CHARACTER_MODELS_DIR": models,
            "PYTHONPATH": os.path.join(payload, "pylib"),
        }
        argv = [
            python,
            script,
            "--models-dir",
            models,
            "--job-dir",
            ctx.job_dir,
            "--output",
            ctx.output,
        ]
        return [
            ToolCommand(
                argv,
                env=env,
                stdin=json.dumps({"values": dict(ctx.values or {})}, ensure_ascii=False),
                cwd=ctx.job_dir,
            )
        ]
