"""Native adapter for the audio editor render (FFmpeg)."""

from __future__ import annotations

import json
import math
import shutil

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand

FORMATS = ("wav", "mp3", "flac", "ogg")


def _number(value, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(number):
        return default
    return number


def parse_cuts(raw) -> list[tuple[float, float]]:
    if raw is None or raw == "":
        return []
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid cuts JSON: {exc}") from exc
    else:
        data = raw
    if not isinstance(data, list):
        raise ValueError("cuts must be a list of ranges")
    ranges: list[tuple[float, float]] = []
    for item in data:
        if isinstance(item, dict):
            start = _number(item.get("start"))
            end = _number(item.get("end"))
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            start = _number(item[0])
            end = _number(item[1])
        else:
            continue
        start = max(0.0, start)
        end = max(0.0, end)
        if end <= start:
            continue
        ranges.append((start, end))
    ranges.sort()
    merged: list[tuple[float, float]] = []
    for start, end in ranges:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _fmt(value: float) -> str:
    return f"{value:.6f}".rstrip("0").rstrip(".") or "0"


def build_filter(
    *,
    trim_start: float = 0.0,
    trim_end: float = 0.0,
    cuts: list[tuple[float, float]] | None = None,
    gain_db: float = 0.0,
    eq_low_db: float = 0.0,
    eq_mid_db: float = 0.0,
    eq_high_db: float = 0.0,
    normalize: bool = False,
) -> str:
    filters: list[str] = []
    trim_start = max(0.0, trim_start)
    trim_end = max(0.0, trim_end)
    cuts = cuts or []
    has_selection = trim_start > 0 or trim_end > 0 or bool(cuts)
    if has_selection:
        terms: list[str] = []
        if trim_start > 0:
            terms.append(f"gte(t,{_fmt(trim_start)})")
        if trim_end > 0:
            terms.append(f"lte(t,{_fmt(trim_end)})")
        for start, end in cuts:
            terms.append(f"(lt(t,{_fmt(start)})+gt(t,{_fmt(end)}))")
        expression = "*".join(terms) if terms else "1"
        filters.append(f"aselect='{expression}'")
        filters.append("asetpts=N/SR/TB")
    if abs(eq_low_db) > 1e-6:
        filters.append(f"bass=g={_fmt(eq_low_db)}:f=100")
    if abs(eq_mid_db) > 1e-6:
        filters.append(f"equalizer=f=1000:t=q:w=1:g={_fmt(eq_mid_db)}")
    if abs(eq_high_db) > 1e-6:
        filters.append(f"treble=g={_fmt(eq_high_db)}:f=8000")
    if abs(gain_db) > 1e-6:
        filters.append(f"volume={_fmt(gain_db)}dB")
    if normalize:
        filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
        filters.append("aresample=48000")
        filters.append("alimiter=limit=0.84")
    return ",".join(filters)


def codec_args(fmt: str) -> list[str]:
    fmt = (fmt or "wav").lower()
    if fmt == "mp3":
        return ["-c:a", "libmp3lame", "-q:a", "2"]
    if fmt == "flac":
        return ["-c:a", "flac"]
    if fmt == "ogg":
        return ["-c:a", "libvorbis", "-q:a", "5"]
    return ["-c:a", "pcm_s16le"]


@register("ffmpeg")
class AudioEditorAdapter(ToolAdapter):
    tool = "ffmpeg"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        source = str(ctx.value("audio", "") or "")
        if not source:
            raise ValueError("missing audio input")
        trim_start = max(0.0, _number(ctx.value("trim_start")))
        trim_end = max(0.0, _number(ctx.value("trim_end")))
        if trim_end > 0 and trim_end <= trim_start:
            raise ValueError("trim_end must be greater than trim_start")
        cuts = parse_cuts(ctx.value("cuts"))
        gain_db = max(-24.0, min(12.0, _number(ctx.value("gain_db"))))
        eq_low = max(-12.0, min(12.0, _number(ctx.value("eq_low_db"))))
        eq_mid = max(-12.0, min(12.0, _number(ctx.value("eq_mid_db"))))
        eq_high = max(-12.0, min(12.0, _number(ctx.value("eq_high_db"))))
        normalize = ctx.value("normalize") is True
        fmt = str(ctx.value("format", "wav") or "wav").lower()
        if fmt not in FORMATS:
            fmt = "wav"
        ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
        argv = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-nostdin", "-i", source]
        chain = build_filter(
            trim_start=trim_start,
            trim_end=trim_end,
            cuts=cuts,
            gain_db=gain_db,
            eq_low_db=eq_low,
            eq_mid_db=eq_mid,
            eq_high_db=eq_high,
            normalize=normalize,
        )
        if chain:
            argv.extend(["-filter:a", chain])
        argv.extend(["-vn", *codec_args(fmt), ctx.output])
        return [ToolCommand(argv)]
