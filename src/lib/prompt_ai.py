#!/usr/bin/env python3
"""Local prompt assistant: translate and improve prompts using local AI.

Translation always runs on the shared Qwen3-4B model installed by the `qwen3`
package, using the `localai` llama.cpp runtime. Prompt improvement first
translates the user's text to English and then uses a tool-native optimizer
when one is exposed as a prompt-only command (currently ACE-Step's
`format-input`), falling back to the local model with tool-specific best
practices.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from typing import Any

MODEL_FILENAME = "Qwen3-4B-Q8_0.gguf"
PROMPT_MAX_CHARS = 8000
DEFAULT_TRANSLATE_TIMEOUT = 120.0
DEFAULT_IMPROVE_TIMEOUT = 180.0
DEFAULT_NATIVE_TIMEOUT = 120.0
LOCAL_THREADS = os.environ.get("AIGAMETOOLS_PROMPT_THREADS", "8")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
END_RE = re.compile(r"\[end of text\]", re.I)

TRANSLATE_SYSTEM = (
    "Translate the user's text to English. Preserve line breaks and any tags "
    "already present, but do not add tags. Do not add notes or explanations. "
    "Output only the English translation."
)

DEFAULT_IMPROVE_GUIDE = (
    "Rewrite the prompt in clear, specific English while preserving the user's "
    "intent. Remove contradictions and filler. Reply with only the improved "
    "prompt, without quotes, labels, markdown fences or explanation."
)

PROMPT_GUIDES: dict[tuple[str, str], str] = {
    ("image.create", "prompt"): (
        "This image generator is FLUX.2 Klein 4B. Write a rich natural-language "
        "description in English covering the main subject and action, visual "
        "style or medium, composition and camera framing, lighting, colors, "
        "environment and mood when implied. Prefer concrete visual details over "
        "keyword lists. Preserve the user's intent, avoid contradictions, and do "
        "not request watermarks, captions or text unless asked. Reply with only "
        "the refined prompt, without quotes, labels or explanation."
    ),
    ("image.create", "negative"): (
        "This is a negative prompt for FLUX.2 Klein 4B: it lists what the image "
        "should avoid. Rewrite in concise English comma-separated negative terms, "
        "preserving the user's intent without turning it into a positive scene "
        "description. Reply with only the negative prompt, without quotes, labels "
        "or explanation."
    ),
    ("image.edit", "prompt"): (
        "This is an image-editing prompt for FLUX.2 Klein 4B. Write a clear "
        "English instruction describing only the intended edit (what changes and "
        "how), preserving the rest of the original image unless the user asks "
        "otherwise. Be specific about visual style and composition when relevant. "
        "Reply with only the edited prompt, without quotes, labels or explanation."
    ),
    ("image.edit", "negative"): (
        "This is a negative prompt for FLUX.2 Klein 4B image editing. Rewrite in "
        "concise English comma-separated negative terms describing what should be "
        "avoided, preserving the user's intent. Reply with only the negative "
        "prompt, without quotes, labels or explanation."
    ),
    ("audio.effect", "prompt"): (
        "This sound-effect generator is MOSS SoundEffect v2. Write an English "
        "caption of one primary sound event, not an instruction. Include source "
        "or actor, action/event, material or surface, space/acoustics, "
        "distance/perspective and texture/mood when relevant, in 1-2 concrete "
        "sensory sentences. Do not include duration, do not ask for speech or "
        "music unless explicitly requested, and keep unwanted things out of the "
        "positive prompt. Reply with only the refined caption, without quotes, "
        "labels or explanation."
    ),
    ("audio.music", "prompt"): (
        "This music generator is ACE-Step 1.5. Write an English caption covering "
        "genre/style, emotion/atmosphere, instruments, timbre/texture, era or "
        "reference when implied, production, vocals and tempo/groove or structure "
        "hints when relevant. Be specific and consistent; resolve contradictions "
        "with a temporal evolution if needed. Do not put BPM, key, time signature "
        "or duration metadata in the caption. Reply with only the refined "
        "caption, without quotes, labels or explanation."
    ),
    ("audio.music", "lyrics"): (
        "These are lyrics for ACE-Step 1.5. Improve the English lyrics while "
        "preserving the story, meaning and speaker intent. Use clear line breaks "
        "and standard structure tags such as [Verse], [Chorus], [Bridge] and "
        "[Outro] when appropriate. Keep lines singable and avoid adding stage "
        "directions or explanations. Reply with only the refined lyrics, without "
        "quotes, labels or explanation."
    ),
    ("audio.speak", "text"): (
        "This text is spoken by Piper TTS. Rewrite it as natural, clear English "
        "prose optimized for speech: add punctuation and line breaks that create "
        "natural pauses, expand ambiguous abbreviations only when needed, and "
        "avoid markdown, emojis, speaker labels or instructions. Preserve the "
        "user's meaning. Reply with only the refined text, without quotes, labels "
        "or explanation."
    ),
}

NATIVE_FIELDS: dict[tuple[str, str], str] = {
    ("audio.music", "prompt"): "caption",
    ("audio.music", "lyrics"): "lyrics",
}


def default_prompts() -> dict[str, Any]:
    """Built-in translation prompt and one improvement guide per tool/field."""
    improve = {"default": DEFAULT_IMPROVE_GUIDE}
    for (tool_id, field), guide in PROMPT_GUIDES.items():
        improve[f"{tool_id}:{field}"] = guide
    return {"translate": TRANSLATE_SYSTEM, "improve": improve}


class PromptAIError(RuntimeError):
    def __init__(self, message: str, status: int = 500) -> None:
        super().__init__(message)
        self.status = status


def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, ""))
        return value if value > 0 else default
    except ValueError:
        return default


def validate_text(raw: Any) -> str:
    if not isinstance(raw, str):
        raise PromptAIError("invalid text", 400)
    text = raw.strip()
    if not text:
        raise PromptAIError("type some text before using the AI", 400)
    if len(text) > PROMPT_MAX_CHARS:
        raise PromptAIError(f"text too large (maximum {PROMPT_MAX_CHARS} characters)", 400)
    return text


def resolve_localai(
    data_dir: str,
    runtimes_dir: str | None = None,
    tools_dir: str | None = None,
) -> tuple[str, str] | None:
    """Locate llama-completion and the shared Qwen3-4B GGUF."""
    data_dir = os.path.abspath(data_dir) if data_dir else ""
    runtimes_dir = runtimes_dir or os.environ.get("AIGAMETOOLS_RUNTIMES_DIR") or (
        os.path.join(data_dir, "runtimes") if data_dir else ""
    )
    tools_dir = tools_dir or os.environ.get("AIGAMETOOLS_TOOLS_DIR") or ""
    env_bin = os.environ.get("AIGAMETOOLS_PROMPT_BIN", "").strip()
    env_model = (
        os.environ.get("AIGAMETOOLS_PROMPT_MODEL", "").strip()
        or os.environ.get("AIGAMETOOLS_NAMER_MODEL", "").strip()
    )

    bin_candidates: list[str] = []
    if env_bin:
        bin_candidates.append(env_bin)
    if tools_dir:
        bin_candidates.append(os.path.join(tools_dir, "localai", "usr", "bin", "llama-completion"))
    if runtimes_dir:
        bin_candidates.append(os.path.join(runtimes_dir, "localai", "usr", "bin", "llama-completion"))
    if data_dir:
        bin_candidates.append(os.path.join(data_dir, "runtimes", "localai", "usr", "bin", "llama-completion"))
        bin_candidates.append(os.path.join(data_dir, "tools", "localai", "usr", "bin", "llama-completion"))

    model_candidates: list[str] = []
    if env_model:
        model_candidates.append(env_model)
    if tools_dir:
        model_candidates.append(
            os.path.join(tools_dir, "qwen3", "usr", "share", "qwen3", "models", MODEL_FILENAME)
        )
        model_candidates.append(os.path.join(tools_dir, "qwen3", "models", MODEL_FILENAME))
    if data_dir:
        model_candidates.append(os.path.join(data_dir, "tools", "qwen3", "models", MODEL_FILENAME))
    if runtimes_dir:
        model_candidates.append(
            os.path.join(runtimes_dir, "qwen3", "usr", "share", "qwen3", "models", MODEL_FILENAME)
        )
    # Legacy layout: the encoder used to be installed with the FLUX package.
    if tools_dir:
        model_candidates.append(
            os.path.join(tools_dir, "fluximage", "usr", "share", "fluximage", "models", MODEL_FILENAME)
        )
        model_candidates.append(os.path.join(tools_dir, "fluximage", "models", MODEL_FILENAME))
    if data_dir:
        model_candidates.append(os.path.join(data_dir, "tools", "fluximage", "models", MODEL_FILENAME))

    binary = next(
        (path for path in bin_candidates if path and os.path.isfile(path) and os.access(path, os.X_OK)),
        None,
    )
    model = next((path for path in model_candidates if path and os.path.isfile(path)), None)
    if not binary or not model:
        return None
    return binary, model


def clean_output(raw: Any) -> str:
    text = ANSI_RE.sub("", str(raw or ""))
    text = re.sub(r"<think>.*?</think>", " ", text, flags=re.I | re.S)
    text = re.sub(r"</?think>", " ", text, flags=re.I)
    text = END_RE.sub("", text).strip()
    lines = text.splitlines()
    while lines and lines[0].strip().startswith("```"):
        lines.pop(0)
    while lines and lines[-1].strip().startswith("```"):
        lines.pop()
    cleaned = "\n".join(line.rstrip() for line in lines).strip()
    if len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in "\"'":
        cleaned = cleaned[1:-1].strip()
    return cleaned


def run_local(
    system: str,
    text: str,
    *,
    data_dir: str,
    runtimes_dir: str | None = None,
    tools_dir: str | None = None,
    timeout: float = DEFAULT_IMPROVE_TIMEOUT,
    temperature: float = 0.4,
) -> str:
    runtime = resolve_localai(data_dir, runtimes_dir, tools_dir)
    if runtime is None:
        raise PromptAIError(
            "Local AI unavailable — install the local AI package in Settings → Tools",
            503,
        )
    binary, model = runtime
    system_text = system.rstrip()
    if "/no_think" not in system_text:
        system_text = f"{system_text} /no_think"
    env = os.environ.copy()
    env.setdefault("LC_ALL", "C")
    bin_dir = os.path.dirname(binary)
    ld_path = env.get("LD_LIBRARY_PATH", "")
    env["LD_LIBRARY_PATH"] = f"{bin_dir}:{ld_path}" if ld_path else bin_dir
    args = [
        binary,
        "-m", model,
        "-ngl", "0",
        "-c", "4096",
        "-n", "640",
        "-t", LOCAL_THREADS,
        "-nr",
        "-cnv",
        "-st",
        "-p", text,
        "-sys", system_text,
        "--temp", f"{temperature:g}",
        "--top-p", "0.9",
        "--top-k", "40",
        "--min-p", "0",
        "--repeat-penalty", "1.05",
        "--reasoning", "off",
        "--reasoning-budget", "0",
        "--no-display-prompt",
        "--no-warmup",
        "--no-perf",
        "--simple-io",
        "--color", "off",
    ]
    try:
        proc = subprocess.run(
            args,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        raise PromptAIError("the local AI took too long to respond; try again", 504) from exc
    except OSError as exc:
        raise PromptAIError(f"could not run the local AI: {exc}", 503) from exc
    if proc.returncode != 0:
        detail = (proc.stderr or "").strip().splitlines()
        message = detail[-1] if detail else f"code {proc.returncode}"
        raise PromptAIError(f"local AI failure: {message}", 500)
    result = clean_output(proc.stdout)
    if not result:
        raise PromptAIError("the local AI returned an empty response", 500)
    return result


def translate_prompt(
    text: Any,
    *,
    data_dir: str,
    runtimes_dir: str | None = None,
    tools_dir: str | None = None,
    system: str | None = None,
) -> str:
    cleaned = validate_text(text)
    system_text = str(system or "").strip() or TRANSLATE_SYSTEM
    return run_local(
        system_text,
        cleaned,
        data_dir=data_dir,
        runtimes_dir=runtimes_dir,
        tools_dir=tools_dir,
        timeout=_env_float("AIGAMETOOLS_PROMPT_TIMEOUT", DEFAULT_TRANSLATE_TIMEOUT),
        temperature=0.0,
    )


def resolve_guide(
    tool_id: str, field: str, guides: dict[str, str] | None = None
) -> str:
    """Tool/field guide, then the user's generic guide, then the built-in one."""
    custom = guides or {}
    specific = str(custom.get(f"{tool_id}:{field}") or "").strip()
    if specific:
        return specific
    generic = str(custom.get("default") or "").strip()
    if generic:
        return generic
    return PROMPT_GUIDES.get((tool_id, field), DEFAULT_IMPROVE_GUIDE)


