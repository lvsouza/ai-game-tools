"""In-script help generated from tools.json and the container help files."""

from __future__ import annotations

import os
from typing import Any

from ._tools import TOOLS

TOPICS = [
    "overview", "runtimes", "queue", "scripts", "sdk", "steps",
    "artifacts", "env", "errors", "examples", "libraries", "bpy", "ffmpeg",
    "character",
]

EXAMPLE_NAMES = [
    "audio_trim.py",
    "bpy_adjust.py",
    "errors_and_retry.py",
    "image_to_lod_rig_animation.py",
    "model_shape_texture.py",
    "queue_fifo.py",
    "requirements_offline.py",
    "validation_loop.py",
    "tree_generate.py",
    "vegetation_kinds.py",
    "vegetation_features.py",
    "character_create.py",
    "character_workflow.py",
]


def _format_value(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return ", ".join(_format_value(item) for item in value)
    if isinstance(value, dict):
        return ", ".join(f"{key}: {_format_value(item)}" for key, item in value.items())
    return str(value)


def tool_doc(tool_id: str) -> str:
    config = TOOLS.get(tool_id)
    if not isinstance(config, dict):
        return f"Unknown tool: {tool_id}\nUse aigametools.tool_names() to list tools."
    group, action = tool_id.split(".", 1) if "." in tool_id else (tool_id, tool_id)
    lines = [f"aigametools.{group}.{action}  ({tool_id}) - {config.get('label', '')}"]
    if config.get("description"):
        lines += ["", str(config["description"])]
    client_only = bool((config.get("ui") or {}).get("client")) and not bool(config.get("server_executable"))
    if client_only:
        lines += ["", "Browser-side tool: available in the web UI only; not callable from Python."]
    else:
        lines += [
            "",
            "Python call:",
            f"  job = aigametools.{group}.{action}(...field kwargs...)",
            "  job.wait(timeout=None, quiet=None, raise_on_error=True)",
            "  print(job.status, [(a.name, a.path, a.capabilities) for a in job.artifacts])",
            "",
            "Extra keyword options: wait, quiet, timeout, advanced, raise_on_error, pipeline_id.",
            "File fields accept paths relative to the script project directory.",
        ]
    fields = config.get("fields") or []
    for group_name, title in (("primary", "Primary parameters"), ("advanced", "Advanced parameters")):
        selected = [
            field for field in fields
            if (field.get("group") or "primary") == group_name
        ]
        if not selected:
            continue
        lines += ["", f"{title}:"]
        for field in selected:
            name = field.get("name", "")
            if field.get("positional"):
                flag = f"<{name.upper()}>"
            else:
                flag = field.get("arg") or f"--{name.replace('_', '-')}"
            kind = field.get("type", "text")
            flags = []
            if field.get("required"):
                flags.append("required")
            if field.get("default") is not None:
                flags.append(f"default={_format_value(field['default'])}")
            if field.get("options"):
                labels = field.get("optionLabels") or {}
                opts = ", ".join(
                    f"{item} ({labels.get(str(item), str(item))})" if labels.get(str(item)) else str(item)
                    for item in field["options"]
                )
                flags.append(f"allowed: {opts}")
            if field.get("min") is not None or field.get("max") is not None:
                flags.append(f"range: {field.get('min', '-')}..{field.get('max', '-')}")
            if field.get("accept"):
                flags.append(f"accepts: {field['accept']}")
            if field.get("requires_capabilities"):
                flags.append("requires: " + ", ".join(field["requires_capabilities"]))
            if field.get("hidden"):
                flags.append("hidden in UI; accepted here")
            line = f"  {flag:<26} {kind:<8} {field.get('label', name)}"
            if flags:
                line += "  [" + "; ".join(flags) + "]"
            lines.append(line)
            description = field.get("help") or field.get("tooltip")
            if description:
                lines.append(f"      {description}")
            elif field.get("tooltip") and field.get("help") != field.get("tooltip"):
                lines.append(f"      {field['tooltip']}")
    docs = config.get("docs") or {}
    notes = docs.get("notes") or []
    if notes:
        lines += ["", "Notes:"]
        lines += [f"  - {note}" for note in notes]
    examples = docs.get("examples") or []
    if examples:
        lines += ["", "Examples:"]
        for example in examples:
            lines.append(f"  {example.get('title', 'Example')}")
            for key, prefix in (("cli", "CLI"), ("python", "Python"), ("advanced", "Advanced")):
                if example.get(key):
                    lines.append(f"    {prefix}:")
                    lines += [f"      {line}" for line in str(example[key]).splitlines()]
    lines += [
        "",
        "See also: aigametools py --help steps | artifacts | queue | examples",
        "Discover: aigametools.help('overview'), aigametools.help('image.create')",
    ]
    return "\n".join(lines)


def _help_dir() -> str:
    candidates = [
        os.environ.get("AIGAMETOOLS_HELP_DIR", ""),
        os.path.join(os.environ.get("AIGAMETOOLS_LIB_DIR", ""), "help") if os.environ.get("AIGAMETOOLS_LIB_DIR") else "",
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "lib", "help")),
        "/opt/aigametools/lib/help",
    ]
    for candidate in candidates:
        if candidate and os.path.isdir(candidate):
            return candidate
    return ""


