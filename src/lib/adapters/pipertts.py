"""Native adapter for Piper TTS."""

from __future__ import annotations

import glob
import os

from . import register
from .base import AdapterContext, ToolAdapter, ToolCommand, find_python, first_existing


def _candidates(directory: str, pattern: str) -> list[str]:
    return sorted(path for path in glob.glob(os.path.join(directory, pattern)) if os.path.isfile(path))


def _resolve_voice(query: str, voices: str, bundled: str) -> str | None:
    for directory in (voices, bundled):
        exact = os.path.join(directory, f"{query}.onnx")
        if os.path.isfile(exact):
            return exact
    matches: list[str] = []
    for directory in (voices, bundled):
        matches = _candidates(directory, f"{query}-*.onnx") + _candidates(directory, f"{query}.*.onnx")
        if matches:
            break
    return sorted(matches)[0] if matches else None


def _resolve_language(language: str, voices: str, bundled: str) -> str | None:
    norm = language.replace("-", "_")
    for directory in (voices, bundled):
        matches = (
            _candidates(directory, f"{norm}-*.onnx")
            + _candidates(directory, f"{norm}.*.onnx")
            + _candidates(directory, f"{norm}_*.onnx")
        )
        if matches:
            return sorted(matches)[0]
    return None


@register("pipertts")
class PiperttsAdapter(ToolAdapter):
    tool = "pipertts"
    handles_output = True

    def commands_for_step(self, ctx: AdapterContext, spec, step, args):
        prefix = ctx.runtime.prefix("pipertts")
        payload = ctx.runtime.payload("pipertts")
        python = find_python(prefix, "usr/python")
        pylib = os.path.join(prefix, "usr", "pylib")
        data = ctx.runtime.data_dir_for("pipertts")
        voices = os.path.join(data, "voices")
        bundled = os.path.join(payload, "voices")
        os.makedirs(voices, exist_ok=True)

        text = str(ctx.value("text", ""))
        if not text.strip():
            raise ValueError("empty text")
        voice = str(ctx.value("voice", ""))
        language = str(ctx.value("language", ""))
        model = ""
        if voice:
            model = _resolve_voice(voice, voices, bundled) or ""
            if not model:
                raise ValueError(f"voice '{voice}' not found (see the voice catalog)")
        elif language:
            model = _resolve_language(language, voices, bundled) or ""
            if not model:
                raise ValueError(f"no voice installed for language '{language}'")
        else:
            installed = _candidates(voices, "*.onnx") or _candidates(bundled, "*.onnx")
            if len(installed) == 1:
                model = installed[0]
            elif len(installed) > 1:
                raise ValueError("multiple voices installed; provide --language or --voice")
            else:
                raise ValueError("no voice installed (aigametools deps install pipertts)")

        argv = [python, "-m", "piper_tts", "-m", model, "--data-dir", voices, "--data-dir", bundled]
        for name, flag in (
            ("length_scale", "--length-scale"),
            ("noise_scale", "--noise-scale"),
            ("noise_w", "--noise-w-scale"),
            ("sentence_silence", "--sentence-silence"),
        ):
            value = ctx.value(name)
            if value is not None:
                argv.extend([flag, str(value)])
        argv.extend(["-f", ctx.output])
        return [ToolCommand(argv, env={"PYTHONPATH": pylib}, stdin=text)]
