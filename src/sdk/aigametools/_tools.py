"""Generated tool functions from tools.json."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from . import _client
from ._job import Job, NotSupportedError


def _tools_json_path() -> str:
    candidates = [
        os.environ.get("AIGAMETOOLS_TOOLS_JSON", ""),
        os.path.join(os.environ.get("AIGAMETOOLS_LIB_DIR", ""), "tools.json") if os.environ.get("AIGAMETOOLS_LIB_DIR") else "",
        os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "lib", "tools.json")),
        "/opt/aigametools/lib/tools.json",
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return ""


def load_tools_config() -> dict[str, Any]:
    path = _tools_json_path()
    if not path:
        return {"tools": {}}
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


TOOLS_CONFIG = load_tools_config()
TOOLS: dict[str, dict[str, Any]] = TOOLS_CONFIG.get("tools") or {}


def _json_value(value: Any) -> Any:
    if isinstance(value, Path):
        return os.path.abspath(str(value))
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    return value


def _object_path(value: Any) -> Any:
    if isinstance(value, (str, Path)):
        return _abs_path(value)
    path = getattr(value, "path", None)
    if isinstance(path, str) and path:
        return path
    artifacts = getattr(value, "artifacts", None)
    if artifacts:
        artifacts = list(artifacts)
        if artifacts:
            primary = next((item for item in artifacts if getattr(item, "primary", False)), artifacts[0])
            candidate = getattr(primary, "path", None)
            if isinstance(candidate, str) and candidate:
                return candidate
    return value


def _object_job_id(value: Any) -> Any:
    if isinstance(value, (str, int)):
        return str(value)
    job_id = getattr(value, "job_id", None)
    if isinstance(job_id, str) and job_id:
        return job_id
    if hasattr(value, "id") and hasattr(value, "artifacts"):
        return str(value.id)
    return value


def _normalize_file_values(tool_id: str, values: dict[str, Any]) -> dict[str, Any]:
    config = TOOLS.get(tool_id) or {}
    field_types = {
        str(field.get("name")): str(field.get("type") or "")
        for field in (config.get("fields") or [])
    }
    normalized = dict(values)
    for name, kind in field_types.items():
        if name not in normalized:
            continue
        value = normalized[name]
        if kind == "file":
            if isinstance(value, (list, tuple)):
                normalized[name] = [_object_path(item) for item in value]
            else:
                normalized[name] = _object_path(value)
        elif kind == "job":
            if isinstance(value, (list, tuple)):
                normalized[name] = [_object_job_id(item) for item in value]
            else:
                normalized[name] = _object_job_id(value)
    return normalized


def _abs_path(value: Any) -> Any:
    if isinstance(value, Path):
        return os.path.abspath(str(value))
    if isinstance(value, str) and value and not os.path.isabs(value):
        candidate = os.path.abspath(value)
        if os.path.exists(candidate):
            return candidate
    return value


def _bind_positional(tool_id: str, fields: list[dict[str, Any]], args: tuple[Any, ...]) -> dict[str, Any]:
    positional_fields = [field for field in fields if field.get("positional")]
    if len(args) > len(positional_fields):
        raise TypeError(f"{tool_id}: too many positional arguments")
    values: dict[str, Any] = {}
    for field, raw in zip(positional_fields, args):
        values[str(field.get("name"))] = raw
    return values


def _is_client_only(config: dict[str, Any]) -> bool:
    return bool((config.get("ui") or {}).get("client")) and not bool(
        config.get("server_executable")
    )


def make_job(
    tool_id: str,
    *,
    values: dict[str, Any],
    advanced: str | None = None,
    pipeline_id: str | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    raise_on_error: bool = True,
) -> Job:
    config = TOOLS.get(tool_id) or {}
    if _is_client_only(config):
        raise NotSupportedError(
            f"{tool_id} is a browser-side tool and cannot run through the container Python SDK"
        )
    payload = {
        "tool": tool_id,
        "values": _json_value(_normalize_file_values(tool_id, values)),
        "advanced": advanced or "",
    }
    run_id = os.environ.get("AIGAMETOOLS_RUN_ID")
    if pipeline_id:
        payload["pipeline_id"] = pipeline_id
    elif run_id:
        payload["pipeline_id"] = run_id
    if run_id:
        payload["origin"] = "script"
    snapshot = _client.request_json("POST", "/api/jobs", payload)
    job = Job(None, snapshot, tool=tool_id, quiet=quiet)
    # Attach client methods dynamically to avoid import cycles.
    job.client = _ClientAdapter()
    if wait:
        job.wait(timeout=timeout, quiet=quiet, raise_on_error=raise_on_error)
    return job


class _ClientAdapter:
    def get_job(self, job_id: str) -> dict[str, Any]:
        return _client.request_json("GET", f"/api/jobs/{job_id}")

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        return _client.request_json("POST", f"/api/jobs/{job_id}/cancel", {})


def call_tool(tool_id: str, *args: Any, **kwargs: Any) -> Job:
    config = TOOLS.get(tool_id)
    if not config:
        raise AttributeError(f"Unknown tool: {tool_id}")
    if _is_client_only(config):
        raise NotSupportedError(
            f"{tool_id} is a browser-side tool and cannot run through the container Python SDK"
        )
    fields = list(config.get("fields") or [])
    special_keys = {
        "advanced", "wait", "quiet", "timeout", "raise_on_error", "pipeline_id",
    }
    special = {key: kwargs.pop(key) for key in list(kwargs.keys()) if key in special_keys}
    values = _bind_positional(tool_id, fields, args)
    values.update(kwargs)
    return make_job(
        tool_id,
        values=values,
        advanced=special.get("advanced"),
        pipeline_id=special.get("pipeline_id"),
        wait=bool(special.get("wait", True)),
        quiet=special.get("quiet"),
        timeout=special.get("timeout"),
        raise_on_error=bool(special.get("raise_on_error", True)),
    )


def tool_names() -> list[str]:
    return sorted(TOOLS.keys())
