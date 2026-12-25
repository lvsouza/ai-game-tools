"""Job and artifact handles for the aigametools Python SDK."""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

from . import _client


class JobError(RuntimeError):
    def __init__(self, message: str, job_id: str | None = None, status: str | None = None, snapshot: dict[str, Any] | None = None):
        super().__init__(message)
        self.job_id = job_id
        self.status = status
        self.snapshot = snapshot or {}


class JobCancelled(JobError):
    pass


class NotSupportedError(RuntimeError):
    pass


class Artifact:
    def __init__(self, data: dict[str, Any], job_id: str | None = None):
        self._data = dict(data or {})
        self.job_id = job_id

    @property
    def name(self) -> str:
        return str(self._data.get("name") or "")

    @property
    def type(self) -> str:
        return str(self._data.get("type") or "file")

    @property
    def capabilities(self) -> list[str]:
        return list(self._data.get("capabilities") or [])

    @property
    def path(self) -> str:
        return str(self._data.get("path") or "")

    @property
    def url(self) -> str:
        return str(self._data.get("url") or "")

    @property
    def size(self) -> int:
        try:
            return int(self._data.get("size") or 0)
        except (TypeError, ValueError):
            return 0

    @property
    def primary(self) -> bool:
        return bool(self._data.get("primary"))

    @property
    def role(self) -> str:
        return str(self._data.get("role") or "")

    @property
    def raw(self) -> dict[str, Any]:
        return dict(self._data)

    def read_bytes(self) -> bytes:
        url = self.url
        if not url and self.path:
            # Container-local file; safe to read directly from the script.
            with open(self.path, "rb") as handle:
                return handle.read()
        if not url:
            raise ValueError("Artifact has no download URL")
        return _client.fetch_bytes(url)

    def download(self, dest: str | os.PathLike[str] | None = None) -> str:
        if dest is None:
            dest_path = os.path.join(os.getcwd(), self.name or "artifact.bin")
        else:
            dest_path = os.fspath(dest)
            if os.path.isdir(dest_path):
                dest_path = os.path.join(dest_path, self.name or "artifact.bin")
        os.makedirs(os.path.dirname(os.path.abspath(dest_path)), exist_ok=True)
        with open(dest_path, "wb") as handle:
            handle.write(self.read_bytes())
        return os.path.abspath(dest_path)

    def __repr__(self) -> str:
        return f"Artifact(name={self.name!r}, type={self.type!r}, capabilities={self.capabilities!r})"


class Job:
    def __init__(self, client: Any, snapshot: dict[str, Any] | None = None, tool: str | None = None, quiet: bool | None = None):
        self.client = client
        self.tool = tool or str((snapshot or {}).get("tool") or "")
        self.quiet = quiet
        self.snapshot_data: dict[str, Any] = dict(snapshot or {})

    @property
    def id(self) -> str:
        return str(self.snapshot_data.get("id") or "")

    @property
    def status(self) -> str:
        return str(self.snapshot_data.get("status") or "")

    @property
    def error(self) -> str | None:
        value = self.snapshot_data.get("error")
        return str(value) if value else None

    @property
    def artifacts(self) -> list[Artifact]:
        return [Artifact(item, self.id) for item in (self.snapshot_data.get("artifacts") or []) if isinstance(item, dict)]

    @property
    def values(self) -> dict[str, Any]:
        return dict(self.snapshot_data.get("values") or {})

    def refresh(self) -> "Job":
        self.snapshot_data = self.client.get_job(self.id)
        return self

    def _quiet(self) -> bool:
        if self.quiet is not None:
            return bool(self.quiet)
        return os.environ.get("AIGAMETOOLS_QUIET", "0") == "1"

    def wait(
        self,
        timeout: float | None = None,
        *,
        quiet: bool | None = None,
        raise_on_error: bool = True,
        log_prefix: bool = True,
    ) -> "Job":
        if not self.id:
            raise JobError("Job has no id")
        quiet_flag = self._quiet() if quiet is None else bool(quiet)
        deadline = time.monotonic() + timeout if timeout else None
        last_status = None
        stream_path = f"/api/jobs/{self.id}/stream"
        stream_resolver = getattr(self.client, "stream_path", None)
        if callable(stream_resolver):
            try:
                stream_path = str(stream_resolver(self.id) or stream_path)
            except Exception:
                pass
        for raw in _client.stream_lines(stream_path, timeout=timeout):
            if deadline is not None and time.monotonic() > deadline:
                raise JobError(f"Timed out waiting for job {self.id}", self.id, self.status, self.snapshot_data)
            try:
                event = json.loads(raw)
            except Exception:
                continue
            kind = event.get("type")
            if kind == "snapshot":
                status = str(event.get("status") or "")
                if status and status != last_status:
                    last_status = status
                    if not quiet_flag and status in ("queued", "running") and event.get("queue_position"):
                        queue_position = event.get("queue_position")
                        if status == "queued" and queue_position and int(queue_position) > 0:
                            print(f"[{self.tool}] queued (#{queue_position})", file=sys.stderr, flush=True)
            elif kind == "log":
                text = str(event.get("text") or "")
                if not quiet_flag:
                    prefix = f"[{self.tool}] " if log_prefix else ""
                    print(prefix + text, file=sys.stderr, flush=True)
            elif kind == "done":
                status = str(event.get("status") or "")
                returncode = event.get("returncode")
                error = event.get("error")
                try:
                    self.refresh()
                except Exception:
                    self.snapshot_data.update(
                        {
                            "status": status,
                            "error": error,
                            "returncode": returncode,
                            "artifacts": event.get("artifacts") or self.snapshot_data.get("artifacts") or [],
                        }
                    )
                if status == "canceled":
                    if raise_on_error:
                        raise JobCancelled(f"Job {self.id} was canceled", self.id, status, self.snapshot_data)
                    return self
                if status in ("error", "interrupted") or (status == "done" and returncode not in (0, None)):
                    if raise_on_error:
                        message = self.error or error or f"Job {self.id} failed ({status})"
                        raise JobError(str(message), self.id, status, self.snapshot_data)
                    return self
                return self
        # Stream ended without a done event; refresh and decide.
        self.refresh()
        if self.status == "done":
            return self
        if self.status == "canceled":
            if raise_on_error:
                raise JobCancelled(f"Job {self.id} was canceled", self.id, self.status, self.snapshot_data)
            return self
        if self.status in ("error", "interrupted") and raise_on_error:
            raise JobError(self.error or f"Job {self.id} failed", self.id, self.status, self.snapshot_data)
        return self

    def cancel(self) -> "Job":
        self.snapshot_data = self.client.cancel_job(self.id)
        return self

    def download(self, dest: str | os.PathLike[str] | None = None) -> list[str]:
        paths = []
        for artifact in self.artifacts:
            if not artifact.url and not artifact.path:
                continue
            paths.append(artifact.download(dest))
        return paths

    def __repr__(self) -> str:
        return f"Job(id={self.id!r}, tool={self.tool!r}, status={self.status!r})"
