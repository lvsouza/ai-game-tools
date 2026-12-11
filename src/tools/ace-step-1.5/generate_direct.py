#!/usr/bin/env python3
"""Headless ACE-Step 1.5 generation (no HTTP server).

Loads the DiT (turbo) and optional 5Hz LM directly and writes audio files to
/app/output (bind-mounted to ./output on the host).

Examples:
    python generate_direct.py --example example_01
    python generate_direct.py --prompt "epic cinematic orchestral" --duration 90 --instrumental
"""

import argparse
import gc
import json
import os
import sys
import time

os.environ.setdefault("MALLOC_ARENA_MAX", "2")

for _v in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
    os.environ.pop(_v, None)


def _cleanup_memory() -> None:
    """Release Python, GPU and glibc arena memory at the end of a run."""
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            try:
                torch.cuda.empty_cache()
            except Exception:
                pass
            try:
                torch.cuda.ipc_collect()
            except Exception:
                pass
    except Exception:
        pass
    try:
        import ctypes

        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass
    gc.collect()

PROJECT_ROOT = os.environ.get("ACESTEP_PROJECT_ROOT", "/app")
CHECKPOINT_DIR = os.environ.get(
    "ACESTEP_CHECKPOINTS_DIR", os.path.join(PROJECT_ROOT, "checkpoints")
)
SAVE_DIR = os.environ.get("ACESTEP_OUTPUT_DIR", os.path.join(PROJECT_ROOT, "output"))


