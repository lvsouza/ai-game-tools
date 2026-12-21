#!/usr/bin/env python3
"""acestepmusic analyze / annotate — audio understanding (CPU-only).

analyze SRC.wav          -> JSON with caption, lyrics, bpm, key, time signature,
                            language, genre, duration (and audio codes).
annotate --audio-dir DIR -> writes <stem>.caption.txt, <stem>.lyrics.txt and
                            <stem>.json next to each audio, plus a dataset.json.

The labels come from the 5Hz LM. Review the lyrics/caption before training.
"""

from __future__ import annotations

import argparse
import contextlib
import gc
import json
import math
import os
import sys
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

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".opus", ".m4a"}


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
    except Exception:
        pass
    try:
        import ctypes

        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except Exception:
        pass
    gc.collect()


def _parse_int(value):
    if value is None or value == "N/A" or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _discover(audio_dir: str) -> list[Path]:
    root = Path(audio_dir)
    if not root.is_dir():
        return []
    return sorted(
        p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
    )


def _analyze_one(dit, llm, audio_path: str, instrumental: bool = False, transcribe_lyrics: bool = True) -> dict:
    from loguru import logger

    codes = dit.convert_src_audio_to_codes(audio_path)
    if not codes or str(codes).startswith("❌"):
        raise RuntimeError(f"audio encoding failed: {codes}")
    metadata, status = llm.understand_audio_from_codes(
        audio_codes=codes,
        temperature=0.7,
        use_constrained_decoding=True,
    )
    if not metadata:
        raise RuntimeError(f"LM understanding failed: {status}")

    caption = metadata.get("caption", "") or ""
    genre = metadata.get("genres") or metadata.get("genre") or ""
    lyrics = metadata.get("lyrics", "") or ""
    language = metadata.get("vocal_language") or metadata.get("language") or "unknown"
    is_instrumental = bool(instrumental)
    if is_instrumental:
        lyrics = "[Instrumental]"
        language = "unknown"
    elif not transcribe_lyrics:
        lyrics = "[Instrumental]"

    return {
        "audio_path": os.path.abspath(audio_path),
        "filename": os.path.basename(audio_path),
        "caption": caption,
        "genre": genre,
        "lyrics": lyrics,
        "bpm": _parse_int(metadata.get("bpm")),
        "keyscale": metadata.get("keyscale", "") or "",
        "timesignature": str(metadata.get("timesignature", "") or ""),
        "language": language,
        "duration": metadata.get("duration"),
        "is_instrumental": is_instrumental,
        "audio_codes": codes,
    }


def _init(args):
    from acestep.handler import AceStepHandler
    from acestep.llm_inference import LLMHandler
    from acestep.model_downloader import ensure_lm_model

    dit = AceStepHandler()
    status, ok = dit.initialize_service(
        project_root=SRC,
        config_path=args.model,
        device="cpu",
        use_flash_attention=False,
        compile_model=False,
        offload_to_cpu=False,
        offload_dit_to_cpu=False,
        quantization=None,
    )
    if not ok:
        raise RuntimeError(f"DiT init failed: {status}")

    dl_ok, dl_msg = ensure_lm_model(model_name=args.lm, checkpoints_dir=CKPT)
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
    return dit, llm


