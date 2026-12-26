"""Native adapter for the headless TreeGen runtime (QuickJS)."""

from __future__ import annotations

import json
import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, find_python


@register("treegen")
class TreegenAdapter(ToolAdapter):
    tool = "treegen"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        prefix = ctx.runtime.prefix("treegen")
        payload = ctx.runtime.payload("treegen")
        python = find_python(prefix, "usr/python")
        script = os.path.join(payload, "scripts", "generate.py")
        host = os.path.join(payload, "host.js")
        if not (
            os.access(python, os.X_OK)
            and os.path.isfile(script)
            and os.path.isfile(host)
        ):
            raise RuntimeError(
                "treegen runtime is not installed "
                "(run `aigametools deps install treegen --parts runtime`)"
            )
        pylib = os.path.join(prefix, "usr", "pylib")
        argv = [
            python,
            script,
            "--host",
            host,
            "--job-dir",
            ctx.job_dir,
            "--output",
            ctx.output,
        ]
        values = dict(ctx.values or {})
        env = {"PYTHONPATH": pylib}
        if os.environ.get("TREEGEN_MEMORY_MB"):
            env["TREEGEN_MEMORY_MB"] = os.environ["TREEGEN_MEMORY_MB"]
        if os.environ.get("TREEGEN_TIMEOUT"):
            env["TREEGEN_TIMEOUT"] = os.environ["TREEGEN_TIMEOUT"]
        return [
            ToolCommand(
                argv,
                env=env,
                stdin=json.dumps({"values": values}, ensure_ascii=False),
                cwd=ctx.job_dir,
            )
        ]
