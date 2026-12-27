"""Dependency/runtime installation helpers (aigametools.deps)."""

from __future__ import annotations

import builtins
import os
import sys
import time
from typing import Any

from ._client import request_json


def _status() -> dict[str, Any]:
    data = request_json("GET", "/api/dependencies")
    return data if isinstance(data, dict) else {}


def _tool_entry(data: dict[str, Any], tool: str) -> dict[str, Any] | None:
    for item in data.get("tools") or []:
        if isinstance(item, dict) and item.get("id") == tool:
            return item
    return None


def _operations(data: dict[str, Any]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in data.get("operations") or []:
        if isinstance(item, dict) and str(item.get("id")) not in seen:
            seen.add(str(item.get("id")))
            result.append(item)
    for key in ("queue",):
        for item in data.get(key) or []:
            if isinstance(item, dict) and str(item.get("id")) not in seen:
                seen.add(str(item.get("id")))
                result.append(item)
    active = data.get("active")
    if isinstance(active, dict) and str(active.get("id")) not in seen:
        result.append(active)
    return result


def _requested_parts(parts: str | list[str] | tuple[str, ...] | None) -> list[str]:
    if parts is None:
        return ["runtime", "models"]
    if isinstance(parts, (builtins.list, builtins.tuple)):
        return [str(item) for item in parts if str(item)]
    return [item.strip() for item in str(parts).split(",") if item.strip()]


def _parts_ready(data: dict[str, Any], tool: str, parts: list[str]) -> bool:
    entry = _tool_entry(data, tool)
    if not entry:
        return False
    if entry.get("status") in ("installed", "embedded"):
        return True
    part_map = entry.get("parts") or {}
    requested = parts or ["runtime", "models"]
    checked = 0
    for part in requested:
        info = part_map.get(part)
        if not isinstance(info, dict):
            continue
        checked += 1
        status = str(info.get("status") or "")
        if status not in ("installed", "not-required", "embedded"):
            return False
    return checked > 0


def _parts_removed(data: dict[str, Any], tool: str, parts: list[str]) -> bool:
    entry = _tool_entry(data, tool)
    if not entry:
        return True
    part_map = entry.get("parts") or {}
    requested = parts or ["runtime", "models"]
    for part in requested:
        info = part_map.get(part)
        if isinstance(info, dict) and str(info.get("status") or "") in ("installed", "embedded"):
            return False
    return True


def _wait(
    tool: str,
    parts: list[str],
    *,
    remove: bool = False,
    timeout: float | None = None,
    quiet: bool = False,
    raise_on_error: bool = True,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout if timeout else None
    seen_logs: dict[str, int] = {}
    last_progress: dict[str, Any] = {}
    last_error: str | None = None
    while True:
        data = _status()
        ops = _operations(data)
        for op in ops:
            if str(op.get("tool") or "") != tool:
                continue
            op_id = str(op.get("id") or "")
            logs = [str(item) for item in (op.get("logs") or [])]
            start = seen_logs.get(op_id, 0)
            if logs and start < len(logs):
                if not quiet:
                    for line in logs[start:]:
                        if line:
                            print(f"[deps {tool}] {line}", file=sys.stderr, flush=True)
                seen_logs[op_id] = len(logs)
            progress = op.get("progress")
            step = op.get("step")
            key = (progress, step)
            if key != last_progress.get(op_id) and not quiet:
                last_progress[op_id] = key
                if step:
                    pct = f" {progress:.0f}%" if isinstance(progress, (int, float)) else ""
                    print(f"[deps {tool}] {step}{pct}", file=sys.stderr, flush=True)
            if str(op.get("status") or "") == "error":
                last_error = str(op.get("error") or f"{tool}: dependency operation failed")
            if str(op.get("status") or "") == "canceled":
                last_error = last_error or f"{tool}: dependency operation canceled"
        active_for_tool = [
            op for op in ops
            if str(op.get("tool") or "") == tool
            and str(op.get("status") or "") in ("queued", "running", "paused", "downloading", "installing")
        ]
        ready = _parts_removed(data, tool, parts) if remove else _parts_ready(data, tool, parts)
        if ready and not active_for_tool:
            if not quiet:
                print(f"[deps {tool}] {'removed' if remove else 'installed'}", file=sys.stderr, flush=True)
            return _tool_entry(data, tool) or data
        if not active_for_tool and last_error:
            if raise_on_error:
                raise RuntimeError(last_error)
            return _tool_entry(data, tool) or data
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError(f"timed out waiting for dependency operation on {tool}")
        time.sleep(0.5)


def status() -> dict[str, Any]:
    """Return dependency status (runtimes, models, operations, queue, history)."""
    return _status()


def list() -> dict[str, Any]:  # noqa: A001
    """Alias for status()."""
    return _status()


def operations() -> list[dict[str, Any]]:
    """Return active/queued dependency operations."""
    return _operations(_status())


def installed(tool: str) -> bool:
    entry = _tool_entry(_status(), tool)
    return bool(entry and entry.get("status") in ("installed", "embedded"))


def missing(tool: str) -> list[str]:
    entry = _tool_entry(_status(), tool)
    if not entry:
        raise ValueError(f"Unknown dependency: {tool}")
    result = []
    for part, info in (entry.get("parts") or {}).items():
        if isinstance(info, dict) and str(info.get("status") or "") not in (
            "installed", "not-required", "embedded"
        ):
            result.append(part)
    return result


def _token(token: str | None) -> str | None:
    return token or os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")


def install(
    tool: str,
    parts: str | list[str] = "all",
    token: str | None = None,
    wait: bool = True,
    timeout: float | None = None,
    quiet: bool = False,
    raise_on_error: bool = True,
) -> dict[str, Any]:
    """Install runtime and/or model parts for a dependency id."""
    requested = str(parts) if isinstance(parts, str) else ",".join(parts)
    payload: dict[str, Any] = {"parts": requested}
    token_value = _token(token)
    if token_value:
        payload["token"] = token_value
    response = request_json("POST", f"/api/dependencies/{tool}/install", payload)
    if not wait:
        return response if isinstance(response, dict) else {}
    parts_list = _requested_parts(parts)
    return _wait(
        tool,
        parts_list,
        timeout=timeout,
        quiet=quiet,
        raise_on_error=raise_on_error,
    )


def ensure(
    tool: str,
    parts: str | list[str] = "all",
    token: str | None = None,
    wait: bool = True,
    timeout: float | None = None,
    quiet: bool = False,
    raise_on_error: bool = True,
) -> dict[str, Any]:
    """Install only the requested parts that are currently missing."""
    data = _status()
    parts_list = _requested_parts(parts)
    if _parts_ready(data, tool, parts_list):
        return _tool_entry(data, tool) or data
    entry = _tool_entry(data, tool)
    if not entry:
        raise ValueError(f"Unknown dependency: {tool}")
    missing_parts = [
        part for part in parts_list
        if isinstance((entry.get("parts") or {}).get(part), dict)
        and str(((entry.get("parts") or {}).get(part) or {}).get("status") or "")
        not in ("installed", "not-required", "embedded")
    ]
    if not missing_parts:
        missing_parts = parts_list
    return install(
        tool,
        parts=missing_parts,
        token=token,
        wait=wait,
        timeout=timeout,
        quiet=quiet,
        raise_on_error=raise_on_error,
    )


def remove(
    tool: str,
    parts: str | list[str] = "all",
    purge: bool = False,
    wait: bool = True,
    timeout: float | None = None,
    quiet: bool = False,
    raise_on_error: bool = True,
) -> dict[str, Any]:
    requested = str(parts) if isinstance(parts, str) else ",".join(parts)
    response = request_json(
        "POST",
        f"/api/dependencies/{tool}/remove",
        {"parts": requested, "purge": bool(purge)},
    )
    if not wait:
        return response if isinstance(response, dict) else {}
    return _wait(
        tool,
        _requested_parts(parts),
        remove=True,
        timeout=timeout,
        quiet=quiet,
        raise_on_error=raise_on_error,
    )


def _control(tool: str, action: str) -> dict[str, Any]:
    if action not in ("cancel", "pause", "resume"):
        raise ValueError(f"Unsupported dependency action: {action}")
    path = (
        f"/api/dependencies/operations/{tool}/{action}"
        if tool.startswith("op:") or "/" in tool
        else f"/api/dependencies/{tool}/{action}"
    )
    if tool.startswith("op:"):
        path = f"/api/dependencies/operations/{tool[3:]}/{action}"
    return request_json("POST", path, {})


def cancel(tool: str) -> dict[str, Any]:
    """Cancel active/queued operations for a tool (or op:<operation_id>)."""
    return _control(tool, "cancel")


def pause(tool: str) -> dict[str, Any]:
    """Pause active/queued operations for a tool (or op:<operation_id>)."""
    return _control(tool, "pause")


def resume(tool: str) -> dict[str, Any]:
    """Resume paused operations for a tool (or op:<operation_id>)."""
    return _control(tool, "resume")


__all__ = [
    "status", "list", "operations", "installed", "missing",
    "install", "ensure", "remove", "cancel", "pause", "resume",
]