def _read_topic(topic: str) -> str | None:
    topic = topic.strip()
    base = _help_dir()
    if not base:
        return None
    if topic.startswith("examples/"):
        name = topic.split("/", 1)[1]
        if not name.endswith(".py"):
            name += ".py"
        path = os.path.join(base, "examples", name)
    elif topic in EXAMPLE_NAMES or (topic + ".py") in EXAMPLE_NAMES:
        name = topic if topic.endswith(".py") else topic + ".py"
        path = os.path.join(base, "examples", name)
    else:
        path = os.path.join(base, topic + ".md")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    return None


def help(topic: str | None = None, tool: str | None = None) -> str:  # noqa: A001
    """Print and return help for a tool or topic.

    help()                      -> SDK index
    help("image.create")        -> generated tool reference
    help(tool="image.create")   -> same
    help("steps")               -> topic guide (overview/runtimes/queue/scripts/sdk/steps/artifacts/env/errors/examples)
    help("character")           -> complete Character/GNM Python guide
    help("examples/audio_trim") -> full example script
    """
    target = tool or topic
    if isinstance(target, str) and (target == "help" or target in TOOLS):
        text = tool_doc(target)
        print(text)
        return text
    if isinstance(target, str) and target in ("deps", "assets", "downloads", "jobs", "docs", "run", "vegetation"):
        import pydoc
        from . import assets, deps, docs, downloads, jobs, run, vegetation
        module = {
            "deps": deps, "assets": assets, "downloads": downloads,
            "jobs": jobs, "docs": docs, "run": run, "vegetation": vegetation,
        }[target]
        text = pydoc.render_doc(module, renderer=pydoc.plaintext)
        print(text)
        return text
    if target is None:
        groups: dict[str, list[str]] = {}
        for tool_id in sorted(TOOLS):
            group, action = tool_id.split(".", 1) if "." in tool_id else (tool_id, tool_id)
            groups.setdefault(group, []).append(action)
        lines = ["aigametools Python SDK help", "", "Tools:"]
        for group, actions in groups.items():
            lines.append(f"  aigametools.{group}: {', '.join(actions)}")
        lines += [
            "",
            "Usage:",
            "  help('image.create')        full generated tool reference",
            "  help()                      this index",
            "",
            "Modules: deps, assets, downloads, jobs, docs, run, vegetation, character, audio, image, model3d, mesh, rig, animation",
            "Character guide: help('character') (full Python reference and cookbook)",
            "Topics: " + ", ".join(TOPICS),
            "Examples: " + ", ".join(EXAMPLE_NAMES),
            "  help('examples')",
            "  help('examples/audio_trim')",
        ]
        text = "\n".join(lines)
        print(text)
        return text
    topic = str(target)
    if topic == "examples":
        text = _read_topic("examples") or "Examples: " + ", ".join(EXAMPLE_NAMES)
        print(text)
        return text
    text = _read_topic(topic)
    if text is None:
        available = list(TOPICS) + list(EXAMPLE_NAMES) + sorted(TOOLS.keys())
        text = (
            f"Unknown help topic: {topic}\n"
            f"Available topics: {', '.join(TOPICS)}\n"
            f"Examples: {', '.join(EXAMPLE_NAMES)}\n"
            "Use help('<tool_id>') for a tool reference."
        )
    print(text)
    return text
