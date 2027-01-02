"""Native adapter for FLUX.2 Klein (sd-cli)."""

from __future__ import annotations

import os
import random

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand

PRESETS = {
    "standard": {"profile": "distilled", "steps": 4, "cfg": 1.0, "width": 1024, "height": 1024, "hires": 0, "offload": 1},
    "fast": {"profile": "distilled", "steps": 4, "cfg": 1.0, "width": 768, "height": 768, "hires": 0, "offload": 1},
    "quality": {"profile": "base", "steps": 20, "cfg": 4.0, "width": 1024, "height": 1024, "hires": 0, "offload": 1},
    "print": {
        "profile": "base", "steps": 20, "cfg": 4.0, "width": 1024, "height": 1024,
        "hires": 1, "offload": 1, "hires_scale": 2, "hires_denoise": 0.5,
    },
    "portrait": {"profile": "distilled", "steps": 4, "cfg": 1.0, "width": 880, "height": 1184, "hires": 0, "offload": 1},
    "landscape": {"profile": "distilled", "steps": 4, "cfg": 1.0, "width": 1184, "height": 880, "hires": 0, "offload": 1},
    "edit": {"profile": "distilled", "steps": 4, "cfg": 1.0, "width": 1024, "height": 1024, "hires": 0, "offload": 1},
}

ASPECTS = {
    "1:1": (1024, 1024),
    "3:4": (880, 1184),
    "4:3": (1184, 880),
    "9:16": (752, 1392),
    "16:9": (1392, 752),
}

PROFILE_FILES = {
    "distilled": "flux-2-klein-4b-Q8_0.gguf",
    "base": "flux-2-klein-base-4b-Q8_0.gguf",
}
ENCODER_FILE = "Qwen3-4B-Q8_0.gguf"
VAE_FILE = "flux2-vae.safetensors"


