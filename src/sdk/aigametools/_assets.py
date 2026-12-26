"""Asset history and global job helpers."""

from __future__ import annotations

import json
import os
import urllib.parse
from typing import Any, Iterator

from . import _client
from ._job import Artifact, Job


class Asset:
    """One published artifact from job history (with its owning job metadata)."""

    def __init__(self, artifact: dict[str, Any], job: dict[str, Any] | None = None):
        self._artifact = dict(artifact or {})
        self._job = dict(job or {})

    @property
    def job_id(self) -> str:
        return str(self._job.get("id") or self._artifact.get("job_id") or "")

    @property
    def name(self) -> str:
        return str(self._artifact.get("name") or "")

    @property
    def type(self) -> str:
        return str(self._artifact.get("type") or "file")

    @property
    def capabilities(self) -> list[str]:
        return list(self._artifact.get("capabilities") or [])

    @property
    def path(self) -> str:
        return str(self._artifact.get("path") or "")

    @property
    def url(self) -> str:
        return str(self._artifact.get("url") or "")

    @property
    def size(self) -> int:
        try:
            return int(self._artifact.get("size") or 0)
        except (TypeError, ValueError):
            return 0

    @property
    def primary(self) -> bool:
        return bool(self._artifact.get("primary"))

    @property
    def role(self) -> str:
        return str(self._artifact.get("role") or "")

    @property
    def title(self) -> str:
        return str(self._artifact.get("title") or self._job.get("title") or self.name)

    @property
    def created(self) -> str:
        return str(self._job.get("created") or "")

    @property
    def tool(self) -> str:
        return str(self._job.get("tool") or "")

    @property
    def values(self) -> dict[str, Any]:
        return dict(self._job.get("values") or {})

    @property
    def raw(self) -> dict[str, Any]:
        return dict(self._artifact)

    @property
    def artifact(self) -> Artifact:
        return Artifact(self._artifact, self.job_id)

    @property
    def job(self) -> dict[str, Any]:
        return dict(self._job)

    def read_bytes(self) -> bytes:
        return self.artifact.read_bytes()

    def download(self, dest: str | os.PathLike[str] | None = None) -> str:
        """Write the file inside the container (script environment)."""
        return self.artifact.download(dest)

    def download_to_host(self, dest: str | os.PathLike[str] | None = None, name: str | None = None) -> dict[str, Any]:
        """Ask the CLI to download this asset to the host after the run."""
        from . import _downloads
        return _downloads.download(self, dest=dest, name=name)

    def inspect(self) -> dict[str, Any]:
        response = _client.request_json("POST", "/api/assets/inspect", {"path": self.path})
        return dict((response or {}).get("analysis") or {})

    def __repr__(self) -> str:
        return f"Asset(job_id={self.job_id!r}, name={self.name!r}, type={self.type!r}, capabilities={self.capabilities!r})"


def list_assets(
    limit: int = 20,
    offset: int = 0,
    filter: str | None = None,  # noqa: A002
    type: str | None = None,  # noqa: A002
    tool: str | None = None,
    capability: str | None = None,
    search: str | None = None,
    favorites_only: bool = False,
    pipeline_id: str | None = None,
    has_artifacts: bool = True,
) -> list[Asset]:
    """List assets from persisted job history (newest jobs first)."""
    params: dict[str, Any] = {
        "limit": max(1, min(100, int(limit))),
        "offset": max(0, int(offset)),
        "has_artifacts": "1" if has_artifacts else "0",
        "all_artifacts": "1",
    }
    filter_name = type or filter or ""
    if filter_name:
        params["filter"] = filter_name
        params["type"] = filter_name
    if tool:
        params["tool"] = tool
    if capability:
        params["capability"] = capability
    if search:
        params["q"] = search
    if favorites_only:
        params["favorites"] = "1"
    if pipeline_id:
        params["pipeline_id"] = pipeline_id
    data = _client.request_json("GET", "/api/assets?" + urllib.parse.urlencode(params))
    assets: list[Asset] = []
    for job in (data or {}).get("jobs") or []:
        if not isinstance(job, dict):
            continue
        for artifact in job.get("artifacts") or []:
            if not isinstance(artifact, dict) or artifact.get("internal"):
                continue
            if filter_name and artifact.get("type") != filter_name:
                continue
            if capability and capability not in (artifact.get("capabilities") or []):
                continue
            assets.append(Asset(artifact, job))
    return assets


def search(query: str, **kwargs: Any) -> list[Asset]:
    return list_assets(search=query, **kwargs)


def latest(**kwargs: Any) -> Asset | None:
    kwargs.setdefault("limit", 1)
    assets = list_assets(**kwargs)
    return assets[0] if assets else None


def iter_all(limit: int = 100, **kwargs: Any) -> Iterator[Asset]:
    offset = 0
    while True:
        batch = list_assets(limit=limit, offset=offset, **kwargs)
        if not batch:
            break
        for asset in batch:
            yield asset
        if len(batch) < limit:
            break
        offset += limit


def get_asset(job_id: str, name: str | None = None) -> Asset | None:
    data = _client.request_json("GET", f"/api/jobs/{job_id}")
    if not isinstance(data, dict):
        return None
    artifacts = [
        artifact for artifact in (data.get("artifacts") or [])
        if isinstance(artifact, dict) and not artifact.get("internal")
    ]
    if not artifacts:
        return None
    if name:
        chosen = next((a for a in artifacts if a.get("name") == name), None)
        if chosen is None:
            raise ValueError(f"Artifact not found in job {job_id}: {name}")
    else:
        chosen = next((a for a in artifacts if a.get("primary")), artifacts[0])
    return Asset(chosen, data)


class _JobClient:
    def get_job(self, job_id: str) -> dict[str, Any]:
        return _client.request_json("GET", f"/api/jobs/{job_id}")

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        return _client.request_json("POST", f"/api/jobs/{job_id}/cancel", {})


def list_jobs(limit: int = 20, offset: int = 0, terminal: bool = False) -> list[Job]:
    params: dict[str, Any] = {"limit": max(1, int(limit)), "offset": max(0, int(offset))}
    if terminal:
        params["terminal"] = "1"
    data = _client.request_json("GET", "/api/jobs?" + urllib.parse.urlencode(params))
    jobs = []
    for item in (data or {}).get("jobs") or []:
        if isinstance(item, dict):
            job = Job(_JobClient(), item, tool=item.get("tool"))
            jobs.append(job)
    return jobs


def get_job(job_id: str) -> Job:
    data = _client.request_json("GET", f"/api/jobs/{job_id}")
    return Job(_JobClient(), data or {}, tool=(data or {}).get("tool"))


def cancel_job(job_id: str) -> Job:
    data = _client.request_json("POST", f"/api/jobs/{job_id}/cancel", {})
    return Job(_JobClient(), data or {}, tool=(data or {}).get("tool"))


def delete_job(job_id: str, delete_files: bool = True) -> Any:
    suffix = "?delete_files=1" if delete_files else "?delete_files=0"
    return _client.request_json("DELETE", f"/api/jobs/{job_id}{suffix}")


__all__ = [
    "Asset", "list_assets", "search", "latest", "iter_all", "get_asset",
    "list_jobs", "get_job", "cancel_job", "delete_job",
]
