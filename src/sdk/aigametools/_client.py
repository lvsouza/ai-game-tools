"""Minimal HTTP client for the aigametools container API (stdlib only)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterator


class ApiError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def _base_url() -> str:
    return (
        os.environ.get("AIGAMETOOLS_API_URL")
        or os.environ.get("AIGAMETOOLS_INTERNAL_API_URL")
        or "http://127.0.0.1:7860"
    ).rstrip("/")


def _decode_error(body: bytes, status: int) -> ApiError:
    text = body.decode("utf-8", errors="replace").strip()
    message = text
    try:
        data = json.loads(text)
        if isinstance(data, dict) and data.get("error"):
            message = str(data["error"])
    except Exception:
        pass
    return ApiError(message or f"HTTP {status}", status)


def request_json(method: str, path: str, body: Any = None, timeout: float = 60.0) -> Any:
    url = _base_url() + path
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            if not raw.strip():
                return None
            return json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        error_body = b""
        try:
            error_body = exc.read()
        except Exception:
            pass
        raise _decode_error(error_body, exc.code) from None
    except urllib.error.URLError as exc:
        raise ApiError(f"could not reach the aigametools API at {_base_url()}: {exc.reason}") from None


def upload_file(path: str, tool: str | None = None, field: str | None = None, timeout: float = 120.0) -> dict[str, Any]:
    url_path = "/api/upload"
    params: dict[str, str] = {}
    if tool and field:
        params = {"tool": tool, "field": field}
    if params:
        url_path += "?" + urllib.parse.urlencode(params)
    url = _base_url() + url_path
    with open(path, "rb") as handle:
        data = handle.read()
    name = os.path.basename(path)
    headers = {
        "X-Filename": urllib.parse.quote(name),
        "Content-Type": "application/octet-stream",
    }
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            error_body = exc.read()
        except Exception:
            error_body = b""
        raise _decode_error(error_body, exc.code) from None
    except urllib.error.URLError as exc:
        raise ApiError(f"could not reach the aigametools API at {_base_url()}: {exc.reason}") from None


def stream_lines(path: str, timeout: float | None = None) -> Iterator[str]:
    url = _base_url() + path
    request = urllib.request.Request(url, headers={"Accept": "application/x-ndjson"})
    try:
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        try:
            error_body = exc.read()
        except Exception:
            error_body = b""
        raise _decode_error(error_body, exc.code) from None
    except urllib.error.URLError as exc:
        raise ApiError(f"could not reach the aigametools API at {_base_url()}: {exc.reason}") from None
    try:
        while True:
            raw = response.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").strip()
            if line:
                yield line
    finally:
        response.close()


def fetch_bytes(path: str, timeout: float = 120.0) -> bytes:
    url = path if path.startswith("http://") or path.startswith("https://") else _base_url() + path
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        try:
            error_body = exc.read()
        except Exception:
            error_body = b""
        raise _decode_error(error_body, exc.code) from None
    except urllib.error.URLError as exc:
        raise ApiError(f"could not download {url}: {exc.reason}") from None


def api_base_url() -> str:
    return _base_url()
