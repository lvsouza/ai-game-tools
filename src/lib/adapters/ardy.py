"""Native adapter for ARDY text-to-motion (generate + Blender retarget)."""

from __future__ import annotations

import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, find_python


@register("ardy")
class ArdyAdapter(ToolAdapter):
    tool = "ardy"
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

    def _generate(self, ctx: AdapterContext, motion: str) -> ToolCommand:
        payload = ctx.runtime.payload("ardy")
        src = os.path.join(payload, "src")
        python = find_python(payload, "python")
        script = os.path.join(payload, "scripts", "ardy_generate.py")
        if not os.path.isfile(script):
            raise RuntimeError("ardy runtime is not installed (run `aigametools deps install ardy`)")
        argv = [
            python,
            script,
            "--prompt",
            str(ctx.value("prompt", "")),
            "--model",
            str(ctx.value("model", "soma")),
            "--duration",
            str(ctx.value("duration", 5.0)),
            "--profile",
            str(ctx.value("profile", "low-vram")),
            "--device",
            str(ctx.value("device", "auto")),
            "--text-encoder-device",
            str(ctx.value("text_encoder_device", "auto")),
            "--output",
            motion,
        ]
        for name, flag in (
            ("seed", "--seed"),
            ("diffusion_steps", "--diffusion-steps"),
            ("cfg_weight", "--cfg-weight"),
            ("history_frames", "--history-frames"),
            ("constraints", "--constraints"),
            ("timeline", "--timeline"),
            ("text_encoder", "--text-encoder"),
        ):
            value = ctx.value(name)
            if value not in (None, ""):
                argv.extend([flag, str(value)])
        if ctx.values.get("offload") is True:
            argv.append("--offload")
        if ctx.values.get("auto_cpu_fallback") is False:
            argv.append("--no-auto-cpu-fallback")
        if ctx.values.get("no_postprocess") is True:
            argv.append("--no-postprocess")
        env = {
            "ARDY_PROFILE": str(ctx.value("profile", "low-vram")),
            "ARDY_DEVICE": str(ctx.value("device", "auto")),
            "ARDY_TEXT_ENCODER_DEVICE": str(ctx.value("text_encoder_device", "auto")),
        }
        return ToolCommand(argv, env=env, cwd=src)

    def _retarget(self, ctx: AdapterContext, motion: str | None) -> ToolCommand:
        scripts = os.path.join(ctx.runtime.payload("meshtools"), "scripts")
        blender = self._blender(ctx)
        script = os.path.join(scripts, "ardy_motion.py")
        if not blender or not os.path.isfile(script):
            raise RuntimeError(
                "meshtools runtime is not installed (run `aigametools deps install meshtools`)"
            )
        target = str(ctx.value("target", ""))
        if not target:
            raise ValueError("animation ardy needs a rigged target model")
        argv = [
            blender,
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            script,
            "--",
            "--target",
            target,
            "--mode",
            str(ctx.value("mode", "retarget")),
            "--map",
            str(ctx.value("map", "auto")),
            "--output",
            ctx.output,
        ]
        if motion:
            argv.extend(["--motion", motion])
        timeline = ctx.value("timeline")
        if timeline:
            argv.extend(["--timeline", str(timeline)])
        if ctx.values.get("root_motion") is False:
            argv.append("--no-root-motion")
        if ctx.values.get("loop") is True:
            argv.append("--loop")
        return ToolCommand(argv)

    def commands_for_step(self, ctx, spec, step, args):
        prompt = str(ctx.value("prompt", "") or "").strip()
        timeline = ctx.value("timeline")
        if not prompt and not timeline:
            raise ValueError("ardy needs a prompt (or a timeline to merge)")
        motion = os.path.join(ctx.job_dir, "motion.npz")
        commands: list[ToolCommand] = []
        if prompt:
            commands.append(self._generate(ctx, motion))
        commands.append(self._retarget(ctx, motion if prompt else None))
        return commands
