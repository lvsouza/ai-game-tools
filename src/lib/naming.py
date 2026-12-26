#!/usr/bin/env python3
"""Optional local asset/job naming with the shared Qwen3-4B model.

Stdlib-only helper shared by the UI server and the CLI job recorder. Naming is
strictly optional: when the `naming.auto` preference is disabled, callers keep
the legacy prompt-derived job title and artifact filenames. When enabled, a
deterministic programmatic composer always produces a faithful human-readable
title (same language as the input) and a separate snake_case file stem; the
local model is only used to refine that title when the runtime is available.

Prompts are template-based: callers may override the built-in job/asset
templates (Settings -> AI prompts) and every `{placeholder}` listed in
`JOB_TEMPLATE_VARIABLES` / `ASSET_TEMPLATE_VARIABLES` is filled before the
model call.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import unicodedata
from typing import Any, Callable

MODEL_FILENAME = "Qwen3-4B-Q8_0.gguf"
NAME_MAX_LEN = 40
NAME_MAX_WORDS = 4
SIBLING_MAX_WORDS = 5
TITLE_MAX_LEN = 56
TITLE_MAX_WORDS = 8
PROMPT_MAX_LEN = 2400
DEFAULT_TIMEOUT = float(os.environ.get("AIGAMETOOLS_NAMER_TIMEOUT", "60"))

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
PLACEHOLDER_RE = re.compile(r"\{([a-z][a-z0-9_]*)\}")
LOD_INDEX_RE = re.compile(r"lod[_-]?(\d+)", re.IGNORECASE)
UUID_PREFIX_RE = re.compile(r"^[0-9a-f]{32}-", re.IGNORECASE)
PRIORITY_TEXT_FIELDS = ("prompt", "text", "lyrics", "sample_query")
INTERNAL_BASENAMES = {"meta.json", "stdout.log", "stderr.log", "mock.log", "lods.json"}
# Text fields that describe what the asset must NOT be (or raw CLI flags).
EXCLUDED_TEXT_FIELDS = {"negative", "negative_prompt", "advanced"}
INTERNAL_VALUE_FIELDS = {
    "advanced",
    "exports",
    "mock_sleep",
    "options",
    "recipe",
    "recipe_file",
    "system_prompt",
}
MAX_VALUE_LEN = 320

# Quality knobs that say nothing about the asset content.
NOISY_PARAM_FIELDS = {
    "steps",
    "cfg",
    "cfg_scale",
    "sigma_shift",
    "guidance",
    "guidance_scale",
    "top_k",
    "top_p",
    "temperature",
    "repetition_penalty",
    "num_beams",
    "noise_scale",
    "noise_w",
    "length_scale",
    "sentence_silence",
    "max_inference_seconds",
    "max_tokens",
    "batch",
}

PROMPT_FIELD_NAMES = {
    "description",
    "instruction",
    "lyrics",
    "prompt",
    "query",
    "sample_query",
    "text",
}
PRIMARY_VALUE_KEYS = (
    "prompt",
    "text",
    "species",
    "name",
    "sample_query",
    "lyrics",
    "description",
)
FIELD_KEYWORDS = (
    "prompt",
    "text",
    "species",
    "name",
    "subject",
    "description",
    "lyrics",
    "lyric",
    "instruction",
    "query",
)
TOOL_ALIASES = {
    "vegetation.tree": "vegetation.create",
}
GENERIC_FILE_STEMS = {
    "asset",
    "audio",
    "file",
    "image",
    "input",
    "mesh",
    "model",
    "output",
    "result",
    "sample",
    "temp",
    "untitled",
}
DEFAULT_MODIFIER_VALUES = {
    "",
    "any",
    "auto",
    "default",
    "natural",
    "none",
    "normal",
    "original",
    "random",
    "standard",
}
SMALL_WORDS_EN = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "but",
    "by",
    "for",
    "from",
    "in",
    "nor",
    "of",
    "on",
    "or",
    "per",
    "the",
    "to",
    "via",
    "with",
}
PT_MARKERS = {
    "as",
    "com",
    "da",
    "das",
    "de",
    "do",
    "dos",
    "em",
    "na",
    "nas",
    "no",
    "nos",
    "o",
    "os",
    "para",
    "por",
    "que",
    "um",
    "uma",
}
ES_MARKERS = {
    "con",
    "del",
    "el",
    "la",
    "las",
    "los",
    "para",
    "por",
    "un",
    "una",
}
OVERLAP_STOPWORDS = (
    SMALL_WORDS_EN
    | PT_MARKERS
    | ES_MARKERS
    | {
        "asset",
        "audio",
        "da",
        "de",
        "do",
        "em",
        "generated",
        "image",
        "model",
        "output",
        "uma",
        "um",
    }
)

JOB_TEMPLATE_VARIABLES = (
    "tool_id",
    "tool_label",
    "tool_description",
    "tool_family",
    "inputs",
    "params",
    "outputs",
    "examples",
    "candidate_title",
)

ASSET_TEMPLATE_VARIABLES = JOB_TEMPLATE_VARIABLES + (
    "job_name",
    "base_name",
    "base_title",
    "base_instruction",
    "base_rule",
    "asset_kind",
    "asset_role",
    "asset_ext",
    "asset_index",
    "asset_total",
    "asset_primary",
)

FAMILY_EXAMPLES: dict[str, str] = {
    "image": (
        '- "a red fox sleeping in a snowy forest at night" -> Red Fox Sleeping in a Snowy Forest\n'
        '- "cyberpunk street market, neon signs, rain" -> Cyberpunk Street Market'
    ),
    "audio": (
        '- "lo-fi jazz with warm piano and vinyl crackle" -> Lo-fi Jazz with Warm Piano\n'
        '- "glass bottle breaking on concrete" -> Glass Bottle Breaking'
    ),
    "model3d": (
        "- species: Golden Trumpet Tree, variant: natural -> Golden Trumpet Tree\n"
        "- image of a cartoon sword -> Cartoon Sword"
    ),
    "mesh": (
        "- LODs of a dragon mesh -> Dragon LOD Set\n"
        "- cleaned-up knight helmet -> Knight Helmet"
    ),
    "rig": (
        "- automatic rig of a humanoid knight -> Knight Rig\n"
        "- rig of a cartoon bird -> Cartoon Bird Rig"
    ),
    "animation": (
        "- walk cycle applied to a goblin -> Goblin Walk\n"
        "- idle animation for a robot -> Robot Idle"
    ),
    "other": '- "a cozy cabin" -> Cozy Cabin',
}

DEFAULT_JOB_TEMPLATE = """You craft a concise, human-readable display title for a generated game asset job.

