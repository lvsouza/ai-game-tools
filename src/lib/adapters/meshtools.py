"""Native adapter for the Blender-based mesh tools."""

from __future__ import annotations

import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand

SCRIPT_BY_COMMAND = {
    "cleanup": "cleanup.py",
    "clean": "cleanup.py",
    "lod": "lod.py",
    "levels": "lod.py",
    "retopo": "retopo.py",
    "remesh": "retopo.py",
    "animation": "animation.py",
    "anim": "animation.py",
    "retarget": "animation.py",
    "rig": "rig_manual.py",
    "rigmanual": "rig_manual.py",
    "inspect": "inspect.py",
    "info": "inspect.py",
    "metadata": "inspect.py",
    "transfer": "transfer.py",
    "reattach": "transfer.py",
}


@register("meshtools")
class MeshtoolsAdapter(ToolAdapter):
    tool = "meshtools"
    handles_output = True

    def _blender(self, ctx: AdapterContext) -> str:
        payload = ctx.runtime.payload("meshtools")
        for candidate in (
            os.path.join(payload, "blender", "blender"),
            os.path.join(payload, "blender", "blender-bin"),
            os.path.join(payload, "..", "blender", "blender"),
        ):
            if os.access(candidate, os.X_OK):
                return os.path.abspath(candidate)
        return ""

    def commands_for_step(self, ctx, spec, step, args):
        exec_args = [str(arg) for arg in (spec.get("args") or [])]
        script = SCRIPT_BY_COMMAND.get(exec_args[0]) if exec_args else None
        blender = self._blender(ctx)
        scripts = os.path.join(ctx.runtime.payload("meshtools"), "scripts")
        if not blender or not script or not os.path.isfile(os.path.join(scripts, script)):
            raise RuntimeError("meshtools runtime is not installed (run `aigametools deps install meshtools`)")
        argv = [
            blender,
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            os.path.join(scripts, script),
            "--",
            *exec_args[1:],
        ]
        job_arg = step.get("job_arg") or ctx.tool_cfg.get("job_arg")
        if job_arg:
            argv.extend([str(job_arg), ctx.job_dir])
        argv.extend(args)
        output_cfg = ctx.tool_cfg.get("output") or {}
        if not output_cfg.get("none"):
            if output_cfg.get("positional"):
                argv.append(ctx.output)
            else:
                argv.extend([str(output_cfg.get("arg") or "-o"), ctx.output])
        return [ToolCommand(argv)]
