"""Native adapter for standalone BiRefNet background removal."""

from __future__ import annotations

import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, find_python


@register("birefnet")
class BirefnetAdapter(ToolAdapter):
    tool = "birefnet"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        prefix = ctx.runtime.prefix("birefnet")
        payload = os.path.join(prefix, "usr", "share", "birefnet")
        python = find_python(payload, "python")
        script = os.path.join(payload, "scripts", "background.py")
        image = str(ctx.value("image") or ctx.value("reference_image") or "")
        if not image:
            raise ValueError("missing image")
        dtype = str(ctx.value("dtype", "fp16"))
        argv = [
            python,
            script,
            "--image",
            image,
            "--job",
            ctx.job_dir,
            "--dtype",
            dtype,
        ]
        return [ToolCommand(argv)]
