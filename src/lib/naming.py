#!/usr/bin/env python3
"""Optional local asset/job naming with the shared Qwen3-4B model.

Stdlib-only helper shared by the UI server and the CLI job recorder. Naming is
strictly optional: when the `localai` runtime or the `qwen3` model is not
installed or the `naming.auto` preference is disabled, callers keep the
existing prompt-derived job title and artifact filenames.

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
from typing import Any, Callable

MODEL_FILENAME = "Qwen3-4B-Q8_0.gguf"
NAME_MAX_LEN = 40
NAME_MAX_WORDS = 4
SIBLING_MAX_WORDS = 5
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

JOB_TEMPLATE_VARIABLES = (
    "tool_id",
    "tool_label",
    "tool_description",
    "tool_family",
    "inputs",
    "params",
    "outputs",
    "examples",
)

ASSET_TEMPLATE_VARIABLES = JOB_TEMPLATE_VARIABLES + (
    "job_name",
    "base_name",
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
        '- "a red fox sleeping in a snowy forest at night" -> red_fox_snow_forest\n'
        '- "cyberpunk street market, neon signs, rain" -> cyberpunk_market_rain'
    ),
    "audio": (
        '- "lo-fi jazz with warm piano and vinyl crackle" -> lofi_jazz_piano\n'
        '- "glass bottle breaking on concrete" -> glass_bottle_break'
    ),
    "model3d": (
        "- image of a cartoon sword -> cartoon_sword\n"
        "- textured stone well -> stone_well"
    ),
    "mesh": (
        "- LODs of a dragon mesh -> dragon_lod_set\n"
        "- cleaned-up knight helmet -> knight_helmet_clean"
    ),
    "rig": (
        "- automatic rig of a humanoid knight -> knight_rig\n"
        "- rig of a cartoon bird -> bird_rig"
    ),
    "animation": (
        "- walk cycle applied to a goblin -> goblin_walk\n"
        "- idle animation for a robot -> robot_idle"
    ),
    "other": '- "a cozy cabin" -> cozy_cabin',
}

DEFAULT_JOB_TEMPLATE = """You name a generated game asset for a local game-asset tool.

Tool: {tool_label} ({tool_id})
What the tool does: {tool_description}

Input data:
{inputs}

Parameters: {params}

Outputs produced: {outputs}

Rules:
- Reply with ONE identifier in lowercase English snake_case (1-4 words, letters/digits/underscore only).
- Describe the CONTENT of the asset (subject, style, mood, part), never the tool, the file format or generic words like asset, output, generated, image, audio or model.
- Be specific and truthful: if the input is vague, use the most specific term available instead of inventing a subject.
- Do not use numbers unless they are part of the subject.
- No quotes, no explanation, no markdown.

Examples:
{examples}

Job identifier:"""

DEFAULT_ASSET_TEMPLATE = """You name ONE specific output file from a generated game asset job.

Tool: {tool_label} ({tool_id})
What the tool does: {tool_description}
Job name: {job_name}
Asset: {asset_index} of {asset_total}; kind={asset_kind}; role={asset_role}; extension={asset_ext}; primary={asset_primary}
{base_instruction}

Input data:
{inputs}

Parameters: {params}

All outputs in this job: {outputs}

Rules:
- Reply with ONE identifier in lowercase English snake_case (1-5 words, letters/digits/underscore only).
- Describe what the ASSET is (subject, style, mood, part), never the tool, the file format or generic words like asset, output, generated, image, audio or model.
- Be specific and truthful: if the input is vague, use the most specific term available instead of inventing a subject.
- Do not use numbers unless they are part of the subject.
{base_rule}
- No quotes, no explanation, no markdown.

Examples:
{examples}

