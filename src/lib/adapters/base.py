"""Shared types and helpers for the native tool adapters."""

from __future__ import annotations

import glob
import os
from dataclasses import dataclass, field
from typing import Any

from runtime import ToolRuntime


@dataclass
class AdapterContext:
    runtime: ToolRuntime
    tool_cfg: dict[str, Any]
    values: dict[str, Any]
    advanced: str
    job_dir: str
    output: str

    def value(self, name: str, default: Any = None) -> Any:
        value = self.values.get(name)
        return default if value is None or value == "" else value


@dataclass
class ToolCommand:
    argv: list[str]
    env: dict[str, str] = field(default_factory=dict)
    stdin: str | None = None
    cwd: str | None = None


class ToolAdapter:
    tool = ""

    def commands(self, ctx: AdapterContext) -> list[ToolCommand]:
        raise NotImplementedError


def field_args(
    tool_cfg: dict[str, Any],
    values: dict[str, Any],
    selected: set[str] | None = None,
) -> list[str]:
    """Argv for the tool fields, mirroring the UI form contract."""
    out: list[str] = []
    for field_cfg in tool_cfg.get("fields") or []:
        name = str(field_cfg.get("name") or "")
        if selected is not None and name not in selected:
            continue
        value = values.get(name)
        arg = field_cfg.get("arg")
        prefix = str(field_cfg.get("value_prefix") or "")
        if (
            field_cfg.get("type") != "checkbox"
            and not field_cfg.get("positional")
            and not arg
            and not prefix
        ):
            continue
        if field_cfg.get("type") == "checkbox":
            if value is True:
                if arg and not field_cfg.get("omit_true"):
                    out.append(str(arg))
            elif value is False and field_cfg.get("false_arg"):
                out.append(str(field_cfg["false_arg"]))
            continue
        if value is None or value == "":
            continue
        if isinstance(value, list):
            for item in value:
                if field_cfg.get("positional"):
                    out.append(str(item))
                else:
                    if arg:
                        out.append(str(arg))
                    out.append(prefix + str(item))
            continue
        if field_cfg.get("positional"):
            out.append(str(value))
        else:
            if arg:
                out.append(str(arg))
            out.append(prefix + str(value))
    return out


def first_existing(*paths: str) -> str | None:
    for path in paths:
        if path and os.path.exists(path):
            return path
    return None


def find_python(prefix: str, subdir: str = "python") -> str:
    """First python3* executable under <prefix>/<subdir>/bin."""
    base = os.path.join(prefix, subdir, "bin")
    for name in ("python3", "python"):
        candidate = os.path.join(base, name)
        if os.access(candidate, os.X_OK):
            return candidate
    for candidate in sorted(glob.glob(os.path.join(base, "python3*"))):
        if os.access(candidate, os.X_OK):
            return candidate
    return os.path.join(base, "python3")


def prepend(env: dict[str, str], key: str, value: str, sep: str = os.pathsep) -> None:
    current = env.get(key, "")
    if value and value not in current.split(sep):
        env[key] = value + sep + current if current else value
