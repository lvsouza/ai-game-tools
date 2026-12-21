#!/usr/bin/env python3
"""acestepmusic format-input - enhance caption/lyrics with the 5Hz LM only.

This command runs ACE-Step's native `format_sample` without loading the DiT or
generating audio, so the UI can show the optimized prompt before applying it.
It prints one JSON document with --json; logs/progress go to stderr.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from pathlib import Path

SRC = os.environ.get("ACESTEPMUSIC_SRC") or str(Path(__file__).resolve().parent)
for _path in (SRC, os.path.join(SRC, "shims")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

CKPT = os.environ.get("ACESTEP_CHECKPOINTS_DIR") or str(Path(SRC).resolve().parent / "models")
EXIT_OK = 0
EXIT_USAGE = 2
EXIT_NOT_FOUND = 3
EXIT_RUNTIME = 4


def _parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="acestepmusic format-input")
    parser.add_argument("--prompt", "-p", default="")
    parser.add_argument("--lyrics", default="")
    parser.add_argument("--bpm", type=int, default=None)
    parser.add_argument("--keyscale", default=None)
    parser.add_argument("--timesignature", default=None)
    parser.add_argument("--language", "--vocal-language", dest="language", default=None)
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--lm", default=os.environ.get("ACESTEP_LM_MODEL_PATH", "acestep-5Hz-lm-0.6B"))
    parser.add_argument("--temperature", type=float, default=0.85)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args(argv)


def _configure_logger(quiet: bool) -> None:
    try:
        from loguru import logger

        logger.remove()
        logger.add(sys.stderr, level="WARNING" if quiet else "INFO")
    except Exception:
        pass


def _format(args) -> dict:
    from acestep.inference import format_sample
    from acestep.llm_inference import LLMHandler

    prompt = (args.prompt or "").strip()
    lyrics = (args.lyrics or "").strip()
    if not prompt and not lyrics:
        raise SystemExit("provide --prompt and/or --lyrics")
    lm_dir = Path(CKPT) / args.lm
    if not lm_dir.is_dir():
        raise FileNotFoundError(f"LM model not found: {lm_dir}")

    with contextlib.redirect_stdout(sys.stderr):
        llm = LLMHandler()
        status, ok = llm.initialize(
            checkpoint_dir=CKPT,
            lm_model_path=args.lm,
            backend="pt",
            device="cpu",
            offload_to_cpu=False,
            dtype=None,
        )
        if not ok:
            raise RuntimeError(f"LM init failed: {status}")
        metadata = {}
        if args.bpm is not None:
            metadata["bpm"] = args.bpm
        if args.keyscale:
            metadata["keyscale"] = args.keyscale
        if args.timesignature:
            metadata["timesignature"] = args.timesignature
        if args.language and args.language != "unknown":
            metadata["language"] = args.language
        if args.duration is not None and args.duration > 0:
            metadata["duration"] = args.duration
        formatted = format_sample(
            llm_handler=llm,
            caption=prompt,
            lyrics=lyrics,
            user_metadata=metadata or None,
            temperature=args.temperature,
            use_constrained_decoding=True,
        )
    if not formatted.success:
        raise RuntimeError(formatted.error or formatted.status_message or "format failed")
    return {
        "ok": True,
        "command": "format-input",
        "caption": formatted.caption or prompt,
        "lyrics": formatted.lyrics or lyrics,
        "bpm": formatted.bpm,
        "keyscale": formatted.keyscale,
        "timesignature": formatted.timesignature,
        "language": formatted.language,
        "duration": formatted.duration,
    }


def main(argv=None) -> int:
    args = _parse_args(argv)
    _configure_logger(args.quiet)
    try:
        result = _format(args)
    except SystemExit as exc:
        if isinstance(exc.code, int):
            return int(exc.code)
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_NOT_FOUND
    except Exception as exc:  # noqa: BLE001
        print(f"error: format-input failed: {exc}", file=sys.stderr)
        return EXIT_RUNTIME
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(result["caption"])
        if result["lyrics"]:
            print()
            print(result["lyrics"])
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
