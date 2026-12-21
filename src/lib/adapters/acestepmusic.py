"""Native adapter for ACE-Step music generation."""

from __future__ import annotations

import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, find_python


@register("acestepmusic")
class AcestepmusicAdapter(ToolAdapter):
    tool = "acestepmusic"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        payload = os.path.join(ctx.runtime.prefix("acestepmusic"), "usr", "share", "acestepmusic")
        src = os.path.join(payload, "src")
        python = find_python(payload, "python")
        argv = [python, os.path.join(src, "cli_generate.py"), *args, "-o", ctx.output]
        return [ToolCommand(argv)]
