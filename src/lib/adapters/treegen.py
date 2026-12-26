"""Native adapter for the headless TreeGen runtime (Node + headless-gl)."""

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
        host = os.path.join(payload, "node", "host.mjs")
        node_root = ctx.runtime.root("nodejs")
        node = os.path.join(node_root, "usr", "bin", "node")
        if not (
            os.access(python, os.X_OK)
            and os.path.isfile(script)
            and os.path.isfile(host)
        ):
            raise RuntimeError(
                "treegen runtime is not installed "
                "(run `aigametools deps install treegen --parts runtime`)"
            )
        if not os.access(node, os.X_OK):
            raise RuntimeError(
                "nodejs runtime is not installed "
                "(run `aigametools deps install nodejs --parts runtime`)"
            )
        argv = [
            python,
            script,
            "--node",
            node,
            "--host",
            host,
            "--job-dir",
            ctx.job_dir,
            "--output",
            ctx.output,
        ]
        values = dict(ctx.values or {})
        command = [str(part).lower() for part in (ctx.tool_cfg.get("command") or [])]
        if command and command[-1] == "ground" and not values.get("mode"):
            values["mode"] = "ground"
        env = {}
        if os.environ.get("TREEGEN_RENDERER"):
            env["TREEGEN_RENDERER"] = os.environ["TREEGEN_RENDERER"]
        if os.environ.get("TREEGEN_NODE_MEMORY_MB"):
            env["TREEGEN_NODE_MEMORY_MB"] = os.environ["TREEGEN_NODE_MEMORY_MB"]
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
