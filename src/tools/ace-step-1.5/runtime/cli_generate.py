#!/usr/bin/env python3
"""acestepmusic generate/edit — CPU-only ACE-Step 1.5 CLI.

Tasks: text2music, cover, repaint, lego, extract, complete, stems.
Contract: with --json, one JSON document on stdout; logs on stderr.
Exit codes: 0 ok, 2 usage, 3 not found, 4 runtime/invalid audio.

Every track runs in its own child process; --count and stems are sequential,
so peak memory equals a single track.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import gc
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("MALLOC_ARENA_MAX", "2")

SRC = os.environ.get("ACESTEPMUSIC_SRC") or str(Path(__file__).resolve().parent)
for _p in (SRC, os.path.join(SRC, "shims")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

CKPT = os.environ.get("ACESTEP_CHECKPOINTS_DIR") or str(Path(SRC).resolve().parent / "models")
DATA_DIR = os.environ.get("ACESTEPMUSIC_DATA_DIR") or os.path.expanduser(
    "~/.local/share/acestepmusic"
)

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NOT_FOUND = 3
EXIT_RUNTIME = 4
EXIT_BAD_AUDIO = 42

VALID_FORMATS = {"wav", "wav32", "flac", "mp3", "opus", "aac"}
VALID_TASKS = {"text2music", "cover", "repaint", "lego", "extract", "complete", "stems"}
BASE_ONLY = {"lego", "extract", "complete", "stems"}


# ---------------------------------------------------------------------------
# Memory / helpers
# ---------------------------------------------------------------------------
def _cleanup_memory() -> None:
    gc.collect()
    try:
        if "torch" in sys.modules:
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


def _track_names():
    try:
        from acestep.constants import TRACK_NAMES
        return list(TRACK_NAMES)
    except Exception:
        return [
            "woodwinds", "brass", "fx", "synth", "strings", "percussion",
            "keyboard", "guitar", "bass", "drums", "backing_vocals", "vocals",
        ]


def _load_example(name: str) -> dict:
    filename = name if name.endswith(".json") else f"{name}.json"
    path = Path(SRC) / "examples" / "text2music" / filename
    if not path.is_file():
        raise SystemExit(f"example not found: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _resolve_format(args) -> str:
    if args.format:
        return args.format
    if args.output:
        ext = Path(args.output).suffix.lower().lstrip(".")
        if ext in VALID_FORMATS:
            return ext
    return "wav"


def _resolve_model(args) -> str:
    if args.model:
        return args.model
    return "acestep-v15-base" if args.task_type in BASE_ONLY else "acestep-v15-turbo"


def _default_instruction(task: str, track: str | None, tracks: list[str]) -> str:
    try:
        from acestep.constants import DEFAULT_DIT_INSTRUCTION, TASK_INSTRUCTIONS
    except Exception:
        return "Fill the audio semantic mask based on the given conditions:"
    if task == "lego":
        return TASK_INSTRUCTIONS["lego"].format(TRACK_NAME=(track or "TRACK").upper())
    if task == "extract":
        return TASK_INSTRUCTIONS["extract"].format(TRACK_NAME=(track or "TRACK").upper())
    if task == "complete":
        return TASK_INSTRUCTIONS["complete"].format(TRACK_CLASSES=", ".join(tracks))
    if task in ("cover", "repaint"):
        return TASK_INSTRUCTIONS[task]
    return DEFAULT_DIT_INSTRUCTION


def _edit_suffix(args) -> str:
    task = args.task_type
    if task == "cover":
        return "cover"
    if task == "repaint":
        return f"repaint_{args.repainting_start:g}-{args.repainting_end:g}"
    if task == "lego":
        return f"lego_{args.track_name}"
    if task == "extract":
        return str(args.track_name)
    if task == "complete":
        return "complete"
    return "edit"


def _track_output(args, fmt: str, i: int, count: int, stamp: str) -> str:
    out_dir = Path(DATA_DIR) / "outputs"
    if args.output:
        p = Path(args.output).expanduser()
        if p.is_dir():
            return str(p / f"{stamp}_{i}.{fmt}")
        if count == 1:
            return str(p) if p.suffix else str(p) + f".{fmt}"
        return str(p.with_name(f"{p.stem}_{i}{p.suffix or '.' + fmt}"))
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.task_type == "text2music":
        base = f"{stamp}_acestep"
    elif args.src_audio:
        base = f"{Path(args.src_audio).stem}_{_edit_suffix(args)}"
    else:
        base = f"{stamp}_acestep"
    return str(out_dir / (f"{base}.{fmt}" if count == 1 else f"{base}_{i}.{fmt}"))


def _audio_health(tensor, sr: int) -> tuple[bool, str]:
    try:
        import torch

        if tensor is None:
            return True, "no tensor"
        t = tensor.detach().float().cpu()
        if torch.isnan(t).any() or torch.isinf(t).any():
            return False, "NaN/Inf in audio"
        mono = t.mean(dim=0) if t.dim() == 2 else t
        if mono.numel() == 0:
            return False, "empty audio"
        peak = float(mono.abs().max())
        win = max(1, int(sr))
        rms_vals = []
        for i in range(0, mono.numel(), win):
            seg = mono[i:i + win]
            if seg.numel():
                rms_vals.append(float(torch.sqrt(torch.mean(seg * seg))))
        rms_vals.sort()
        med = rms_vals[len(rms_vals) // 2] if rms_vals else 0.0
        med_db = 20 * math.log10(max(med, 1e-9))
        if peak < 1e-3 or med_db < -50.0:
            return False, f"near-silent audio (median {med_db:.1f} dBFS, peak {peak:.4f})"
        return True, f"median {med_db:.1f} dBFS"
    except Exception as exc:  # noqa: BLE001
        return True, f"health check skipped: {exc}"


def _validate_result(result) -> None:
    if os.environ.get("ACESTEPMUSIC_SKIP_HEALTH", "").strip().lower() in ("1", "true", "yes", "on"):
        return
    for audio in (result.audios or []):
        ok, reason = _audio_health(audio.get("tensor"), int(audio.get("sample_rate", 48000)))
        if not ok:
            raise RuntimeError(f"invalid audio: {reason}")


def _audio_meta(path: str, fallback_tensor=None, fallback_sr: int = 48000):
    try:
        import soundfile as sf

        i = sf.info(path)
        return i.samplerate, i.channels, i.frames
    except Exception:
        pass
    try:
        import torch

        if fallback_tensor is not None:
            t = fallback_tensor
            ch = int(t.shape[0]) if t.dim() == 2 else 1
            n = int(t.shape[-1])
            return int(fallback_sr), ch, n
    except Exception:
        pass
    return int(fallback_sr), 2, 0


# ---------------------------------------------------------------------------
# One attempt (worker only, always CPU)
# ---------------------------------------------------------------------------
def _run_once(args, base_params, fmt: str, tmp_dir: str):
    from loguru import logger
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.model_downloader import ensure_lm_model
    from acestep.inference import (
        GenerationParams, GenerationConfig, generate_music, create_sample, format_sample,
    )

    model = _resolve_model(args)
    logger.info(
        f"task={args.task_type} model={model} "
        f"lm={'(disabled)' if args.no_lm else args.lm}"
    )

    dit = AceStepHandler()
    status, ok = dit.initialize_service(
        project_root=SRC,
        config_path=model,
        device="cpu",
        use_flash_attention=False,
        compile_model=False,
        offload_to_cpu=False,
        offload_dit_to_cpu=False,
        quantization=None,
    )
    if not ok:
        raise RuntimeError(f"DiT init failed: {status}")

    if args.lora:
        try:
            lora_status = dit.load_lora(args.lora)
            logger.info(f"LoRA: {lora_status}")
            if args.lora_scale is not None and hasattr(dit, "set_lora_scale"):
                logger.info(f"LoRA scale: {dit.set_lora_scale(args.lora_scale)}")
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(f"Failed to load LoRA '{args.lora}': {exc}")

    need_lm = (
        not args.no_lm
        and (bool(args.sample_query) or bool(args.format_input) or bool(base_params.get("thinking")))
    )
    llm = None
    if need_lm:
        dl_ok, dl_msg = ensure_lm_model(model_name=args.lm, checkpoints_dir=CKPT)
        logger.info(dl_msg)
        if not dl_ok:
            raise RuntimeError(f"LM model unavailable: {dl_msg}")
        llm = LLMHandler()
        lm_status, lm_ok = llm.initialize(
            checkpoint_dir=CKPT,
            lm_model_path=args.lm,
            backend="pt",
            device="cpu",
            offload_to_cpu=False,
            dtype=None,
        )
        if not lm_ok:
            raise RuntimeError(f"LM init failed: {lm_status}")

    try:
        if args.sample_query:
            if llm is None:
                raise RuntimeError("--sample-query requires the LM (do not use --no-lm)")
            sample = create_sample(
                llm_handler=llm,
                query=args.sample_query,
                instrumental=bool(args.instrumental),
                vocal_language=(base_params.get("vocal_language") or None)
                if base_params.get("vocal_language") not in (None, "", "unknown") else None,
                temperature=0.85,
            )
            if not sample.success:
                raise RuntimeError(f"sample generation failed: {sample.error or sample.status_message}")
            base_params.update({
                "caption": sample.caption or base_params.get("caption", ""),
                "lyrics": sample.lyrics or base_params.get("lyrics", ""),
                "bpm": sample.bpm or base_params.get("bpm"),
                "duration": sample.duration or base_params.get("duration"),
                "keyscale": sample.keyscale or base_params.get("keyscale", ""),
                "timesignature": sample.timesignature or base_params.get("timesignature", ""),
                "vocal_language": sample.language or base_params.get("vocal_language", "en"),
                "thinking": True,
            })
            logger.info(f"Simple Mode caption: {base_params['caption'][:120]!r}")

        if args.format_input:
            if llm is None:
                raise RuntimeError("--format-input requires the LM (do not use --no-lm)")
            formatted = format_sample(
                llm_handler=llm,
                caption=base_params.get("caption", ""),
                lyrics=base_params.get("lyrics", ""),
                user_metadata={
                    "bpm": base_params.get("bpm"),
                    "keyscale": base_params.get("keyscale"),
                    "timesignature": base_params.get("timesignature"),
                    "duration": base_params.get("duration"),
                    "language": base_params.get("vocal_language"),
                },
                temperature=0.85,
            )
            if not formatted.success:
                raise RuntimeError(f"format failed: {formatted.error or formatted.status_message}")
            base_params.update({
                "caption": formatted.caption or base_params.get("caption", ""),
                "lyrics": formatted.lyrics or base_params.get("lyrics", ""),
                "bpm": formatted.bpm or base_params.get("bpm"),
                "duration": formatted.duration or base_params.get("duration"),
                "keyscale": formatted.keyscale or base_params.get("keyscale", ""),
                "timesignature": formatted.timesignature or base_params.get("timesignature", ""),
                "vocal_language": formatted.language or base_params.get("vocal_language", "en"),
            })
            logger.info(f"Format Input caption: {base_params['caption'][:120]!r}")

        params = GenerationParams(**base_params)
        config = GenerationConfig(
            batch_size=1,
            audio_format=fmt,
            use_random_seed=args.seed < 0,
        )
        result = generate_music(dit, llm, params=params, config=config, save_dir=tmp_dir)
    finally:
        try:
            del dit
            del llm
        except Exception:
            pass
        _cleanup_memory()

    if not result.success:
        raise RuntimeError(result.error or result.status_message or "generation failed")
    _validate_result(result)
    return result


# ---------------------------------------------------------------------------
# Worker (one track)
# ---------------------------------------------------------------------------
def _worker_generate(args) -> dict:
    from loguru import logger

    if args.task_type not in VALID_TASKS:
        raise SystemExit(f"unknown task: {args.task_type}")
    if args.task_type == "stems":
        raise SystemExit("stems is handled by the supervisor")

    tracks = [t.strip() for t in (args.track_classes or "").split(",") if t.strip()]
    valid_tracks = set(_track_names())
    if args.track_name and args.track_name not in valid_tracks:
        raise SystemExit(f"unknown track: {args.track_name} (valid: {', '.join(sorted(valid_tracks))})")
    for t in tracks:
        if t not in valid_tracks:
            raise SystemExit(f"unknown track: {t} (valid: {', '.join(sorted(valid_tracks))})")

    if args.task_type in {"cover", "repaint", "lego", "extract", "complete"} and not args.src_audio:
        raise SystemExit(f"--src-audio is required for task '{args.task_type}'")
    if args.reference_audio and args.task_type != "text2music":
        raise SystemExit("--reference-audio is only valid for text2music")
    if args.task_type in {"cover", "repaint", "lego", "complete"} and not args.prompt:
        raise SystemExit(f"--prompt is required for task '{args.task_type}'")
    if args.task_type in {"lego", "extract"} and not args.track_name:
        raise SystemExit(f"--track-name is required for task '{args.task_type}'")
    if args.task_type == "complete" and not tracks:
        raise SystemExit("--tracks (comma-separated) is required for task 'complete'")
    if args.task_type == "repaint":
        if args.repainting_start is None:
            raise SystemExit("--start is required for repaint")
        if args.repainting_end is None:
            args.repainting_end = -1
        if args.repainting_end != -1 and args.repainting_end <= args.repainting_start:
            raise SystemExit("--end must be greater than --start (or -1)")
        span = (args.repainting_end - args.repainting_start) if args.repainting_end != -1 else None
        if span is not None and (span < 3 or span > 90):
            logger.warning(f"repaint span {span:g}s is outside the recommended 3-90s range")
    if args.sample_query or args.format_input:
        if args.task_type != "text2music":
            raise SystemExit("--sample-query/--format-input are only valid for text2music")
        if args.no_lm:
            raise SystemExit("--sample-query/--format-input require the LM (remove --no-lm)")

    ex = {}
    if args.task_type == "text2music" and args.example and args.prompt is None and args.lyrics is None:
        try:
            ex = _load_example(args.example)
        except SystemExit as exc:
            print(f"error: {exc}", file=sys.stderr)
            raise SystemExit(EXIT_NOT_FOUND)

    caption = args.prompt if args.prompt is not None else ex.get("caption", "")
    lyrics = args.lyrics if args.lyrics is not None else ex.get("lyrics", "")
    if args.lyrics_file:
        with open(args.lyrics_file, "r", encoding="utf-8") as fh:
            lyrics = fh.read()
    if args.instrumental:
        lyrics = "[Instrumental]"

    if args.task_type == "text2music" and not caption and not lyrics and not args.sample_query:
        raise SystemExit("provide --prompt/--lyrics, --example, or --sample-query")

    duration = args.duration
    if duration is None:
        duration = ex.get("duration", 120) if args.task_type == "text2music" else -1
    bpm = args.bpm if args.bpm is not None else (ex.get("bpm") if args.task_type == "text2music" else None)
    keyscale = args.keyscale if args.keyscale is not None else (ex.get("keyscale", "") if args.task_type == "text2music" else "")
    timesig = (args.timesignature if args.timesignature is not None else
               (str(ex.get("timesignature", "")) if ex.get("timesignature") else "")) if args.task_type == "text2music" else ""
    language = args.vocal_language if args.vocal_language is not None else (
        ex.get("language", "en") if args.task_type == "text2music" else "unknown"
    )

    if args.task_type in {"cover", "repaint", "extract"}:
        thinking = False
    elif args.task_type in {"text2music", "lego", "complete"}:
        thinking = bool(ex.get("think", True)) and not args.no_lm if args.task_type == "text2music" else (not args.no_lm)
    else:
        thinking = False
    if args.sample_query or args.format_input:
        thinking = True

    instruction = args.instruction or _default_instruction(args.task_type, args.track_name, tracks)

    fmt = _resolve_format(args)
    output = args.output
    if not output:
        output = _track_output(args, fmt, 1, 1, time.strftime("%Y%m%d-%H%M%S"))
    output = str(Path(output).expanduser())
    if not Path(output).suffix:
        output += f".{fmt}"
    Path(output).parent.mkdir(parents=True, exist_ok=True)

    model = _resolve_model(args)
    if not (Path(CKPT) / model).is_dir():
        print(f"error: model not found: {Path(CKPT) / model}", file=sys.stderr)
        raise SystemExit(EXIT_NOT_FOUND)

    is_base = "turbo" not in model
    steps = args.steps if args.steps is not None else (32 if is_base else 8)
    shift = args.shift if args.shift is not None else (1.0 if is_base else 3.0)
    guidance = args.guidance_scale if args.guidance_scale is not None else (7.0 if is_base else 1.0)
    timesteps = None
    if args.timesteps:
        try:
            timesteps = [float(x) for x in str(args.timesteps).split(",") if x.strip()]
        except ValueError:
            raise SystemExit("--timesteps must be comma-separated numbers")

    base_params = dict(
        task_type=args.task_type,
        thinking=thinking,
        caption=caption,
        lyrics=lyrics,
        instrumental=args.instrumental,
        bpm=bpm,
        keyscale=keyscale,
        timesignature=timesig,
        vocal_language=language,
        duration=duration,
        inference_steps=steps,
        shift=shift,
        guidance_scale=guidance,
        infer_method=args.infer_method,
        sampler_mode=args.sampler_mode,
        velocity_norm_threshold=args.velocity_norm_threshold,
        velocity_ema_factor=args.velocity_ema_factor,
        cfg_interval_start=args.cfg_interval_start,
        cfg_interval_end=args.cfg_interval_end,
        use_adg=args.use_adg,
        timesteps=timesteps,
        seed=args.seed,
        use_constrained_decoding=args.constrained_decoding,
        dcw_enabled=args.dcw,
        instruction=instruction,
        src_audio=args.src_audio,
        reference_audio=args.reference_audio,
        repainting_start=args.repainting_start if args.repainting_start is not None else 0.0,
        repainting_end=args.repainting_end if args.repainting_end is not None else -1,
        chunk_mask_mode=args.chunk_mask_mode,
        repaint_mode=args.repaint_mode,
        repaint_strength=args.repaint_strength,
        audio_cover_strength=args.cover_strength,
    )

    tmp_dir = tempfile.mkdtemp(prefix="acestepmusic-")
    t0 = time.time()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            result = _run_once(args, base_params, fmt, tmp_dir)
        elapsed = time.time() - t0
        audios = result.audios or []
        if not audios:
            raise RuntimeError("generation produced no audio")
        outputs = []
        for idx, audio in enumerate(audios):
            src_path = audio.get("path")
            if not src_path or not Path(src_path).exists():
                continue
            dst = output if len(audios) == 1 else str(Path(output).with_name(f"{Path(output).stem}_{idx+1}{Path(output).suffix}"))
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            if os.path.abspath(src_path) != os.path.abspath(dst):
                shutil.move(src_path, dst)
            sr, ch, frames = _audio_meta(dst, audio.get("tensor"), audio.get("sample_rate", 48000))
            outputs.append({
                "path": os.path.abspath(dst),
                "format": fmt,
                "sample_rate": int(sr),
                "channels": int(ch),
                "duration_seconds": round(frames / sr, 3) if sr else None,
                "bytes": os.path.getsize(dst),
                "seed": (audio.get("params") or {}).get("seed"),
                "track": args.track_name,
            })
        if not outputs:
            raise RuntimeError("audio file was not written")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        _cleanup_memory()

    return {
        "command": "generate",
        "task_type": args.task_type,
        "output": outputs[0]["path"],
        "outputs": outputs,
        "format": fmt,
        "model": model,
        "lm": None if (args.no_lm or not thinking) else args.lm,
        "device": "cpu",
        "elapsed_seconds": round(elapsed, 2),
        "caption": caption,
        "instrumental": bool(args.instrumental),
        "thinking": bool(thinking),
        "source": args.src_audio,
        "reference": args.reference_audio,
        "start": args.repainting_start,
        "end": args.repainting_end,
        "cover_strength": args.cover_strength,
        "track": args.track_name,
        "tracks": tracks,
        "instruction": instruction,
        "lora": args.lora,
        "lora_scale": args.lora_scale,
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _parse_args(argv=None):
    ap = argparse.ArgumentParser(prog="acestepmusic generate")
    ap.add_argument("--prompt", "-p", default=None)
    ap.add_argument("--lyrics", default=None)
    ap.add_argument("--lyrics-file", default=None)
    ap.add_argument("--example", default=None)
    ap.add_argument("--instrumental", action="store_true")
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--bpm", type=int, default=None)
    ap.add_argument("--keyscale", default=None)
    ap.add_argument("--timesignature", default=None)
    ap.add_argument("--vocal-language", dest="vocal_language", default=None)
    ap.add_argument("--format", default=None, choices=sorted(VALID_FORMATS))
    ap.add_argument("-o", "--output", default=None)
    ap.add_argument("--count", "--batch", dest="count", type=int, default=1)
    ap.add_argument("--seed", type=int, default=-1)
    ap.add_argument("--steps", type=int, default=None)
    ap.add_argument("--shift", type=float, default=None)
    ap.add_argument("--guidance-scale", type=float, default=None)
    ap.add_argument("--infer-method", default="ode", choices=["ode", "sde"])
    ap.add_argument("--sampler-mode", default="euler", choices=["euler", "heun"])
    ap.add_argument("--velocity-norm-threshold", type=float, default=0.0)
    ap.add_argument("--velocity-ema-factor", type=float, default=0.0)
    ap.add_argument("--cfg-interval-start", type=float, default=0.0)
    ap.add_argument("--cfg-interval-end", type=float, default=1.0)
    ap.add_argument("--use-adg", action="store_true")
    ap.add_argument("--timesteps", default=None)
    ap.add_argument("--model", default=None)
    ap.add_argument("--lm", default=os.environ.get("ACESTEP_LM_MODEL_PATH", "acestep-5Hz-lm-0.6B"))
    ap.add_argument("--no-lm", action="store_true")
    ap.add_argument("--constrained-decoding", action="store_true")
    ap.add_argument("--dcw", dest="dcw", action="store_true", default=None)
    ap.add_argument("--no-dcw", dest="dcw", action="store_false")
    ap.add_argument("--task-type", default="text2music", choices=sorted(VALID_TASKS))
    ap.add_argument("--src-audio", default=None)
    ap.add_argument("--reference-audio", default=None)
    ap.add_argument("--start", dest="repainting_start", type=float, default=None)
    ap.add_argument("--end", dest="repainting_end", type=float, default=None)
    ap.add_argument("--chunk-mask-mode", default="auto", choices=["auto", "explicit"])
    ap.add_argument("--repaint-mode", default="balanced", choices=["balanced", "conservative", "aggressive"])
    ap.add_argument("--repaint-strength", type=float, default=0.5)
    ap.add_argument("--cover-strength", type=float, default=1.0)
    ap.add_argument("--instruction", default=None)
    ap.add_argument("--track-name", "--track", dest="track_name", default=None)
    ap.add_argument("--track-classes", "--tracks", dest="track_classes", default=None)
    ap.add_argument("--sample-query", default=None)
    ap.add_argument("--format-input", action="store_true")
    ap.add_argument("--lora", default=None)
    ap.add_argument("--lora-scale", type=float, default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--_worker", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--_report", default=None, help=argparse.SUPPRESS)
    return ap.parse_args(argv)


def _configure_logger(quiet: bool) -> None:
    from loguru import logger

    logger.remove()
    logger.add(sys.stderr, level="WARNING" if quiet else "INFO")


def _print_report(report: dict, args) -> None:
    if args.json:
        print(json.dumps(report, indent=2))
        return
    print(f"wrote: {report['output']}")
    for o in report.get("outputs", []):
        track = f" [{o['track']}]" if o.get("track") else ""
        print(f"  {o['path']}{track}  {o['duration_seconds']}s  {o['format']}  {o['bytes']} bytes")
    print(f"task: {report.get('task_type')}  tracks: {report.get('count', 1)}  elapsed: {report.get('elapsed_seconds')}s")


def _worker_cmd(args, output_path: str, report_path: str) -> list[str]:
    cmd = [
        sys.executable, os.path.abspath(__file__),
        "--_worker", "--_report", report_path,
        "--output", output_path,
        "--task-type", args.task_type,
    ]

    def add(flag, val):
        if val is not None:
            cmd.extend([flag, str(val)])

    add("--prompt", args.prompt)
    add("--lyrics", args.lyrics)
    add("--lyrics-file", args.lyrics_file)
    add("--example", args.example)
    if args.instrumental:
        cmd.append("--instrumental")
    add("--duration", args.duration)
    add("--bpm", args.bpm)
    add("--keyscale", args.keyscale)
    add("--timesignature", args.timesignature)
    add("--vocal-language", args.vocal_language)
    add("--format", args.format)
    add("--seed", args.seed)
    add("--steps", args.steps)
    add("--shift", args.shift)
    add("--guidance-scale", args.guidance_scale)
    add("--infer-method", args.infer_method)
    add("--sampler-mode", args.sampler_mode)
    add("--velocity-norm-threshold", args.velocity_norm_threshold)
    add("--velocity-ema-factor", args.velocity_ema_factor)
    add("--cfg-interval-start", args.cfg_interval_start)
    add("--cfg-interval-end", args.cfg_interval_end)
    if args.use_adg:
        cmd.append("--use-adg")
    add("--timesteps", args.timesteps)
    add("--model", args.model)
    add("--lm", args.lm)
    if args.no_lm:
        cmd.append("--no-lm")
    if args.constrained_decoding:
        cmd.append("--constrained-decoding")
    if args.dcw is True:
        cmd.append("--dcw")
    elif args.dcw is False:
        cmd.append("--no-dcw")
    add("--src-audio", args.src_audio)
    add("--reference-audio", args.reference_audio)
    add("--start", args.repainting_start)
    add("--end", args.repainting_end)
    add("--chunk-mask-mode", args.chunk_mask_mode)
    add("--repaint-mode", args.repaint_mode)
    add("--repaint-strength", args.repaint_strength)
    add("--cover-strength", args.cover_strength)
    add("--instruction", args.instruction)
    add("--track-name", args.track_name)
    add("--track-classes", args.track_classes)
    add("--sample-query", args.sample_query)
    if args.format_input:
        cmd.append("--format-input")
    add("--lora", args.lora)
    add("--lora-scale", args.lora_scale)
    if args.quiet:
        cmd.append("--quiet")
    if args.json:
        cmd.append("--json")
    return cmd


def _run_worker(args) -> int:
    _configure_logger(args.quiet)
    try:
        report = _worker_generate(args)
        if args._report:
            Path(args._report).write_text(json.dumps(report, indent=2), encoding="utf-8")
        else:
            _print_report(report, args)
        return EXIT_OK
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else EXIT_USAGE
    except Exception as exc:  # noqa: BLE001
        code = EXIT_BAD_AUDIO if "invalid audio" in str(exc).lower() else EXIT_RUNTIME
        print(f"error: generation failed: {exc}", file=sys.stderr)
        return code
    finally:
        _cleanup_memory()


def _run_one(args, output_path: str) -> tuple[int, dict | None]:
    report_path = tempfile.mktemp(prefix="acestepmusic-", suffix=".json")
    try:
        rc = subprocess.run(
            _worker_cmd(args, output_path, report_path),
            stdout=sys.stderr, stderr=sys.stderr,
        ).returncode
        if rc != 0:
            return (EXIT_RUNTIME if rc == EXIT_BAD_AUDIO else rc), None
        return 0, json.loads(Path(report_path).read_text(encoding="utf-8"))
    finally:
        try:
            os.unlink(report_path)
        except OSError:
            pass
        _cleanup_memory()


def _run_supervisor(args) -> int:
    _configure_logger(args.quiet)
    if args.count < 1:
        print("error: --count must be >= 1", file=sys.stderr)
        return EXIT_USAGE
    fmt = _resolve_format(args)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    t0 = time.time()

    if args.task_type == "stems":
        if not args.src_audio:
            print("error: stems requires --src-audio", file=sys.stderr)
            return EXIT_USAGE
        tracks = [t.strip() for t in (args.track_classes or "").split(",") if t.strip()]
        if not tracks:
            tracks = _track_names()
        valid = set(_track_names())
        bad = [t for t in tracks if t not in valid]
        if bad:
            print(f"error: unknown track(s): {', '.join(bad)}", file=sys.stderr)
            return EXIT_USAGE
        out_dir = Path(args.output).expanduser() if args.output else (Path(DATA_DIR) / "outputs")
        out_dir.mkdir(parents=True, exist_ok=True)
        all_outputs = []
        first = None
        for track in tracks:
            sub = copy.copy(args)
            sub.task_type = "extract"
            sub.track_name = track
            sub.track_classes = None
            sub.count = 1
            sub.output = str(out_dir / f"{Path(args.src_audio).stem}_{track}.{fmt}")
            rc, report = _run_one(sub, sub.output)
            if rc != 0:
                return rc
            if first is None:
                first = report
            all_outputs.extend(report.get("outputs", []))
        report = {
            "command": "generate",
            "task_type": "stems",
            "output": all_outputs[0]["path"] if all_outputs else "",
            "outputs": all_outputs,
            "count": len(all_outputs),
            "format": fmt,
            "model": _resolve_model(args),
            "lm": None,
            "device": "cpu",
            "elapsed_seconds": round(time.time() - t0, 2),
            "caption": "",
            "instrumental": False,
            "thinking": False,
            "source": args.src_audio,
            "tracks": tracks,
        }
        _print_report(report, args)
        return EXIT_OK

    outputs = [_track_output(args, fmt, i, args.count, stamp) for i in range(1, args.count + 1)]

    if args.dry_run:
        plan = {
            "dry_run": True,
            "device": "cpu",
            "task_type": args.task_type,
            "model": _resolve_model(args),
            "lm": None if args.no_lm else args.lm,
            "count": args.count,
            "outputs": outputs,
            "format": fmt,
            "duration": args.duration,
            "source": args.src_audio,
            "reference": args.reference_audio,
            "track": args.track_name,
            "tracks": args.track_classes,
            "sample_query": args.sample_query,
            "format_input": args.format_input,
            "lora": args.lora,
        }
        print(json.dumps(plan, indent=2))
        return EXIT_OK

    all_outputs = []
    first = None
    for out in outputs:
        rc, report = _run_one(args, out)
        if rc != 0:
            return rc
        if first is None:
            first = report
        all_outputs.extend(report.get("outputs", []))

    if not all_outputs or first is None:
        print("error: no audio produced", file=sys.stderr)
        return EXIT_RUNTIME

    report = {
        "command": "generate",
        "task_type": first.get("task_type", args.task_type),
        "output": all_outputs[0]["path"],
        "outputs": all_outputs,
        "count": args.count,
        "format": fmt,
        "model": first.get("model", _resolve_model(args)),
        "lm": first.get("lm"),
        "device": "cpu",
        "elapsed_seconds": round(time.time() - t0, 2),
        "caption": first.get("caption", ""),
        "instrumental": first.get("instrumental", bool(args.instrumental)),
        "thinking": first.get("thinking", False),
        "source": first.get("source"),
        "reference": first.get("reference"),
        "start": first.get("start"),
        "end": first.get("end"),
        "cover_strength": first.get("cover_strength"),
        "track": first.get("track"),
        "tracks": first.get("tracks"),
        "instruction": first.get("instruction"),
        "lora": first.get("lora"),
        "lora_scale": first.get("lora_scale"),
    }
    _print_report(report, args)
    return EXIT_OK


def main() -> int:
    args = _parse_args()
    if args._worker:
        return _run_worker(args)
    return _run_supervisor(args)


if __name__ == "__main__":
    sys.exit(main())