Tool: {tool_label} ({tool_id})
What the tool does: {tool_description}

Input data:
{inputs}

Parameters: {params}

Outputs produced: {outputs}

Suggested faithful title: {candidate_title}

Rules:
- Reply with ONLY the title on one line: natural capitalization, 2-6 words, at most 60 characters.
- Use the same language as the input/name; never translate proper nouns, species or names.
- Describe the CONTENT of the asset (subject, style, mood, part), using only facts shown above; never invent.
- Do not use snake_case (no underscores), file extensions, tool names, or generic words like asset, output, generated, image, audio or model.
- Preserve proper nouns and species names exactly.
- Do not use numbers unless they are part of the subject.
- No quotes, no explanation, no markdown.
- If the suggested title is already accurate, repeat it unchanged.

Examples:
{examples}

Job title:"""

DEFAULT_ASSET_TEMPLATE = """You polish the concise, human-readable display title for ONE specific output file from a generated game asset job.

Tool: {tool_label} ({tool_id})
What the tool does: {tool_description}
Job title: {job_name}
Asset: {asset_index} of {asset_total}; kind={asset_kind}; role={asset_role}; extension={asset_ext}; primary={asset_primary}
{base_instruction}

Input data:
{inputs}

Parameters: {params}

All outputs in this job: {outputs}

Suggested faithful title: {candidate_title}

Rules:
- Reply with ONLY the title on one line: natural capitalization, 2-6 words, at most 60 characters.
- Use the same language as the input/name; never translate proper nouns, species or names.
- Describe what the ASSET is (subject, style, mood, part), using only facts shown above; never invent.
- Do not use snake_case (no underscores), file extensions, tool names, or generic words like asset, output, generated, image, audio or model.
- Preserve proper nouns and species names exactly.
- Do not use numbers unless they are part of the subject.
{base_rule}
- No quotes, no explanation, no markdown.
- If the suggested title is already accurate, repeat it unchanged.

Examples:
{examples}

