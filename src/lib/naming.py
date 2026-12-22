#!/usr/bin/env python3
"""Optional local asset/job naming with the shared Qwen3-4B model.

Stdlib-only helper shared by the UI server and the CLI job recorder. Naming is
strictly optional: when the `localai` runtime or the `qwen3` model is not
installed or the `naming.auto` preference is disabled, callers keep the
existing prompt-derived job title and artifact filenames.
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
PROMPT_MAX_LEN = 1600
DEFAULT_TIMEOUT = float(os.environ.get("AIGAMETOOLS_NAMER_TIMEOUT", "60"))

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]*$")
UUID_PREFIX_RE = re.compile(r"^[0-9a-f]{32}-", re.IGNORECASE)
PRIORITY_TEXT_FIELDS = ("prompt", "text", "lyrics", "sample_query")
INTERNAL_BASENAMES = {"meta.json", "stdout.log", "stderr.log", "mock.log", "lods.json"}
MAX_VALUE_LEN = 320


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


def normalize_name(raw: Any) -> str | None:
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
            and 1 <= len(candidate.split("_")) <= NAME_MAX_WORDS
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


def _collect_inputs(tool_cfg: dict[str, Any], values: dict[str, Any]) -> tuple[list[str], list[str]]:
    fields = tool_cfg.get("fields") or []
    by_name = {str(field.get("name") or ""): field for field in fields if isinstance(field, dict)}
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
                params.append(f"{field.get('label') or name}={value}")
                seen.add(name)
        elif kind == "file":
            if isinstance(value, str) and value.strip():
                descriptions.append(f"{field.get('label') or name}: {_clean_file_name(value)}")
                seen.add(name)
        elif kind == "job":
            if isinstance(value, str) and value.strip():
                params.append(f"{field.get('label') or name}={value}")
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


def build_job_prompt(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]],
) -> str:
    descriptions, params = _collect_inputs(tool_cfg, values)
    lines = [
        "Create ONE descriptive name for this generated game asset job.",
        "Use lowercase English snake_case (1-4 words, letters/digits/underscore only).",
        f"Tool: {tool_cfg.get('label') or tool_id} ({tool_id})",
    ]
    if descriptions:
        lines.append("Input data:")
        lines.extend(f"- {item}" for item in descriptions[:10])
    if params:
        lines.append("Parameters: " + "; ".join(params[:14]))
    lines.append(f"Generated outputs: {_media_summary(planned)}.")
    lines.append("Reply with only the identifier, no quotes or explanation.")
    prompt = "\n".join(lines)
    if len(prompt) > PROMPT_MAX_LEN:
        prompt = prompt[: PROMPT_MAX_LEN - 1].rstrip() + "…"
    return prompt


def build_asset_prompt(
    tool_id: str,
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    planned: list[dict[str, Any]],
    descriptor: dict[str, Any],
    index: int,
    total: int,
) -> str:
    descriptions, params = _collect_inputs(tool_cfg, values)
    kind = str(descriptor.get("artifact_type") or "asset")
    ext = str(descriptor.get("ext") or "").lstrip(".")
    role = "primary output" if descriptor.get("primary") else "additional output"
    lines = [
        f"Create ONE descriptive name for this specific {kind} asset from a generated game asset job.",
        "Use lowercase English snake_case (1-4 words, letters/digits/underscore only).",
        f"Asset: {index + 1} of {total}; type={kind}; role={role}"
        + (f"; extension={ext}" if ext else ""),
        f"Tool: {tool_cfg.get('label') or tool_id} ({tool_id})",
    ]
    if total > 1:
        lines.append("Give this asset a distinct name that differentiates it from sibling outputs.")
    if descriptions:
        lines.append("Input data:")
        lines.extend(f"- {item}" for item in descriptions[:10])
    if params:
        lines.append("Parameters: " + "; ".join(params[:14]))
    lines.append(f"All generated outputs: {_media_summary(planned)}.")
    lines.append("Reply with only the identifier, no quotes or explanation.")
    prompt = "\n".join(lines)
    if len(prompt) > PROMPT_MAX_LEN:
        prompt = prompt[: PROMPT_MAX_LEN - 1].rstrip() + "…"
    return prompt


def generate_name(
    binary: str,
    model: str,
    prompt: str,
    timeout: float = DEFAULT_TIMEOUT,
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
        name = normalize_name(proc.stdout)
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
) -> tuple[str | None, dict[str, str]]:
    """Generate the job name and one name per media asset (one call each).

    `used` shares the slug namespace with names generated earlier (e.g. while
    the job was still running) and `skip_rels` avoids renaming assets that were
    already published.
    """
    if not planned or not auto_enabled(data_dir):
        return None, {}
    runtime = resolve_runtime(data_dir, runtimes_dir, tools_dir)
    if not runtime:
        return None, {}
    binary, model = runtime

    def stopped() -> bool:
        return bool(should_stop and should_stop())

    job_name: str | None = None
    asset_names: dict[str, str] = {}
    used_slugs = used if used is not None else set()
    skipped = skip_rels or set()

    if not stopped():
        job_prompt = build_job_prompt(tool_id, tool_cfg, values, planned)
        slug = generate_name(binary, model, job_prompt, timeout=timeout)
        if slug:
            job_name = unique_slug(slug, used_slugs)
            if log:
                log(f"AI naming: job = {job_name}")
        elif log:
            log("AI naming: failed to generate the job name; keeping the current title")

    media = [item for item in planned if item.get("nameable", False)]
    for index, descriptor in enumerate(media):
        if str(descriptor.get("rel") or "") in skipped:
            continue
        if stopped():
            break
        prompt = build_asset_prompt(
            tool_id, tool_cfg, values, planned, descriptor, index, len(media)
        )
        slug = generate_name(binary, model, prompt, timeout=timeout)
        rel = str(descriptor.get("rel") or "")
        if slug:
            slug = unique_slug(slug, used_slugs)
            asset_names[rel] = slug
            if log:
                log(f"AI naming: asset {rel} = {slug}")
        elif log:
            log(f"AI naming: failed to generate a name for asset {rel}; keeping the current name")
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
    media = [item for item in planned if item.get("nameable", False)]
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
        tool_id, tool_cfg, values, planned, descriptor, index, max(len(media), 1)
    )
    slug = generate_name(binary, model, prompt, timeout=timeout)
    if not slug:
        if log:
            log(
                f"AI naming: failed to generate a name for asset {descriptor.get('rel')}; "
                "keeping the current name"
            )
        return None
    slug = unique_slug(slug, used if used is not None else set())
    if log:
        log(f"AI naming: asset {descriptor.get('rel')} = {slug}")
    return slug