def improve_system_prompt(
    tool_id: str, field: str, tool_label: str = "", guide: str | None = None
) -> str:
    resolved = str(guide or "").strip() or PROMPT_GUIDES.get(
        (tool_id, field), DEFAULT_IMPROVE_GUIDE
    )
    label = tool_label or tool_id
    return (
        f"You improve prompts for the local tool {label} ({tool_id}), field '{field}'. "
        "The user's text has already been translated to English. Follow these "
        f"tool-specific best practices: {resolved}"
    )


def _run_native_acestep(
    text: str,
    field: str,
    *,
    native_command: list[str] | None,
    native_env: dict[str, str] | None,
    timeout: float,
) -> str | None:
    if not native_command:
        return None
    binary = native_command[0]
    if not binary or not os.path.isfile(binary) or not os.access(binary, os.X_OK):
        return None
    run_env = native_env or os.environ.copy()
    probe = native_command + ["--help"]
    try:
        checked = subprocess.run(
            probe,
            text=True,
            capture_output=True,
            timeout=15,
            check=False,
            env=run_env,
        )
    except Exception:
        return None
    if checked.returncode != 0:
        return None

    args = native_command + ["--json", "--quiet"]
    if field == "lyrics":
        args.extend(["--lyrics", text])
    else:
        args.extend(["--prompt", text])
    try:
        proc = subprocess.run(
            args,
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
            env=run_env,
        )
    except subprocess.TimeoutExpired as exc:
        raise PromptAIError("the native optimizer took too long to respond", 504) from exc
    except OSError as exc:
        raise PromptAIError(f"could not run the native optimizer: {exc}", 500) from exc
    if proc.returncode != 0:
        detail = (proc.stderr or "").strip().splitlines()
        message = detail[-1] if detail else f"code {proc.returncode}"
        raise PromptAIError(f"native optimizer failure: {message}", 500)
    try:
        payload = json.loads(proc.stdout or "{}")
    except Exception as exc:
        raise PromptAIError("invalid response from the native optimizer", 500) from exc
    key = "lyrics" if field == "lyrics" else "caption"
    result = clean_output(payload.get(key))
    if not result:
        raise PromptAIError("the native optimizer returned empty text", 500)
    return result


