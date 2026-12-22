"""Job progress parsed from tool output.

The engines report progress in three shapes, all handled here:

- tqdm bars (ACE-Step, MOSS, SkinTokens, TRELLIS with verbose);
- the stable-diffusion.cpp console bar (FLUX.2 Klein);
- the ``[progress] <value> <text>`` marker printed by our own wrappers
  (TRELLIS stages and the Blender mesh scripts).

``parse_line`` turns one output line into a :class:`ProgressUpdate`;
``parse_phase`` maps known log messages to a human phase label.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")

# tqdm: " 12%|█▎        | 1/8 [00:02<00:17,  2.54s/it]"
TQDM_RE = re.compile(
    r"(?P<percent>\d{1,3})%\|[^|]*\|\s*(?P<step>\d+)/(?P<total>\d+)"
    r"\s*\[(?P<elapsed>[^<\]]*)<(?P<remaining>[^,\]]+),\s*(?P<rate>[^\]]+)\]"
)

# stable-diffusion.cpp: "  |====>     | 2/4 - 1.23s/it - ETA 00:03"
SDCPP_RE = re.compile(
    r"\|\s*=*\s*>?\s*\|\s*(?P<step>\d+)/(?P<total>\d+)\s*-\s*(?P<rate>[0-9.]+(?:s/it|it/s))"
    r"(?:\s*-\s*ETA\s+(?P<eta>[\d:]+))?"
)

# stable-diffusion.cpp weight loading rows:
# "Weights ready    [####################] 40/40"
SDCPP_WEIGHTS_RE = re.compile(
    r"(?P<label>Weights ready|Compute done)\s*\[[#\s]*\]\s*(?P<done>\d+)/(?P<total>\d+)"
)

# Our own marker: "[progress] 0.350 Sampling the shape SLat"
MARKER_RE = re.compile(r"\[progress\]\s+(?P<value>\d+(?:\.\d+)?)\s*(?P<text>.*)")

# Bars that only describe model loading; they would make the progress jump
# back and forth before the actual generation starts.
_IGNORED_TQDM = ("checkpoint shards", "loading", "downloading")

# Tool-specific log messages mapped to a phase label (first match wins).
_PHASE_MARKERS: dict[str, list[tuple[str, str]]] = {
    "audio.music": [
        ("LM tokenizer", "Loading model"),
        ("Loading 5Hz LM", "Loading model"),
        ("Formatting sample", "Preparing the prompt"),
        ("Format completed", "Preparing the prompt"),
        ("LM chunk", "Generating audio codes"),
        ("Generating audio codes", "Generating audio codes"),
        ("DiT diffusion", "Diffusion"),
        ("Decoding latents", "Decoding audio"),
        ("VAE decode", "Decoding audio"),
        ("tiled_decode", "Decoding audio"),
    ],
    "audio.effect": [
        ("Carregando", "Loading model"),
        ("Pipeline pronto", "Generating sound"),
        ("VAE fixado", "Generating sound"),
    ],
    "image.create": [
        ("Weights ready", "Loading weights"),
        ("Compute done", "Loading weights"),
    ],
    "image.edit": [
        ("Weights ready", "Loading weights"),
        ("Compute done", "Loading weights"),
    ],
    "rig.create": [
        ("Loading model", "Loading model"),
        ("bpy_server is ready", "Exporting rig"),
        ("Exported", "Exporting rig"),
    ],
}


@dataclass
class ProgressUpdate:
    """One progress observation; every field is optional."""

    percent: float | None = None
    step: int | None = None
    steps: int | None = None
    rate: str | None = None
    eta: float | None = None
    label: str | None = None


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text or "")


def _clamp_percent(value: float) -> float:
    return max(0.0, min(100.0, float(value)))


def _seconds(stamp: str) -> float | None:
    """Parse "00:17", "1:02:03" or "17" into seconds."""
    text = (stamp or "").strip()
    if not text or text == "?":
        return None
    parts = text.split(":")
    try:
        numbers = [float(part) for part in parts]
    except ValueError:
        return None
    seconds = 0.0
    for number in numbers:
        seconds = seconds * 60.0 + number
    return seconds


def _rate(rate: str | None) -> str | None:
    value = (rate or "").strip()
    if not value or value.startswith("?"):
        return None
    return value


def parse_line(text: str) -> ProgressUpdate | None:
    """Parse one output line (already split on \\r/\\n)."""
    clean = strip_ansi(text).strip()
    if not clean:
        return None

    marker = MARKER_RE.search(clean)
    if marker:
        value = float(marker.group("value"))
        percent = value * 100.0 if value <= 1.0 else value
        label = (marker.group("text") or "").strip() or None
        return ProgressUpdate(percent=_clamp_percent(percent), label=label)

    weights = SDCPP_WEIGHTS_RE.search(clean)
    if weights:
        return ProgressUpdate(label=weights.group("label"))

    bar = SDCPP_RE.search(clean)
    if bar:
        total = int(bar.group("total"))
        step = int(bar.group("step"))
        if total <= 0:
            return None
        return ProgressUpdate(
            percent=_clamp_percent(step * 100.0 / total),
            step=step,
            steps=total,
            rate=bar.group("rate"),
            eta=_seconds(bar.group("eta") or ""),
        )

    tq = TQDM_RE.search(clean)
    if tq:
        lowered = clean.lower()
        if any(needle in lowered for needle in _IGNORED_TQDM):
            return None
        total = int(tq.group("total"))
        step = int(tq.group("step"))
        if total <= 1:
            # Single-item bars (e.g. the SkinTokens dataloader) carry no
            # information worth showing.
            return None
        return ProgressUpdate(
            percent=_clamp_percent(step * 100.0 / total),
            step=step,
            steps=total,
            rate=_rate(tq.group("rate")),
            eta=_seconds(tq.group("remaining")),
        )

    return None


def parse_phase(tool: str, text: str) -> str | None:
    """Return a phase label for a known log message of the given tool."""
    clean = strip_ansi(text)
    for needle, label in _PHASE_MARKERS.get(tool, []):
        if needle in clean:
            return label
    return None
