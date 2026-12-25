"""Advanced script helpers: custom steps, publishing, inspection."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from . import _client
from ._job import Job, JobError


def run_id() -> str:
    value = os.environ.get("AIGAMETOOLS_RUN_ID", "").strip()
    if not value:
        raise RuntimeError("This helper can only be used inside an aigametools --py script")
    return value


class _Client:
    def get_job(self, job_id: str) -> dict[str, Any]:
        return _client.request_json("GET", f"/api/jobs/{job_id}")

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        return _client.request_json("POST", f"/api/jobs/{job_id}/cancel", {})


class _StepClient:
    def __init__(self, run_id: str) -> None:
        self.run_id = run_id

    def get_job(self, step_id: str) -> dict[str, Any]:
        return _client.request_json("GET", f"/api/scripts/{self.run_id}/steps/{step_id}")

    def cancel_job(self, step_id: str) -> dict[str, Any]:
        return _client.request_json("POST", f"/api/scripts/{self.run_id}/steps/{step_id}/cancel", {})

    def stream_path(self, step_id: str) -> str:
        return f"/api/scripts/{self.run_id}/steps/{step_id}/stream"


def inspect(path: str | os.PathLike[str]) -> dict[str, Any]:
    if isinstance(path, (str, os.PathLike)) and os.path.exists(os.fspath(path)):
        target = os.path.abspath(os.fspath(path))
    else:
        target = str(path)
    return _client.request_json("POST", "/api/assets/inspect", {"path": target})


def publish(
    path: str | os.PathLike[str],
    *,
    type: str | None = None,
    name: str | None = None,
    title: str | None = None,
) -> dict[str, Any]:
    rid = run_id()
    payload: dict[str, Any] = {"path": os.path.abspath(os.fspath(path))}
    if type:
        payload["type"] = type
    if name:
        payload["name"] = name
    if title:
        payload["title"] = title
    return _client.request_json("POST", f"/api/scripts/{rid}/artifacts", payload)


def list_jobs() -> list[dict[str, Any]]:
    rid = run_id()
    data = _client.request_json("GET", f"/api/scripts/{rid}")
    return list((data or {}).get("jobs") or [])


def step(
    kind: str,
    payload: dict[str, Any] | None = None,
    *,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    raise_on_error: bool = True,
) -> Job:
    rid = run_id()
    if not isinstance(payload, dict):
        payload = {}
    body = {"kind": kind, **payload}
    snapshot = _client.request_json("POST", f"/api/scripts/{rid}/steps", body)
    job = Job(_StepClient(rid), snapshot, tool=f"script.{kind}", quiet=quiet)
    if wait:
        job.wait(timeout=timeout, quiet=quiet, raise_on_error=raise_on_error)
    return job


def python(
    code: str | None = None,
    *,
    script: str | os.PathLike[str] | None = None,
    args: list[str] | None = None,
    outputs: list[str | os.PathLike[str]] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    title: str | None = None,
    raise_on_error: bool = True,
) -> Job:
    if not code and not script:
        raise ValueError("run.python requires code= or script=")
    payload: dict[str, Any] = {
        "code": code or "",
        "script": os.fspath(script) if script else "",
        "args": [str(item) for item in (args or [])],
        "outputs": [os.fspath(item) for item in (outputs or [])],
    }
    if title:
        payload["title"] = title
    return step("python", payload, wait=wait, quiet=quiet, timeout=timeout, raise_on_error=raise_on_error)


def ffmpeg(
    *,
    input: str | os.PathLike[str] | None = None,
    output: str | os.PathLike[str] | None = None,
    args: list[str] | None = None,
    outputs: list[str | os.PathLike[str]] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    title: str | None = None,
    raise_on_error: bool = True,
) -> Job:
    cmd_args = [str(item) for item in (args or [])]
    if input is not None or output is not None:
        if input is not None:
            cmd_args = ["-y", "-i", os.fspath(input), *cmd_args]
        if output is not None:
            cmd_args = [*cmd_args, os.fspath(output)]
    declared = list(outputs or [])
    if output is not None and not declared:
        declared = [os.fspath(output)]
    payload: dict[str, Any] = {
        "args": cmd_args,
        "outputs": [os.fspath(item) for item in declared],
    }
    if title:
        payload["title"] = title
    return step("ffmpeg", payload, wait=wait, quiet=quiet, timeout=timeout, raise_on_error=raise_on_error)


def blender(
    script: str | os.PathLike[str],
    *,
    args: list[str] | None = None,
    outputs: list[str | os.PathLike[str]] | None = None,
    wait: bool = True,
    quiet: bool | None = None,
    timeout: float | None = None,
    title: str | None = None,
    raise_on_error: bool = True,
) -> Job:
    payload: dict[str, Any] = {
        "script": os.fspath(script),
        "args": [str(item) for item in (args or [])],
        "outputs": [os.fspath(item) for item in (outputs or [])],
    }
    if title:
        payload["title"] = title
    return step("blender", payload, wait=wait, quiet=quiet, timeout=timeout, raise_on_error=raise_on_error)


__all__ = ["run_id", "inspect", "publish", "list_jobs", "step", "python", "ffmpeg", "blender"]
