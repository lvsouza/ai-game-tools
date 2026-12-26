"""Execution of user Python scripts inside the container.

Python scripts are uploaded as a small custom archive, unpacked into an
isolated project directory under the workspace and executed by a dedicated
worker thread.  This lane is intentionally separate from the serialized
generation worker: the script can create jobs/steps on the regular queue and
wait for them, while the script process itself is restricted (CPU affinity,
nice, memory/time limits, no GPU) and only one script run is active at a time.
"""

from __future__ import annotations

import base64
import codecs
import hashlib
import json
import mimetypes
import os
import queue
import re
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import traceback
import uuid
from typing import Any

try:
    import resource
except Exception:  # pragma: no cover - non-POSIX
    resource = None  # type: ignore[assignment]


TERMINAL = {"done", "error", "canceled", "interrupted"}
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
UNSTABLE_SUFFIXES = (".tmp", ".part", ".partial", ".incomplete", ".crdownload")
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_FILES = 10000
MAX_CHUNK_LOG_BYTES = 8 * 1024 * 1024


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _safe_name(name: str, default: str = "file") -> str:
    base = os.path.basename(str(name or "").replace("\\", "/"))
    cleaned = SAFE_NAME_RE.sub("-", base).strip("-.")
    return cleaned or default


def _is_within(base: str, target: str) -> bool:
    try:
        return os.path.commonpath([os.path.abspath(base), os.path.abspath(target)]) == os.path.abspath(base)
    except ValueError:
        return False


def _python_version_key() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