Asset title:"""


def auto_enabled(data_dir: str) -> bool:
    """Read `naming.auto` from ui-state.json; defaults to enabled."""
    try:
        with open(os.path.join(data_dir, "ui-state.json"), encoding="utf-8") as handle:
            state = json.load(handle)
    except Exception:
        return True
    if not isinstance(state, dict):
        return True
    naming = state.get("naming")
    if isinstance(naming, dict) and isinstance(naming.get("auto"), bool):
        return naming["auto"]
    return True


def default_prompts() -> dict[str, Any]:
    """Built-in templates plus the placeholders each one supports."""
    return {
        "job": DEFAULT_JOB_TEMPLATE,
        "asset": DEFAULT_ASSET_TEMPLATE,
        "variables": {
            "job": list(JOB_TEMPLATE_VARIABLES),
            "asset": list(ASSET_TEMPLATE_VARIABLES),
        },
    }


def render_template(template: str, variables: dict[str, Any]) -> str:
    """Fill `{placeholder}` tokens; unknown placeholders become empty."""

    def replace(match: re.Match[str]) -> str:
        return str(variables.get(match.group(1), "") or "")

    return PLACEHOLDER_RE.sub(replace, template).strip()


def resolve_runtime(
    data_dir: str,
    runtimes_dir: str | None = None,
    tools_dir: str | None = None,
) -> tuple[str, str] | None:
    """Locate the `assetnamer` wrapper and the shared Qwen3-4B GGUF.

    Honors `AIGAMETOOLS_NAMER_BIN` / `AIGAMETOOLS_NAMER_MODEL` overrides (useful
    in tests and development) and the AppImage (`tools/qwen3/usr/...`) and
    container (`runtimes/localai` + `tools/qwen3/models`) layouts.
    """
    data_dir = os.path.abspath(data_dir) if data_dir else ""
    runtimes_dir = runtimes_dir or os.environ.get("AIGAMETOOLS_RUNTIMES_DIR") or (
        os.path.join(data_dir, "runtimes") if data_dir else ""
    )
    tools_dir = tools_dir or os.environ.get("AIGAMETOOLS_TOOLS_DIR") or ""

    env_bin = os.environ.get("AIGAMETOOLS_NAMER_BIN", "").strip()
    env_model = os.environ.get("AIGAMETOOLS_NAMER_MODEL", "").strip()

    bin_candidates: list[str] = []
    if env_bin:
        bin_candidates.append(env_bin)
    if tools_dir:
        bin_candidates.append(os.path.join(tools_dir, "localai", "usr", "bin", "assetnamer"))
    if runtimes_dir:
        bin_candidates.append(os.path.join(runtimes_dir, "localai", "usr", "bin", "assetnamer"))
    if data_dir:
        bin_candidates.append(os.path.join(data_dir, "runtimes", "localai", "usr", "bin", "assetnamer"))
        bin_candidates.append(os.path.join(data_dir, "tools", "localai", "usr", "bin", "assetnamer"))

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


def _strip_model_markup(raw: Any) -> str:
    text = ANSI_RE.sub("", str(raw or ""))
    text = re.sub(r".*?</think>", " ", text, flags=re.I | re.S)
    text = re.sub(r"\[end of text\]", " ", text, flags=re.I)
    text = re.sub(r"<\|[^|]*\|>", " ", text)
    return text


def _strip_title_markup(text: str) -> str:
    text = text.strip()
    text = re.sub(r"^(?:[-*•]|\d+[.)])\s+", "", text)
    text = text.strip("`*_# ")
    text = re.sub(r"^(?:job|asset|title)\s*:\s*", "", text, flags=re.I)
    text = text.strip("`'\"“”‘’[](){}<>.,;:!? ")
    return " ".join(text.split())


def normalize_name(raw: Any, max_words: int = NAME_MAX_WORDS) -> str | None:
    """Validate/sanitize a model reply into a snake_case file stem."""
    text = _strip_model_markup(raw)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    candidates: list[str] = []
    for line in reversed(lines):
        if line.startswith("```"):
            continue
        cleaned = line.strip("`'\"[](){}<>.,;:!? ")
        if not cleaned:
            continue
        cleaned = re.sub(r"[\s-]+", "_", cleaned).lower()
        cleaned = re.sub(r"[^a-z0-9_]", "", cleaned)
        cleaned = re.sub(r"_+", "_", cleaned).strip("_")
        if cleaned:
            candidates.append(cleaned)
        # Lines with an explanation: try the snake_case tokens at the end.
        for token in reversed(re.findall(r"[A-Za-z][A-Za-z0-9_]{1,39}", line)):
            token = re.sub(r"_+", "_", token.lower()).strip("_")
            if token:
                candidates.append(token)
        break
    for candidate in candidates:
        if (
            2 <= len(candidate) <= NAME_MAX_LEN
            and NAME_RE.match(candidate)
            and 1 <= len(candidate.split("_")) <= max_words
            and any(ch.isalpha() for ch in candidate)
        ):
            return candidate
    return None


def slugify(text: Any, max_len: int = NAME_MAX_LEN) -> str:
    """Turn a human title into a lowercase ASCII snake_case file stem."""
    raw = unicodedata.normalize("NFKD", str(text or ""))
    raw = "".join(ch for ch in raw if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "_", raw.lower()).strip("_")
    slug = re.sub(r"_+", "_", slug)
    if slug and not slug[0].isalpha():
        slug = f"asset_{slug}"
    slug = slug[:max_len].rstrip("_")
    return slug if slug and NAME_RE.match(slug) else ""


def humanize_slug(slug: Any) -> str:
    """Best-effort natural title for legacy metadata that only has a slug."""
    text = re.sub(r"[_-]+", " ", str(slug or "")).strip()
    if not text:
        return ""
    return _smart_title_case(_limit_title(text, max_words=TITLE_MAX_WORDS, max_len=TITLE_MAX_LEN))


def _tokens(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", str(text or ""))
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch)).lower()
    return re.findall(r"[a-z0-9]+", normalized)


def _smart_title_case(text: str) -> str:
    text = " ".join(str(text or "").split())
    if not text:
        return ""
    lower = text.lower()
    words = _tokens(text)
    is_sentence_language = bool(
        re.search(r"[áàâãéêíóôõúüçñ]", lower)
        or any(word in PT_MARKERS for word in words)
        or any(word in ES_MARKERS for word in words)
    )
    if is_sentence_language:
        for index, char in enumerate(text):
            if char.isalpha():
                return text[:index] + char.upper() + text[index + 1 :]
        return text
    tokens = text.split()
    out: list[str] = []
    for index, token in enumerate(tokens):
        match = re.match(r"^(\W*)(.*?)(\W*)$", token, flags=re.UNICODE)
        if not match or not match.group(2):
            out.append(token)
            continue
        lead, core, tail = match.groups()
        if "-" in core and core == core.lower():
            core = "-".join(part.capitalize() for part in core.split("-"))
        elif core.isupper() and 2 <= len(core) <= 5:
            pass
        elif any(ch.isupper() for ch in core[1:]) and not core.islower():
            pass
        elif core.lower() in SMALL_WORDS_EN and index not in (0, len(tokens) - 1):
            core = core.lower()
        else:
            core = core.capitalize()
        out.append(f"{lead}{core}{tail}")
    return " ".join(out)


def _limit_title(
    text: str,
    max_words: int = TITLE_MAX_WORDS,
    max_len: int = TITLE_MAX_LEN,
) -> str:
    text = " ".join(str(text or "").split()).strip(" -–—:;,.")
    if not text:
        return ""
    words = text.split()
    if len(words) > max_words:
        words = words[:max_words]
    while words and words[-1].lower().strip(".,;:") in SMALL_WORDS_EN:
        words.pop()
    text = " ".join(words).rstrip(" -–—:;,.")
    if len(text) <= max_len:
        return text
    cut = text[:max_len]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" -–—:;,.")


def is_gibberish_title(text: Any) -> bool:
    title = str(text or "").strip()
    if len(title) < 2 or not any(ch.isalpha() for ch in title):
        return True
    letters = [ch for ch in title if ch.isalpha()]
    if len(letters) < 2:
        return True
    if re.search(r"(.)\1{5,}", title, flags=re.S):
        return True
    words = re.findall(r"[^\W\d_]+", title, flags=re.UNICODE)
    if not words:
        return True
    for word in words:
        if len(word) > 28:
            return True
        if re.search(r"(.)\1{3,}", word, flags=re.I):
            return True
        if len(word) >= 6 and not any(ch in "aeiouyáàâãéêíóôõúüAEIOUYÁÀÂÃÉÊÍÓÔÕÚÜ" for ch in word):
            return True
        if re.search(r"[bcdfghjklmnpqrstvwxyz]{8,}", word, flags=re.I):
            return True
    digits = sum(ch.isdigit() for ch in title)
    if digits > len(letters):
        return True
    return False


def normalize_title(raw: Any, max_words: int = TITLE_MAX_WORDS) -> str | None:
    """Normalize a model reply into a natural human-readable title."""
    text = _strip_model_markup(raw)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in reversed(lines):
        if line.startswith("```"):
            continue
        cleaned = _strip_title_markup(line)
        if not cleaned:
            continue
        had_separator = "_" in cleaned
        cleaned = re.sub(r"_+", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        cleaned = re.sub(r"\.(?:glb|gltf|obj|fbx|ply|stl|usdz|png|jpe?g|webp|wav|mp3|flac|ogg|opus|aac)$", "", cleaned, flags=re.I)
        cleaned = cleaned.strip(" -–—:;,.")
        if not cleaned or max_words < 1:
            continue
        if had_separator or cleaned == cleaned.lower() and "_" in line:
            cleaned = _smart_title_case(cleaned)
        cleaned = _limit_title(cleaned, max_words=max_words, max_len=TITLE_MAX_LEN)
        if cleaned and not is_gibberish_title(cleaned):
            return cleaned
        break
    return None


def unique_slug(slug: str, used: set[str]) -> str:
    if slug not in used:
        used.add(slug)
        return slug
    index = 2
    while True:
        suffix = f"_{index}"
        base = slug[: max(1, NAME_MAX_LEN - len(suffix))].rstrip("_")
        candidate = f"{base}{suffix}"
        if candidate not in used:
            used.add(candidate)
            return candidate
        index += 1


def _sibling_suffix(descriptor: dict[str, Any], base_ext: str, ordinal: int) -> str:
    """Short, deterministic suffix for a sibling output of the same job."""
    role = str(descriptor.get("role") or "")
    rel = str(descriptor.get("rel") or "")
    basename = os.path.basename(rel)
    if role == "lod":
        match = LOD_INDEX_RE.search(basename)
        return f"lod{match.group(1)}" if match else "lod"
    if role in ("normal-map", "texture", "mesh", "cutout"):
        return role.replace("-", "_")
    ext = str(descriptor.get("ext") or os.path.splitext(basename)[1]).lstrip(".").lower()
    if ext and ext != base_ext:
        return re.sub(r"[^a-z0-9]", "", ext) or "asset"
    return str(ordinal)


def _sibling_title_suffix(descriptor: dict[str, Any], base_ext: str, ordinal: int) -> str:
    """Human-readable suffix for a sibling output title."""
    role = str(descriptor.get("role") or "")
    rel = str(descriptor.get("rel") or "")
    basename = os.path.basename(rel)
    if role == "lod":
        match = LOD_INDEX_RE.search(basename)
        return f"LOD {match.group(1)}" if match else "LOD"
    if role == "normal-map":
        return "Normal Map"
    if role in ("texture", "mesh", "cutout"):
        return role.capitalize()
    ext = str(descriptor.get("ext") or os.path.splitext(basename)[1]).lstrip(".").lower()
    if ext and ext != base_ext:
        return ext.upper()
    return f"Variant {ordinal}"


def _sibling_stem(base: str, suffix: str) -> str:
    if not base:
        return suffix
    tail = suffix.strip("_") or "asset"
    words = base.split("_")
    while len(words) > 1 and len("_".join(words + [tail])) > NAME_MAX_LEN:
        words.pop()
    while len(words) > 1 and len(words) + 1 > SIBLING_MAX_WORDS:
        words.pop()
    stem = "_".join(words) or "asset"
    return f"{stem}_{tail}"[:NAME_MAX_LEN].rstrip("_")


def enforce_base(name: str, base: str, suffix: str) -> str:
    """Make sure a sibling name keeps the base stem (truncating when needed)."""
    if not base:
        return name
    if name == base or not name.startswith(base + "_"):
        words = base.split("_")
        tail = suffix.strip("_") or "asset"
        while len(words) > 1 and len("_".join(words + [tail])) > NAME_MAX_LEN:
            words.pop()
        while len(words) > 1 and len(words) + 1 > SIBLING_MAX_WORDS:
            words.pop()
        stem = "_".join(words) or "asset"
        name = f"{stem}_{tail}"
    name = name[:NAME_MAX_LEN].rstrip("_")
    return name if NAME_RE.match(name) else base


def ensure_base_title(base_title: str, suffix_label: str) -> str:
    """Append a natural distinguishing suffix to a sibling title."""
    base = str(base_title or "").strip()
    suffix = str(suffix_label or "").strip()
    if not suffix:
        return _limit_title(base, max_words=TITLE_MAX_WORDS, max_len=TITLE_MAX_LEN)
    suffix_text = f" ({suffix})"
    room = max(1, TITLE_MAX_LEN - len(suffix_text))
    base = _limit_title(base, max_words=TITLE_MAX_WORDS, max_len=room)
    return f"{base}{suffix_text}" if base else suffix


def nameable_asset(tool_id: str, rel: str, artifact_type: str) -> bool:
    """Media assets get their own name; internal files do not."""
    if artifact_type not in ("image", "audio", "model"):
        return False
    relative = str(rel or "").replace("\\", "/")
    base = os.path.basename(relative).lower()
    if base in INTERNAL_BASENAMES or base.endswith(".report.json"):
        return False
    if base.startswith("thumbnail.") or base.startswith("thumb."):
        return False
    if tool_id != "model3d.background" and relative.startswith("background/"):
        return False
    return True


def _short(value: Any, limit: int = MAX_VALUE_LEN) -> str:
    text = " ".join(str(value or "").split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def _clean_file_name(value: str) -> str:
    base = os.path.basename(value)
    base = UUID_PREFIX_RE.sub("", base)
    return _short(base, 80)


def _humanize_key(name: str) -> str:
    text = re.sub(r"[_\-]+", " ", str(name or "")).strip()
    return text[:1].upper() + text[1:] if text else ""


def _field_is_ignored(name: str, field: dict[str, Any]) -> bool:
    if name in EXCLUDED_TEXT_FIELDS or name in INTERNAL_VALUE_FIELDS:
        return True
    if name == "seed" or name.endswith("_seed") or name.startswith("mock"):
        return True
    if field.get("hidden"):
        return True
    return False


def _value_text(value: Any, limit: int = MAX_VALUE_LEN) -> str:
    if isinstance(value, bool):
        return "true" if value else ""
    if isinstance(value, (str, int, float)):
        return _short(value, limit)
    return ""


def _collect_inputs(
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    job_context: dict[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    fields = tool_cfg.get("fields") or []
    by_name = {str(field.get("name") or ""): field for field in fields if isinstance(field, dict)}
    context = job_context or {}
    descriptions: list[str] = []
    params: list[str] = []
    seen: set[str] = set()

    def add_description(name: str, value: Any) -> None:
        if name in seen:
            return
        field = by_name.get(name) or {}
        label = str(field.get("label") or name)
        text = _short(value)
        if text:
            descriptions.append(f"{label}: {text}")
            seen.add(name)

    for name in PRIORITY_TEXT_FIELDS:
        value = values.get(name)
        if isinstance(value, (str, int, float)) and str(value).strip():
            add_description(name, value)

    for field in fields:
        if not isinstance(field, dict):
            continue
        name = str(field.get("name") or "")
        if not name or name in seen or _field_is_ignored(name, field):
            continue
        value = values.get(name)
        if value is None or value == "":
            continue
        kind = str(field.get("type") or "")
        if kind in ("textarea", "text"):
            if isinstance(value, str):
                add_description(name, value)
        elif kind == "select":
            if isinstance(value, (str, int, float)) and str(value).strip():
                params.append(f"{field.get('label') or name}={_short(value, 80)}")
                seen.add(name)
        elif kind == "checkbox":
            if value is True:
                params.append(f"{field.get('label') or name}=true")
                seen.add(name)
        elif kind in ("number", "integer"):
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if name in NOISY_PARAM_FIELDS:
                    continue
                default = field.get("default")
                if default is not None and str(value) == str(default):
                    continue
                params.append(f"{field.get('label') or name}={value}")
                seen.add(name)
        elif kind == "file":
            if isinstance(value, str) and value.strip():
                descriptions.append(f"{field.get('label') or name}: {_clean_file_name(value)}")
                seen.add(name)
        elif kind == "job":
            if isinstance(value, str) and value.strip():
                label = str(field.get("label") or name)
                reference = context.get(value.strip())
                if reference:
                    descriptions.append(f"{label}: {_short(reference)}")
                    seen.add(name)

    # Values not declared as fields (legacy tool ids, client-side metadata, etc.)
    for key, value in values.items():
        name = str(key or "")
        if not name or name in seen:
            continue
        field = by_name.get(name) or {}
        if name in NOISY_PARAM_FIELDS or _field_is_ignored(name, field):
            continue
        if name in ("source_job", "reference_job") and isinstance(value, str):
            reference = context.get(value.strip())
            if reference:
                descriptions.append(f"{_humanize_key(name)}: {_short(reference)}")
                seen.add(name)
            continue
        text = _value_text(value)
        if text:
            descriptions.append(f"{_humanize_key(name)}: {text}")
            seen.add(name)

    return descriptions, params


def _media_summary(planned: list[dict[str, Any]]) -> str:
    counts: dict[str, int] = {}
    for item in planned:
        if item.get("nameable", False):
            kind = str(item.get("artifact_type") or "asset")
            counts[kind] = counts.get(kind, 0) + 1
    if not counts:
        return "no media assets"
    return ", ".join(f"{count} {kind}(s)" for kind, count in sorted(counts.items()))


def _tool_family(tool_id: str, tool_cfg: dict[str, Any]) -> str:
    category = str(tool_cfg.get("category") or "").strip().lower()
    if category in FAMILY_EXAMPLES:
        return category
    prefix = str(tool_id or "").split(".", 1)[0].lower()
    return prefix if prefix in FAMILY_EXAMPLES else "other"


def _tool_description(tool_cfg: dict[str, Any]) -> str:
    ui = tool_cfg.get("ui") or {}
    text = str(tool_cfg.get("description") or ui.get("tagline") or "").strip()
    return _short(text, 400) or "(not provided)"


def _format_list(items: list[str]) -> str:
    return "\n".join(f"- {item}" for item in items) if items else "(none)"


def _humanize_file_stem(raw: str) -> str:
    base = _clean_file_name(raw)
    stem = os.path.splitext(base)[0] if "." in base else base
    stem = re.sub(r"[0-9a-f]{8,}", " ", stem, flags=re.I)
    stem = re.sub(r"\b\d{4,}\b", " ", stem)
    stem = re.sub(r"[._\-]+", " ", stem).strip()
    if not stem or stem.lower() in GENERIC_FILE_STEMS:
        return ""
    return stem


def _clean_structured_title(raw: Any) -> str:
    text = " ".join(str(raw or "").split()).strip(" -–—:;,.")
    if not text:
        return ""
    text = re.sub(r"[_/]+", " ", text)
    text = " ".join(text.split())
    if "/" in str(raw or "") or "_" in str(raw or ""):
        text = _smart_title_case(text)
    elif text == text.lower():
        text = text[:1].upper() + text[1:]
    text = _limit_title(text, max_words=TITLE_MAX_WORDS, max_len=TITLE_MAX_LEN)
    return "" if is_gibberish_title(text) else text


def _condense_prompt_title(raw: Any) -> str:
    text = _strip_title_markup(" ".join(str(raw or "").split()))
    if not text:
        return ""
    segment = text
    for part in re.split(r"[\n\r]+|(?<=[.!?;])\s+", text):
        part = part.strip()
        if part:
            segment = part
            break
    comma_parts = [part.strip() for part in segment.split(",") if part.strip()]
    candidate = comma_parts[0] if comma_parts and len(comma_parts[0].split()) >= 2 else segment
    candidate = re.sub(
        r"^(?:an?\s+)?(?:image|photo|picture|render|illustration|drawing|painting|3d\s+model)\s+of\s+",
        "",
        candidate,
        flags=re.I,
    )
    candidate = re.sub(
        r"^(?:uma?\s+)?(?:imagem|foto|fotografia|ilustração|ilustracao|desenho|pintura|"
        r"renderização|renderizacao|modelo\s+3d)\s+de\s+",
        "",
        candidate,
        flags=re.I,
    )
    candidate = re.sub(
        r"^(?:(?:a|an|the|um|uma|o|os|as|un|una|el|la|los|las)\s+)+",
        "",
        candidate,
        flags=re.I,
    )
    candidate = _strip_title_markup(candidate)
    if not candidate:
        candidate = _strip_title_markup(text)
    candidate = _smart_title_case(candidate)
    candidate = _limit_title(candidate, max_words=TITLE_MAX_WORDS, max_len=TITLE_MAX_LEN)
    return "" if is_gibberish_title(candidate) else candidate


def _entry_text(
    tool_id: str,
    values: dict[str, Any],
    job_context: dict[str, str] | None,
    name: str,
    field: dict[str, Any],
) -> tuple[str, str]:
    value = values.get(name)
    if value is None or value == "":
        return "", ""
    kind = str(field.get("type") or "")
    if kind == "job" and isinstance(value, str):
        reference = (job_context or {}).get(value.strip())
        if not reference:
            return "", kind
        return reference.split(" (", 1)[0].strip(), kind
    if kind == "file" and isinstance(value, str):
        return _clean_file_name(value), kind
    text = _value_text(value)
    return text, kind


def _naming_selection(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    job_context: dict[str, str] | None = None,
) -> dict[str, Any]:
    fields = [field for field in (tool_cfg.get("fields") or []) if isinstance(field, dict)]
    by_name = {str(field.get("name") or ""): field for field in fields}
    raw_cfg = tool_cfg.get("naming")
    cfg: dict[str, Any] = raw_cfg if isinstance(raw_cfg, dict) else {}
    primary_names = [str(name) for name in (cfg.get("primary") or []) if str(name)]
    modifier_names = [str(name) for name in (cfg.get("modifiers") or []) if str(name)]

    primary_entries: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add_entry(name: str) -> None:
        if not name or name in seen or name not in values:
            return
        field = by_name.get(name) or {}
        if _field_is_ignored(name, field):
            return
        text, kind = _entry_text(tool_id, values, job_context, name, field)
        if not text:
            return
        seen.add(name)
        primary_entries.append(
            {
                "name": name,
                "label": str(field.get("label") or _humanize_key(name)),
                "text": text,
                "kind": kind,
                "field": field,
            }
        )

    for name in primary_names:
        add_entry(name)
    if not primary_entries:
        for name in PRIMARY_VALUE_KEYS:
            add_entry(name)
    if not primary_entries:
        for field in fields:
            name = str(field.get("name") or "")
            kind = str(field.get("type") or "")
            if kind not in ("textarea", "text"):
                continue
            label = str(field.get("label") or "").lower()
            if any(keyword in name.lower() or keyword in label for keyword in FIELD_KEYWORDS):
                add_entry(name)
    if not primary_entries:
        for name in list(PRIMARY_VALUE_KEYS) + list(values.keys()):
            if name not in seen and name not in INTERNAL_VALUE_FIELDS and not name.startswith("mock"):
                if name in NOISY_PARAM_FIELDS or name in EXCLUDED_TEXT_FIELDS or name == "seed":
                    continue
                if isinstance(values.get(name), str):
                    add_entry(str(name))
    if not primary_entries:
        for name in ("source_job", "reference_job"):
            reference = (job_context or {}).get(str(values.get(name) or "").strip())
            if reference and name not in seen:
                seen.add(name)
                primary_entries.append(
                    {
                        "name": name,
                        "label": _humanize_key(name),
                        "text": reference.split(" (", 1)[0].strip(),
                        "kind": "job",
                        "field": by_name.get(name) or {},
                    }
                )
    if not primary_entries:
        for field in fields:
            if str(field.get("type") or "") == "file":
                add_entry(str(field.get("name") or ""))
    if not primary_entries:
        for name in ("target_name", "source_name", "source_rig", "catalog_key"):
            add_entry(name)

    modifier_entries: list[dict[str, Any]] = []
    names = modifier_names or ["variant"]
    for name in names:
        if name in seen or name not in values:
            continue
        field = by_name.get(name) or {}
        if _field_is_ignored(name, field):
            continue
        text, kind = _entry_text(tool_id, values, job_context, name, field)
        if not text or text.strip().lower() in DEFAULT_MODIFIER_VALUES:
            continue
        seen.add(name)
        modifier_entries.append({"name": name, "text": text, "kind": kind})

    return {
        "primary": primary_entries,
        "modifiers": modifier_entries,
    }


def _selection_context_text(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    job_context: dict[str, str] | None = None,
) -> str:
    descriptions, params = _collect_inputs(tool_cfg, values, job_context)
    parts = [
        str(tool_cfg.get("label") or ""),
        str(tool_cfg.get("description") or ""),
        tool_id,
        *descriptions,
        *params,
    ]
    return "\n".join(part for part in parts if part)


def compose_programmatic_title(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]] | None = None,
    job_context: dict[str, str] | None = None,
) -> str:
    """Build a faithful natural-language title without calling any model."""
    tool_id = TOOL_ALIASES.get(str(tool_id or ""), str(tool_id or ""))
    tool_cfg = tool_cfg or {}
    values = values if isinstance(values, dict) else {}
    selection = _naming_selection(tool_id, tool_cfg, values, job_context)
    candidate = ""
    for entry in selection["primary"]:
        raw = str(entry.get("text") or "")
        kind = str(entry.get("kind") or "")
        name = str(entry.get("name") or "")
        if kind == "file":
            candidate = _smart_title_case(_humanize_file_stem(raw))
        elif name in PROMPT_FIELD_NAMES or (
            kind in ("textarea", "text") and len(raw.split()) > 4
        ):
            candidate = _condense_prompt_title(raw)
        else:
            candidate = _clean_structured_title(raw)
        if candidate and not is_gibberish_title(candidate):
            break
        candidate = ""
    if not candidate:
        label = str(tool_cfg.get("label") or "").strip()
        if label:
            candidate = _clean_structured_title(label)
        if not candidate:
            tail = tool_id.split(".", 1)[-1]
            candidate = _smart_title_case(re.sub(r"[_-]+", " ", tail))
    candidate = candidate or "Untitled"
    for modifier in selection["modifiers"]:
        mod = _clean_structured_title(modifier.get("text"))
        if not mod or is_gibberish_title(mod):
            continue
        if mod.lower() in candidate.lower():
            continue
        padded = f"{candidate} ({mod})"
        if len(padded) <= TITLE_MAX_LEN:
            candidate = padded
    return _limit_title(candidate, max_words=TITLE_MAX_WORDS, max_len=TITLE_MAX_LEN) or "Untitled"


def derive_job_title(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]] | None = None,
    job_context: dict[str, str] | None = None,
) -> str:
    """Public alias used by the server to derive a job title up front."""
    return compose_programmatic_title(tool_id, tool_cfg, values, planned, job_context)


def _overlap_tokens(text: str) -> set[str]:
    return {
        token
        for token in _tokens(text)
        if len(token) > 2 and token not in OVERLAP_STOPWORDS
    }


def validate_title(
    raw_title: Any,
    candidate: str,
    context_text: str = "",
    max_words: int = TITLE_MAX_WORDS,
) -> str | None:
    """Accept a model title only when it is well-formed and grounded in facts."""
    title = normalize_title(raw_title, max_words=max_words)
    if not title:
        return None
    if re.search(r"\.[a-z0-9]{2,5}$", title, flags=re.I):
        return None
    facts = _overlap_tokens(f"{candidate}\n{context_text}")
    output_tokens = _overlap_tokens(title)
    if facts and output_tokens and not (facts & output_tokens):
        return None
    if not output_tokens:
        return None
    return title


def _base_variables(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]],
    job_context: dict[str, str] | None,
) -> dict[str, Any]:
    descriptions, params = _collect_inputs(tool_cfg, values, job_context)
    family = _tool_family(tool_id, tool_cfg)
    return {
        "tool_id": tool_id,
        "tool_label": str(tool_cfg.get("label") or tool_id),
        "tool_description": _tool_description(tool_cfg),
        "tool_family": family,
        "inputs": _format_list(descriptions[:10]),
        "params": "; ".join(params[:14]) if params else "(none)",
        "outputs": _media_summary(planned),
        "examples": FAMILY_EXAMPLES.get(family, FAMILY_EXAMPLES["other"]),
        "candidate_title": "",
    }


def _clamp_prompt(prompt: str) -> str:
    if len(prompt) <= PROMPT_MAX_LEN:
        return prompt
    return prompt[: PROMPT_MAX_LEN - 1].rstrip() + "…"


def build_job_prompt(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]],
    template: str | None = None,
    job_context: dict[str, str] | None = None,
    candidate_title: str = "",
) -> str:
    variables = _base_variables(tool_id, tool_cfg, values, planned, job_context)
    variables["candidate_title"] = _short(candidate_title, TITLE_MAX_LEN) or "(not available)"
    return _clamp_prompt(render_template(template or DEFAULT_JOB_TEMPLATE, variables))


def build_asset_prompt(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]],
    descriptor: dict[str, Any],
    index: int,
    total: int,
    template: str | None = None,
    job_name: str = "",
    base_name: str = "",
    job_context: dict[str, str] | None = None,
    candidate_title: str = "",
    base_title: str = "",
) -> str:
    variables = _base_variables(tool_id, tool_cfg, values, planned, job_context)
    kind = str(descriptor.get("artifact_type") or "asset")
    ext = str(descriptor.get("ext") or "").lstrip(".")
    primary = bool(descriptor.get("primary"))
    if primary or not base_name:
        base_instruction = ""
        base_rule = ""
    else:
        display_base = base_title or humanize_slug(base_name)
        base_instruction = (
            f"Base asset title: {display_base} (file stem: {base_name}). This is a sibling "
            f"output of the same asset; keep the base title and add a short natural "
            "distinguishing suffix such as LOD 1, Normal Map, Texture or PNG."
        )
        base_rule = f"- Keep the base title `{display_base}` unchanged; only add the natural suffix."
    variables.update(
        {
            "job_name": _short(job_name, 120) or "(not named yet)",
            "base_name": base_name,
            "base_title": base_title or (humanize_slug(base_name) if base_name else ""),
            "base_instruction": base_instruction,
            "base_rule": base_rule,
            "asset_kind": kind,
            "asset_role": str(descriptor.get("role") or kind),
            "asset_ext": ext or "(none)",
            "asset_index": index + 1,
            "asset_total": total,
            "asset_primary": "yes" if primary else "no",
            "candidate_title": _short(candidate_title, TITLE_MAX_LEN) or "(not available)",
        }
    )
    return _clamp_prompt(render_template(template or DEFAULT_ASSET_TEMPLATE, variables))


def generate_name(
    binary: str,
    model: str,
    prompt: str,
    timeout: float = DEFAULT_TIMEOUT,
    max_words: int = NAME_MAX_WORDS,
) -> str | None:
    """Legacy helper: run the model and return a snake_case stem."""
    env = os.environ.copy()
    env.setdefault("LC_ALL", "C")
    for _ in range(2):
        try:
            proc = subprocess.run(
                [binary, "--model", model],
                input=prompt,
                text=True,
                capture_output=True,
                timeout=timeout,
                check=False,
                env=env,
            )
        except Exception:
            return None
        if proc.returncode != 0:
            return None
        name = normalize_name(proc.stdout, max_words=max_words)
        if name:
            return name
    return None


def generate_title(
    binary: str,
    model: str,
    prompt: str,
    timeout: float = DEFAULT_TIMEOUT,
    max_words: int = TITLE_MAX_WORDS,
) -> str | None:
    """Run the model and return a normalized natural title (not yet validated)."""
    env = os.environ.copy()
    env.setdefault("LC_ALL", "C")
    for _ in range(2):
        try:
            proc = subprocess.run(
                [binary, "--model", model],
                input=prompt,
                text=True,
                capture_output=True,
                timeout=timeout,
                check=False,
                env=env,
            )
        except Exception:
            return None
        if proc.returncode != 0:
            return None
        name = normalize_title(proc.stdout, max_words=max_words)
        if name:
            return name
    return None


def _base_ext_for(
    media: list[dict[str, Any]],
    descriptor: dict[str, Any] | None = None,
) -> str:
    if descriptor and descriptor.get("primary"):
        return str(descriptor.get("ext") or "").lstrip(".").lower()
    for item in media:
        if item.get("primary"):
            return str(item.get("ext") or "").lstrip(".").lower()
    if media:
        return str(media[0].get("ext") or "").lstrip(".").lower()
    return ""


def generate_names(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]],
    *,
    data_dir: str,
    runtimes_dir: str | None = None,
    tools_dir: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    log: Callable[[str], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    used: set[str] | None = None,
    skip_rels: set[str] | None = None,
    prompts: dict[str, Any] | None = None,
    job_context: dict[str, str] | None = None,
    base_name: str = "",
    base_title: str = "",
) -> tuple[dict[str, str] | None, dict[str, dict[str, str]]]:
    """Generate the job title and one title/file stem per media asset.

    Returns `(job_result, assets)` where `job_result` is `{"title", "source"}`
    and each asset entry is `{"title", "stem", "source"}`. The deterministic
    composer always runs when `naming.auto` is enabled; the local model only
    refines job/base titles when available and the reply passes validation.
    Sibling outputs reuse the base title/stem and receive deterministic role
    suffixes without extra model calls.
    """
    if not planned or not auto_enabled(data_dir):
        return None, {}
    runtime = resolve_runtime(data_dir, runtimes_dir, tools_dir)
    templates = prompts or {}
    job_template = str(templates.get("job") or "").strip() or None
    asset_template = str(templates.get("asset") or "").strip() or None
    tool_id = TOOL_ALIASES.get(str(tool_id or ""), str(tool_id or ""))

    def stopped() -> bool:
        return bool(should_stop and should_stop())

    context_text = _selection_context_text(tool_id, tool_cfg, values, job_context)
    job_candidate = compose_programmatic_title(tool_id, tool_cfg, values, planned, job_context)

    job_result: dict[str, str] | None = None
    asset_names: dict[str, dict[str, str]] = {}
    used_slugs = used if used is not None else set()
    skipped = skip_rels or set()
    base = base_name
    display_base = base_title or (humanize_slug(base) if base else "")
    media = [item for item in planned if item.get("nameable", False)]
    media.sort(key=lambda item: not item.get("primary", False))
    base_ext = _base_ext_for(media) if base else ""

    if not stopped():
        title = job_candidate
        source = "programmatic"
        if runtime:
            binary, model = runtime
            job_prompt = build_job_prompt(
                tool_id,
                tool_cfg,
                values,
                planned,
                job_template,
                job_context,
                candidate_title=job_candidate,
            )
            raw = generate_title(binary, model, job_prompt, timeout=timeout)
            refined = validate_title(raw, job_candidate, context_text)
            if refined:
                title = refined
                source = "ai"
            elif raw and log:
                log(f"AI naming: rejected unrelated or invalid job title {raw!r}; keeping {title}")
        job_result = {"title": title, "source": source}
        if log:
            log(f"AI naming: job = {title} ({source})")

    for index, descriptor in enumerate(media):
        rel = str(descriptor.get("rel") or "")
        if rel in skipped:
            continue
        if stopped():
            break
        if base:
            suffix = _sibling_suffix(descriptor, base_ext, index + 1)
            stem = unique_slug(_sibling_stem(base, suffix), used_slugs)
            label = _sibling_title_suffix(descriptor, base_ext, index + 1)
            title = ensure_base_title(display_base or humanize_slug(base), label)
            asset_names[rel] = {"title": title, "stem": stem, "source": "programmatic"}
            if log:
                log(f"AI naming: asset {rel} = {title} [{stem}] (programmatic)")
            continue

        candidate = compose_programmatic_title(tool_id, tool_cfg, values, planned, job_context)
        title = candidate
        source = "programmatic"
        if runtime:
            binary, model = runtime
            prompt = build_asset_prompt(
                tool_id,
                tool_cfg,
                values,
                planned,
                descriptor,
                index,
                len(media),
                asset_template,
                job_name=(job_result or {}).get("title") or "",
                base_name="",
                job_context=job_context,
                candidate_title=candidate,
            )
            raw = generate_title(
                binary,
                model,
                prompt,
                timeout=timeout,
                max_words=SIBLING_MAX_WORDS if base else TITLE_MAX_WORDS,
            )
            refined = validate_title(raw, candidate, f"{context_text}\n{job_candidate}")
            if refined:
                title = refined
                source = "ai"
            elif raw and log:
                log(f"AI naming: rejected unrelated or invalid asset title {raw!r}; keeping {title}")
        stem = slugify(title) or slugify(job_candidate) or "asset"
        stem = unique_slug(stem, used_slugs)
        base = stem
        display_base = title
        if not base_ext:
            base_ext = str(descriptor.get("ext") or "").lstrip(".").lower()
        asset_names[rel] = {"title": title, "stem": stem, "source": source}
        if log:
            log(f"AI naming: asset {rel} = {title} [{stem}] ({source})")

    return job_result, asset_names


def generate_asset_name(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]],
    descriptor: dict[str, Any],
    *,
    data_dir: str,
    runtimes_dir: str | None = None,
    tools_dir: str | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    used: set[str] | None = None,
    log: Callable[[str], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    prompts: dict[str, Any] | None = None,
    job_context: dict[str, str] | None = None,
    job_name: str = "",
    base_name: str = "",
    base_title: str = "",
) -> dict[str, str] | None:
    """Name a single media asset (used while the job is still generating)."""
    if not descriptor.get("nameable", False):
        return None
    if should_stop and should_stop():
        return None
    if not auto_enabled(data_dir):
        return None
    runtime = resolve_runtime(data_dir, runtimes_dir, tools_dir)
    templates = prompts or {}
    asset_template = str(templates.get("asset") or "").strip() or None
    tool_id = TOOL_ALIASES.get(str(tool_id or ""), str(tool_id or ""))
    media = [item for item in planned if item.get("nameable", False)]
    media.sort(key=lambda item: not item.get("primary", False))
    index = next(
        (
            position
            for position, item in enumerate(media)
            if item.get("rel") == descriptor.get("rel")
        ),
        None,
    )
    if index is None:
        media = media + [descriptor]
        index = len(media) - 1
    used_slugs = used if used is not None else set()
    display_base = base_title or (humanize_slug(base_name) if base_name else "")

    if base_name:
        base_ext = _base_ext_for(media)
        suffix = _sibling_suffix(descriptor, base_ext, index + 1)
        stem = unique_slug(_sibling_stem(base_name, suffix), used_slugs)
        label = _sibling_title_suffix(descriptor, base_ext, index + 1)
        title = ensure_base_title(display_base or humanize_slug(base_name), label)
        if log:
            log(f"AI naming: asset {descriptor.get('rel')} = {title} [{stem}] (programmatic)")
        return {"title": title, "stem": stem, "source": "programmatic"}

    context_text = _selection_context_text(tool_id, tool_cfg, values, job_context)
    candidate = compose_programmatic_title(tool_id, tool_cfg, values, planned, job_context)
    title = candidate
    source = "programmatic"
    if runtime:
        binary, model = runtime
        prompt = build_asset_prompt(
            tool_id,
            tool_cfg,
            values,
            planned,
            descriptor,
            index,
            max(len(media), 1),
            asset_template,
            job_name=job_name,
            base_name="",
            job_context=job_context,
            candidate_title=candidate,
        )
        raw = generate_title(binary, model, prompt, timeout=timeout)
        refined = validate_title(raw, candidate, context_text)
        if refined:
            title = refined
            source = "ai"
        elif raw and log:
            log(f"AI naming: rejected unrelated or invalid asset title {raw!r}; keeping {title}")
    stem = unique_slug(slugify(title) or slugify(job_name) or "asset", used_slugs)
    if log:
        log(f"AI naming: asset {descriptor.get('rel')} = {title} [{stem}] ({source})")
    return {"title": title, "stem": stem, "source": source}