def _snap16(value: int) -> int:
    return ((value + 8) // 16) * 16


@register("fluximage")
class FluximageAdapter(ToolAdapter):
    tool = "fluximage"
    handles_output = True

    def _resolve(self, ctx: AdapterContext, name: str) -> str:
        dirs = [
            os.path.join(ctx.runtime.data_dir_for("fluximage"), "models"),
            ctx.runtime.shared_qwen_models(),
            os.path.join(ctx.runtime.root("fluximage"), "usr", "share", "fluximage", "models"),
        ]
        for directory in dirs:
            if directory and os.path.isfile(os.path.join(directory, name)):
                return os.path.join(directory, name)
        return ""

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        values = ctx.values
        preset = str(ctx.value("preset", ""))
        preset_cfg = PRESETS.get(preset, {}) if preset else {}
        profile = str(ctx.value("profile") or preset_cfg.get("profile") or "distilled")
        if profile not in PROFILE_FILES:
            raise ValueError(f"unknown profile '{profile}' (use distilled or base)")
        steps = int(ctx.value("steps", preset_cfg.get("steps", 20 if profile == "base" else 4)))
        cfg = float(ctx.value("cfg", preset_cfg.get("cfg", 4.0 if profile == "base" else 1.0)))

        aspect = str(ctx.value("aspect", ""))
        if aspect:
            if aspect not in ASPECTS:
                raise ValueError(f"unknown aspect '{aspect}'")
            width, height = ASPECTS[aspect]
        else:
            width = int(preset_cfg.get("width", 1024))
            height = int(preset_cfg.get("height", 1024))
        width = _snap16(int(ctx.value("width", width)))
        height = _snap16(int(ctx.value("height", height)))

        sampler = str(ctx.value("sampler", "euler"))
        scheduler = str(ctx.value("scheduler", "flux2"))
        flash = str(ctx.value("flash_attn", "auto"))

        hires = 1 if values.get("hires") is True else int(preset_cfg.get("hires", 0))
        hires_scale = ctx.value("hires_scale", preset_cfg.get("hires_scale"))
        hires_denoise = ctx.value("hires_denoise", preset_cfg.get("hires_denoise"))

        seed_value = ctx.value("seed")
        if seed_value is None:
            seed = 42
        elif str(seed_value) == "-1":
            seed = random.randint(0, 2147483646)
        else:
            seed = int(seed_value)

        diffusion = self._resolve(ctx, PROFILE_FILES[profile])
        encoder = self._resolve(ctx, ENCODER_FILE)
        vae = self._resolve(ctx, VAE_FILE)
        if not diffusion:
            raise ValueError(f"diffusion model for profile '{profile}' not found")
        if not encoder:
            raise ValueError(f"text encoder '{ENCODER_FILE}' not found")
        if not vae:
            raise ValueError(f"VAE '{VAE_FILE}' not found")

        prompt = str(ctx.value("prompt", ""))
        if not prompt.strip():
            raise ValueError("empty prompt")
        refs = []
        for name in ("ref_image", "ref_images"):
            raw = values.get(name)
            if raw is None:
                continue
            if isinstance(raw, list):
                refs.extend(str(item) for item in raw if item)
            elif raw:
                refs.append(str(raw))

        argv = [
            os.path.join(ctx.runtime.prefix("fluximage"), "usr", "bin", "sd-cli"),
            "--diffusion-model", diffusion,
            "--llm", encoder,
            "--vae", vae,
            "-p", prompt,
        ]
        negative = ctx.value("negative")
        if negative is not None:
            argv.extend(["--negative-prompt", str(negative)])
        argv.extend(
            [
                "--width", str(width),
                "--height", str(height),
                "--steps", str(steps),
                "--cfg-scale", str(cfg),
                "--sampling-method", sampler,
                "--scheduler", scheduler,
                "--seed", str(seed),
            ]
        )
        for name, flag in (
            ("guidance", "--guidance"),
            ("sigmas", "--sigmas"),
            ("batch", "--batch-count"),
            ("clip_skip", "--clip-skip"),
            ("eta", "--eta"),
            ("flow_shift", "--flow-shift"),
        ):
            value = ctx.value(name)
            if value is not None:
                argv.extend([flag, str(value)])
        for ref in refs:
            if ref:
                argv.extend(["-r", str(ref)])
        for name, flag in (
            ("init_image", "--init-img"),
            ("mask", "--mask"),
            ("strength", "--strength"),
        ):
            value = ctx.value(name)
            if value is not None:
                argv.extend([flag, str(value)])

        offload = ctx.value("offload_to_cpu")
        if offload is True or (offload is None and int(preset_cfg.get("offload", os.environ.get("FLUXIMAGE_OFFLOAD", "1"))) == 1):
            argv.append("--offload-to-cpu")
        argv.extend(["--flash-attn", flash])
        for name, flag in (
            ("backend", "--backend"),
            ("params_backend", "--params-backend"),
            ("vae_tile_size", "--vae-tile-size"),
            ("vae_tile_overlap", "--vae-tile-overlap"),
            ("threads", "--threads"),
            ("max_vram", "--max-vram"),
            ("max_ram", "--max-ram"),
            ("cache_mode", "--cache-mode"),
            ("cache_option", "--cache-option"),
        ):
            value = ctx.value(name)
            if value is not None:
                argv.extend([flag, str(value)])
        if values.get("vae_tiling") is True:
            argv.append("--vae-tiling")
        if values.get("vae_on_cpu") is True:
            argv.append("--vae-on-cpu")
        if values.get("clip_on_cpu") is True:
            argv.append("--clip-on-cpu")

        if hires == 1:
            argv.append("--hires")
            for value, flag in (
                (hires_scale, "--hires-scale"),
                (ctx.value("hires_width"), "--hires-width"),
                (ctx.value("hires_height"), "--hires-height"),
                (ctx.value("hires_steps"), "--hires-steps"),
                (hires_denoise, "--hires-denoising-strength"),
                (ctx.value("hires_upscaler"), "--hires-upscaler"),
                (ctx.value("hires_sigmas"), "--hires-sigmas"),
            ):
                if value is not None:
                    argv.extend([flag, str(value)])

        for name, flag in (
            ("control_image", "--control-image"),
            ("control_net", "--control-net"),
            ("control_type", "--control-type"),
            ("control_strength", "--control-strength"),
        ):
            value = ctx.value(name)
            if value is not None:
                argv.extend([flag, str(value)])
        if values.get("disable_metadata") is True:
            argv.append("--disable-image-metadata")

        preview = str(ctx.value("preview", "proj") or "proj").lower()
        if preview == "auto":
            preview = "proj"
        try:
            batch_count = int(ctx.value("batch", 1) or 1)
        except (TypeError, ValueError):
            batch_count = 1
        if preview in ("proj", "vae") and batch_count == 1:
            preview_dir = os.path.join(ctx.job_dir, ".live")
            try:
                os.makedirs(preview_dir, exist_ok=True)
            except OSError:
                pass
            argv.extend(
                [
                    "--preview",
                    preview,
                    "--preview-path",
                    os.path.join(preview_dir, "preview.png"),
                ]
            )
            interval = ctx.value("preview_interval")
            if interval not in (None, ""):
                argv.extend(["--preview-interval", str(interval)])

        argv.extend(["-o", ctx.output])
        return [ToolCommand(argv)]
