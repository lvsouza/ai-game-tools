"""QuickJS host bridge for the headless TreeGen runtime.

Loads the bundled JS host, invokes its RPC helpers synchronously for
discovery/validation and pumps the async export promises while receiving
output files chunk by chunk from JavaScript.
"""

from __future__ import annotations

import base64
import json
import os
import re
import time
from typing import Any


SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class HostError(RuntimeError):
    pass


class TreeGenHost:
    def __init__(self, host_path: str, *, memory_mb: int | None = None) -> None:
        try:
            import quickjs  # type: ignore
        except Exception as exc:  # pragma: no cover - runtime dependency
            raise HostError(
                "quickjs-ng is not installed in the treegen runtime. "
                "Reinstall it with: aigametools deps install treegen --parts runtime"
            ) from exc
        self._quickjs: Any = quickjs
        self._host_path = os.path.abspath(host_path)
        if not os.path.isfile(self._host_path):
            raise HostError(f"TreeGen host bundle not found: {self._host_path}")
        self._ctx: Any = quickjs.Context()
        limit_mb = memory_mb or int(os.environ.get("TREEGEN_MEMORY_MB") or 6144)
        if limit_mb > 0:
            self._ctx.set_memory_limit(limit_mb * 1024 * 1024)
        self._handles: dict[str, Any] = {}
        self._paths: dict[str, str] = {}
        self._job_dir: str | None = None
        ctx: Any = self._ctx
        ctx.add_callable("__tg_start", self._fs_start)
        ctx.add_callable("__tg_write", self._fs_write)
        with open(self._host_path, encoding="utf-8") as handle:
            bundle = handle.read()
        try:
            ctx.eval(bundle)
        except Exception as exc:
            raise HostError(f"Failed to evaluate TreeGen host bundle: {exc}") from exc

    # ------------------------------------------------------------- file sink
    def _safe_target(self, name: str) -> str:
        if self._job_dir is None:
            raise HostError("No job directory configured for file output")
        if not name or not SAFE_NAME.match(name) or name in (".", ".."):
            raise HostError(f"Unsafe output name: {name!r}")
        return os.path.join(self._job_dir, name)

    def _fs_start(self, name: str) -> None:
        self._close_handles()
        target = self._safe_target(str(name))
        os.makedirs(os.path.dirname(target), exist_ok=True)
        handle = open(target, "wb")
        self._handles[str(name)] = handle
        self._paths[str(name)] = target

    def _fs_write(self, name: str, chunk: str) -> None:
        handle = self._handles.get(str(name))
        if handle is None:
            raise HostError(f"Write before start for {name!r}")
        handle.write(base64.b64decode(chunk))

    def _close_handles(self) -> None:
        for handle in list(self._handles.values()):
            try:
                handle.close()
            except Exception:
                pass
        self._handles.clear()

    def cleanup_outputs(self) -> None:
        self._close_handles()
        for path in set(self._paths.values()):
            try:
                os.remove(path)
            except OSError:
                pass
        self._paths.clear()

    # ------------------------------------------------------------------ RPC
    def _eval_arg(self, payload: Any) -> str:
        return json.dumps(json.dumps(payload, ensure_ascii=False))

    def rpc(self, name: str, payload: Any = None) -> Any:
        code = f"__TreeGenRPC.{name}({self._eval_arg(payload)})"
        ctx: Any = self._ctx
        if ctx is None:
            raise HostError("TreeGen host is closed")
        raw = ctx.eval(code)
        try:
            reply = json.loads(raw)
        except Exception as exc:
            raise HostError(f"Invalid reply from TreeGen RPC {name}: {exc}") from exc
        if not isinstance(reply, dict) or not reply.get("ok"):
            raise HostError(str((reply or {}).get("error") or f"TreeGen RPC {name} failed"))
        return reply.get("result")

    # ------------------------------------------------------------------- run
    def run(self, spec: dict[str, Any], job_dir: str, *, timeout: float | None = None) -> dict[str, Any]:
        self._job_dir = os.path.abspath(job_dir)
        os.makedirs(self._job_dir, exist_ok=True)
        self._paths.clear()
        limit = timeout if timeout is not None else float(os.environ.get("TREEGEN_TIMEOUT") or 1800)
        started = time.monotonic()
        ctx = self._ctx
        if ctx is None:
            raise HostError("TreeGen host is closed")
        code = f"__TreeGenRPC.run({self._eval_arg(spec)})"
        try:
            ctx.eval(code)
            while not ctx.eval("!!globalThis.__tg_done"):
                ran = ctx.execute_pending_job()
                if not ran:
                    if ctx.eval("!!globalThis.__tg_done"):
                        break
                    raise HostError("TreeGen host stopped with pending work incomplete")
                if time.monotonic() - started > limit:
                    raise HostError(f"TreeGen timed out after {limit:.0f}s (set TREEGEN_TIMEOUT to extend)")
            done = json.loads(ctx.eval("JSON.stringify(globalThis.__tg_done)"))
        finally:
            self._close_handles()
        if not done.get("ok"):
            message = str(done.get("error") or "TreeGen export failed")
            raise HostError(message)
        result = done.get("result") or {}
        result["elapsed_seconds"] = round(time.monotonic() - started, 2)
        return result

    def close(self) -> None:
        self._close_handles()
        ctx = getattr(self, "_ctx", None)
        if ctx is not None:
            try:
                ctx.gc()
            except Exception:
                pass
            self._ctx = None


def build_data(host_path: str, out_dir: str, memory_mb: int | None = None) -> dict[str, Any]:
    """Generate catalog.json, schema.json and presets.json from the JS host."""
    os.makedirs(out_dir, exist_ok=True)
    host = TreeGenHost(host_path, memory_mb=memory_mb)
    try:
        catalog = host.rpc("catalog", {"scope": "all"})
        schema_data = host.rpc("schema", {})
        presets = host.rpc("presets", {})
    finally:
        host.close()
    files = {
        "catalog.json": catalog,
        "schema.json": schema_data,
        "presets.json": presets,
    }
    for name, data in files.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, separators=(",", ":"))
    return {
        "catalog": len(catalog) if isinstance(catalog, list) else 0,
        "presets": len(presets) if isinstance(presets, dict) else 0,
        "files": list(files),
    }
