#!/usr/bin/env python3
"""Unified aigametools web UI backend.

Standard-library only. Jobs are serialized through a single worker so no two
tools (and therefore no two models) run at the same time.
"""

from __future__ import annotations

import argparse
import calendar
import contextlib
import fcntl
import fnmatch
import glob
import json
import mimetypes
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MAX_UPLOAD = 512 * 1024 * 1024
MAX_LOG_LINES = 6000
MAX_JSON_BODY = 1 * 1024 * 1024
TERMINAL_STATES = {"done", "error", "canceled", "interrupted"}
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
WEB_STATIC_EXTS = {
    ".html", ".js", ".mjs", ".css", ".map", ".json", ".txt",
    ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico",
    ".woff", ".woff2", ".ttf", ".otf", ".wasm",
    ".glb", ".gltf", ".bin",
}

FRONTEND_MISSING_HTML = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>AIGameTools</title>
<style>
body{background:#090b10;color:#e6e9f2;font-family:system-ui,sans-serif;display:grid;
place-items:center;min-height:100vh;margin:0}
main{max-width:520px;padding:32px;background:#121722;border:1px solid #232a38;
border-radius:16px;line-height:1.6}
code{background:#1b2230;padding:2px 8px;border-radius:6px;color:#a5b4fc}
h1{margin-top:0}
</style></head><body><main>
<h1>Frontend não compilado</h1>
<p>O servidor está funcionando, mas o build do frontend ainda não foi gerado.
Compile a interface com:</p>
<p><code>npm ci &amp;&amp; npm run build</code> (dentro de <code>src/ui/web/</code>)</p>
<p>Depois recarregue esta página.</p>
</main></body></html>
"""


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def safe_name(name: str) -> str:
    name = os.path.basename(name or "file")
    name = SAFE_NAME_RE.sub("-", name).strip("-")
    return name or "file"


def is_within(base: str, target: str) -> bool:
    try:
        base_real = os.path.realpath(base)
        target_real = os.path.realpath(target)
        return os.path.commonpath([base_real, target_real]) == base_real
    except Exception:
        return False


def file_size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


WORKSPACE_DIR_NAME = ".aigametools"


def flatten_rel(rel: str) -> str:
    relative = rel.replace("\\", "/")
    parts = [part for part in relative.split("/") if part not in ("", ".", "..")]
    flat = "-".join(parts)
    return SAFE_NAME_RE.sub("-", flat).strip("-") or "file"


def prepare_workspace(path: str | None) -> tuple[str, str, str]:
    workspace = os.path.abspath(os.path.expanduser(path or os.getcwd()))
    if not os.path.isdir(workspace):
        raise ValueError(f"workspace não existe ou não é um diretório: {workspace}")
    if not os.access(workspace, os.W_OK | os.X_OK):
        raise ValueError(f"workspace sem permissão de escrita: {workspace}")
    base = os.path.join(workspace, WORKSPACE_DIR_NAME)
    uploads = os.path.join(base, "uploads")
    outputs = os.path.join(base, "outputs")
    try:
        os.makedirs(uploads, exist_ok=True)
        os.makedirs(outputs, exist_ok=True)
        gitignore = os.path.join(base, ".gitignore")
        if not os.path.exists(gitignore):
            with open(gitignore, "w", encoding="utf-8") as handle:
                handle.write("*\n")
        probe = os.path.join(base, f".write-probe-{uuid.uuid4().hex}")
        with open(probe, "wb") as handle:
            handle.write(b"")
        os.unlink(probe)
    except OSError as exc:
        raise ValueError(f"não foi possível preparar {base}: {exc}") from exc
    return workspace, uploads, outputs


def load_tools(ui_dir: str) -> dict[str, Any]:
    path = os.path.join(ui_dir, "tools.json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class JobManager:
    def __init__(
        self,
        data_dir: str,
        ui_dir: str,
        cli_path: str | None = None,
        mock: bool = False,
        workspace_dir: str | None = None,
    ) -> None:
        self.data_dir = os.path.abspath(data_dir)
        self.ui_dir = os.path.abspath(ui_dir)
        self.cli_path = cli_path or os.path.abspath(os.path.join(self.ui_dir, "..", "cli", "aigametools"))
        self.mock = mock
        self.mode = os.environ.get("AIGAMETOOLS_MODE", "")
        self.fetch_on_job = (
            os.environ.get("AIGAMETOOLS_FETCH_ON_JOB", "1" if self.mode == "container" else "0") == "1"
        )
        self.mock_tool = os.path.join(self.ui_dir, "mock_tool.py")
        self.config = load_tools(self.ui_dir)
        self.tools: dict[str, dict[str, Any]] = self.config.get("tools", {})
        self.workspace_dir, self.uploads_dir, self.outputs_dir = prepare_workspace(
            workspace_dir or os.environ.get("AIGAMETOOLS_WORKSPACE")
        )
        self.presets_dir = os.path.join(
            self.workspace_dir, WORKSPACE_DIR_NAME, "presets", "bonemap"
        )

        self.jobs_dir = os.path.join(self.data_dir, "jobs")
        self.cache_dir = os.path.join(self.data_dir, "cache")
        self.ui_state_path = os.path.join(self.data_dir, "ui-state.json")
        for directory in (self.jobs_dir, self.cache_dir, self.presets_dir):
            os.makedirs(directory, exist_ok=True)
        self.ui_state = self._load_ui_state()

        self.lock = threading.RLock()
        self.jobs: dict[str, dict[str, Any]] = {}
        self.order: list[str] = []
        self.work: queue.Queue[str | None] = queue.Queue()
        self.current_id: str | None = None
        self.current_proc: subprocess.Popen[str] | None = None
        self._adopted: set[str] = set()
        self._load_history()
        self._load_history_new()
        self._write_heartbeat()
        self.worker = threading.Thread(target=self._worker, name="aigametools-worker", daemon=True)
        self.worker.start()
        self.heartbeat = threading.Thread(target=self._heartbeat_loop, name="aigametools-heartbeat", daemon=True)
        self.heartbeat.start()

    def _seed_tools(self) -> list[str]:
        tools: list[str] = []
        for tool_id, tool in self.tools.items():
            for field in tool.get("fields", []):
                name = str(field.get("name") or "")
                if name == "seed" or name.endswith("_seed"):
                    tools.append(tool_id)
                    break
        return tools

    def _default_ui_state(self) -> dict[str, Any]:
        return {
            "sidebars": {"config": True, "assets": True},
            "random_seed": {tool_id: True for tool_id in self._seed_tools()},
            "viewer": {"auto_rotate": True, "wireframe": False, "skeleton": False},
        }

    def _load_ui_state(self) -> dict[str, Any]:
        state = self._default_ui_state()
        try:
            with open(self.ui_state_path, encoding="utf-8") as handle:
                loaded = json.load(handle)
        except Exception:
            loaded = {}
        if isinstance(loaded, dict):
            sidebars = loaded.get("sidebars")
            if isinstance(sidebars, dict):
                for key in ("config", "assets"):
                    if isinstance(sidebars.get(key), bool):
                        state["sidebars"][key] = sidebars[key]
            random_seed = loaded.get("random_seed")
            if isinstance(random_seed, dict):
                for tool_id in self._seed_tools():
                    if isinstance(random_seed.get(tool_id), bool):
                        state["random_seed"][tool_id] = random_seed[tool_id]
            viewer = loaded.get("viewer")
            if isinstance(viewer, dict):
                for key in ("auto_rotate", "wireframe", "skeleton"):
                    if isinstance(viewer.get(key), bool):
                        state["viewer"][key] = viewer[key]
        return state

    def _save_ui_state(self) -> None:
        path = self.ui_state_path
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self.ui_state, handle, indent=1, ensure_ascii=False)
        os.replace(tmp, path)

    def ui_state_snapshot(self) -> dict[str, Any]:
        with self.lock:
            return json.loads(json.dumps(self.ui_state))

    def update_ui_state(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            sidebars = payload.get("sidebars")
            if isinstance(sidebars, dict):
                for key in ("config", "assets"):
                    if isinstance(sidebars.get(key), bool):
                        self.ui_state["sidebars"][key] = sidebars[key]
            random_seed = payload.get("random_seed")
            if isinstance(random_seed, dict):
                known = set(self._seed_tools())
                for tool_id, value in random_seed.items():
                    if tool_id in known and isinstance(value, bool):
                        self.ui_state["random_seed"][tool_id] = value
            viewer = payload.get("viewer")
            if isinstance(viewer, dict):
                for key in ("auto_rotate", "wireframe", "skeleton"):
                    if isinstance(viewer.get(key), bool):
                        self.ui_state["viewer"][key] = viewer[key]
            self._save_ui_state()
            return json.loads(json.dumps(self.ui_state))

    def _heartbeat_loop(self) -> None:
        # independente do polling do browser (abas em segundo plano podem ser
        # congeladas) — a CLI usa o heartbeat para decidir submit vs local;
        # o mesmo tick adota jobs criados pela CLI
        while True:
            time.sleep(2.0)
            self._write_heartbeat()
            try:
                with self.lock:
                    self._load_history_new()
            except Exception:
                traceback.print_exc()

    # -------------------------------------------------------------- heartbeat
    def _write_heartbeat(self) -> None:
        """Marca que um server com fila está vivo neste data_dir.

        A CLI consulta este arquivo (fresco < 15s) para decidir entre
        *submit* na fila compartilhada e execução local.
        """
        try:
            path = os.path.join(self.data_dir, "server.json")
            tmp = path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump({"pid": os.getpid(), "time": now_iso()}, handle)
            os.replace(tmp, path)
        except OSError:
            pass

    # ------------------------------------------------------------------ jobs
    def _normalize_meta(self, meta: Any, meta_path: str) -> dict[str, Any] | None:
        if not isinstance(meta, dict) or not meta.get("id"):
            return None
        if meta.get("status") == "running":
            # processo morto junto com o server; não há como retomar
            meta["status"] = "interrupted"
            meta["updated"] = now_iso()
        elif meta.get("status") == "queued" and meta.get("origin") != "cli":
            meta["status"] = "interrupted"
            meta["updated"] = now_iso()
        # queued de CLI continua adotável (command/env estão no meta)
        meta.setdefault("log", [])
        meta.setdefault("log_version", 0)
        meta.setdefault("log_start", 0)
        meta.setdefault("artifacts", [])
        meta.setdefault("cancel_requested", False)
        meta.setdefault("command", [])
        meta.setdefault("origin", "ui")
        job_dir = meta.get("job_dir") or os.path.dirname(meta_path)
        meta["job_dir"] = job_dir
        for artifact in meta["artifacts"]:
            if not isinstance(artifact, dict):
                continue
            artifact.setdefault("primary", False)
            if not artifact.get("path") and artifact.get("name"):
                artifact["path"] = os.path.abspath(os.path.join(job_dir, artifact["name"]))
        return meta

    def _load_history_new(self) -> None:
        """Rescan incremental: jobs criados fora deste processo (pela CLI) entram
        na memória — e os `queued` da CLI são adotados pela fila do server."""
        for meta_path in sorted(glob.glob(os.path.join(self.jobs_dir, "*", "meta.json"))):
            job_id = os.path.basename(os.path.dirname(meta_path))
            if job_id in self.jobs:
                continue
            try:
                with open(meta_path, encoding="utf-8") as handle:
                    meta = json.load(handle)
            except Exception:
                continue
            meta = self._normalize_meta(meta, meta_path)
            if meta is None:
                continue
            self.jobs[meta["id"]] = meta
            self.order.append(meta["id"])
            if meta.get("origin") == "cli" and meta.get("status") == "queued":
                if meta["id"] not in self._adopted:
                    self._adopted.add(meta["id"])
                    self.work.put(meta["id"])

    def _load_history(self) -> None:
        metas: list[tuple[float, dict[str, Any]]] = []
        for meta_path in glob.glob(os.path.join(self.jobs_dir, "*", "meta.json")):
            try:
                with open(meta_path, encoding="utf-8") as handle:
                    meta = json.load(handle)
            except Exception:
                continue
            meta = self._normalize_meta(meta, meta_path)
            if meta is None:
                continue
            self.jobs[meta["id"]] = meta
            self.order.append(meta["id"])
            try:
                created = time.mktime(time.strptime(meta.get("created", now_iso()), "%Y-%m-%dT%H:%M:%SZ"))
            except Exception:
                created = 0.0
            metas.append((created, meta))
        metas.sort(key=lambda item: item[0])
        keep = {meta["id"] for _, meta in metas[-100:]}
        self.order = [job_id for job_id in self.order if job_id in keep]
        self.jobs = {job_id: self.jobs[job_id] for job_id in self.order}

    def _save_meta(self, job: dict[str, Any]) -> None:
        meta = {
            key: value
            for key, value in job.items()
            if key not in ("log",)
        }
        path = os.path.join(job["job_dir"], "meta.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(meta, handle, indent=1, ensure_ascii=False)
        os.replace(tmp, path)

    @staticmethod
    def _public_artifact(artifact: dict[str, Any]) -> dict[str, Any]:
        keys = ("name", "type", "size", "mime", "url", "primary")
        return {key: artifact.get(key) for key in keys}

    def _public_artifacts(self, job: dict[str, Any]) -> list[dict[str, Any]]:
        return [
            self._public_artifact(artifact)
            for artifact in job.get("artifacts", [])
            if isinstance(artifact, dict)
        ]

    def _queue_position(self, job_id: str) -> int:
        if self.jobs.get(job_id, {}).get("status") != "queued":
            return 0
        position = 1
        for other_id in self.order:
            if other_id == job_id:
                break
            if self.jobs.get(other_id, {}).get("status") in ("running", "queued"):
                position += 1
        return position

    def snapshot(self, job_id: str, since: int = 0) -> dict[str, Any] | None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return None
            log = [entry for entry in job.get("log", []) if entry.get("n", 0) >= since]
            return {
                "id": job["id"],
                "tool": job["tool"],
                "label": job.get("label", job["tool"]),
                "stage": job.get("stage", ""),
                "pipeline_id": job.get("pipeline_id"),
                "parent_job_id": job.get("parent_job_id"),
                "thumbnail_url": (job.get("thumbnail") or {}).get("url"),
                "status": job.get("status", "queued"),
                "created": job.get("created"),
                "updated": job.get("updated"),
                "started": job.get("started"),
                "finished": job.get("finished"),
                "queue_position": self._queue_position(job_id),
                "returncode": job.get("returncode"),
                "error": job.get("error"),
                "values": job.get("values", {}),
                "advanced": job.get("advanced", ""),
                "command": job.get("command", []),
                "output": job.get("output"),
                "job_dir": job.get("job_dir"),
                "workspace": job.get("workspace"),
                "outputs_dir": job.get("outputs_dir"),
                "artifacts": self._public_artifacts(job),
                "log": log,
                "log_version": job.get("log_version", 0),
            }

    def list_jobs(
        self,
        limit: int | None = None,
        offset: int = 0,
        terminal: bool = False,
    ) -> dict[str, Any]:
        """Lista resumos de jobs, newest-first.

        Sem `limit`: devolve todos (compat: polling da UI e testes). Com
        `limit`/`offset`: pagina no server; `terminal=1` restringe ao histórico
        concluído. Retorna {"jobs": [...], "total": N} — `total` conta o
        conjunto completo após filtros, para o cliente calcular "has more".
        """
        with self.lock:
            self._write_heartbeat()
            self._load_history_new()
            def _summary(job: dict[str, Any]) -> dict[str, Any]:
                return {
                    "id": job["id"],
                    "tool": job["tool"],
                    "label": job.get("label", job["tool"]),
                    "stage": job.get("stage", ""),
                    "pipeline_id": job.get("pipeline_id"),
                    "parent_job_id": job.get("parent_job_id"),
                    "thumbnail_url": (job.get("thumbnail") or {}).get("url"),
                    "status": job.get("status", "queued"),
                    "created": job.get("created"),
                    "updated": job.get("updated"),
                    "queue_position": self._queue_position(job["id"]),
                    "workspace": job.get("workspace"),
                    "outputs_dir": job.get("outputs_dir"),
                    "artifacts": self._public_artifacts(job),
                    "error": job.get("error"),
                }

            summaries = []
            for job_id in reversed(self.order):
                job = self.jobs[job_id]
                if terminal and job.get("status", "queued") not in ("done", "error", "canceled", "interrupted"):
                    continue
                summaries.append(_summary(job))
            total = len(summaries)
            summaries.sort(key=lambda item: item.get("created") or "", reverse=True)
            if limit is not None:
                start = max(0, offset)
                summaries = summaries[start : start + max(0, limit)]
            return {"jobs": summaries, "total": total}

    def upload_path(self, name: str, data: bytes) -> dict[str, Any]:
        name = safe_name(name)
        stored = f"{uuid.uuid4().hex}-{name}"
        path = os.path.join(self.uploads_dir, stored)
        with open(path, "wb") as handle:
            handle.write(data)
        return {"path": path, "name": name, "size": len(data)}

    # ------------------------------------------------------------- presets
    def _preset_path(self, preset_id: str) -> str | None:
        cleaned = safe_name(preset_id or "")
        if not cleaned:
            return None
        path = os.path.join(self.presets_dir, f"{cleaned}.json")
        return path if is_within(self.presets_dir, path) else None

    def list_bonemap_presets(self) -> list[dict[str, Any]]:
        presets: list[dict[str, Any]] = []
        for path in sorted(glob.glob(os.path.join(self.presets_dir, "*.json"))):
            try:
                with open(path, encoding="utf-8") as handle:
                    data = json.load(handle)
            except Exception:
                continue
            if isinstance(data, dict):
                data.setdefault("id", os.path.splitext(os.path.basename(path))[0])
                presets.append(data)
        presets.sort(key=lambda item: str(item.get("updated") or item.get("name") or ""))
        return presets

    def save_bonemap_preset(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("preset inválido")
        mapping = payload.get("map")
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError("mapeamento de ossos vazio")
        preset_id = str(payload.get("id") or "").strip() or uuid.uuid4().hex[:12]
        path = self._preset_path(preset_id)
        if path is None:
            raise ValueError("id de preset inválido")
        cleaned = os.path.splitext(os.path.basename(path))[0]
        data = {
            "id": cleaned,
            "name": str(payload.get("name") or "").strip() or cleaned,
            "targetSkeleton": str(payload.get("targetSkeleton") or ""),
            "sourceSkeleton": str(payload.get("sourceSkeleton") or ""),
            "map": {str(key): str(value) for key, value in mapping.items()},
            "updated": now_iso(),
        }
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=1, ensure_ascii=False)
        os.replace(tmp, path)
        return data

    def delete_bonemap_preset(self, preset_id: str) -> bool:
        path = self._preset_path(preset_id)
        if path is None or not os.path.isfile(path):
            return False
        os.unlink(path)
        return True

    # ---------------------------------------------------------- client jobs
    def import_artifact(
        self,
        tool_id: str,
        filename: str,
        data: bytes,
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Registra um artefato gerado no navegador (ex.: GLB animado).

        Ferramentas com `ui.client = true` não executam CLI; o frontend produz o
        arquivo e o envia aqui para entrar no histórico/assets como job `done`.
        """
        tool_cfg = self.tools.get(tool_id)
        if not tool_cfg:
            raise ValueError(f"ferramenta desconhecida: {tool_id}")
        if not (tool_cfg.get("ui") or {}).get("client"):
            raise ValueError(f"ferramenta não aceita artefato do navegador: {tool_id}")
        if not data:
            raise ValueError("arquivo vazio")
        name = safe_name(filename or "output.glb")
        ext = os.path.splitext(name)[1] or ".glb"
        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        job_dir = os.path.join(self.jobs_dir, job_id)
        os.makedirs(job_dir, exist_ok=True)
        output_path = os.path.join(job_dir, f"output{ext}")
        with open(output_path, "wb") as handle:
            handle.write(data)
        client_meta = meta if isinstance(meta, dict) else {}
        job: dict[str, Any] = {
            "id": job_id,
            "tool": tool_id,
            "label": tool_cfg.get("label", tool_id),
            "stage": str(tool_cfg.get("stage") or ""),
            "pipeline_id": job_id,
            "parent_job_id": client_meta.get("source_job") or None,
            "status": "done",
            "created": now_iso(),
            "updated": now_iso(),
            "started": now_iso(),
            "finished": now_iso(),
            "returncode": 0,
            "error": None,
            "values": client_meta,
            "advanced": "",
            "command": [],
            "commands": [],
            "output": output_path,
            "job_dir": job_dir,
            "workspace": self.workspace_dir,
            "outputs_dir": self.outputs_dir,
            "artifacts": [],
            "thumbnail": None,
            "log": [],
            "log_version": 0,
            "log_start": 0,
            "cancel_requested": False,
            "origin": "ui",
            "client": True,
        }
        artifacts, errors = self._publish_artifacts(job, tool_cfg)
        job["artifacts"] = artifacts
        if errors:
            job["log"].append({"n": 0, "stream": "stderr", "text": "; ".join(errors)})
            job["log_version"] = 1
        with self.lock:
            self.jobs[job_id] = job
            self.order.append(job_id)
            self._save_meta(job)
        return self.snapshot(job_id) or {}

    def _validate_values(self, tool_cfg: dict[str, Any], values: dict[str, Any]) -> None:
        for field in tool_cfg.get("fields", []):
            name = field["name"]
            value = values.get(name)
            if field.get("required") and (value is None or str(value).strip() == ""):
                raise ValueError(f"campo obrigatório: {field.get('label', name)}")
            if field.get("type") == "file" and value:
                if not is_within(self.uploads_dir, str(value)):
                    raise ValueError(f"arquivo não enviado pela UI: {name}")
            if field.get("type") == "job" and value:
                job_id = str(value)
                if job_id not in self.jobs:
                    raise ValueError(f"job de origem não encontrado: {job_id}")

        # Validação condicional da etapa de textura (shape nativo x malha externa).
        if str(tool_cfg.get("stage") or "") == "texture":
            mode = str(values.get("texture_mode") or "shape")
            if mode == "shape":
                if not values.get("source_job"):
                    raise ValueError("selecione um shape de origem")
            elif mode == "mesh":
                if not values.get("mesh"):
                    raise ValueError("envie uma malha para texturizar")
                if not values.get("reference_job") and not values.get("reference_image"):
                    raise ValueError("informe uma referência (imagem ou job de origem)")

    def _ext_for(self, tool_cfg: dict[str, Any], values: dict[str, Any]) -> str:
        output = tool_cfg.get("output") or {}
        ext = output.get("ext") or "bin"
        field_name = output.get("ext_field")
        if field_name:
            value = values.get(field_name)
            if value:
                ext = str(value)
        ext = ext.lstrip(".")
        return ext or "bin"

    def _build_commands(
        self,
        tool_cfg: dict[str, Any],
        values: dict[str, Any],
        advanced: str,
        job_dir: str,
    ) -> tuple[list[list[str]], str]:
        fields: list[dict[str, Any]] = list(tool_cfg.get("fields") or [])
        by_name = {field["name"]: field for field in fields}
        steps = tool_cfg.get("pipeline")
        if not steps:
            steps = [{"command": tool_cfg.get("command", [])}]

        commands: list[list[str]] = []
        for step in steps:
            when = step.get("when")
            if when:
                actual = values.get(when.get("field"))
                expected = when.get("equals", True)
                if actual != expected:
                    continue
            when_in = step.get("when_in")
            if when_in:
                actual = values.get(when_in.get("field"))
                if actual not in (when_in.get("values") or []):
                    continue
            when_file = step.get("when_file")
            if when_file and not values.get(when_file):
                continue
            when_false = step.get("when_false")
            if when_false and values.get(when_false) is True:
                continue
            names = step.get("fields")
            selected = (
                [by_name[name] for name in names if name in by_name]
                if names is not None
                else fields
            )
            cmd = [self.cli_path] + [str(part) for part in (step.get("command") or [])]
            job_arg = step.get("job_arg", tool_cfg.get("job_arg"))
            if job_arg:
                cmd.extend([str(job_arg), job_dir])
            for field in selected:
                name = field["name"]
                if field.get("type") == "job":
                    continue
                value = values.get(name)
                arg = field.get("arg")
                prefix = str(field.get("value_prefix") or "")
                if field.get("type") == "checkbox":
                    if value is True:
                        if arg and not field.get("omit_true"):
                            cmd.append(arg)
                    elif value is False and field.get("false_arg"):
                        cmd.append(field["false_arg"])
                    continue
                if value is None or value == "":
                    continue
                if isinstance(value, list):
                    for item in value:
                        if field.get("positional"):
                            cmd.append(str(item))
                        else:
                            if arg:
                                cmd.append(arg)
                            cmd.append(prefix + str(item))
                    continue
                if field.get("positional"):
                    cmd.append(str(value))
                else:
                    if arg:
                        cmd.append(arg)
                    cmd.append(prefix + str(value))
            step_output = step.get("output")
            if isinstance(step_output, dict) and not step_output.get("none"):
                step_ext = str(step_output.get("ext") or self._ext_for(tool_cfg, values)).lstrip(".") or "bin"
                step_path = os.path.join(job_dir, f"output.{step_ext}")
                if step_output.get("positional"):
                    cmd.append(step_path)
                else:
                    cmd.append(str(step_output.get("arg") or "-o"))
                    cmd.append(step_path)
            commands.append(cmd)

        if advanced and advanced.strip() and commands:
            commands[-1].extend(shlex.split(advanced))

        ext = self._ext_for(tool_cfg, values)
        output_path = os.path.join(job_dir, f"output.{ext}")
        output_cfg = tool_cfg.get("output") or {}
        if not output_cfg.get("none") and commands:
            if output_cfg.get("positional"):
                commands[-1].append(output_path)
            else:
                commands[-1].append(output_cfg.get("arg") or "-o")
                commands[-1].append(output_path)
        return commands, output_path

    def _build_command(
        self,
        tool_cfg: dict[str, Any],
        values: dict[str, Any],
        advanced: str,
        job_dir: str,
    ) -> tuple[list[str], str]:
        """Compatibilidade: retorna o primeiro comando de uma ferramenta."""
        commands, output = self._build_commands(tool_cfg, values, advanced, job_dir)
        return (commands[0] if commands else []), output

    def new_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        tool_id = str(payload.get("tool") or "")
        tool_cfg = self.tools.get(tool_id)
        if not tool_cfg:
            raise ValueError(f"ferramenta desconhecida: {tool_id}")
        if (tool_cfg.get("ui") or {}).get("client"):
            raise ValueError(f"ferramenta client-side não usa job de CLI: {tool_id}")
        values = payload.get("values") or {}
        if not isinstance(values, dict):
            raise ValueError("values deve ser um objeto")
        advanced = str(payload.get("advanced") or "")
        self._validate_values(tool_cfg, values)

        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        job_dir = os.path.join(self.jobs_dir, job_id)
        os.makedirs(job_dir, exist_ok=True)
        commands, output_path = self._build_commands(tool_cfg, values, advanced, job_dir)

        stage = str(tool_cfg.get("stage") or "")
        source_id = str(values.get("source_job") or values.get("reference_job") or "")
        source_job = self.jobs.get(source_id) if source_id else None
        pipeline_id = job_id
        parent_job_id = None
        if source_job:
            parent_job_id = source_id
            pipeline_id = str(source_job.get("pipeline_id") or source_id)

        job: dict[str, Any] = {
            "id": job_id,
            "tool": tool_id,
            "label": tool_cfg.get("label", tool_id),
            "stage": stage,
            "pipeline_id": pipeline_id,
            "parent_job_id": parent_job_id,
            "status": "queued",
            "created": now_iso(),
            "updated": now_iso(),
            "started": None,
            "finished": None,
            "returncode": None,
            "error": None,
            "values": values,
            "advanced": advanced,
            "command": commands[0] if commands else [],
            "commands": commands,
            "output": output_path,
            "job_dir": job_dir,
            "workspace": self.workspace_dir,
            "outputs_dir": self.outputs_dir,
            "artifacts": [],
            "thumbnail": None,
            "log": [],
            "log_version": 0,
            "log_start": 0,
            "cancel_requested": False,
        }
        with self.lock:
            self.jobs[job_id] = job
            self.order.append(job_id)
            self._save_meta(job)
        self.work.put(job_id)
        return self.snapshot(job_id) or {}

    def cancel(self, job_id: str) -> dict[str, Any] | None:
        proc = None
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return None
            if job.get("status") == "queued":
                job["status"] = "canceled"
                job["updated"] = now_iso()
                job["finished"] = job["updated"]
                self._save_meta(job)
                return self.snapshot(job_id)
            if job.get("status") == "running":
                job["cancel_requested"] = True
                job["updated"] = now_iso()
                proc = self.current_proc if self.current_id == job_id else None
            else:
                return self.snapshot(job_id)
        if proc is not None:
            self._terminate(proc)
        return self.snapshot(job_id)

    def _terminate(self, proc: subprocess.Popen[str]) -> None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except Exception:
            try:
                proc.terminate()
            except Exception:
                pass

        def force() -> None:
            time.sleep(4.0)
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass

        threading.Thread(target=force, daemon=True).start()

    def _append_log(self, job: dict[str, Any], stream: str, text: str) -> None:
        with self.lock:
            n = job.get("log_version", 0)
            job.setdefault("log", []).append({"n": n, "stream": stream, "text": text})
            job["log_version"] = n + 1
            if len(job["log"]) > MAX_LOG_LINES:
                drop = len(job["log"]) - MAX_LOG_LINES
                del job["log"][:drop]
                job["log_start"] = job.get("log_start", 0) + drop

    def _read_stream(self, job: dict[str, Any], stream, name: str, label: str = "") -> None:
        try:
            for line in iter(stream.readline, ""):
                text = line.rstrip("\n")
                if label:
                    text = f"[{label}] {text}"
                self._append_log(job, name, text)
        except Exception:
            pass
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def _job_cwd(self, job: dict[str, Any]) -> str:
        if job.get("origin") == "cli":
            workspace = str(job.get("workspace") or "")
            if workspace and os.path.isdir(workspace):
                return workspace
        return str(job["job_dir"])

    def _resolve_job_output(self, job: dict[str, Any]) -> str:
        output = str(job.get("output") or "")
        if not output:
            return ""
        if not os.path.isabs(output) and job.get("origin") == "cli":
            workspace = str(job.get("workspace") or "")
            if workspace:
                return os.path.abspath(os.path.join(workspace, output))
        return os.path.abspath(output)

    def _run_process(
        self, job: dict[str, Any], cmd: list[str], env: dict[str, str], label: str = "",
        cwd: str | None = None,
    ) -> tuple[int, str | None]:
        proc: subprocess.Popen[str] | None = None
        rc = 1
        err: str | None = None
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=cwd or job["job_dir"],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                start_new_session=True,
            )
            with self.lock:
                self.current_proc = proc
                job["pid"] = proc.pid
            out_thread = threading.Thread(
                target=self._read_stream, args=(job, proc.stdout, "stdout", label), daemon=True
            )
            err_thread = threading.Thread(
                target=self._read_stream, args=(job, proc.stderr, "stderr", label), daemon=True
            )
            out_thread.start()
            err_thread.start()
            rc = proc.wait()
            out_thread.join(timeout=5)
            err_thread.join(timeout=5)
        except FileNotFoundError as exc:
            err = f"comando não encontrado: {exc}"
        except Exception as exc:
            err = f"falha ao executar: {exc}"
        finally:
            with self.lock:
                self.current_proc = None
        return rc, err

    @staticmethod
    def _artifact_type_for(rel: str, patterns: list[dict[str, Any]]) -> str:
        basename = os.path.basename(rel)
        for spec in patterns:
            pattern = str(spec.get("glob") or "")
            if not pattern:
                continue
            if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(basename, pattern):
                return str(spec.get("type") or "file")
        return "file"

    def _unique_output_path(self, name: str) -> str:
        base, ext = os.path.splitext(name)
        candidate = os.path.join(self.outputs_dir, name)
        n = 2
        while os.path.exists(candidate):
            candidate = os.path.join(self.outputs_dir, f"{base}-{n}{ext}")
            n += 1
        return candidate

    def _publish_artifacts(
        self, job: dict[str, Any], tool_cfg: dict[str, Any]
    ) -> tuple[list[dict[str, Any]], list[str]]:
        patterns = tool_cfg.get("artifacts") or []
        keep_job_dir = bool(tool_cfg.get("keep_job_dir"))
        ignored = {"meta.json", "stdout.log", "stderr.log", "mock.log"}
        job_dir = job["job_dir"]
        primary_basename = os.path.basename(self._resolve_job_output(job))
        sources: list[tuple[str, str]] = []
        for root, _dirs, names in os.walk(job_dir):
            for name in names:
                path = os.path.join(root, name)
                if not os.path.isfile(path) or os.path.islink(path):
                    continue
                rel = os.path.relpath(path, job_dir)
                if rel in ignored or os.path.basename(rel) in ignored:
                    continue
                if keep_job_dir and name != primary_basename and not any(
                    fnmatch.fnmatch(rel, str(spec.get("glob") or ""))
                    or fnmatch.fnmatch(name, str(spec.get("glob") or ""))
                    for spec in patterns
                    if spec.get("glob")
                ):
                    continue
                sources.append((rel, path))
        sources.sort(key=lambda item: item[0])

        output_cfg = tool_cfg.get("output") or {}
        primary_globs = list(output_cfg.get("globs") or [])
        if output_cfg.get("glob"):
            primary_globs.append(str(output_cfg["glob"]))
        primary_source = self._resolve_job_output(job)
        primary_rel = None
        # Respeita a ordem de `output.globs`: o primeiro padrão que casar vence.
        # Isso evita que um shape cru (`shape/*/mesh.glb`) ofusque o modelo
        # texturizado (`texture/*/model.glb`) só por ordem alfabética.
        for pattern in primary_globs:
            primary_rel = next(
                (
                    rel
                    for rel, _path in sources
                    if fnmatch.fnmatch(rel, str(pattern))
                    or fnmatch.fnmatch(os.path.basename(rel), str(pattern))
                ),
                None,
            )
            if primary_rel is not None:
                break
        if primary_rel is None:
            primary_rel = next(
                (rel for rel, path in sources if os.path.abspath(path) == primary_source),
                sources[0][0] if sources else None,
            )

        slug = safe_name(str(job.get("tool") or "job").replace(".", "-"))
        artifacts: list[dict[str, Any]] = []
        errors: list[str] = []
        for rel, path in sources:
            is_primary = rel == primary_rel
            artifact_type = self._artifact_type_for(rel, patterns)
            if is_primary and artifact_type == "file":
                out_ext = "." + str(output_cfg.get("ext") or "").lstrip(".").lower()
                if out_ext in {".glb", ".gltf", ".obj", ".fbx"}:
                    artifact_type = "model"
                elif out_ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}:
                    artifact_type = "image"
                elif out_ext in {".wav", ".mp3", ".flac", ".opus", ".aac"}:
                    artifact_type = "audio"
            ext = os.path.splitext(path)[1]
            if is_primary:
                final_name = f"{slug}-{job['id']}{ext}" if ext else f"{slug}-{job['id']}"
            else:
                final_name = f"{slug}-{job['id']}-{flatten_rel(rel)}"
                if not os.path.splitext(final_name)[1] and ext:
                    final_name += ext
            target = self._unique_output_path(final_name)
            moved = True
            try:
                if os.path.abspath(path) != os.path.abspath(target):
                    if keep_job_dir:
                        shutil.copy2(path, target)
                    else:
                        shutil.move(path, target)
            except Exception as exc:
                moved = False
                errors.append(f"falha ao publicar {rel}: {exc}")
                target = path
                final_name = rel
            artifacts.append(
                {
                    "name": final_name,
                    "path": os.path.abspath(target),
                    "type": artifact_type,
                    "size": file_size(target),
                    "mime": mimetypes.guess_type(target)[0] or "application/octet-stream",
                    "url": f"/api/jobs/{job['id']}/files/{urllib.parse.quote(final_name)}",
                    "primary": is_primary and moved,
                }
            )
        artifacts.sort(key=lambda item: (not item.get("primary"), item["name"]))
        return artifacts, errors

    def _generate_thumbnail(
        self, job: dict[str, Any], artifacts: list[dict[str, Any]]
    ) -> None:
        if self.mock:
            return
        model = next(
            (item for item in artifacts if item.get("type") == "model"),
            None,
        )
        if not model or not os.path.isfile(str(model.get("path") or "")):
            return
        if not os.path.exists(self.cli_path):
            return
        thumb = os.path.join(job["job_dir"], "thumbnail.png")
        cmd = [
            self.cli_path,
            "model3d",
            "preview",
            str(model["path"]),
            "-o",
            thumb,
            "--size",
            "320",
            "--cpu",
        ]
        try:
            proc = subprocess.run(
                cmd,
                cwd=job["job_dir"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=180,
            )
        except Exception:
            return
        if proc.returncode != 0 or not os.path.isfile(thumb):
            return
        job["thumbnail"] = {
            "path": os.path.abspath(thumb),
            "url": f"/api/jobs/{job['id']}/thumbnail",
        }

    def thumbnail_path(self, job_id: str) -> str | None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return None
            thumb = job.get("thumbnail") or {}
            path = thumb.get("path")
            if path and os.path.isfile(path):
                return str(path)
        return None

    def _queue_lock(self) -> "contextlib.AbstractContextManager[None]":
        """Lock exclusivo de execução (CLI e server compartilham)."""
        path = os.path.join(self.data_dir, "queue.lock")
        handle = open(path, "w")

        @contextlib.contextmanager
        def _ctx():
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                try:
                    yield
                finally:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            finally:
                handle.close()

        return _ctx()

    def _collect_cli_output(self, job: dict[str, Any]) -> None:
        """Job originado na CLI (adotado): o `-o` do usuário fica fora do
        job_dir — copia o resultado (e auxiliares vizinhos que casem com os
        globs do tools.json) para dentro do job_dir antes da publicação."""
        output = self._resolve_job_output(job)
        if not output or not os.path.isfile(output):
            return
        job_dir = os.path.abspath(job["job_dir"])
        if os.path.dirname(output) == job_dir:
            return
        try:
            shutil.copy2(output, os.path.join(job_dir, os.path.basename(output)))
        except OSError as exc:
            print(f"aigametools: falha ao copiar saída CLI: {exc}", file=sys.stderr, flush=True)
            return
        tool_cfg = self.tools.get(str(job.get("tool") or ""), {})
        patterns = [str(spec.get("glob") or "") for spec in (tool_cfg.get("artifacts") or []) if spec.get("glob")]
        if not patterns:
            return
        # auxiliares só se criados durante o job (evita publicar arquivos antigos
        # que por acaso estejam no diretório do -o do usuário)
        started = job.get("started")
        start_epoch = 0.0
        if started:
            try:
                start_epoch = calendar.timegm(time.strptime(started, "%Y-%m-%dT%H:%M:%SZ"))
            except ValueError:
                start_epoch = 0.0
        out_dir = os.path.dirname(output)
        for name in os.listdir(out_dir):
            path = os.path.join(out_dir, name)
            if not os.path.isfile(path) or os.path.abspath(path) == output:
                continue
            if not any(fnmatch.fnmatch(name, pattern) for pattern in patterns):
                continue
            if start_epoch and os.path.getmtime(path) < start_epoch - 5:
                continue
            try:
                shutil.copy2(path, os.path.join(job_dir, name))
            except OSError:
                pass

    def artifact_path(self, job_id: str, name: str) -> str | None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return None
            for artifact in job.get("artifacts", []):
                if not isinstance(artifact, dict) or artifact.get("name") != name:
                    continue
                path = artifact.get("path")
                if path and os.path.isfile(path):
                    return str(path)
        return None

    def _worker(self) -> None:
        while True:
            job_id = self.work.get()
            if job_id is None:
                return
            try:
                self._run_job(job_id)
            except Exception:
                traceback.print_exc()
            finally:
                self.work.task_done()

    def _fetch_tool_for(self, tool_id: str) -> str | None:
        if tool_id.startswith("audio.speak"):
            return "pipertts"
        if tool_id.startswith("audio.music"):
            return "acestepmusic"
        if tool_id.startswith("audio.effect"):
            return "mosssfx"
        if tool_id.startswith("image."):
            return "fluximage"
        if tool_id.startswith("model3d."):
            return "trellis2model"
        if tool_id.startswith("rig."):
            return "skintokensrig"
        return None

    @staticmethod
    def _link_or_copy(src: str, dst: str) -> None:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if os.path.exists(dst):
            return
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)

    def _copy_tree(self, src: str, dst: str) -> None:
        if not os.path.isdir(src):
            return
        for root, _dirs, names in os.walk(src):
            rel = os.path.relpath(root, src)
            for name in names:
                self._link_or_copy(
                    os.path.join(root, name),
                    os.path.join(dst, rel, name) if rel != "." else os.path.join(dst, name),
                )

    @staticmethod
    def _newest_shape_dir(source_dir: str) -> str | None:
        candidates = []
        for path in glob.glob(os.path.join(source_dir, "shape", "*")):
            if os.path.isdir(path) and os.path.isfile(os.path.join(path, "meta.json")):
                candidates.append(path)
        if not candidates:
            return None
        return max(candidates, key=os.path.getmtime)

    def _prepare_precut_background(self, job_dir: str, image_path: str) -> None:
        folder = os.path.join(job_dir, "background", "precut")
        os.makedirs(folder, exist_ok=True)
        shutil.copy2(image_path, os.path.join(folder, "rgba.png"))
        with open(os.path.join(folder, "meta.json"), "w", encoding="utf-8") as handle:
            json.dump({"stage": "background", "model": "birefnet", "source": "precut"}, handle)

    def _prepare_stage_inputs(self, job: dict[str, Any]) -> None:
        """Prepara o job com artefatos da origem escolhida / imagens já recortadas."""
        tool_id = str(job.get("tool") or "")
        values = job.get("values") or {}
        job_dir = str(job["job_dir"])

        if tool_id == "model3d.shape":
            image_path = values.get("image")
            mode = str(values.get("mode") or "staged")
            if values.get("shape_preprocessed") is True and image_path and mode in ("shape", "staged"):
                self._prepare_precut_background(job_dir, str(image_path))
                shutil.copy2(str(image_path), os.path.join(job_dir, "input.png"))
            return

        if tool_id != "model3d.texture":
            return
        mode = str(values.get("texture_mode") or "shape")

        if mode == "shape":
            source_id = str(values.get("source_job") or "")
            source = self.jobs.get(source_id)
            if not source:
                raise ValueError("shape de origem não encontrado")
            if source.get("status") != "done":
                raise ValueError("o shape de origem ainda não terminou")
            source_dir = str(source["job_dir"])
            shape_dir = self._newest_shape_dir(source_dir)
            if not shape_dir:
                raise ValueError("o job de origem não contém um shape")
            input_png = os.path.join(source_dir, "input.png")
            if os.path.isfile(input_png):
                self._link_or_copy(input_png, os.path.join(job_dir, "input.png"))
            self._copy_tree(
                os.path.join(source_dir, "background"), os.path.join(job_dir, "background")
            )
            self._copy_tree(
                shape_dir, os.path.join(job_dir, "shape", os.path.basename(shape_dir))
            )
            return

        if mode == "mesh":
            reference_image = values.get("reference_image")
            if reference_image and values.get("reference_preprocessed") is True:
                self._prepare_precut_background(job_dir, str(reference_image))
                return
            reference_id = str(values.get("reference_job") or "")
            if reference_image or not reference_id:
                return
            reference = self.jobs.get(reference_id)
            if not reference:
                raise ValueError("job de referência não encontrado")
            if reference.get("status") != "done":
                raise ValueError("o job de referência ainda não terminou")
            self._copy_tree(
                os.path.join(str(reference["job_dir"]), "background"),
                os.path.join(job_dir, "background"),
            )

    def _run_job(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job.get("status") != "queued":
                return
            job["status"] = "running"
            job["started"] = now_iso()
            job["updated"] = job["started"]
            self.current_id = job_id
            self._save_meta(job)
            tool_cfg = self.tools.get(job["tool"], {})

        env = os.environ.copy()
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        env.setdefault("PYTHONUNBUFFERED", "1")
        env["AIGAMETOOLS_DATA_DIR"] = self.data_dir
        env["AIGAMETOOLS_CLI"] = self.cli_path
        env["AIGAMETOOLS_JOB_ID"] = job_id
        # jobs da UI já são registrados pelo server: nunca deixar a CLI gravar de novo
        env["AIGAMETOOLS_RECORD_JOBS"] = "0"

        if self.mock:
            commands = [[sys.executable, self.mock_tool, job["tool"], job["job_dir"]]]
            env["MOCK_SPEC"] = json.dumps(
                {"tool": job["tool"], "values": job.get("values", {}), "advanced": job.get("advanced", "")},
                ensure_ascii=False,
            )
        else:
            commands = [
                [str(part) for part in command]
                for command in (job.get("commands") or [job.get("command", [])])
            ]
            if job.get("origin") == "cli":
                # replay das exportações do setup_env registradas pela CLI
                for key, value in (job.get("cli_env") or {}).items():
                    env[key] = str(value)

        job_cwd = self._job_cwd(job)
        if job.get("origin") == "cli":
            resolved_output = self._resolve_job_output(job)
            if resolved_output:
                job["output"] = resolved_output

        stdout_path = os.path.join(job["job_dir"], "stdout.log")
        stderr_path = os.path.join(job["job_dir"], "stderr.log")
        rc = 0
        err: str | None = None

        try:
            self._prepare_stage_inputs(job)
        except Exception as exc:
            err = str(exc)
            rc = rc or 1

        # Container mode: download missing weights before running the tool.
        if not self.mock and self.fetch_on_job and err is None:
            fetch_tool = self._fetch_tool_for(job["tool"])
            if fetch_tool and os.path.exists(self.cli_path):
                self._append_log(job, "stdout", f"verificando pesos de {fetch_tool}...")
                rc, err = self._run_process(job, [self.cli_path, "fetch", fetch_tool], env, label="fetch")
                if job.get("cancel_requested"):
                    err = None

        if not job.get("cancel_requested") and err is None and rc == 0:
            # exclusão mútua com execuções locais da CLI (flock no mesmo
            # arquivo): nunca há duas gerações simultâneas no mesmo data dir
            with self._queue_lock():
                for command in commands:
                    if job.get("cancel_requested"):
                        break
                    if not command:
                        continue
                    rc, err = self._run_process(job, command, env, cwd=job_cwd)
                    if err or rc != 0:
                        break

        # Persist raw streams for debugging.
        try:
            with open(stdout_path, "w", encoding="utf-8") as handle:
                for entry in job.get("log", []):
                    if entry.get("stream") == "stdout":
                        handle.write(entry.get("text", "") + "\n")
            with open(stderr_path, "w", encoding="utf-8") as handle:
                for entry in job.get("log", []):
                    if entry.get("stream") == "stderr":
                        handle.write(entry.get("text", "") + "\n")
        except Exception:
            pass

        try:
            self._collect_cli_output(job)
            artifacts, publish_errors = self._publish_artifacts(job, tool_cfg)
        except Exception as exc:
            traceback.print_exc()
            artifacts = []
            publish_errors = [f"falha ao publicar artefatos: {exc}"]

        self._generate_thumbnail(job, artifacts)

        with self.lock:
            job["returncode"] = rc
            if job.get("cancel_requested"):
                job["status"] = "canceled"
            elif err:
                job["status"] = "error"
                job["error"] = err
            elif rc == 0:
                job["status"] = "done"
            else:
                job["status"] = "error"
                job["error"] = f"processo terminou com código {rc}"
            if publish_errors:
                job["status"] = "error"
                detail = "; ".join(publish_errors)
                job["error"] = f"{job['error']}; {detail}" if job.get("error") else detail
            job["finished"] = now_iso()
            job["updated"] = job["finished"]
            job["artifacts"] = artifacts
            self.current_id = None
            self._save_meta(job)

    def stop(self) -> None:
        proc = None
        with self.lock:
            proc = self.current_proc
        if proc is not None:
            self._terminate(proc)
        self.work.put(None)


class UIHandler(BaseHTTPRequestHandler):
    server_version = "aigametools-ui/1.0"
    protocol_version = "HTTP/1.1"

    @property
    def manager(self) -> JobManager:
        return self.server.manager  # type: ignore[attr-defined]

    @property
    def ui_dir(self) -> str:
        return self.server.ui_dir  # type: ignore[attr-defined]

    @property
    def web_dir(self) -> str:
        return self.server.web_dir  # type: ignore[attr-defined]

    def _serve_web(self, path: str) -> None:
        """Serve files from the compiled frontend directory (dist)."""
        rel = urllib.parse.urlparse(path).path.lstrip("/")
        if not rel or rel.endswith("/"):
            rel += "index.html"
        target = os.path.join(self.web_dir, rel)
        if not is_within(self.web_dir, target):
            self._send_error_json("caminho não permitido", 403)
            return
        ext = os.path.splitext(target)[1].lower()
        if ext not in WEB_STATIC_EXTS:
            self._send_error_json("arquivo não permitido", 403)
            return
        if ext == ".html" and not os.path.isfile(target) and rel != "index.html":
            self._send_error_json("arquivo não encontrado", 404)
            return
        if os.path.isfile(target):
            content_type = None
            if ext == ".glb":
                content_type = "model/gltf-binary"
            elif ext == ".gltf":
                content_type = "model/gltf+json"
            elif ext == ".bin":
                content_type = "application/octet-stream"
            self._send_file(target, content_type)
            return
        if rel == "index.html":
            index = os.path.join(self.web_dir, "index.html")
            if os.path.isfile(index):
                self._send_file(index, "text/html; charset=utf-8")
                return
            body = FRONTEND_MISSING_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        self._send_error_json("arquivo não encontrado", 404)

    def log_message(self, format: str, *args: Any) -> None:
        if self.path.startswith("/api/"):
            sys.stderr.write("[ui] %s - %s\n" % (self.address_string(), format % args))

    def _send_json(self, payload: Any, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_error_json(self, message: str, status: int = 400) -> None:
        self._send_json({"ok": False, "error": message}, status)

    def _send_file(self, path: str, content_type: str | None = None, download: bool = False) -> None:
        if not os.path.isfile(path):
            self._send_error_json("arquivo não encontrado", 404)
            return
        size = file_size(path)
        ctype = content_type or mimetypes.guess_type(path)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(path)}"')
        self.end_headers()
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(1024 * 1024)
                if not chunk:
                    break
                self.wfile.write(chunk)

    def _read_body(self, limit: int) -> bytes:
        length = int(self.headers.get("Content-Length") or "0")
        if length < 0 or length > limit:
            raise ValueError("corpo da requisição grande demais")
        data = self.rfile.read(length)
        if len(data) != length:
            raise ValueError("corpo incompleto")
        return data

    def _read_json(self) -> dict[str, Any]:
        raw = self._read_body(MAX_JSON_BODY)
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception as exc:
            raise ValueError(f"JSON inválido: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError("JSON deve ser um objeto")
        return payload

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if path == "/tools.json":
                self._send_file(os.path.join(self.ui_dir, "tools.json"), "application/json; charset=utf-8")
                return
            if path.startswith("/api/"):
                if path == "/api/health":
                    self._send_json(
                        {
                            "ok": True,
                            "time": now_iso(),
                            "workspace": self.manager.workspace_dir,
                            "uploads_dir": self.manager.uploads_dir,
                            "outputs_dir": self.manager.outputs_dir,
                        }
                    )
                    return
                if path == "/api/tools":
                    payload = dict(self.manager.config)
                    payload["workspace"] = self.manager.workspace_dir
                    payload["uploads_dir"] = self.manager.uploads_dir
                    payload["outputs_dir"] = self.manager.outputs_dir
                    self._send_json(payload)
                    return
                if path == "/api/ui-state":
                    self._send_json(self.manager.ui_state_snapshot())
                    return
                if path == "/api/presets/bonemap":
                    self._send_json({"presets": self.manager.list_bonemap_presets()})
                    return
                if path == "/api/jobs":
                    limit = query.get("limit", [None])[0]
                    offset = int(query.get("offset", ["0"])[0] or "0")
                    payload = self.manager.list_jobs(
                        limit=int(limit) if limit else None,
                        offset=offset,
                        terminal=bool(query.get("terminal", ["0"])[0] not in ("0", "", "false")),
                    )
                    self._send_json(payload)
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)", path)
                if match:
                    since = int(query.get("since", ["0"])[0] or "0")
                    snapshot = self.manager.snapshot(match.group(1), since=since)
                    if snapshot is None:
                        self._send_error_json("job não encontrado", 404)
                    else:
                        self._send_json(snapshot)
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)/thumbnail", path)
                if match:
                    target = self.manager.thumbnail_path(match.group(1))
                    if target is None:
                        self._send_error_json("thumbnail não encontrada", 404)
                    else:
                        self._send_file(target, "image/png")
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)/files/(.+)", path)
                if match:
                    job_id = match.group(1)
                    name = urllib.parse.unquote(match.group(2))
                    snapshot = self.manager.snapshot(job_id)
                    if snapshot is None:
                        self._send_error_json("job não encontrado", 404)
                        return
                    target = self.manager.artifact_path(job_id, name)
                    if target is None:
                        self._send_error_json("arquivo não encontrado", 404)
                        return
                    roots = [self.manager.outputs_dir]
                    if snapshot.get("job_dir"):
                        roots.append(str(snapshot["job_dir"]))
                    if not any(is_within(root, target) for root in roots):
                        self._send_error_json("arquivo não permitido", 403)
                        return
                    self._send_file(target, download=query.get("download", ["0"])[0] == "1")
                    return
                self._send_error_json("rota não encontrada", 404)
                return
            self._serve_web(path)
        except Exception as exc:
            self._send_error_json(f"erro interno: {exc}", 500)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if path == "/api/upload":
                name = self.headers.get("X-Filename") or query.get("name", ["upload.bin"])[0]
                name = urllib.parse.unquote(name)
                data = self._read_body(MAX_UPLOAD)
                self._send_json(self.manager.upload_path(name, data))
                return
            if path == "/api/ui-state":
                payload = self._read_json()
                self._send_json(self.manager.update_ui_state(payload))
                return
            if path == "/api/presets/bonemap":
                payload = self._read_json()
                self._send_json(self.manager.save_bonemap_preset(payload), 201)
                return
            if path == "/api/artifacts":
                tool_id = query.get("tool", [""])[0]
                filename = self.headers.get("X-Filename") or query.get("name", ["output.glb"])[0]
                filename = urllib.parse.unquote(filename)
                meta: dict[str, Any] = {}
                raw_meta = self.headers.get("X-Meta") or ""
                if raw_meta:
                    try:
                        decoded = json.loads(urllib.parse.unquote(raw_meta))
                        if isinstance(decoded, dict):
                            meta = decoded
                    except Exception:
                        meta = {}
                data = self._read_body(MAX_UPLOAD)
                snapshot = self.manager.import_artifact(tool_id, filename, data, meta)
                self._send_json(snapshot, 201)
                return
            if path == "/api/jobs":
                payload = self._read_json()
                snapshot = self.manager.new_job(payload)
                self._send_json(snapshot, 201)
                return
            match = re.fullmatch(r"/api/jobs/([^/]+)/cancel", path)
            if match:
                snapshot = self.manager.cancel(match.group(1))
                if snapshot is None:
                    self._send_error_json("job não encontrado", 404)
                else:
                    self._send_json(snapshot)
                return
            self._send_error_json("rota não encontrada", 404)
        except ValueError as exc:
            self._send_error_json(str(exc), 400)
        except Exception as exc:
            self._send_error_json(f"erro interno: {exc}", 500)

    def do_DELETE(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            match = re.fullmatch(r"/api/presets/bonemap/([^/]+)", path)
            if match:
                ok = self.manager.delete_bonemap_preset(urllib.parse.unquote(match.group(1)))
                if ok:
                    self._send_json({"ok": True})
                else:
                    self._send_error_json("preset não encontrado", 404)
                return
            self._send_error_json("rota não encontrada", 404)
        except Exception as exc:
            self._send_error_json(f"erro interno: {exc}", 500)


def create_server(
    host: str, port: int, manager: JobManager, ui_dir: str, web_dir: str | None = None
) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), UIHandler)
    httpd.daemon_threads = True
    httpd.manager = manager  # type: ignore[attr-defined]
    resolved_ui = os.path.abspath(ui_dir)
    httpd.ui_dir = resolved_ui  # type: ignore[attr-defined]
    if web_dir is None:
        web_dir = os.path.join(resolved_ui, "dist")
    httpd.web_dir = os.path.abspath(web_dir)  # type: ignore[attr-defined]
    return httpd


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aigametools ui", description="Unified aigametools web UI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.environ.get("AIGAMETOOLS_UI_PORT", "7860")))
    parser.add_argument("--open", action="store_true", help="abrir o navegador ao iniciar")
    parser.add_argument("--mock", action="store_true", help="usar ferramentas simuladas (desenvolvimento)")
    parser.add_argument("--data-dir", default=os.environ.get("AIGAMETOOLS_DATA_DIR"))
    parser.add_argument(
        "--workspace",
        "--output-dir",
        dest="workspace",
        default=os.environ.get("AIGAMETOOLS_WORKSPACE"),
        help="diretório onde a UI foi invocada (padrão: diretório atual)",
    )
    parser.add_argument("--ui-dir", default=os.path.dirname(os.path.abspath(__file__)))
    parser.add_argument("--web-dir", default=None, help="diretório do frontend compilado (padrão: ui-dir/dist)")
    parser.add_argument("--cli", default=os.environ.get("AIGAMETOOLS_CLI"))
    args = parser.parse_args(argv)

    ui_dir = os.path.abspath(args.ui_dir)
    web_dir = os.path.abspath(args.web_dir) if args.web_dir else None
    data_dir = args.data_dir or os.path.join(
        os.environ.get("XDG_DATA_HOME", os.path.join(os.path.expanduser("~"), ".local", "share")),
        "aigametools",
    )
    mock = bool(args.mock or os.environ.get("AIGAMETOOLS_UI_MOCK") == "1")
    try:
        manager = JobManager(
            data_dir=data_dir,
            ui_dir=ui_dir,
            cli_path=args.cli,
            mock=mock,
            workspace_dir=args.workspace,
        )
    except ValueError as exc:
        print(f"aigametools ui: {exc}", file=sys.stderr, flush=True)
        return 2
    httpd = create_server(args.host, args.port, manager, ui_dir, web_dir)
    host, port = httpd.server_address[:2]
    url = f"http://{host}:{port}"
    print(f"aigametools ui: {url}", flush=True)
    print(f"dados: {data_dir}", flush=True)
    print(f"workspace: {manager.workspace_dir}", flush=True)
    print(f"uploads: {manager.uploads_dir}", flush=True)
    print(f"saídas: {manager.outputs_dir}", flush=True)
    print(f"frontend: {httpd.web_dir}", flush=True)  # type: ignore[attr-defined]
    if mock:
        print("modo: mock (sem ferramentas reais)", flush=True)
    if args.open:
        threading.Thread(target=lambda: (time.sleep(0.6), webbrowser.open(url)), daemon=True).start()
    try:
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nencerrando...", flush=True)
    finally:
        manager.stop()
        httpd.shutdown()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
