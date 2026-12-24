"""Native adapter for ARDY text-to-motion (generate + Blender retarget)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, find_python
from ardy_variation import build_cli_variation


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

    def _generate_env(self, ctx: AdapterContext) -> dict[str, str]:
        return {
            "ARDY_PROFILE": str(ctx.value("profile", "low-vram")),
            "ARDY_DEVICE": str(ctx.value("device", "auto")),
            "ARDY_TEXT_ENCODER_DEVICE": str(ctx.value("text_encoder_device", "auto")),
        }

    def _append_generate_options(self, ctx: AdapterContext, argv: list[str]) -> None:
        for name, flag in (
            ("seed", "--seed"),
            ("diffusion_steps", "--diffusion-steps"),
            ("cfg_weight", "--cfg-weight"),
            ("history_frames", "--history-frames"),
            ("constraints", "--constraints"),
            ("timeline", "--timeline"),
            ("text_encoder", "--text-encoder"),
            ("max_prompt_seconds", "--max-prompt-seconds"),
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

    def _generate_script(self, ctx: AdapterContext) -> tuple[str, str, str] | None:
        payload = ctx.runtime.payload("ardy")
        src = os.path.join(payload, "src")
        python = find_python(payload, "python")
        script = os.path.join(payload, "scripts", "ardy_generate.py")
        if not os.path.isfile(script):
            raise RuntimeError("ardy runtime is not installed (run `aigametools deps install ardy`)")
        return python, src, script

    def _generate(self, ctx: AdapterContext, motion: str) -> ToolCommand:
        runtime = self._generate_script(ctx)
        if runtime is None:
            raise RuntimeError("ardy runtime is not installed (run `aigametools deps install ardy`)")
        python, src, script = runtime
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
        self._append_generate_options(ctx, argv)
        return ToolCommand(argv, env=self._generate_env(ctx), cwd=src)

    def _generate_batch(self, ctx: AdapterContext, batch: str) -> ToolCommand:
        runtime = self._generate_script(ctx)
        if runtime is None:
            raise RuntimeError("ardy runtime is not installed (run `aigametools deps install ardy`)")
        python, src, script = runtime
        clips_dir = os.path.join(ctx.job_dir, "clips")
        argv = [
            python,
            script,
            "--batch",
            str(batch),
            "--output-dir",
            clips_dir,
            "--model",
            str(ctx.value("model", "soma")),
            "--profile",
            str(ctx.value("profile", "low-vram")),
            "--device",
            str(ctx.value("device", "auto")),
            "--text-encoder-device",
            str(ctx.value("text_encoder_device", "auto")),
        ]
        self._append_generate_options(ctx, argv)
        return ToolCommand(argv, env=self._generate_env(ctx), cwd=src)

    def _generate_variation(self, ctx: AdapterContext, variation: str) -> ToolCommand:
        runtime = self._generate_script(ctx)
        if runtime is None:
            raise RuntimeError("ardy runtime is not installed (run `aigametools deps install ardy`)")
        python, src, script = runtime
        clips_dir = os.path.join(ctx.job_dir, "clips")
        argv = [
            python,
            script,
            "--variation",
            str(variation),
            "--output-dir",
            clips_dir,
            "--model",
            str(ctx.value("model", "soma")),
            "--profile",
            str(ctx.value("profile", "low-vram")),
            "--device",
            str(ctx.value("device", "auto")),
            "--text-encoder-device",
            str(ctx.value("text_encoder_device", "auto")),
        ]
        self._append_generate_options(ctx, argv)
        return ToolCommand(argv, env=self._generate_env(ctx), cwd=src)

    def _retarget_argv(
        self,
        ctx: AdapterContext,
        output: str,
        *,
        motion: str | None = None,
        timeline: str | None = None,
        batch: str | None = None,
    ) -> list[str] | None:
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
            output,
        ]
        if motion:
            argv.extend(["--motion", motion])
        if timeline:
            argv.extend(["--timeline", str(timeline)])
        if batch:
            argv.extend(["--batch", str(batch)])
        if ctx.values.get("root_motion") is False:
            argv.append("--no-root-motion")
        if ctx.values.get("loop") is True:
            argv.append("--loop")
        if ctx.values.get("in_place") is True:
            argv.append("--in-place")
        if ctx.values.get("align_ground") is True:
            argv.append("--align-ground")
        return argv

    def _retarget(
        self, ctx: AdapterContext, motion: str | None, timeline: str | None = None
    ) -> ToolCommand:
        if timeline is None:
            value = ctx.value("timeline")
            timeline = str(value) if value else None
        argv = self._retarget_argv(
            ctx,
            ctx.output,
            motion=motion,
            timeline=timeline,
        )
        assert argv is not None
        return ToolCommand(argv)

    def _retarget_batch(self, ctx: AdapterContext, manifest: str) -> ToolCommand:
        draft = os.path.join(ctx.job_dir, "drafts", "preview.glb")
        argv = self._retarget_argv(ctx, draft, batch=manifest)
        assert argv is not None
        return ToolCommand(argv)

    def commands_for_step(self, ctx, spec, step, args):
        variation = ctx.value("variation")
        if variation:
            try:
                manifest = json.loads(Path(str(variation)).read_text(encoding="utf-8"))
            except Exception as error:
                raise ValueError(f"invalid ARDY variation manifest: {error}")
            kind = str(manifest.get("kind") or "generate") if isinstance(manifest, dict) else "generate"
            if kind == "export":
                timeline = manifest.get("timeline") if isinstance(manifest, dict) else None
                if not isinstance(timeline, dict):
                    raise ValueError("ARDY export variation has no timeline")
                timeline_path = os.path.join(ctx.job_dir, "variation-timeline.json")
                Path(timeline_path).write_text(json.dumps(timeline), encoding="utf-8")
                return [self._retarget(ctx, None, timeline=timeline_path)]
            clips_dir = os.path.join(ctx.job_dir, "clips")
            manifest_path = os.path.join(clips_dir, "manifest.json")
            if isinstance(manifest, dict) and manifest.get("final"):
                argv = self._retarget_argv(ctx, ctx.output, batch=manifest_path)
                assert argv is not None
                return [
                    self._generate_variation(ctx, str(variation)),
                    ToolCommand(argv),
                ]
            return [
                self._generate_variation(ctx, str(variation)),
                self._retarget_batch(ctx, manifest_path),
            ]

        cli_built = build_cli_variation(
            ctx.values, ctx.job_dir, final=True, single_animation=False
        )
        if cli_built is not None:
            cli_values, manifest = cli_built
            variation = str(cli_values.get("variation") or "")
            kind = str(manifest.get("kind") or "generate")
            if kind == "export":
                timeline = manifest.get("timeline") if isinstance(manifest, dict) else None
                if not isinstance(timeline, dict):
                    raise ValueError("ARDY export variation has no timeline")
                timeline_path = os.path.join(ctx.job_dir, "cli-timeline.json")
                Path(timeline_path).write_text(json.dumps(timeline), encoding="utf-8")
                return [self._retarget(ctx, None, timeline=timeline_path)]
            clips_dir = os.path.join(ctx.job_dir, "clips")
            manifest_path = os.path.join(clips_dir, "manifest.json")
            argv = self._retarget_argv(ctx, ctx.output, batch=manifest_path)
            assert argv is not None
            return [
                self._generate_variation(ctx, variation),
                ToolCommand(argv),
            ]

        batch = ctx.value("batch")
        if batch:
            clips_dir = os.path.join(ctx.job_dir, "clips")
            manifest = os.path.join(clips_dir, "manifest.json")
            return [
                self._generate_batch(ctx, str(batch)),
                self._retarget_batch(ctx, manifest),
            ]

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