def _write_sidecars(sample: dict) -> None:
    base = os.path.splitext(sample["audio_path"])[0]
    Path(base + ".caption.txt").write_text(sample["caption"] + "\n", encoding="utf-8")
    Path(base + ".lyrics.txt").write_text(sample["lyrics"] + "\n", encoding="utf-8")
    meta = {
        "caption": sample["caption"],
        "bpm": sample["bpm"],
        "keyscale": sample["keyscale"],
        "timesignature": sample["timesignature"],
        "language": sample["language"],
    }
    Path(base + ".json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(prog="acestepmusic analyze")
    ap.add_argument("--src-audio", default=None, help="audio file to analyze")
    ap.add_argument("--audio-dir", default=None, help="directory to annotate (recursive)")
    ap.add_argument("--output", default=None, help="dataset JSON path (annotate mode)")
    ap.add_argument("--sidecars", action="store_true", default=True,
                    help="write .caption.txt/.lyrics.txt/.json next to each audio (default)")
    ap.add_argument("--no-sidecars", dest="sidecars", action="store_false")
    ap.add_argument("--instrumental", action="store_true", help="force [Instrumental]")
    ap.add_argument("--no-transcribe-lyrics", dest="transcribe_lyrics", action="store_false",
                    help="do not keep LM lyrics (use [Instrumental])")
    ap.add_argument("--codes-only", action="store_true")
    ap.add_argument("--model", default=os.environ.get("ACESTEP_CONFIG_PATH", "acestep-v15-turbo"))
    ap.add_argument("--lm", default=os.environ.get("ACESTEP_LM_MODEL_PATH", "acestep-5Hz-lm-0.6B"))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    from loguru import logger

    logger.remove()
    logger.add(sys.stderr, level="WARNING" if args.quiet else "INFO")

    if not args.src_audio and not args.audio_dir:
        print("error: provide --src-audio or --audio-dir", file=sys.stderr)
        return EXIT_USAGE

    files: list[Path] = []
    if args.audio_dir:
        files = _discover(args.audio_dir)
        if not files:
            print(f"error: no audio files found in {args.audio_dir}", file=sys.stderr)
            return EXIT_NOT_FOUND
    else:
        p = Path(args.src_audio).expanduser()
        if not p.is_file():
            print(f"error: audio not found: {p}", file=sys.stderr)
            return EXIT_NOT_FOUND
        files = [p]

    t0 = time.time()
    try:
        with contextlib.redirect_stdout(sys.stderr):
            dit, llm = _init(args)
    except Exception as exc:  # noqa: BLE001
        print(f"error: {exc}", file=sys.stderr)
        _cleanup_memory()
        return EXIT_RUNTIME

    try:
        if args.audio_dir:
            samples = []
            for i, f in enumerate(files, 1):
                logger.info(f"[{i}/{len(files)}] {f.name}")
                try:
                    with contextlib.redirect_stdout(sys.stderr):
                        sample = _analyze_one(dit, llm, str(f), args.instrumental, args.transcribe_lyrics)
                except Exception as exc:  # noqa: BLE001
                    logger.warning(f"failed {f.name}: {exc}")
                    continue
                samples.append(sample)
                if args.sidecars:
                    _write_sidecars(sample)
            output = args.output or os.path.join(os.path.abspath(args.audio_dir), "dataset.json")
            dataset = {"samples": samples, "metadata": {}}
            Path(output).write_text(json.dumps(dataset, indent=2), encoding="utf-8")
            report = {
                "command": "annotate",
                "audio_dir": os.path.abspath(args.audio_dir),
                "dataset": os.path.abspath(output),
                "count": len(samples),
                "sidecars": bool(args.sidecars),
                "elapsed_seconds": round(time.time() - t0, 2),
                "samples": [
                    {k: v for k, v in s.items() if k != "audio_codes"} for s in samples
                ],
            }
            if args.json:
                print(json.dumps(report, indent=2))
            else:
                print(f"annotated: {len(samples)} file(s)")
                print(f"dataset:   {report['dataset']}")
                for s in samples:
                    print(f"  {s['filename']}  bpm={s['bpm']} key={s['keyscale']} lang={s['language']}")
            return EXIT_OK

        with contextlib.redirect_stdout(sys.stderr):
            sample = _analyze_one(dit, llm, str(files[0]), args.instrumental, args.transcribe_lyrics)
        if args.codes_only:
            report = {"command": "analyze", "audio_codes": sample.pop("audio_codes")}
        else:
            report = {"command": "analyze", "device": "cpu", **{k: v for k, v in sample.items() if k != "audio_codes"}}
            report["audio_codes"] = sample["audio_codes"]
        report["elapsed_seconds"] = round(time.time() - t0, 2)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(f"caption:   {report.get('caption', '')}")
            print(f"lyrics:    {report.get('lyrics', '')[:200]}")
            print(f"bpm:       {report.get('bpm')}  key: {report.get('keyscale')}  "
                  f"time: {report.get('timesignature')}  lang: {report.get('language')}")
            print(f"genre:     {report.get('genre', '')}  duration: {report.get('duration')}")
        return EXIT_OK
    except Exception as exc:  # noqa: BLE001
        print(f"error: analysis failed: {exc}", file=sys.stderr)
        return EXIT_RUNTIME
    finally:
        try:
            del dit
            del llm
        except Exception:
            pass
        _cleanup_memory()


if __name__ == "__main__":
    sys.exit(main())