def improve_prompt(
    text: Any,
    tool_id: str,
    field: str,
    *,
    data_dir: str,
    runtimes_dir: str | None = None,
    tools_dir: str | None = None,
    native_command: list[str] | None = None,
    native_env: dict[str, str] | None = None,
    tool_label: str = "",
    translate_system: str | None = None,
    guides: dict[str, str] | None = None,
) -> tuple[str, str]:
    """Translate to English first, then improve. Returns (text, provider)."""
    cleaned = validate_text(text)
    translated = translate_prompt(
        cleaned,
        data_dir=data_dir,
        runtimes_dir=runtimes_dir,
        tools_dir=tools_dir,
        system=translate_system,
    )
    native_field = NATIVE_FIELDS.get((tool_id, field))
    if native_field:
        native = _run_native_acestep(
            translated,
            field,
            native_command=native_command,
            native_env=native_env,
            timeout=_env_float("AIGAMETOOLS_PROMPT_NATIVE_TIMEOUT", DEFAULT_NATIVE_TIMEOUT),
        )
        if native:
            return native, "native"
    improved = run_local(
        improve_system_prompt(
            tool_id, field, tool_label, guide=resolve_guide(tool_id, field, guides)
        ),
        translated,
        data_dir=data_dir,
        runtimes_dir=runtimes_dir,
        tools_dir=tools_dir,
        timeout=_env_float("AIGAMETOOLS_PROMPT_TIMEOUT", DEFAULT_IMPROVE_TIMEOUT),
        temperature=0.55,
    )
    return improved, "localai"