Asset identifier:"""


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


def normalize_name(raw: Any, max_words: int = NAME_MAX_WORDS) -> str | None:
    """Validate/sanitize the model reply into a snake_case slug."""
    text = ANSI_RE.sub("", str(raw or ""))
    text = re.sub(r".*?</think>", " ", text, flags=re.I | re.S)
    text = re.sub(r"\[end of text\]", " ", text, flags=re.I)
    text = re.sub(r"<\|[^|]*\|>", " ", text)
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
        if not name or name in seen or name == "seed" or name.endswith("_seed"):
            continue
        value = values.get(name)
        if value is None or value == "":
            continue
        kind = str(field.get("type") or "")
        if kind in ("textarea", "text"):
            if isinstance(value, str) and name not in EXCLUDED_TEXT_FIELDS:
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
) -> str:
    variables = _base_variables(tool_id, tool_cfg, values, planned, job_context)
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
) -> str:
    variables = _base_variables(tool_id, tool_cfg, values, planned, job_context)
    kind = str(descriptor.get("artifact_type") or "asset")
    ext = str(descriptor.get("ext") or "").lstrip(".")
    primary = bool(descriptor.get("primary"))
    if primary or not base_name:
        base_instruction = ""
        base_rule = ""
    else:
        base_instruction = (
            f"Base asset name: {base_name}. This is a sibling output of the same asset; "
            f"the reply MUST start with `{base_name}` followed by a short distinguishing "
            "suffix (for example _lod1, _normal_map, _flac or _2)."
        )
        base_rule = f"- Keep the base stem `{base_name}` unchanged; only add the suffix."
    variables.update(
        {
            "job_name": _short(job_name, 120) or "(not named yet)",
            "base_name": base_name,
            "base_instruction": base_instruction,
            "base_rule": base_rule,
            "asset_kind": kind,
            "asset_role": str(descriptor.get("role") or kind),
            "asset_ext": ext or "(none)",
            "asset_index": index + 1,
            "asset_total": total,
            "asset_primary": "yes" if primary else "no",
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
) -> tuple[str | None, dict[str, str]]:
    """Generate the job name and one name per media asset (one call each).

    `used` shares the slug namespace with names generated earlier (e.g. while
    the job was still running) and `skip_rels` avoids renaming assets that were
    already published. The first named asset defines the base stem; later
    assets keep it and only add a distinguishing suffix (enforced by
    `enforce_base`), unless `base_name` is already known from an earlier pass.
    """
    if not planned or not auto_enabled(data_dir):
        return None, {}
    runtime = resolve_runtime(data_dir, runtimes_dir, tools_dir)
    if not runtime:
        return None, {}
    binary, model = runtime
    templates = prompts or {}
    job_template = str(templates.get("job") or "").strip() or None
    asset_template = str(templates.get("asset") or "").strip() or None

    def stopped() -> bool:
        return bool(should_stop and should_stop())

    job_name: str | None = None
    asset_names: dict[str, str] = {}
    used_slugs = used if used is not None else set()
    skipped = skip_rels or set()
    base = base_name
    base_ext = ""

    if not stopped():
        job_prompt = build_job_prompt(
            tool_id, tool_cfg, values, planned, job_template, job_context
        )
        slug = generate_name(binary, model, job_prompt, timeout=timeout)
        if slug:
            job_name = unique_slug(slug, used_slugs)
            if log:
                log(f"AI naming: job = {job_name}")
        elif log:
            log("AI naming: failed to generate the job name; keeping the current title")

    media = [item for item in planned if item.get("nameable", False)]
    media.sort(key=lambda item: not item.get("primary", False))
    for index, descriptor in enumerate(media):
        if str(descriptor.get("rel") or "") in skipped:
            continue
        if stopped():
            break
        prompt = build_asset_prompt(
            tool_id,
            tool_cfg,
            values,
            planned,
            descriptor,
            index,
            len(media),
            asset_template,
            job_name=job_name or "",
            base_name=base,
            job_context=job_context,
        )
        slug = generate_name(
            binary,
            model,
            prompt,
            timeout=timeout,
            max_words=SIBLING_MAX_WORDS if base else NAME_MAX_WORDS,
        )
        rel = str(descriptor.get("rel") or "")
        if not slug:
            if log:
                log(f"AI naming: failed to generate a name for asset {rel}; keeping the current name")
            continue
        if not base:
            base = slug
            base_ext = str(descriptor.get("ext") or "").lstrip(".").lower()
            final = slug
        else:
            suffix = _sibling_suffix(descriptor, base_ext, index + 1)
            final = enforce_base(slug, base, suffix)
        final = unique_slug(final, used_slugs)
        asset_names[rel] = final
        if log:
            log(f"AI naming: asset {rel} = {final}")
    return job_name, asset_names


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
) -> str | None:
    """Name a single media asset (used while the job is still generating)."""
    if not descriptor.get("nameable", False):
        return None
    if should_stop and should_stop():
        return None
    if not auto_enabled(data_dir):
        return None
    runtime = resolve_runtime(data_dir, runtimes_dir, tools_dir)
    if not runtime:
        return None
    binary, model = runtime
    templates = prompts or {}
    asset_template = str(templates.get("asset") or "").strip() or None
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
        base_name=base_name,
        job_context=job_context,
    )
    slug = generate_name(
        binary,
        model,
        prompt,
        timeout=timeout,
        max_words=SIBLING_MAX_WORDS if base_name else NAME_MAX_WORDS,
    )
    if not slug:
        if log:
            log(
                f"AI naming: failed to generate a name for asset {descriptor.get('rel')}; "
                "keeping the current name"
            )
        return None
    if base_name:
        suffix = _sibling_suffix(descriptor, "", index + 1)
        slug = enforce_base(slug, base_name, suffix)
    slug = unique_slug(slug, used if used is not None else set())
    if log:
        log(f"AI naming: asset {descriptor.get('rel')} = {slug}")
    return slug
