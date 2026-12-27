"""Native adapter for SkinTokens automatic rigging."""

from __future__ import annotations

import os
import socket
import sys

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, find_python


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("0.0.0.0", 0))
        return int(sock.getsockname()[1])


@register("skintokensrig")
class SkintokensrigAdapter(ToolAdapter):
    tool = "skintokensrig"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        payload = os.path.join(
            ctx.runtime.prefix("skintokensrig"), "usr", "share", "skintokensrig"
        )
        src = os.path.join(payload, "src")
        python = find_python(payload, "python")
        input_path = str(ctx.value("input", ""))
        if not input_path:
            raise ValueError("rig needs an input mesh")

        transfer = "--no-transfer" not in args
        skeleton = "--use-skeleton" in args
        postprocess = "--use-postprocess" in args

        argv = [python, os.path.join(src, "demo.py"), "--input", input_path, "--output", ctx.output]
        if transfer:
            argv.append("--use_transfer")
        if skeleton:
            argv.append("--use_skeleton")
        if postprocess:
            argv.append("--use_postprocess")
        for name, flag, default in (
            ("top_k", "--top_k", "5"),
            ("top_p", "--top_p", "0.95"),
            ("temperature", "--temperature", "1.0"),
            ("repetition_penalty", "--repetition_penalty", "2.0"),
            ("num_beams", "--num_beams", "10"),
        ):
            argv.extend([flag, str(ctx.value(name, default))])

        env = {
            "RIG_DEVICE": str(ctx.value("device", os.environ.get("RIG_DEVICE", "auto"))),
            "SKINTOKENS_BPY_PORT": str(_free_port()),
        }
        fallback = ctx.values.get("auto_cpu_fallback")
        if fallback is True:
            env["RIG_AUTO_CPU_FALLBACK"] = "1"
        elif fallback is False:
            env["RIG_AUTO_CPU_FALLBACK"] = "0"
        commands = [ToolCommand(argv, env=env, cwd=src)]
        canonicalize = "--no-canonicalize" not in args
        script = os.path.join(payload, "scripts", "canonicalize_glb.py")
        if canonicalize and ctx.values.get("canonicalize_bones", True) is not False:
            if os.path.isfile(script):
                commands.append(ToolCommand([python, script, ctx.output], cwd=src))
            else:
                print(
                    "[skintokensrig] canonicalizer missing from the runtime; "
                    "keeping generated bone names",
                    file=sys.stderr,
                )
        return commands
