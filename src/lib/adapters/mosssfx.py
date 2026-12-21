"""Native adapter for MOSS SoundEffect."""

from __future__ import annotations

import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, field_args, find_python


@register("mosssfx")
class MosssfxAdapter(ToolAdapter):
    tool = "mosssfx"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        payload = os.path.join(ctx.runtime.prefix("mosssfx"), "usr", "share", "mosssfx")
        src = os.path.join(payload, "src")
        python = find_python(payload, "python")
        argv = [python, os.path.join(src, "generate.py"), *args, "-o", ctx.output]
        return [ToolCommand(argv)]