class ScriptManager:
    def __init__(self, manager: Any) -> None:
        self.manager = manager
        self.data_dir = os.path.abspath(manager.data_dir)
        self.workspace_dir = os.path.abspath(manager.workspace_dir)
        self.uploads_dir = os.path.abspath(manager.uploads_dir)
        self.outputs_dir = os.path.abspath(manager.outputs_dir)
        self.scripts_meta_dir = os.path.join(self.data_dir, "scripts")
        self.runs_dir = os.path.join(self.workspace_dir, ".aigametools", "runs")
        self.python_root = os.path.join(self.data_dir, "python")
        self.sdk_dir = self._find_sdk_dir()
        for path in (self.scripts_meta_dir, self.runs_dir, self.python_root):
            os.makedirs(path, exist_ok=True)
        self.lock = threading.RLock()
        self.condition = threading.Condition(self.lock)
        self.runs: dict[str, dict[str, Any]] = {}
        self.order: list[str] = []
        self.steps: dict[str, dict[str, Any]] = {}
        self.step_order: list[str] = []
        self.current_step_id: str | None = None
        self.current_step_proc: subprocess.Popen[bytes] | None = None
        self.work: queue.Queue[str | None] = queue.Queue()
        self.current_id: str | None = None
        self.current_proc: subprocess.Popen[bytes] | None = None
        self._stop = threading.Event()
        self._load_history()
        self._load_steps()
        self.worker = threading.Thread(target=self._worker, name="aigametools-scripts", daemon=True)
        self.worker.start()

    # ------------------------------------------------------------------ setup
    def _find_sdk_dir(self) -> str:
        candidates = [
            os.environ.get("AIGAMETOOLS_SDK_DIR", ""),
            os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "sdk")),
            "/opt/aigametools/sdk",
        ]
        for candidate in candidates:
            if candidate and os.path.isdir(os.path.join(candidate, "aigametools")):
                return os.path.abspath(candidate)
        return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "sdk"))

    def _base_python(self) -> str:
        return (
            os.environ.get("AIGAMETOOLS_SCRIPT_PYTHON")
            or os.environ.get("AIGAMETOOLS_UI_PYTHON")
            or sys.executable
        )

    # ---------------------------------------------------------------- history
    def _meta_path(self, run_id: str) -> str:
        return os.path.join(self.scripts_meta_dir, run_id, "meta.json")

    def _run_dir(self, run_id: str) -> str:
        return os.path.join(self.runs_dir, run_id)

    def _load_history(self) -> None:
        if not os.path.isdir(self.scripts_meta_dir):
            return
        for name in sorted(os.listdir(self.scripts_meta_dir)):
            meta_path = self._meta_path(name)
            if not os.path.isfile(meta_path):
                continue
            try:
                with open(meta_path, encoding="utf-8") as handle:
                    meta = json.load(handle)
            except Exception:
                continue
            if not isinstance(meta, dict) or not meta.get("id"):
                continue
            meta.setdefault("status", "done")
            meta.setdefault("artifacts", [])
            meta.setdefault("downloads", [])
            meta.setdefault("chunks", [])
            meta.setdefault("chunk_seq", 0)
            meta.setdefault("project_dir", os.path.join(self._run_dir(meta["id"]), "project"))
            meta.setdefault("published_sources", {})
            if meta.get("status") in ("queued", "running"):
                meta["status"] = "interrupted"
                meta["finished"] = meta.get("finished") or _now()
                meta["updated"] = meta["finished"]
                meta["error"] = meta.get("error") or "server restarted while the script was running"
                try:
                    self._save_meta_locked(meta)
                except Exception:
                    pass
            self.runs[meta["id"]] = meta
            self.order.append(meta["id"])

    def _save_meta_locked(self, run: dict[str, Any]) -> None:
        meta = {
            key: value
            for key, value in run.items()
            if key not in ("chunks", "lock", "condition", "log_files")
        }
        directory = os.path.dirname(self._meta_path(run["id"]))
        os.makedirs(directory, exist_ok=True)
        tmp = self._meta_path(run["id"]) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(meta, handle, indent=1, ensure_ascii=False)
        os.replace(tmp, self._meta_path(run["id"]))

    def _log_path(self, run_id: str, stream: str) -> str:
        directory = os.path.join(self.scripts_meta_dir, run_id)
        os.makedirs(directory, exist_ok=True)
        return os.path.join(directory, f"{stream}.log")

    # --------------------------------------------------------------- create
    @staticmethod
    def _unpack_archive(data: bytes, project_dir: str) -> None:
        os.makedirs(project_dir, exist_ok=True)
        offset = 0
        total = len(data)
        count = 0
        written = 0
        while offset < total:
            if offset + 4 > total:
                raise ValueError("Invalid project archive: truncated path length")
            path_len = int.from_bytes(data[offset : offset + 4], "big")
            offset += 4
            if path_len <= 0 or path_len > 4096 or offset + path_len > total:
                raise ValueError("Invalid project archive: bad path length")
            raw_path = data[offset : offset + path_len]
            offset += path_len
            try:
                rel = raw_path.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValueError("Invalid project archive: path is not UTF-8") from exc
            rel = rel.replace("\\", "/")
            parts = [part for part in rel.split("/") if part not in ("", ".")]
            if not parts or any(part == ".." for part in parts) or rel.startswith("/"):
                raise ValueError(f"Invalid project archive path: {rel!r}")
            if offset + 8 > total:
                raise ValueError("Invalid project archive: truncated data length")
            data_len = int.from_bytes(data[offset : offset + 8], "big")
            offset += 8
            if data_len < 0 or offset + data_len > total:
                raise ValueError("Invalid project archive: truncated data")
            count += 1
            written += data_len
            if count > MAX_ARCHIVE_FILES or written > MAX_ARCHIVE_BYTES:
                raise ValueError("Project archive is too large")
            target = os.path.join(project_dir, *parts)
            if not _is_within(project_dir, target):
                raise ValueError(f"Project archive path escapes the project: {rel!r}")
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with open(target, "wb") as handle:
                handle.write(data[offset : offset + data_len])
            offset += data_len
            # Preserve executable bit for scripts when present in the tar-like archive.
            # The CLI archive has no permission metadata; files stay non-executable by default.
        if count == 0:
            raise ValueError("Project archive is empty")

    def create_run(self, meta: dict[str, Any], archive: bytes) -> dict[str, Any]:
        if not isinstance(meta, dict):
            raise ValueError("Invalid script metadata")
        if not isinstance(archive, (bytes, bytearray)) or not archive:
            raise ValueError("Project archive is empty")
        if len(archive) > MAX_ARCHIVE_BYTES:
            raise ValueError("Project archive is too large")
        script = str(meta.get("script") or "").strip().replace("\\", "/")
        if not script or script.startswith("/") or ".." in script.split("/"):
            raise ValueError("Invalid script path")
        run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        run_dir = self._run_dir(run_id)
        project_dir = os.path.join(run_dir, "project")
        self._unpack_archive(bytes(archive), project_dir)
        script_path = os.path.join(project_dir, *script.split("/"))
        if not _is_within(project_dir, script_path) or not os.path.isfile(script_path):
            raise ValueError("Script file not found in project archive")
        args = meta.get("args") or []
        if not isinstance(args, list):
            raise ValueError("Invalid script arguments")
        args = [str(item) for item in args]
        with_packages = meta.get("with") or meta.get("with_packages") or []
        if isinstance(with_packages, str):
            with_packages = [with_packages]
        if not isinstance(with_packages, list):
            raise ValueError("Invalid package list")
        with_packages = [str(item) for item in with_packages if str(item).strip()]
        requirements = meta.get("requirements")
        if requirements is not None:
            requirements = str(requirements)
            req_path = os.path.join(project_dir, *requirements.replace("\\", "/").split("/"))
            if not _is_within(project_dir, req_path):
                raise ValueError("Invalid requirements path")
        try:
            timeout = float(meta.get("timeout") or 0)
        except (TypeError, ValueError):
            raise ValueError("Invalid timeout")
        try:
            memory_mb = int(meta.get("memory_mb") or 0)
        except (TypeError, ValueError):
            raise ValueError("Invalid memory limit")
        try:
            cpu = int(meta.get("cpu") or 1)
        except (TypeError, ValueError):
            raise ValueError("Invalid cpu limit")
        cpu = max(1, min(64, cpu))
        quiet = bool(meta.get("quiet"))
        offline = bool(meta.get("offline"))
        no_install = bool(meta.get("no_install"))
        now = _now()
        run: dict[str, Any] = {
            "id": run_id,
            "script": script,
            "args": args,
            "name": str(meta.get("name") or os.path.basename(script)),
            "status": "queued",
            "created": now,
            "updated": now,
            "started": None,
            "finished": None,
            "exit_code": None,
            "error": None,
            "project_dir": project_dir,
            "run_dir": run_dir,
            "pipeline_id": run_id,
            "artifacts": [],
            "published_sources": {},
            "downloads": [],
            "chunks": [],
            "chunk_seq": 0,
            "chunk_bytes": 0,
            "cancel_requested": False,
            "timed_out": False,
            "quiet": quiet,
            "requirements": requirements,
            "with_packages": with_packages,
            "offline": offline,
            "no_install": no_install,
            "timeout": timeout,
            "memory_mb": memory_mb,
            "cpu": cpu,
            "python_path": None,
            "sdk_dir": self.sdk_dir,
            "log_files": {},
        }
        os.makedirs(run_dir, exist_ok=True)
        os.makedirs(os.path.join(project_dir, "outputs"), exist_ok=True)
        os.makedirs(os.path.join(run_dir, "home"), exist_ok=True)
        os.makedirs(os.path.join(run_dir, "tmp"), exist_ok=True)
        with self.lock:
            self.runs[run_id] = run
            self.order.append(run_id)
            self._save_meta_locked(run)
            self.condition.notify_all()
        self.work.put(run_id)
        return self.snapshot(run_id) or {}

    # --------------------------------------------------------------- snapshot
    def _public_artifact(self, artifact: dict[str, Any]) -> dict[str, Any]:
        keys = (
            "name", "type", "size", "mime", "url", "path", "primary",
            "internal", "title", "title_source", "role", "capabilities",
            "source", "script_run_id",
        )
        return {key: artifact.get(key) for key in keys if key in artifact}

    def _public_artifacts(self, run: dict[str, Any]) -> list[dict[str, Any]]:
        return [self._public_artifact(a) for a in run.get("artifacts") or [] if isinstance(a, dict)]

    def snapshot(self, run_id: str) -> dict[str, Any] | None:
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                return None
            snapshot = {
                "id": run["id"],
                "script": run.get("script"),
                "args": list(run.get("args") or []),
                "name": run.get("name"),
                "status": run.get("status", "queued"),
                "created": run.get("created"),
                "updated": run.get("updated"),
                "started": run.get("started"),
                "finished": run.get("finished"),
                "exit_code": run.get("exit_code"),
                "error": run.get("error"),
                "pipeline_id": run.get("pipeline_id"),
                "project_dir": run.get("project_dir"),
                "workspace": self.workspace_dir,
                "outputs_dir": self.outputs_dir,
                "artifacts": self._public_artifacts(run),
                "downloads": self._public_downloads(run),
                "quiet": bool(run.get("quiet")),
                "cpu": run.get("cpu"),
                "memory_mb": run.get("memory_mb"),
                "timeout": run.get("timeout"),
                "log_version": run.get("chunk_seq", 0),
            }
        jobs_method = getattr(self.manager, "jobs_for_pipeline", None)
        if callable(jobs_method):
            try:
                snapshot["jobs"] = jobs_method(run_id)
            except Exception:
                snapshot["jobs"] = []
        return snapshot

    def list_runs(self, limit: int | None = None, offset: int = 0) -> dict[str, Any]:
        with self.lock:
            order = list(reversed(self.order))
            total = len(order)
            if limit is not None:
                order = order[offset : offset + max(0, limit)]
            runs = [self.snapshot(run_id) for run_id in order]
        return {"scripts": [item for item in runs if item], "total": total}

    def get_run_internal(self, run_id: str) -> dict[str, Any]:
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                raise ValueError("Script run not found")
            return run

    def artifact_file(self, run_id: str, name: str) -> str | None:
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                return None
            for artifact in run.get("artifacts") or []:
                if isinstance(artifact, dict) and artifact.get("name") == name:
                    path = artifact.get("path")
                    if path and os.path.isfile(str(path)):
                        return str(path)
        return None

    def chunks_since(self, run_id: str, since: int) -> tuple[list[dict[str, Any]], bool, dict[str, Any] | None]:
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                return [], True, None
            chunks = [c for c in run.get("chunks") or [] if int(c.get("n", 0)) >= since]
            terminal = run.get("status") in TERMINAL
            done = None
            if terminal:
                done = {
                    "type": "done",
                    "id": run_id,
                    "status": run.get("status"),
                    "exit_code": run.get("exit_code"),
                    "error": run.get("error"),
                    "artifacts": self._public_artifacts(run),
                    "downloads": self._public_downloads(run),
                }
            return chunks, terminal, done

    # --------------------------------------------------------------- chunks
    def _append_chunk(self, run: dict[str, Any], stream: str, data: bytes) -> None:
        if not data:
            return
        encoded = base64.b64encode(data).decode("ascii")
        with self.lock:
            seq = int(run.get("chunk_seq", 0))
            run["chunk_seq"] = seq + 1
            run["chunks"].append({"n": seq, "stream": stream, "data": encoded, "size": len(data)})
            run["chunk_bytes"] = int(run.get("chunk_bytes", 0)) + len(data)
            chunks = run["chunks"]
            while run["chunk_bytes"] > MAX_CHUNK_LOG_BYTES and len(chunks) > 1:
                removed = chunks.pop(0)
                run["chunk_bytes"] -= int(removed.get("size", 0))
            run["updated"] = _now()
            self.condition.notify_all()
        try:
            with open(self._log_path(run["id"], stream), "ab") as handle:
                handle.write(data)
        except Exception:
            pass

    def _emit_text(self, run: dict[str, Any], stream: str, text: str) -> None:
        self._append_chunk(run, stream, text.encode("utf-8", errors="replace"))

    # --------------------------------------------------------------- env
    def _requirements_for(self, run: dict[str, Any]) -> list[str]:
        project_dir = str(run["project_dir"])
        packages: list[str] = []
        req_rel = run.get("requirements")
        candidates: list[str] = []
        if req_rel:
            candidates.append(os.path.join(project_dir, *str(req_rel).replace("\\", "/").split("/")))
        else:
            candidates.append(os.path.join(project_dir, "requirements.txt"))
        for path in candidates:
            if path and os.path.isfile(path) and _is_within(project_dir, path):
                try:
                    with open(path, encoding="utf-8") as handle:
                        for line in handle:
                            line = line.split("#", 1)[0].strip()
                            if line and not line.startswith("-"):
                                packages.append(line)
                except OSError:
                    pass
                break
        packages.extend(str(item) for item in (run.get("with_packages") or []))
        # Preserve order, drop duplicates.
        return list(dict.fromkeys(packages))

    def _env_dir_for(self, run: dict[str, Any], requirements: list[str]) -> str:
        key = hashlib.sha256(
            ("\n".join(requirements) + "\n" + _python_version_key()).encode("utf-8")
        ).hexdigest()[:24]
        return os.path.join(self.python_root, "venvs", key)

    def _run_setup_cmd(self, run: dict[str, Any], cmd: list[str], env: dict[str, str], cwd: str) -> int:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        threads = []
        for stream_name, pipe in (("stdout", proc.stdout), ("stderr", proc.stderr)):
            if pipe is None:
                continue
            t = threading.Thread(
                target=self._pump_pipe,
                args=(run, stream_name, pipe, False),
                daemon=True,
            )
            t.start()
            threads.append(t)
        rc = proc.wait()
        for t in threads:
            t.join(timeout=5)
        return rc

    def _base_env(self, run: dict[str, Any], python_path: str, include_gpu: bool = False) -> dict[str, str]:
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        env["AIGAMETOOLS_API_URL"] = getattr(self.manager, "api_url", "") or "http://127.0.0.1:7860"
        env["AIGAMETOOLS_RUN_ID"] = run["id"]
        env["AIGAMETOOLS_PROJECT_DIR"] = run["project_dir"]
        env["AIGAMETOOLS_WORKSPACE"] = self.workspace_dir
        env["AIGAMETOOLS_DATA_DIR"] = self.data_dir
        env["AIGAMETOOLS_OUTPUTS_DIR"] = self.outputs_dir
        env["AIGAMETOOLS_SDK_DIR"] = self.sdk_dir
        env["AIGAMETOOLS_TOOLS_JSON"] = os.path.join(self.manager.lib_dir, "tools.json")
        env["AIGAMETOOLS_HELP_DIR"] = os.path.join(self.manager.lib_dir, "help")
        env["AIGAMETOOLS_QUIET"] = "1" if run.get("quiet") else "0"
        env["HOME"] = os.path.join(run["run_dir"], "home")
        env["TMPDIR"] = os.path.join(run["run_dir"], "tmp")
        project_dir = run["project_dir"]
        pythonpath = [self.sdk_dir, project_dir]
        if env.get("PYTHONPATH"):
            pythonpath.append(env["PYTHONPATH"])
        env["PYTHONPATH"] = os.pathsep.join(pythonpath)
        if not include_gpu:
            for key in ("CUDA_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES", "ROCR_VISIBLE_DEVICES"):
                env[key] = ""
        venv_bin = os.path.dirname(os.path.abspath(python_path)) if python_path else ""
        path_parts = [part for part in env.get("PATH", "").split(os.pathsep) if part]
        if venv_bin and venv_bin not in path_parts:
            env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
        return env

    def ensure_environment(self, run: dict[str, Any]) -> str:
        requirements = self._requirements_for(run)
        base_python = self._base_python()
        python_path = base_python
        if requirements:
            env_dir = self._env_dir_for(run, requirements)
            venv_python = os.path.join(env_dir, "bin", "python")
            if not os.path.isfile(venv_python):
                if run.get("no_install"):
                    raise RuntimeError(
                        "The project requires packages but --no-install was requested and the environment is not cached"
                    )
                self._emit_text(run, "stderr", f"[aigametools] creating script environment: {', '.join(requirements)}\n")
                os.makedirs(os.path.dirname(env_dir), exist_ok=True)
                env = os.environ.copy()
                env["PYTHONUNBUFFERED"] = "1"
                rc = self._run_setup_cmd(
                    run, [base_python, "-m", "venv", env_dir], env, str(run["project_dir"])
                )
                if rc != 0 or not os.path.isfile(venv_python):
                    raise RuntimeError("failed to create the script virtual environment")
                pip_cmd = [
                    venv_python, "-m", "pip", "install",
                    "--disable-pip-version-check", "--no-cache-dir",
                ]
                if run.get("offline"):
                    pip_cmd.append("--no-index")
                pip_cmd.extend(requirements)
                rc = self._run_setup_cmd(run, pip_cmd, env, str(run["project_dir"]))
                if rc != 0:
                    raise RuntimeError("failed to install project requirements")
            python_path = venv_python
        run["python_path"] = python_path
        return python_path

    def step_environment(self, run_id: str) -> dict[str, Any]:
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                raise ValueError("Script run not found")
            if run.get("status") not in ("running", "queued"):
                raise ValueError("Script run is not active")
            python_path = run.get("python_path")
            if not python_path:
                python_path = self._base_python()
            project_dir = run["project_dir"]
            env = self._base_env(run, python_path, include_gpu=False)
        return {
            "python": python_path,
            "project_dir": project_dir,
            "sdk_dir": self.sdk_dir,
            "env": env,
            "run_id": run_id,
        }

    def step_runtime_env(self, run_id: str, tool: str) -> dict[str, str]:
        info = self.step_environment(run_id)
        if tool == "meshtools":
            env = self.manager.runtime.env_for("meshtools")
            info_env = info["env"]
            for key in (
                "AIGAMETOOLS_API_URL", "AIGAMETOOLS_RUN_ID", "AIGAMETOOLS_PROJECT_DIR",
                "AIGAMETOOLS_WORKSPACE", "AIGAMETOOLS_DATA_DIR", "AIGAMETOOLS_OUTPUTS_DIR",
                "AIGAMETOOLS_SDK_DIR", "AIGAMETOOLS_TOOLS_JSON", "AIGAMETOOLS_HELP_DIR",
                "PYTHONPATH", "HOME", "TMPDIR",
            ):
                env[key] = info_env.get(key, env.get(key, ""))
            return env
        return info["env"]

    # --------------------------------------------------------------- runner
    def _pump_pipe(self, run: dict[str, Any], stream_name: str, pipe: Any, record: bool = True) -> None:
        try:
            fd = pipe.fileno() if hasattr(pipe, "fileno") else pipe
            while True:
                try:
                    data = os.read(fd, 4096)
                except OSError:
                    break
                if not data:
                    break
                self._append_chunk(run, stream_name, data)
        finally:
            try:
                if hasattr(pipe, "close"):
                    pipe.close()
            except Exception:
                pass

    def _kill_process_group(self, proc: subprocess.Popen[bytes] | None, force: bool = False) -> None:
        if proc is None or proc.poll() is not None:
            return
        try:
            sig = signal.SIGKILL if force else signal.SIGTERM
            if hasattr(os, "killpg"):
                os.killpg(os.getpgid(proc.pid), sig)
            else:  # pragma: no cover
                proc.kill() if force else proc.terminate()
        except Exception:
            try:
                proc.kill() if force else proc.terminate()
            except Exception:
                pass

    def _terminate_with_grace(self, proc: subprocess.Popen[bytes]) -> None:
        self._kill_process_group(proc, force=False)
        def force() -> None:
            time.sleep(3.0)
            if proc.poll() is None:
                self._kill_process_group(proc, force=True)
        threading.Thread(target=force, daemon=True).start()

    @staticmethod
    def _launcher_code(timeout: float, memory_mb: int, cpu: int) -> str:
        # Executed by the child Python before it replaces itself with the script.
        # Doing the limits here avoids preexec_fn in a multithreaded server.
        return (
            "import os, sys\n"
            "try:\n"
            "    import resource\n"
            f"    if {memory_mb} > 0:\n"
            f"        resource.setrlimit(resource.RLIMIT_AS, ({memory_mb} * 1024 * 1024, {memory_mb} * 1024 * 1024))\n"
            f"    if {timeout} > 0:\n"
            f"        secs = int({timeout} + 60) * max(1, {cpu})\n"
            "        resource.setrlimit(resource.RLIMIT_CPU, (secs, secs + 5))\n"
            "except Exception:\n"
            "    pass\n"
            "try:\n"
            "    os.nice(10)\n"
            "except Exception:\n"
            "    pass\n"
            "try:\n"
            f"    if {cpu} > 0:\n"
            "        avail = sorted(os.sched_getaffinity(0))\n"
            f"        if len(avail) > {cpu}:\n"
            f"            os.sched_setaffinity(0, set(avail[:{cpu}]))\n"
            "except Exception:\n"
            "    pass\n"
            "os.execv(sys.argv[1], sys.argv[1:])\n"
        )

    def _run_process_for_script(self, run: dict[str, Any], python_path: str, env: dict[str, str]) -> int:
        project_dir = str(run["project_dir"])
        script = str(run["script"])
        args = [str(item) for item in run.get("args") or []]
        timeout = float(run.get("timeout") or 0)
        memory_mb = int(run.get("memory_mb") or 0)
        cpu = int(run.get("cpu") or 1)
        if os.name == "posix":
            launcher = self._launcher_code(timeout, memory_mb, cpu)
            # python -c CODE PYTHON -u script args...
            cmd = [python_path, "-c", launcher, python_path, "-u", script, *args]
        else:  # pragma: no cover - Windows host server not shipped
            cmd = [python_path, "-u", script, *args]
        with self.lock:
            if run.get("cancel_requested"):
                run["status"] = "canceled"
                return 130
        proc = subprocess.Popen(
            cmd,
            cwd=project_dir,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        with self.lock:
            self.current_proc = proc
            run["pid"] = proc.pid
            run["started"] = run.get("started") or _now()
            run["status"] = "running"
            run["updated"] = _now()
            self._save_meta_locked(run)
            self.condition.notify_all()
        threads: list[threading.Thread] = []
        for stream_name, pipe in (("stdout", proc.stdout), ("stderr", proc.stderr)):
            if pipe is None:
                continue
            t = threading.Thread(
                target=self._pump_pipe,
                args=(run, stream_name, pipe, True),
                daemon=True,
            )
            t.start()
            threads.append(t)
        timer: threading.Timer | None = None
        if timeout > 0:
            def on_timeout() -> None:
                with self.lock:
                    if proc.poll() is None and not run.get("cancel_requested"):
                        run["timed_out"] = True
                        self._emit_text(run, "stderr", f"\n[aigametools] script timed out after {timeout:g}s\n")
                self._terminate_with_grace(proc)
            timer = threading.Timer(timeout, on_timeout)
            timer.daemon = True
            timer.start()
        rc = 1
        try:
            rc = proc.wait()
        finally:
            if timer is not None:
                timer.cancel()
            for t in threads:
                t.join(timeout=5)
            with self.lock:
                self.current_proc = None
                run["returncode"] = rc
        return int(rc)

    def _worker(self) -> None:
        while not self._stop.is_set():
            run_id = self.work.get()
            if run_id is None:
                return
            try:
                run = self.runs.get(run_id)
                if run is None:
                    continue
                with self.lock:
                    if run.get("status") != "queued":
                        continue
                    if run.get("cancel_requested"):
                        run["status"] = "canceled"
                        run["finished"] = _now()
                        run["updated"] = run["finished"]
                        run["exit_code"] = 130
                        run["error"] = "canceled"
                        self._save_meta_locked(run)
                        self.condition.notify_all()
                        continue
                    self.current_id = run_id
                    run["started"] = _now()
                    run["updated"] = run["started"]
                    run["status"] = "running"
                    self._save_meta_locked(run)
                    self.condition.notify_all()
                self._execute(run)
            except Exception as exc:  # pragma: no cover - defensive
                traceback.print_exc()
                try:
                    with self.lock:
                        run = self.runs.get(run_id)
                        if run is not None:
                            run["status"] = "error"
                            run["error"] = f"internal script runner error: {exc}"
                            run["finished"] = _now()
                            run["updated"] = run["finished"]
                            self._save_meta_locked(run)
                            self.condition.notify_all()
                except Exception:
                    pass
            finally:
                with self.lock:
                    self.current_id = None
                self.work.task_done()

    def _execute(self, run: dict[str, Any]) -> None:
        run_id = run["id"]
        for stream_name in ("stdout", "stderr"):
            try:
                with open(self._log_path(run_id, stream_name), "wb"):
                    pass
            except Exception:
                pass
        rc = 1
        error: str | None = None
        timed_out = False
        canceled = False
        try:
            python_path = self.ensure_environment(run)
            env = self._base_env(run, python_path, include_gpu=False)
            rc = self._run_process_for_script(run, python_path, env)
            timed_out = bool(run.get("timed_out"))
            canceled = bool(run.get("cancel_requested"))
            if timed_out:
                error = f"script timed out after {run.get('timeout')}s"
                rc = 124
            elif canceled:
                error = "canceled"
                rc = 130
        except Exception as exc:
            error = str(exc)
            rc = 1
            self._emit_text(run, "stderr", f"[aigametools] {error}\n")
        # Publish direct outputs only when the script did not fail.
        if error is None and rc == 0:
            try:
                self._publish_outputs_dir(run)
            except Exception as exc:
                error = f"failed to publish script outputs: {exc}"
                rc = 1
                self._emit_text(run, "stderr", f"[aigametools] {error}\n")
        with self.lock:
            run["exit_code"] = rc
            if run.get("cancel_requested") or canceled:
                run["status"] = "canceled"
                run["error"] = "canceled"
                if run.get("exit_code") in (None, 0):
                    run["exit_code"] = 130
            elif error is not None or rc != 0:
                run["status"] = "error"
                run["error"] = error or f"process exited with code {rc}"
            else:
                run["status"] = "done"
                run["error"] = None
            run["finished"] = _now()
            run["updated"] = run["finished"]
            self._save_meta_locked(run)
            self.condition.notify_all()

    # --------------------------------------------------------------- steps
    def _step_meta_path(self, run_id: str, step_id: str) -> str:
        return os.path.join(self.scripts_meta_dir, run_id, "steps", f"{step_id}.json")

    def _step_dir(self, run_id: str, step_id: str) -> str:
        return os.path.join(self.scripts_meta_dir, run_id, "steps", step_id)

    def _save_step_locked(self, step: dict[str, Any]) -> None:
        data = {
            key: value
            for key, value in step.items()
            if key not in ("log", "lock", "condition")
        }
        path = self._step_meta_path(step["run_id"], step["id"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1, ensure_ascii=False)
        os.replace(tmp, path)

    def _load_steps(self) -> None:
        if not os.path.isdir(self.scripts_meta_dir):
            return
        for run_name in sorted(os.listdir(self.scripts_meta_dir)):
            steps_dir = os.path.join(self.scripts_meta_dir, run_name, "steps")
            if not os.path.isdir(steps_dir):
                continue
            for name in sorted(os.listdir(steps_dir)):
                if not name.endswith(".json"):
                    continue
                path = os.path.join(steps_dir, name)
                try:
                    with open(path, encoding="utf-8") as handle:
                        step = json.load(handle)
                except Exception:
                    continue
                if not isinstance(step, dict) or not step.get("id"):
                    continue
                step.setdefault("log", [])
                step.setdefault("log_version", 0)
                step.setdefault("artifacts", [])
                step.setdefault("status", "done")
                if step.get("status") in ("queued", "running"):
                    step["status"] = "interrupted"
                    step["finished"] = step.get("finished") or _now()
                    step["updated"] = step["finished"]
                    step["error"] = step.get("error") or "server restarted while the step was running"
                    try:
                        self._save_step_locked(step)
                    except Exception:
                        pass
                self.steps[step["id"]] = step
                self.step_order.append(step["id"])

    @staticmethod
    def _step_public_artifact(artifact: dict[str, Any]) -> dict[str, Any]:
        keys = (
            "name", "type", "size", "mime", "url", "path", "primary",
            "internal", "title", "title_source", "role", "capabilities",
        )
        return {key: artifact.get(key) for key in keys if key in artifact}

    def _step_artifacts(self, step: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            self._step_public_artifact(item)
            for item in (step.get("artifacts") or [])
            if isinstance(item, dict)
        ]

    def step_snapshot(self, run_id: str, step_id: str) -> dict[str, Any] | None:
        with self.lock:
            step = self.steps.get(step_id)
            if not step or step.get("run_id") != run_id:
                return None
            return {
                "id": step["id"],
                "tool": step.get("tool", f"script.{step.get('kind', 'python')}"),
                "label": step.get("label"),
                "title": step.get("title"),
                "kind": "step",
                "origin": "script",
                "stage": "step",
                "pipeline_id": step.get("run_id"),
                "parent_job_id": step.get("run_id"),
                "status": step.get("status", "queued"),
                "created": step.get("created"),
                "updated": step.get("updated"),
                "started": step.get("started"),
                "finished": step.get("finished"),
                "queue_position": 0,
                "progress": step.get("progress"),
                "returncode": step.get("returncode"),
                "error": step.get("error"),
                "values": dict(step.get("values") or {}),
                "advanced": "",
                "command": list(step.get("command") or []),
                "output": "",
                "workspace": self.workspace_dir,
                "outputs_dir": self.outputs_dir,
                "artifacts": self._step_artifacts(step),
                "variations": [],
                "variation_count": 0,
                "ardy_editor": False,
                "log_version": step.get("log_version", 0),
            }

    def list_steps(self, run_id: str) -> list[dict[str, Any]]:
        with self.lock:
            return [
                self.step_snapshot(run_id, step_id) or {}
                for step_id in self.step_order
                if self.steps.get(step_id, {}).get("run_id") == run_id
            ]

    def _step_path(self, base: str, value: Any, label: str) -> str:
        raw = str(value or "").strip()
        if not raw:
            raise ValueError(f"Missing step {label}")
        path = raw if os.path.isabs(raw) else os.path.join(base, raw)
        path = os.path.abspath(path)
        if not _is_within(base, path):
            raise ValueError(f"Step {label} is outside the script project: {raw}")
        return path

    def create_step(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Invalid step payload")
        kind = str(payload.get("kind") or "python").strip().lower()
        if kind not in ("python", "ffmpeg", "blender"):
            raise ValueError(f"Unsupported step kind: {kind}")
        info = self.step_environment(run_id)
        project_dir = str(info["project_dir"])
        args = payload.get("args") or []
        if not isinstance(args, list):
            raise ValueError("Step args must be a list")
        args = [str(item) for item in args]
        raw_outputs = payload.get("outputs") or []
        if isinstance(raw_outputs, str):
            raw_outputs = [raw_outputs]
        if not isinstance(raw_outputs, list):
            raise ValueError("Step outputs must be a list")
        outputs = [self._step_path(project_dir, item, "output") for item in raw_outputs]
        for output in outputs:
            os.makedirs(os.path.dirname(output), exist_ok=True)
        step_cfg: dict[str, Any] = {"kind": kind, "args": args, "outputs": outputs}
        if kind in ("python", "blender"):
            script_value = payload.get("script")
            code = str(payload.get("code") or "")
            if script_value:
                script_path = self._step_path(project_dir, script_value, "script")
                if not os.path.isfile(script_path):
                    raise ValueError(f"Step script not found: {script_value}")
                step_cfg["script"] = script_path
            elif kind == "python" and code:
                step_cfg["code"] = code
            else:
                raise ValueError(
                    f"Step {kind} requires a script file" + (" or code" if kind == "python" else "")
                )
        else:
            if not args:
                raise ValueError("ffmpeg step requires args")
        step_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        step_dir = self._step_dir(run_id, step_id)
        os.makedirs(step_dir, exist_ok=True)
        if step_cfg.get("code"):
            inline_path = os.path.join(step_dir, "step.py")
            with open(inline_path, "w", encoding="utf-8") as handle:
                handle.write(step_cfg["code"])
            step_cfg["inline_path"] = inline_path
        label = str(payload.get("title") or f"Script {kind}")
        now = _now()
        step: dict[str, Any] = {
            "id": step_id,
            "run_id": run_id,
            "tool": f"script.{kind}",
            "label": label,
            "title": label,
            "kind": "step",
            "stage": "step",
            "origin": "script",
            "pipeline_id": run_id,
            "parent_job_id": run_id,
            "status": "queued",
            "created": now,
            "updated": now,
            "started": None,
            "finished": None,
            "returncode": None,
            "error": None,
            "values": {"kind": kind, "args": args, "outputs": raw_outputs},
            "step": step_cfg,
            "command": [],
            "log": [],
            "log_version": 0,
            "artifacts": [],
            "cancel_requested": False,
            "progress": None,
        }
        with self.lock:
            self.steps[step_id] = step
            self.step_order.append(step_id)
            self._save_step_locked(step)
            self.condition.notify_all()
        self.manager.enqueue_step(step_id)
        return self.step_snapshot(run_id, step_id) or {}

    def _step_blender_binary(self) -> str:
        payload = self.manager.runtime.payload("meshtools")
        for candidate in (
            os.path.join(payload, "blender", "blender"),
            os.path.join(payload, "blender", "blender-bin"),
            os.path.join(payload, "..", "blender", "blender"),
        ):
            if os.access(candidate, os.X_OK):
                return os.path.abspath(candidate)
        return ""

    def _append_step_log(self, step: dict[str, Any], stream_name: str, text: str) -> None:
        if not text:
            return
        with self.lock:
            n = int(step.get("log_version", 0))
            entry = {"n": n, "stream": stream_name, "text": text}
            step.setdefault("log", []).append(entry)
            if len(step["log"]) > 6000:
                del step["log"][:-6000]
            step["log_version"] = n + 1
            step["updated"] = _now()
            self.condition.notify_all()

    def _pump_step_stream(self, step: dict[str, Any], stream_name: str, pipe: Any) -> None:
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        pending = ""
        try:
            fd = pipe.fileno()
            while True:
                try:
                    data = os.read(fd, 4096)
                except OSError:
                    break
                if not data:
                    break
                pending += decoder.decode(data)
                parts = re.split(r"[\r\n]", pending)
                pending = parts.pop()
                for part in parts:
                    if part:
                        self._append_step_log(step, stream_name, part)
            pending += decoder.decode(b"", final=True)
            if pending:
                self._append_step_log(step, stream_name, pending)
        finally:
            try:
                pipe.close()
            except Exception:
                pass

    @staticmethod
    def _step_artifact_type(analysis: dict[str, Any], path: str) -> str:
        kind = str(analysis.get("kind") or "")
        if kind in ("image", "audio", "model"):
            return kind
        ext = os.path.splitext(path)[1].lower()
        if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".tif", ".tiff"}:
            return "image"
        if ext in {".wav", ".wav32", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a"}:
            return "audio"
        if ext in {".glb", ".gltf", ".obj", ".ply", ".fbx"}:
            return "model"
        return "file"

    def _collect_step_artifacts(self, step: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
        artifacts: list[dict[str, Any]] = []
        errors: list[str] = []
        outputs = list((step.get("step") or {}).get("outputs") or [])
        for index, raw_path in enumerate(outputs):
            source = os.path.abspath(str(raw_path))
            if not os.path.isfile(source):
                errors.append(f"declared step output not found: {raw_path}")
                continue
            analysis = self.manager._inspect_file(source)
            artifact_type = self._step_artifact_type(analysis, source)
            artifacts.append(
                {
                    "name": os.path.basename(source),
                    "path": source,
                    "type": artifact_type,
                    "size": os.path.getsize(source),
                    "mime": mimetypes.guess_type(source)[0] or "application/octet-stream",
                    "url": "",
                    "primary": index == 0,
                    "internal": False,
                    "role": artifact_type if artifact_type != "file" else "file",
                    "capabilities": list(analysis.get("capabilities") or []),
                }
            )
        return artifacts, errors

    def run_step(self, step_id: str) -> None:
        with self.lock:
            step = self.steps.get(step_id)
            if not step or step.get("status") != "queued":
                return
            if step.get("cancel_requested"):
                step["status"] = "canceled"
                step["exit_code"] = 130
                step["error"] = "Canceled"
                step["finished"] = _now()
                step["updated"] = step["finished"]
                self._save_step_locked(step)
                self.condition.notify_all()
                return
            step["status"] = "running"
            step["started"] = _now()
            step["updated"] = step["started"]
            self.current_step_id = step_id
            self._save_step_locked(step)
            self.condition.notify_all()
        run_id = str(step["run_id"])
        cfg = step.get("step") or {}
        kind = str(cfg.get("kind") or "python")
        rc = 1
        err: str | None = None
        artifacts: list[dict[str, Any]] = []
        output_errors: list[str] = []
        cmd: list[str] = []
        env: dict[str, str] = {}
        cwd: str | None = None
        try:
            if kind == "blender":
                info = self.step_environment(run_id)
                env = self.step_runtime_env(run_id, "meshtools")
                project_dir = str(info["project_dir"])
                blender = self._step_blender_binary()
                if not blender:
                    raise RuntimeError("meshtools runtime is not installed (Blender is required)")
                cmd = [
                    blender,
                    "--background",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "--python",
                    str(cfg.get("script") or ""),
                    "--",
                    *[str(a) for a in cfg.get("args") or []],
                ]
                cwd = project_dir
            elif kind == "ffmpeg":
                info = self.step_environment(run_id)
                env = info["env"]
                project_dir = str(info["project_dir"])
                cmd = ["ffmpeg", *[str(a) for a in cfg.get("args") or []]]
                cwd = project_dir
            else:
                info = self.step_environment(run_id)
                env = info["env"]
                project_dir = str(info["project_dir"])
                script = str(cfg.get("inline_path") or cfg.get("script") or "")
                cmd = [str(info["python"]), "-u", script, *[str(a) for a in cfg.get("args") or []]]
                cwd = project_dir
        except Exception as exc:
            err = str(exc)
        with self.lock:
            step["command"] = cmd
        if cmd and err is None and not step.get("cancel_requested"):
            proc: subprocess.Popen[bytes] | None = None
            try:
                with self.manager._queue_lock():
                    proc = subprocess.Popen(
                        cmd,
                        cwd=cwd,
                        env=env,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        start_new_session=True,
                    )
                    with self.lock:
                        step["pid"] = proc.pid
                        self.current_step_proc = proc
                        step["updated"] = _now()
                        self._save_step_locked(step)
                        self.condition.notify_all()
                    threads: list[threading.Thread] = []
                    for stream_name, pipe in (("stdout", proc.stdout), ("stderr", proc.stderr)):
                        if pipe is None:
                            continue
                        t = threading.Thread(
                            target=self._pump_step_stream,
                            args=(step, stream_name, pipe),
                            daemon=True,
                        )
                        t.start()
                        threads.append(t)
                    rc = proc.wait()
                    for t in threads:
                        t.join(timeout=5)
            except FileNotFoundError as exc:
                err = f"command not found: {exc}"
            except Exception as exc:
                err = f"failed to run step: {exc}"
            finally:
                with self.lock:
                    self.current_step_proc = None
                    step["returncode"] = rc
        if rc == 0 and err is None and not step.get("cancel_requested"):
            try:
                artifacts, output_errors = self._collect_step_artifacts(step)
            except Exception as exc:
                output_errors = [f"failed to inspect step outputs: {exc}"]
        with self.lock:
            step["returncode"] = rc
            if step.get("cancel_requested"):
                step["status"] = "canceled"
                step["error"] = "Canceled"
                if rc in (None, 0):
                    rc = 130
            elif err:
                step["status"] = "error"
                step["error"] = err
            elif output_errors:
                step["status"] = "error"
                step["error"] = "; ".join(output_errors)
            elif rc == 0:
                step["status"] = "done"
                step["error"] = None
            else:
                step["status"] = "error"
                step["error"] = f"process exited with code {rc}"
            step["artifacts"] = artifacts
            step["exit_code"] = rc
            step["finished"] = _now()
            step["updated"] = step["finished"]
            self.current_step_id = None
            self._save_step_locked(step)
            self.condition.notify_all()

    def cancel_step(self, run_id: str, step_id: str) -> dict[str, Any] | None:
        proc = None
        with self.lock:
            step = self.steps.get(step_id)
            if not step or step.get("run_id") != run_id:
                return None
            if step.get("status") in TERMINAL:
                return self.step_snapshot(run_id, step_id)
            step["cancel_requested"] = True
            step["updated"] = _now()
            if step.get("status") == "queued":
                step["status"] = "canceled"
                step["exit_code"] = 130
                step["error"] = "Canceled"
                step["finished"] = step["updated"]
                self._save_step_locked(step)
                self.condition.notify_all()
            elif step.get("status") == "running":
                proc = self.current_step_proc if self.current_step_id == step_id else None
                self._save_step_locked(step)
        if proc is not None:
            self._terminate_with_grace(proc)
        return self.step_snapshot(run_id, step_id)

    def cancel_steps_for_run(self, run_id: str) -> None:
        proc = None
        with self.lock:
            for step in self.steps.values():
                if step.get("run_id") != run_id:
                    continue
                if step.get("status") == "queued":
                    step["cancel_requested"] = True
                    step["status"] = "canceled"
                    step["exit_code"] = 130
                    step["error"] = "Canceled"
                    step["finished"] = _now()
                    step["updated"] = step["finished"]
                    self._save_step_locked(step)
                elif step.get("status") == "running":
                    step["cancel_requested"] = True
                    if self.current_step_id == step.get("id"):
                        proc = self.current_step_proc
                    self._save_step_locked(step)
            self.condition.notify_all()
        if proc is not None:
            self._terminate_with_grace(proc)

    # ------------------------------------------------------------ downloads
    @staticmethod
    def _public_download(download: dict[str, Any]) -> dict[str, Any]:
        keys = ("id", "dest", "name", "size", "url", "source", "created")
        return {key: download.get(key) for key in keys if key in download}

    def _public_downloads(self, run: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            self._public_download(item)
            for item in (run.get("downloads") or [])
            if isinstance(item, dict)
        ]

    def list_downloads(self, run_id: str) -> list[dict[str, Any]]:
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                raise ValueError("Script run not found")
            return self._public_downloads(run)

    def register_download(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Invalid download payload")
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                raise ValueError("Script run not found")
            project_dir = str(run["project_dir"])
        source = payload.get("source") if isinstance(payload.get("source"), dict) else payload
        if not isinstance(source, dict):
            raise ValueError("Invalid download source")
        source_path: str | None = None
        source_info: dict[str, Any] = {}
        if source.get("job_id"):
            job_id = str(source.get("job_id"))
            job = self.manager.jobs.get(job_id)
            if not job:
                raise ValueError(f"Job not found: {job_id}")
            artifacts = [a for a in (job.get("artifacts") or []) if isinstance(a, dict)]
            artifact_name = str(source.get("artifact") or source.get("name") or "")
            artifact = None
            if artifact_name:
                artifact = next((a for a in artifacts if str(a.get("name")) == artifact_name), None)
            if artifact is None:
                artifact = next((a for a in artifacts if a.get("primary")), artifacts[0] if artifacts else None)
            if artifact is None or not artifact.get("path"):
                raise ValueError(f"Job {job_id} has no downloadable artifact")
            source_path = os.path.abspath(str(artifact["path"]))
            source_info = {"job_id": job_id, "artifact": str(artifact.get("name") or "")}
        elif source.get("run_id"):
            other_id = str(source.get("run_id"))
            with self.lock:
                other = self.runs.get(other_id)
                artifacts = list(other.get("artifacts") or []) if other else []
            if other is None:
                raise ValueError(f"Script run not found: {other_id}")
            artifact_name = str(source.get("artifact") or source.get("name") or "")
            artifact = next((a for a in artifacts if isinstance(a, dict) and str(a.get("name")) == artifact_name), None)
            if artifact is None:
                artifact = next((a for a in artifacts if isinstance(a, dict) and a.get("primary")), artifacts[0] if artifacts else None)
            if artifact is None or not artifact.get("path"):
                raise ValueError(f"Script run {other_id} has no matching artifact")
            source_path = os.path.abspath(str(artifact["path"]))
            source_info = {"run_id": other_id, "artifact": str(artifact.get("name") or "")}
        elif source.get("path"):
            raw = str(source.get("path"))
            path = raw if os.path.isabs(raw) else os.path.join(project_dir, raw)
            path = os.path.abspath(path)
            if not _is_within(project_dir, path):
                raise ValueError("Download source is outside the script project")
            source_path = path
            source_info = {"path": os.path.relpath(path, project_dir).replace(os.sep, "/")}
        else:
            raise ValueError("Download source must reference a job artifact, run artifact or project file")
        if not os.path.isfile(source_path):
            raise ValueError("Download source file not found")
        allowed_roots = [self.manager.jobs_dir, self.manager.outputs_dir, self.runs_dir]
        if not any(_is_within(root, source_path) for root in allowed_roots):
            raise ValueError("Download source is outside allowed folders")
        default_name = os.path.basename(source_path) or "artifact.bin"
        name = _safe_name(str(payload.get("name") or default_name), "artifact.bin")
        raw_dest = payload.get("dest")
        if raw_dest is None or str(raw_dest).strip() == "":
            dest = name
        else:
            dest = str(raw_dest).strip().replace("\\", "/")
            if dest.startswith("/") or (len(dest) > 1 and dest[1] == ":"):
                raise ValueError("Download destination must be relative")
            parts = [part for part in dest.split("/") if part not in ("", ".")]
            if any(part == ".." for part in parts):
                raise ValueError("Download destination cannot contain '..'")
            if not parts:
                dest = name
            elif str(raw_dest).strip().endswith("/"):
                dest = "/".join(parts + [name])
            else:
                dest = "/".join(parts)
        now = _now()
        download_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        record = {
            "id": download_id,
            "dest": dest,
            "name": os.path.basename(dest),
            "size": os.path.getsize(source_path),
            "url": f"/api/scripts/{run_id}/downloads/{download_id}/file",
            "source": source_info,
            "source_path": source_path,
            "created": now,
        }
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                raise ValueError("Script run not found")
            run.setdefault("downloads", []).append(record)
            run["updated"] = now
            self._save_meta_locked(run)
            self.condition.notify_all()
        return self._public_download(record)

    def download_file_path(self, run_id: str, download_id: str) -> str | None:
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                return None
            for item in run.get("downloads") or []:
                if isinstance(item, dict) and item.get("id") == download_id:
                    path = item.get("source_path")
                    if path and os.path.isfile(str(path)):
                        return str(path)
        return None

    # ------------------------------------------------------------ artifacts
    def _type_from_analysis(self, analysis: dict[str, Any], path: str) -> str:
        kind = str(analysis.get("kind") or "")
        if kind in ("image", "audio", "model"):
            return kind
        ext = os.path.splitext(path)[1].lower()
        if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".tif", ".tiff"}:
            return "image"
        if ext in {".wav", ".wav32", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a"}:
            return "audio"
        if ext in {".glb", ".gltf", ".obj", ".ply", ".fbx"}:
            return "model"
        return "file"

    def publish_artifact(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Invalid artifact payload")
        raw_path = str(payload.get("path") or "").strip()
        if not raw_path:
            raise ValueError("Artifact path is required")
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                raise ValueError("Script run not found")
            project_dir = str(run["project_dir"])
            run_dir = str(run["run_dir"])
            if not os.path.isabs(raw_path):
                raw_path = os.path.join(project_dir, raw_path)
            source = os.path.abspath(raw_path)
            if not os.path.isfile(source):
                raise ValueError(f"Artifact file not found: {raw_path}")
            if not (_is_within(project_dir, source) or _is_within(run_dir, source)):
                raise ValueError("Artifact path is outside the script run directory")
            existing = (run.get("published_sources") or {}).get(source)
            if existing:
                for artifact in run.get("artifacts") or []:
                    if artifact.get("name") == existing:
                        return self._public_artifact(artifact)
            explicit_type = str(payload.get("type") or "").strip().lower()
            if explicit_type and explicit_type not in ("image", "audio", "model", "file"):
                raise ValueError(f"Invalid artifact type: {explicit_type}")
            requested_name = str(payload.get("name") or os.path.basename(source))
            if not os.path.splitext(requested_name)[1]:
                requested_name += os.path.splitext(source)[1]
            requested_name = _safe_name(requested_name)
            title = str(payload.get("title") or "").strip() or None
        analysis = self.manager._inspect_file(source)
        detected_type = self._type_from_analysis(analysis, source)
        artifact_type = explicit_type or detected_type
        if artifact_type in ("image", "audio", "model") and analysis.get("valid"):
            if analysis.get("kind") != artifact_type:
                # Keep the existing kind if it is valid but the extension says otherwise.
                artifact_type = detected_type if detected_type in ("image", "audio", "model") else artifact_type
        if explicit_type in ("image", "audio", "model"):
            if not analysis.get("valid") or analysis.get("kind") != explicit_type:
                raise ValueError(
                    f"Invalid {explicit_type} artifact: {analysis.get('error') or 'content does not match type'}"
                )
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                raise ValueError("Script run not found")
            target = self.manager._unique_output_path(requested_name)
            shutil.copy2(source, target)
            final_name = os.path.basename(target)
            analysis = self.manager._inspect_file(target)
            artifact_type = explicit_type or self._type_from_analysis(analysis, target)
            if explicit_type in ("image", "audio", "model") and (
                not analysis.get("valid") or analysis.get("kind") != explicit_type
            ):
                try:
                    os.unlink(target)
                except OSError:
                    pass
                raise ValueError(
                    f"Invalid {explicit_type} artifact: {analysis.get('error') or 'content does not match type'}"
                )
            artifacts = run.setdefault("artifacts", [])
            is_primary = not any(bool(item.get("primary")) for item in artifacts if isinstance(item, dict))
            artifact = {
                "name": final_name,
                "path": os.path.abspath(target),
                "type": artifact_type,
                "size": os.path.getsize(target),
                "mime": mimetypes.guess_type(target)[0] or "application/octet-stream",
                "url": f"/api/scripts/{run_id}/files/{final_name}",
                "primary": is_primary,
                "internal": False,
                "role": artifact_type if artifact_type != "file" else "file",
                "capabilities": list(analysis.get("capabilities") or []),
                "source": "script",
                "script_run_id": run_id,
            }
            if title:
                artifact["title"] = title
            artifacts.append(artifact)
            artifacts.sort(key=lambda item: (not bool(item.get("primary")), str(item.get("name") or "")))
            run.setdefault("published_sources", {})[source] = final_name
            run["updated"] = _now()
            self._save_meta_locked(run)
            self.condition.notify_all()
            return self._public_artifact(artifact)

    def _publish_outputs_dir(self, run: dict[str, Any]) -> None:
        project_dir = str(run["project_dir"])
        outputs_dir = os.path.join(project_dir, "outputs")
        if not os.path.isdir(outputs_dir):
            return
        sources: list[str] = []
        for root, dirs, names in os.walk(outputs_dir):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for name in sorted(names):
                if name.startswith("."):
                    continue
                path = os.path.join(root, name)
                if os.path.isfile(path) and not os.path.islink(path) and not name.lower().endswith(UNSTABLE_SUFFIXES):
                    sources.append(path)
        for source in sources:
            if source in (run.get("published_sources") or {}):
                continue
            rel = os.path.relpath(source, outputs_dir)
            try:
                self.publish_artifact(run["id"], {"path": source, "name": rel.replace(os.sep, "_")})
            except Exception as exc:
                self._emit_text(run, "stderr", f"[aigametools] could not publish {rel}: {exc}\n")

    # ---------------------------------------------------------- control
    def cancel_run(self, run_id: str) -> dict[str, Any] | None:
        proc = None
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                return None
            if run.get("status") in TERMINAL:
                return self.snapshot(run_id)
            run["cancel_requested"] = True
            run["updated"] = _now()
            if run.get("status") == "queued":
                run["status"] = "canceled"
                run["exit_code"] = 130
                run["error"] = "canceled"
                run["finished"] = run["updated"]
                self._save_meta_locked(run)
                self.condition.notify_all()
            elif run.get("status") == "running":
                proc = self.current_proc if self.current_id == run_id else None
                self._save_meta_locked(run)
        if proc is not None:
            self._terminate_with_grace(proc)
        self.cancel_steps_for_run(run_id)
        # Cascade to real tool jobs created by this run.
        jobs_method = getattr(self.manager, "pipeline_job_ids", None)
        if callable(jobs_method):
            try:
                for job_id in list(jobs_method(run_id)):
                    try:
                        self.manager.cancel(job_id)
                    except Exception:
                        pass
            except Exception:
                pass
        return self.snapshot(run_id)

    def delete_run(self, run_id: str, delete_files: bool = True) -> bool:
        with self.lock:
            run = self.runs.get(run_id)
            if not run:
                return False
            if run.get("status") in ("queued", "running"):
                raise ValueError("Cannot remove a running script run; cancel it first")
            artifacts = list(run.get("artifacts") or [])
            meta_dir = os.path.join(self.scripts_meta_dir, run_id)
            run_dir = str(run.get("run_dir") or self._run_dir(run_id))
            self.runs.pop(run_id, None)
            self.order = [item for item in self.order if item != run_id]
            removed_steps = [
                step_id for step_id, step in self.steps.items()
                if step.get("run_id") == run_id
            ]
            for step_id in removed_steps:
                self.steps.pop(step_id, None)
            self.step_order = [item for item in self.step_order if item not in removed_steps]
        if delete_files:
            for artifact in artifacts:
                path = artifact.get("path") if isinstance(artifact, dict) else None
                if path:
                    path = os.path.abspath(str(path))
                    if os.path.isfile(path) and _is_within(self.outputs_dir, path):
                        try:
                            os.unlink(path)
                        except OSError:
                            pass
            for directory in (meta_dir, run_dir):
                if os.path.isdir(directory):
                    shutil.rmtree(directory, ignore_errors=True)
        else:
            if os.path.isdir(meta_dir):
                shutil.rmtree(meta_dir, ignore_errors=True)
        return True

    def stop(self) -> None:
        self._stop.set()
        proc = self.current_proc
        if proc is not None:
            self._terminate_with_grace(proc)
        step_proc = self.current_step_proc
        if step_proc is not None:
            self._terminate_with_grace(step_proc)
        try:
            self.work.put(None)
        except Exception:
            pass
