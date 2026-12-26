"""Host download requests (materialized by the CLI `py` command)."""

from __future__ import annotations

import os
from typing import Any

from . import _client


def _run_id() -> str:
    value = os.environ.get("AIGAMETOOLS_RUN_ID", "").strip()
    if not value:
        raise RuntimeError("downloads can only be used inside an aigametools py script")
    return value


def _source_payload(source: Any) -> dict[str, Any]:
    from ._job import Artifact, Job  # local import to avoid cycles

    if isinstance(source, dict):
        return dict(source)
    if isinstance(source, Artifact):
        data = source.raw
        run_id = data.get("script_run_id")
        if run_id:
            return {"run_id": str(run_id), "artifact": source.name}
        if source.job_id:
            return {"job_id": source.job_id, "artifact": source.name}
        url = source.url
        if url.startswith("/api/scripts/"):
            parts = url.split("/")
            if len(parts) >= 4:
                return {"run_id": parts[3], "artifact": source.name}
        raise ValueError("Artifact has no job/run source")
    if hasattr(source, "job_id") and hasattr(source, "name"):
        data = getattr(source, "raw", None) or getattr(source, "artifact", None) or {}
        run_id = data.get("script_run_id") if isinstance(data, dict) else None
        if run_id:
            return {"run_id": str(run_id), "artifact": str(source.name)}
        return {"job_id": str(source.job_id), "artifact": str(source.name)}
    if isinstance(source, Job):
        if not source.artifacts:
            raise ValueError("Job has no artifacts")
        primary = next((a for a in source.artifacts if a.primary), source.artifacts[0])
        return _source_payload(primary)
    if isinstance(source, (str, os.PathLike)):
        raw = os.fspath(source)
        path = raw if os.path.isabs(raw) else os.path.abspath(raw)
        return {"path": path}
    raise TypeError(f"Unsupported download source: {type(source).__name__}")


def download(source: Any, dest: str | os.PathLike[str] | None = None, name: str | None = None) -> dict[str, Any]:
    """Request a host download of an artifact/asset/job or project file.

    dest is relative to the host output root (CLI cwd by default, or -o/--output).
    Use Artifact.download()/Asset.download() to write inside the container instead.
    """
    rid = _run_id()
    payload: dict[str, Any] = {"source": _source_payload(source)}
    if dest is not None:
        payload["dest"] = os.fspath(dest)
    if name:
        payload["name"] = str(name)
    return _client.request_json("POST", f"/api/scripts/{rid}/downloads", payload)


def list() -> list[dict[str, Any]]:  # noqa: A001
    """List host download requests registered for the current run."""
    rid = _run_id()
    data = _client.request_json("GET", f"/api/scripts/{rid}/downloads")
    return [dict(item) for item in ((data or {}).get("downloads") or []) if isinstance(item, dict)]


def pending() -> list[dict[str, Any]]:
    return list()


__all__ = ["download", "list", "pending"]