def load_example(name: str) -> dict:
    if not name:
        return {}
    filename = name if name.endswith(".json") else f"{name}.json"
    path = os.path.join(PROJECT_ROOT, "examples", "text2music", filename)
    if not os.path.isfile(path):
        raise SystemExit(f"Example not found: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def main() -> int:
    ap = argparse.ArgumentParser(description="Headless ACE-Step 1.5 generation")
    ap.add_argument("--example", default=os.environ.get("ACESTEP_EXAMPLE", "example_01"),
                    help="Example JSON name under examples/text2music (default: example_01)")
    ap.add_argument("--prompt", default=None, help="Override caption/prompt")
    ap.add_argument("--lyrics", default=None, help="Override lyrics")
    ap.add_argument("--duration", type=float, default=None, help="Duration in seconds (10-600)")
    ap.add_argument("--language", default=None, help="Vocal language code (e.g. en, zh, pt)")
    ap.add_argument("--instrumental", action="store_true", help="Force instrumental")
    ap.add_argument("--steps", type=int, default=8, help="Inference steps (turbo: 8)")
    ap.add_argument("--shift", type=float, default=3.0, help="Timestep shift (turbo: 3.0)")
    ap.add_argument("--batch", type=int, default=1, help="Batch size (CPU: keep 1)")
    ap.add_argument("--format", default="wav", choices=["wav", "wav32", "flac", "mp3", "opus", "aac"])
    ap.add_argument("--seed", type=int, default=-1)
    ap.add_argument("--config", default=os.environ.get("ACESTEP_CONFIG_PATH", "acestep-v15-turbo"))
    ap.add_argument("--lm", default=os.environ.get("ACESTEP_LM_MODEL_PATH", "acestep-5Hz-lm-0.6B"))
    ap.add_argument("--no-lm", action="store_true", help="DiT-only (disable 5Hz LM)")
    ap.add_argument("--no-constrained", action="store_true",
                    help="Disable FSM constrained decoding in the LM")
    ap.add_argument("--dcw", dest="dcw", action="store_true", default=None,
                    help="Force DCW on")
    ap.add_argument("--no-dcw", dest="dcw", action="store_false",
                    help="Disable DCW (stability)")
    ap.add_argument("--velocity-norm-threshold", type=float, default=0.0,
                    help="Clamp velocity norms (0=off, try 2.0)")
    ap.add_argument("--velocity-ema-factor", type=float, default=0.0,
                    help="Velocity EMA smoothing (0=off, try 0.1)")
    ap.add_argument("--sampler-mode", default="euler", choices=["euler", "heun"])
    ap.add_argument("--infer-method", default="ode", choices=["ode", "sde"])
    args = ap.parse_args()

    os.makedirs(SAVE_DIR, exist_ok=True)

    from loguru import logger
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.model_downloader import ensure_lm_model
    from acestep.inference import GenerationParams, GenerationConfig, generate_music

    ex = {}
    if args.prompt is None and args.lyrics is None and args.example:
        ex = load_example(args.example)

    caption = args.prompt if args.prompt is not None else ex.get("caption", "")
    lyrics = args.lyrics if args.lyrics is not None else ex.get("lyrics", "")
    if args.instrumental:
        lyrics = "[Instrumental]"

    thinking = bool(ex.get("think", True)) and not args.no_lm
    bpm = ex.get("bpm")
    duration = args.duration if args.duration is not None else ex.get("duration", -1)
    keyscale = ex.get("keyscale", "")
    timesig = str(ex.get("timesignature", "")) if ex.get("timesignature") else ""
    language = args.language or ex.get("language", "en")

    logger.info(f"Project root : {PROJECT_ROOT}")
    logger.info(f"Checkpoints  : {CHECKPOINT_DIR}")
    logger.info(f"Output dir   : {SAVE_DIR}")
    logger.info(f"DiT model    : {args.config}")
    logger.info(f"LM model     : {'(disabled)' if args.no_lm else args.lm}")
    logger.info("Device       : cpu")

    # ---- DiT ----
    logger.info("Initializing DiT (downloads on first run)...")
    t0 = time.time()
    dit = AceStepHandler()
    status, ok = dit.initialize_service(
        project_root=PROJECT_ROOT,
        config_path=args.config,
        device="cpu",
        use_flash_attention=False,
        compile_model=False,
        offload_to_cpu=False,
        offload_dit_to_cpu=False,
        quantization=None,
    )
    if not ok:
        logger.error(f"DiT init failed: {status}")
        return 1
    logger.info(f"DiT ready in {time.time() - t0:.1f}s")

    # ---- LM (optional) ----
    llm = None
    if not args.no_lm:
        logger.info("Ensuring LM model is present...")
        try:
            dl_ok, dl_msg = ensure_lm_model(
                model_name=args.lm, checkpoints_dir=CHECKPOINT_DIR
            )
            logger.info(dl_msg)
            if not dl_ok:
                logger.warning("LM download failed; continuing DiT-only")
                thinking = False
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"LM download error: {exc}; continuing DiT-only")
            thinking = False

        if thinking:
            logger.info("Initializing 5Hz LM (device=cpu, dtype=float32)...")
            t0 = time.time()
            llm = LLMHandler()
            lm_status, lm_ok = llm.initialize(
                checkpoint_dir=CHECKPOINT_DIR,
                lm_model_path=args.lm,
                backend=os.environ.get("ACESTEP_LM_BACKEND", "pt"),
                device="cpu",
                offload_to_cpu=False,
                dtype=None,
            )
            if lm_ok:
                logger.info(f"LM ready in {time.time() - t0:.1f}s")
            else:
                logger.warning(f"LM init failed ({lm_status}); continuing DiT-only")
                llm = None
                thinking = False

    params = GenerationParams(
        task_type="text2music",
        thinking=thinking,
        caption=caption,
        lyrics=lyrics,
        instrumental=args.instrumental,
        bpm=bpm,
        keyscale=keyscale,
        timesignature=timesig,
        vocal_language=language,
        duration=duration,
        inference_steps=args.steps,
        shift=args.shift,
        guidance_scale=1.0,
        seed=args.seed,
        use_constrained_decoding=not args.no_constrained,
        dcw_enabled=args.dcw,
        velocity_norm_threshold=args.velocity_norm_threshold,
        velocity_ema_factor=args.velocity_ema_factor,
        sampler_mode=args.sampler_mode,
        infer_method=args.infer_method,
    )
    config = GenerationConfig(
        batch_size=args.batch,
        audio_format=args.format,
        use_random_seed=args.seed < 0,
    )

    logger.info(
        "Generating | "
        f"duration={duration} lang={language} steps={args.steps} "
        f"shift={args.shift} batch={args.batch} format={args.format} thinking={thinking}"
    )
    logger.info(f"Caption: {caption[:120]!r}")

    t0 = time.time()
    try:
        result = generate_music(dit, llm, params=params, config=config, save_dir=SAVE_DIR)
        elapsed = time.time() - t0

        if not result.success:
            logger.error(f"Generation failed: {result.error} / {result.status_message}")
            return 1

        logger.info(f"Generation OK in {elapsed:.1f}s ({len(result.audios)} file(s))")
        for audio in result.audios:
            path = audio.get("path")
            if path:
                size_mb = os.path.getsize(path) / (1024 * 1024) if os.path.exists(path) else 0
                print(f"AUDIO: {path} ({size_mb:.1f} MB)")
        return 0
    finally:
        try:
            del dit
            del llm
        except Exception:
            pass
        _cleanup_memory()


if __name__ == "__main__":
    sys.exit(main())
