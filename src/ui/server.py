#!/usr/bin/env python3
"""Unified aigametools web UI backend.

Standard-library only. Jobs are serialized through a single worker so no two
tools (and therefore no two models) run at the same time.
"""

from __future__ import annotations

import argparse
import codecs
import contextlib
import copy
from dataclasses import dataclass
import fcntl
import fnmatch
import glob
import hashlib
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
import urllib.request
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

_LIB_DIR = os.environ.get("AIGAMETOOLS_LIB_DIR") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib")
)
if _LIB_DIR not in sys.path:
    sys.path.insert(0, _LIB_DIR)

from adapters import AdapterContext, ToolCommand, native_adapter_for  # noqa: E402
from ardy_variation import build_cli_variation  # noqa: E402
from adapters.base import field_args  # noqa: E402
from asset_inspect import inspect_asset, missing_capabilities  # noqa: E402
from progress import ProgressUpdate, parse_line, parse_phase, strip_ansi  # noqa: E402
from runtime import ToolRuntime  # noqa: E402
from scripts import ScriptManager  # noqa: E402

API_VERSION = 1
VEGETATION_CATALOG_SCOPES = ("all", "plants", "rocks", "scenery")
VEGETATION_SCENERY_KINDS = frozenset(
    {"debris", "fungus", "landscaping", "lichen", "shore", "reef"}
)


def _read_text_version(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as handle:
            value = handle.read().strip()
    except OSError:
        return ""
    return value.splitlines()[0].strip() if value else ""


def app_version() -> str:
    value = os.environ.get("AIGAMETOOLS_VERSION", "").strip()
    if value:
        return value
    ui_dir = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(os.environ.get("AIGAMETOOLS_HOME", ""), "VERSION"),
        os.path.join(ui_dir, "VERSION"),
        os.path.join(ui_dir, "..", "VERSION"),
        os.path.join(ui_dir, "..", "..", "VERSION"),
    ]
    for path in candidates:
        if not path.startswith(os.sep):
            continue
        value = _read_text_version(path)
        if value:
            return value
    return "dev"


APP_VERSION = app_version()
APP_COMMIT = os.environ.get("AIGAMETOOLS_COMMIT", "").strip() or "unknown"

GITHUB_REPOSITORY = (
    os.environ.get("AIGAMETOOLS_UPDATE_REPO", "").strip()
    or "lvsouza/ai-game-tools"
)
UPDATE_CHECK_TTL = 24 * 60 * 60
UPDATE_FETCH_TIMEOUT = 5
UPDATE_FAILURE_TTL = 15 * 60
MAX_RELEASE_NOTES_CHARS = 64 * 1024
SEMVER_RE = re.compile(
    r"^[vV]?(\d+)\.(\d+)\.(\d+)"
    r"(?:-([0-9A-Za-z.-]+))?"
    r"(?:\+[0-9A-Za-z.-]+)?$"
)


def parse_semver(value: str) -> tuple[tuple[int, int, int], tuple[tuple[int, Any], ...]] | None:
    match = SEMVER_RE.match(str(value or "").strip())
    if not match:
        return None
    core = (int(match.group(1)), int(match.group(2)), int(match.group(3)))
    raw_pre = match.group(4)
    if not raw_pre:
        return core, ()
    pre: list[tuple[int, Any]] = []
    for identifier in raw_pre.split("."):
        if identifier.isdigit():
            pre.append((0, int(identifier)))
        else:
            pre.append((1, identifier))
    return core, tuple(pre)


def compare_semver(left: str, right: str) -> int | None:
    """Compare two SemVer strings; returns -1/0/1 or None when invalid."""
    parsed_left = parse_semver(left)
    parsed_right = parse_semver(right)
    if parsed_left is None or parsed_right is None:
        return None
    (core_left, pre_left), (core_right, pre_right) = parsed_left, parsed_right
    if core_left != core_right:
        return 1 if core_left > core_right else -1
    if not pre_left and not pre_right:
        return 0
    if not pre_left:
        return 1
    if not pre_right:
        return -1
    for item_left, item_right in zip(pre_left, pre_right):
        if item_left != item_right:
            return 1 if item_left > item_right else -1
    if len(pre_left) != len(pre_right):
        return 1 if len(pre_left) > len(pre_right) else -1
    return 0


class UpdateChecker:
    """Checks the latest GitHub release at most once per day."""

    def __init__(
        self,
        cache_dir: str,
        current_version: str,
        repo: str | None = None,
        ttl: int = UPDATE_CHECK_TTL,
        timeout: float = UPDATE_FETCH_TIMEOUT,
    ) -> None:
        self.cache_dir = cache_dir
        self.cache_path = os.path.join(cache_dir, "update-check.json")
        self.current_version = current_version
        self.repo = (repo or GITHUB_REPOSITORY).strip("/")
        self.ttl = ttl
        self.timeout = timeout
        disabled = os.environ.get("AIGAMETOOLS_DISABLE_UPDATE_CHECK", "").strip().lower()
        self.disabled = disabled in ("1", "true", "yes", "on")
        self._lock = threading.Lock()
        self._last_error_at = 0.0

    @property
    def repo_url(self) -> str:
        return f"https://github.com/{self.repo}"

    @property
    def releases_url(self) -> str:
        return f"https://github.com/{self.repo}/releases"

    def _read_cache(self) -> tuple[float | None, dict[str, Any] | None]:
        try:
            with open(self.cache_path, encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return None, None
        if not isinstance(data, dict) or data.get("repo") != self.repo:
            return None, None
        checked_at = data.get("checked_at")
        latest = data.get("latest")
        if not isinstance(checked_at, (int, float)):
            return None, None
        if latest is not None and not isinstance(latest, dict):
            return None, None
        return float(checked_at), latest

    def _write_cache(self, checked_at: float, latest: dict[str, Any] | None) -> None:
        payload = {
            "repo": self.repo,
            "checked_at": checked_at,
            "latest": latest,
        }
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            tmp = f"{self.cache_path}.{os.getpid()}.{threading.get_ident()}.tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=1, ensure_ascii=False)
            os.replace(tmp, self.cache_path)
        except OSError:
            pass

    def _fetch_latest(self) -> dict[str, Any] | None:
        url = f"https://api.github.com/repos/{self.repo}/releases?per_page=100"
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": f"AIGameTools/{self.current_version}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            raw = response.read(2 * 1024 * 1024)
        releases = json.loads(raw.decode("utf-8"))
        if not isinstance(releases, list):
            return None
        best: dict[str, Any] | None = None
        best_version = ""
        for release in releases:
            if not isinstance(release, dict) or release.get("draft"):
                continue
            tag = str(release.get("tag_name") or "").strip()
            version = tag[1:] if tag[:1].lower() == "v" else tag
            if parse_semver(version) is None:
                continue
            if best is None:
                best, best_version = release, version
                continue
            comparison = compare_semver(version, best_version)
            if comparison is not None and comparison > 0:
                best, best_version = release, version
        if best is None:
            return None
        release_url = str(best.get("html_url") or "").strip()
        tag = str(best.get("tag_name") or f"v{best_version}")
        assets = []
        for asset in best.get("assets") or []:
            if not isinstance(asset, dict):
                continue
            name = str(asset.get("name") or "").strip()
            url = str(asset.get("browser_download_url") or "").strip()
            if not name or not url:
                continue
            assets.append({
                "name": name,
                "url": url,
                "size": asset.get("size") if isinstance(asset.get("size"), int) else None,
            })
        body = str(best.get("body") or "").strip()
        if len(body) > MAX_RELEASE_NOTES_CHARS:
            body = body[:MAX_RELEASE_NOTES_CHARS].rstrip() + "\n…"
        return {
            "version": best_version,
            "tag": tag,
            "name": str(best.get("name") or tag),
            "url": release_url or f"{self.releases_url}/tag/{tag}",
            "published_at": best.get("published_at"),
            "prerelease": bool(best.get("prerelease")),
            "release_notes": body or None,
            "assets": assets,
        }

    def _payload(
        self,
        checked_at: float | None,
        latest: dict[str, Any] | None,
        source: str,
    ) -> dict[str, Any]:
        latest_version = str(latest.get("version") or "") if latest else ""
        comparison = (
            compare_semver(latest_version, self.current_version)
            if latest_version
            else None
        )
        return {
            "current": self.current_version,
            "latest": latest_version or None,
            "latest_tag": latest.get("tag") if latest else None,
            "update_available": comparison == 1,
            "release_name": latest.get("name") if latest else None,
            "release_url": (latest.get("url") if latest else None) or self.releases_url,
            "releases_url": self.releases_url,
            "repo_url": self.repo_url,
            "published_at": latest.get("published_at") if latest else None,
            "prerelease": bool(latest.get("prerelease")) if latest else False,
            "release_notes": (latest.get("release_notes") if latest else None) or None,
            "assets": (latest.get("assets") if latest else None) or [],
            "checked_at": int(checked_at) if checked_at is not None else None,
            "source": source,
        }

    def status(self) -> dict[str, Any]:
        if self.disabled:
            return self._payload(None, None, "disabled")
        with self._lock:
            checked_at, cached_latest = self._read_cache()
            now = time.time()
            if checked_at is not None and now - checked_at < self.ttl:
                return self._payload(checked_at, cached_latest, "cache")
            if self._last_error_at and now - self._last_error_at < UPDATE_FAILURE_TTL:
                return self._payload(
                    checked_at,
                    cached_latest,
                    "cache" if cached_latest is not None else "unavailable",
                )
            try:
                latest = self._fetch_latest()
            except Exception:
                self._last_error_at = now
                return self._payload(
                    checked_at,
                    cached_latest,
                    "cache" if cached_latest is not None else "unavailable",
                )
            checked_at = time.time()
            self._write_cache(checked_at, latest)
            self._last_error_at = 0.0
            return self._payload(checked_at, latest, "github")


MAX_UPLOAD = 512 * 1024 * 1024
MAX_LOG_LINES = 6000
MAX_JSON_BODY = 1 * 1024 * 1024
TERMINAL_STATES = {"done", "error", "canceled", "interrupted"}
# Incremental artifact publication while a job is still generating. A file is
# only published after staying unchanged for two consecutive scans, so variants
# show up in the UI as soon as they are finished.
ARTIFACT_SCAN_INTERVAL = 0.5
UNSTABLE_FILE_SUFFIXES = (".tmp", ".part", ".partial", ".incomplete", ".crdownload")
LIVE_PREVIEW_DIR = ".live"
LIVE_PREVIEW_NAME = "preview.png"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_IEND = b"\x00\x00\x00\x00IEND\xaeB`\x82"
SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
WEB_STATIC_EXTS = {
    ".html", ".js", ".mjs", ".css", ".map", ".json", ".txt",
    ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".ico",
    ".woff", ".woff2", ".ttf", ".otf", ".wasm",
    ".glb", ".gltf", ".bin",
}

@dataclass
class BuiltCommands:
    commands: list[ToolCommand]
    output: str
    exec_tools: list[str]
    labels: list[str]

    def __iter__(self):
        # Compatibility with the old (commands, output, exec_tools) tuple.
        yield [command.argv for command in self.commands]
        yield self.output
        yield self.exec_tools


FRONTEND_MISSING_HTML = """<!doctype html>
<html lang="__LANG__"><head><meta charset="utf-8"><title>AIGameTools</title>
<style>
body{background:#090b10;color:#e6e9f2;font-family:system-ui,sans-serif;display:grid;
place-items:center;min-height:100vh;margin:0}
main{max-width:520px;padding:32px;background:#121722;border:1px solid #232a38;
border-radius:16px;line-height:1.6}
code{background:#1b2230;padding:2px 8px;border-radius:6px;color:#a5b4fc}
h1{margin-top:0}
</style></head><body><main>
<h1>__TITLE__</h1>
<p>__BODY__</p>
<p><code>npm ci &amp;&amp; npm run build</code> (__INSIDE__ <code>src/ui/web/</code>)</p>
<p>__RELOAD__</p>
</main></body></html>
"""

# ---------------------------------------------------------------------------
# i18n: English is canonical; pt-BR is served when Accept-Language asks for it
# ---------------------------------------------------------------------------
DEFAULT_LANG = "en"
SUPPORTED_LANGS = ("en", "pt-BR")
PROMPT_OVERRIDE_MAX = 4000
MAX_IMPROVE_PROMPTS = 64
IMPROVE_PROMPT_KEY_RE = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_]+$")
_LANG = threading.local()

PT_BR_MESSAGES: dict[str, str] = {
    "Cannot remove a running job; cancel it first": "não é possível remover um job em execução; cancele antes",
    "Cannot remove {tool}: required by {dependents}": "não é possível remover {tool}: necessário para {dependents}",
    "Required dependency failed: {tool}": "a dependência obrigatória falhou: {tool}",
    "Client-side tool does not use a CLI job: {tool}": "ferramenta client-side não usa job de CLI: {tool}",
    "Could not prepare {base}: {exc}": "não foi possível preparar {base}: {exc}",
    "Dependency installer not found": "instalador de dependências não encontrado",
    "Dependency manifest not found": "manifesto de dependências não encontrado",
    "Dependency not found": "dependência não encontrada",
    "(embedded in the AppImage)": "(embutido no AppImage)",
    "Empty bone mapping": "mapeamento de ossos vazio",
    "Empty file": "arquivo vazio",
    "Field does not accept prompt improvement": "campo não aceita melhoria de prompt",
    "File not found": "arquivo não encontrado",
    "File type not allowed": "arquivo não permitido",
    "File was not uploaded by the UI: {name}": "arquivo não enviado pela UI: {name}",
    "Input file is outside the allowed folders: {name}": "arquivo de entrada fora das pastas permitidas: {name}",
    "Frontend not built": "Frontend não compilado",
    "Incomplete body": "corpo incompleto",
    "Input file not found": "arquivo de entrada não encontrado",
    "Input file not found: {name}": "arquivo de entrada não encontrado: {name}",
    "Invalid file for {field}: {reason}": "arquivo inválido para {field}: {reason}",
    "File {name} is not compatible with {field}: missing {missing}": "arquivo {name} não é compatível com {field}: faltam {missing}",
    "File {name} is not compatible with {field}": "arquivo {name} não é compatível com {field}",
    "Invalid file type for {field}: {name}": "tipo de arquivo inválido para {field}: {name}",
    "Referenced job has no compatible asset for {field}: {job}": "job referenciado não possui asset compatível para {field}: {job}",
    "Unsupported file type: {name}": "tipo de arquivo não suportado: {name}",
    "inside": "dentro de",
    "Internal error: {exc}": "erro interno: {exc}",
    "Invalid asset filter": "filtro de assets inválido",
    "Invalid field": "campo inválido",
    "Invalid JSON: {exc}": "JSON inválido: {exc}",
    "Invalid limit/offset": "limit/offset inválidos",
    "Invalid preset": "preset inválido",
    "Invalid preset id": "id de preset inválido",
    "Invalid since": "since inválido",
    "Invalid token": "token inválido",
    "Invalid tool": "ferramenta inválida",
    "Job not found": "job não encontrado",
    "JSON must be an object": "JSON deve ser um objeto",
    "No operation in progress": "nenhuma operação em andamento",
    "Operation cannot be paused right now": "operação não pode ser pausada agora",
    "Operation is not paused": "operação não está pausada",
    "Operation not found": "operação não encontrada",
    "Path not allowed": "caminho não permitido",
    "Preset not found": "preset não encontrado",
    "Prompt module unavailable": "módulo de prompts indisponível",
    "Provide a reference (image or source job)": "informe uma referência (imagem ou job de origem)",
    "Reference job not found": "job de referência não encontrado",
    "Request body too large": "corpo da requisição grande demais",
    "Required field: {field}": "campo obrigatório: {field}",
    "Route not found": "rota não encontrada",
    "Select a source shape": "selecione um shape de origem",
    "Source job not found: {job}": "job de origem não encontrado: {job}",
    "Source shape not found": "shape de origem não encontrado",
    "Then reload this page.": "Depois recarregue esta página.",
    "The reference job has not finished yet": "o job de referência ainda não terminou",
    "The server is running, but the frontend build has not been generated yet. Build the interface with:": "O servidor está funcionando, mas o build do frontend ainda não foi gerado. Compile a interface com:",
    "The source job has no reusable shape (integrated-mode jobs do not keep the shape)": "o job de origem não contém um shape reutilizável (jobs no modo integrado não preservam shape)",
    "The source shape has not finished yet": "o shape de origem ainda não terminou",
    "This AppImage already includes all dependencies": "este AppImage já inclui todas as dependências",
    "This AppImage does not allow removing embedded dependencies": "este AppImage não permite remover dependências embutidas",
    "Preview not found": "pré-visualização não encontrada",
    "Thumbnail not found": "thumbnail não encontrada",
    "Tool does not accept browser artifacts: {tool}": "ferramenta não aceita artefato do navegador: {tool}",
    "{tool} has no installable dependencies": "{tool} não possui dependências instaláveis",
    "{tool} is already queued": "{tool} já está na fila",
    "{tool} requires an external token": "{tool} requer um token externo",
    "Unknown tool": "ferramenta desconhecida",
    "Unknown tool: {tool}": "ferramenta desconhecida: {tool}",
    "Upload a mesh to texture": "envie uma malha para texturizar",
    "values must be an object": "values deve ser um objeto",
    "Workspace does not exist or is not a directory: {workspace}": "workspace não existe ou não é um diretório: {workspace}",
    "Workspace is not writable: {workspace}": "workspace sem permissão de escrita: {workspace}",
    "preparing": "preparando",
    "preparing removal": "preparando remoção",
    "paused by the user": "pausado pelo usuário",
    "resuming": "retomando",
    "canceling": "cancelando",
    "downloading": "baixando",
}


def normalize_lang(value: str | None) -> str:
    raw = (value or "").strip().lower().replace("_", "-")
    if raw.startswith("pt"):
        return "pt-BR"
    return DEFAULT_LANG


def parse_accept_language(header: str | None) -> str:
    if not header:
        return DEFAULT_LANG
    for item in header.split(","):
        tag = item.split(";", 1)[0].strip()
        if tag and tag != "*":
            lang = normalize_lang(tag)
            if lang == "pt-BR" or tag.lower().startswith("en"):
                return lang
    return DEFAULT_LANG


def set_request_lang(lang: str) -> None:
    _LANG.value = normalize_lang(lang)


def request_lang() -> str:
    return getattr(_LANG, "value", DEFAULT_LANG)


def tr(template: str, **params: Any) -> str:
    text = template if request_lang() == "en" else PT_BR_MESSAGES.get(template, template)
    if params:
        try:
            text = text.format(**params)
        except (KeyError, IndexError):
            pass
    return text


def frontend_missing_html() -> str:
    return (
        FRONTEND_MISSING_HTML.replace("__LANG__", request_lang())
        .replace("__TITLE__", tr("Frontend not built"))
        .replace(
            "__BODY__",
            tr(
                "The server is running, but the frontend build has not been generated yet. Build the interface with:"
            ),
        )
        .replace("__INSIDE__", tr("inside"))
        .replace("__RELOAD__", tr("Then reload this page."))
    )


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


def gpu_device_info(
    kfd: bool | None = None,
    dri: bool | None = None,
    nvidia: bool | None = None,
    arch: str | None = None,
) -> dict[str, Any]:
    """AMD (ROCm) or NVIDIA (CUDA) presence, without importing torch."""
    if kfd is None:
        kfd = os.path.exists("/dev/kfd")
    if dri is None:
        dri = os.path.isdir("/dev/dri")
    if nvidia is None:
        nvidia = os.path.exists("/dev/nvidiactl") or os.path.exists("/dev/nvidia0")
    vendor = "amd" if kfd and dri else ("nvidia" if nvidia else "none")
    if arch is None:
        arch = os.environ.get("GPU_ARCH") or ("gfx1102" if vendor == "amd" else "")
    return {
        "gpu": vendor != "none",
        "vendor": vendor,
        "arch": arch,
        "kfd": kfd,
        "dri": dri,
        "nvidia": nvidia,
        "gpu_arch": arch,
    }


# ---------------------------------------------------------------------------
# machine metrics (CPU/RAM/GPU) for the hardware popover
# ---------------------------------------------------------------------------

_CPU_SAMPLE_LOCK = threading.Lock()
_CPU_SAMPLE: dict[str, int] = {"idle": 0, "total": 0}


def read_text(path: str) -> str:
    """Best-effort text file read (sysfs/procfs); empty string on failure."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return ""


def read_int(path: str) -> int | None:
    text = read_text(path).strip()
    try:
        return int(text)
    except ValueError:
        return None


def parse_proc_stat(text: str) -> tuple[int, int] | None:
    """(idle, total) jiffies from the aggregate ``cpu`` line of /proc/stat."""
    for line in text.splitlines():
        if not line.startswith("cpu "):
            continue
        try:
            values = [int(part) for part in line.split()[1:]]
        except ValueError:
            return None
        if len(values) < 4:
            return None
        idle = values[3] + (values[4] if len(values) > 4 else 0)
        return idle, sum(values)
    return None


def parse_meminfo(text: str) -> dict[str, Any] | None:
    values: dict[str, int] = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        if key not in ("MemTotal", "MemAvailable"):
            continue
        try:
            values[key] = int(rest.split()[0]) * 1024
        except (ValueError, IndexError):
            continue
    total = values.get("MemTotal")
    available = values.get("MemAvailable")
    if not total or available is None:
        return None
    used = max(0, total - available)
    return {"used": used, "total": total, "percent": round(used / total * 100, 1)}


def _store_cpu_sample(sample: tuple[int, int]) -> tuple[int, int] | None:
    idle, total = sample
    with _CPU_SAMPLE_LOCK:
        previous = (_CPU_SAMPLE["idle"], _CPU_SAMPLE["total"])
        _CPU_SAMPLE["idle"] = idle
        _CPU_SAMPLE["total"] = total
    return previous if previous[1] > 0 else None


def cpu_usage_percent(sample_interval: float = 0.1) -> float | None:
    sample = parse_proc_stat(read_text("/proc/stat"))
    if sample is None:
        return None
    previous = _store_cpu_sample(sample)
    if previous is None and sample_interval > 0:
        time.sleep(sample_interval)
        sample = parse_proc_stat(read_text("/proc/stat"))
        if sample is None:
            return None
        previous = _store_cpu_sample(sample)
    if previous is None:
        return None
    idle, total = sample
    prev_idle, prev_total = previous
    delta_total = total - prev_total
    delta_idle = idle - prev_idle
    if delta_total <= 0:
        return None
    usage = (1 - delta_idle / delta_total) * 100
    return round(max(0.0, min(100.0, usage)), 1)


_CPU_HWMON_NAMES = ("k10temp", "zenpower", "coretemp", "cpu_thermal", "soc_thermal")


def parse_cpuinfo(text: str) -> str | None:
    """Friendly CPU name from /proc/cpuinfo (x86 and ARM variants)."""
    keys = ("model name", "Processor", "Hardware", "cpu model")
    for line in text.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() in keys and value.strip():
            return value.strip()
    return None


def cpu_temperature() -> float | None:
    """CPU package temperature from hwmon (millidegrees), or thermal zones."""
    best: tuple[int, int, float] | None = None
    for hwmon in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        name = read_text(os.path.join(hwmon, "name")).strip().lower()
        if name not in _CPU_HWMON_NAMES:
            continue
        name_rank = _CPU_HWMON_NAMES.index(name)
        for path in glob.glob(os.path.join(hwmon, "temp*_input")):
            raw = read_int(path)
            if raw is None or raw <= 0:
                continue
            label = read_text(path[: -len("_input")] + "_label").strip().lower()
            if "package" in label or "tctl" in label:
                label_rank = 0
            elif "tccd" in label or label.startswith("cpu"):
                label_rank = 1
            elif label:
                label_rank = 2
            else:
                label_rank = 3
            candidate = (name_rank, label_rank, raw / 1000)
            if best is None or candidate[:2] < best[:2]:
                best = candidate
        if best is not None and best[0] == 0:
            break
    if best is not None:
        return round(best[2], 1)
    for zone in sorted(glob.glob("/sys/class/thermal/thermal_zone*")):
        kind = read_text(os.path.join(zone, "type")).strip().lower()
        if kind not in ("x86_pkg_temp", "cpu-thermal", "cpu_thermal", "k10temp"):
            continue
        raw = read_int(os.path.join(zone, "temp"))
        if raw is not None and raw > 0:
            return round(raw / 1000, 1)
    return None


def amd_gpu_metrics() -> dict[str, Any] | None:
    best: dict[str, Any] | None = None
    for device in glob.glob("/sys/class/drm/card*/device"):
        vendor = read_text(os.path.join(device, "vendor")).strip().lower()
        if vendor and vendor not in ("0x1002", "amd", "ati"):
            continue
        busy = read_int(os.path.join(device, "gpu_busy_percent"))
        used = read_int(os.path.join(device, "mem_info_vram_used"))
        total = read_int(os.path.join(device, "mem_info_vram_total"))
        if busy is None and used is None and total is None:
            continue
        temperature = None
        hwmons = sorted(glob.glob(os.path.join(device, "hwmon", "hwmon*")))
        for hwmon in hwmons:
            raw = read_int(os.path.join(hwmon, "temp1_input"))
            if raw is not None:
                temperature = round(raw / 1000, 1)
                break
        name = read_text(os.path.join(device, "product_name")).strip()
        if not name and hwmons:
            hwmon_name = read_text(os.path.join(hwmons[0], "name")).strip()
            if hwmon_name and hwmon_name != "amdgpu":
                name = hwmon_name
        name = name or "AMD GPU"
        metrics = {
            "vendor": "amd",
            "name": name,
            "usage": float(busy) if busy is not None else None,
            "vram_used": used,
            "vram_total": total,
            "temperature": temperature,
        }
        if best is None or (total or 0) > (best.get("vram_total") or 0):
            best = metrics
    return best


def nvidia_gpu_metrics() -> dict[str, Any] | None:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    query = "name,utilization.gpu,memory.used,memory.total,temperature.gpu"
    try:
        proc = subprocess.run(
            [exe, f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    line = next((item for item in (proc.stdout or "").splitlines() if item.strip()), "")
    if not line:
        return None
    parts = [part.strip() for part in line.split(",")]

    def number(index: int) -> float | None:
        try:
            return float(parts[index])
        except (ValueError, IndexError):
            return None

    used = number(2)
    total = number(3)
    return {
        "vendor": "nvidia",
        "name": parts[0] or "NVIDIA GPU",
        "usage": number(1),
        "vram_used": int(used * 1024 * 1024) if used is not None else None,
        "vram_total": int(total * 1024 * 1024) if total is not None else None,
        "temperature": number(4),
    }


def gpu_metrics() -> dict[str, Any]:
    for reader in (amd_gpu_metrics, nvidia_gpu_metrics):
        metrics = reader()
        if metrics:
            return {"available": True, **metrics}
    return {"available": False, "vendor": gpu_device_info().get("vendor") or "none"}


def system_metrics() -> dict[str, Any]:
    return {
        "time": now_iso(),
        "cpu": {
            "usage": cpu_usage_percent(),
            "cores": os.cpu_count() or 1,
            "name": parse_cpuinfo(read_text("/proc/cpuinfo")) or os.uname().machine,
            "temperature": cpu_temperature(),
        },
        "ram": parse_meminfo(read_text("/proc/meminfo")),
        "gpu": gpu_metrics(),
    }


WORKSPACE_DIR_NAME = ".aigametools"
TITLE_MAX_LEN = 56
UUID_PREFIX_RE = re.compile(r"^[0-9a-f]{32}-", re.IGNORECASE)


def clean_job_title(text: Any) -> str:
    line = " ".join(str(text or "").split()).strip(" -–—:;,.")
    if len(line) <= TITLE_MAX_LEN:
        return line
    cut = line[: TITLE_MAX_LEN - 1]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" -–—:;,.") + "…"


def flatten_rel(rel: str) -> str:
    relative = rel.replace("\\", "/")
    parts = [part for part in relative.split("/") if part not in ("", ".", "..")]
    flat = "-".join(parts)
    return SAFE_NAME_RE.sub("-", flat).strip("-") or "file"


def prepare_workspace(path: str | None) -> tuple[str, str, str]:
    workspace = os.path.abspath(os.path.expanduser(path or os.getcwd()))
    if not os.path.isdir(workspace):
        raise ValueError(tr("Workspace does not exist or is not a directory: {workspace}", workspace=workspace))
    if not os.access(workspace, os.W_OK | os.X_OK):
        raise ValueError(tr("Workspace is not writable: {workspace}", workspace=workspace))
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
        raise ValueError(tr("Could not prepare {base}: {exc}", base=base, exc=exc)) from exc
    return workspace, uploads, outputs


def lib_dir_for(ui_dir: str) -> str:
    """Directory holding the shared contract (tools.json), beside ui/ in the tree."""
    return _LIB_DIR


def load_tools(lib_dir: str) -> dict[str, Any]:
    path = os.path.join(lib_dir, "tools.json")
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


class JobManager:
    def __init__(
        self,
        data_dir: str,
        ui_dir: str,
        mock: bool = False,
        workspace_dir: str | None = None,
    ) -> None:
        self.data_dir = os.path.abspath(data_dir)
        self.ui_dir = os.path.abspath(ui_dir)
        self.lib_dir = lib_dir_for(self.ui_dir)
        self.runtime = ToolRuntime(
            data_dir=self.data_dir,
            tools_dir=os.environ.get("AIGAMETOOLS_TOOLS_DIR"),
            runtimes_dir=os.environ.get("AIGAMETOOLS_RUNTIMES_DIR"),
            home_dir=os.environ.get("AIGAMETOOLS_HOME"),
            bundle=os.environ.get("AIGAMETOOLS_BUNDLE"),
            python=os.environ.get("AIGAMETOOLS_UI_PYTHON"),
        )
        self.mock = mock
        self.mode = os.environ.get("AIGAMETOOLS_MODE", "")
        self.embedded = os.environ.get("AIGAMETOOLS_EMBEDDED", "").strip() == "1"
        self.mock_tool = os.path.join(self.ui_dir, "mock_tool.py")
        self.config = load_tools(self.lib_dir)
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
        self.progress_estimates_path = os.path.join(
            self.cache_dir, "progress-estimates.json"
        )
        self.progress_estimates: dict[str, list[float]] = self._load_progress_estimates()

        self.lock = threading.RLock()
        self.condition = threading.Condition(self.lock)
        self.upload_lock = threading.Lock()
        self.inspection_lock = threading.Lock()
        self._inspection_cache: dict[tuple[Any, ...], dict[str, Any]] = {}
        self._preview_lock = threading.Lock()
        self._preview_cache: dict[str, tuple[tuple[int, int], bytes]] = {}
        self.jobs: dict[str, dict[str, Any]] = {}
        self.order: list[str] = []
        self.work: queue.Queue[Any] = queue.Queue()
        self.pending_tokens: list[tuple[str, int | None]] = []
        self.current_id: str | None = None
        self.current_variation: int | None = None
        self.current_proc: subprocess.Popen[str] | None = None
        self._load_history()
        self._load_history_new()
        self._write_heartbeat()
        self.worker = threading.Thread(target=self._worker, name="aigametools-worker", daemon=True)
        self.worker.start()
        self.heartbeat = threading.Thread(target=self._heartbeat_loop, name="aigametools-heartbeat", daemon=True)
        self.heartbeat.start()
        self.prompt_lock = threading.Lock()
        self.dependencies = DependencyManager(self)
        self.update_checker = UpdateChecker(self.cache_dir, APP_VERSION)
        self.api_url = (
            os.environ.get("AIGAMETOOLS_INTERNAL_API_URL")
            or "http://127.0.0.1:7860"
        )
        self.scripts = ScriptManager(self)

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
            "viewer": {
                "auto_rotate": True,
                "wireframe": False,
                "skeleton": False,
                "grid": True,
                "lighting": "studio",
                "shading": "textured",
                "projection": "perspective",
            },
            "favorites": {},
            "naming": {"auto": True},
            "prompts": {
                "naming": {"job": "", "asset": ""},
                "translate": "",
                "improve": {},
            },
            "language": None,
            "onboarding": {"done": False, "version": 0},
        }

    @staticmethod
    def _prompt_override(value: Any) -> str | None:
        """Validated prompt override; an empty string means 'use the default'."""
        if not isinstance(value, str):
            return None
        text = value.strip()
        if len(text) > PROMPT_OVERRIDE_MAX:
            return None
        return text

    @classmethod
    def _merge_prompt_overrides(
        cls, current: dict[str, Any], payload: dict[str, Any]
    ) -> dict[str, Any]:
        merged: dict[str, Any] = {
            "naming": {"job": "", "asset": ""},
            "translate": "",
            "improve": {},
        }
        naming = current.get("naming")
        if isinstance(naming, dict):
            for key in ("job", "asset"):
                text = cls._prompt_override(naming.get(key))
                if text:
                    merged["naming"][key] = text
        translate = cls._prompt_override(current.get("translate"))
        if translate:
            merged["translate"] = translate
        improve = current.get("improve")
        if isinstance(improve, dict):
            for key, value in list(improve.items())[:MAX_IMPROVE_PROMPTS]:
                key = str(key)
                if key != "default" and not IMPROVE_PROMPT_KEY_RE.match(key):
                    continue
                text = cls._prompt_override(value)
                if text:
                    merged["improve"][key] = text

        requested = payload.get("naming")
        if isinstance(requested, dict):
            for key in ("job", "asset"):
                text = cls._prompt_override(requested.get(key))
                if text is not None:
                    merged["naming"][key] = text
        if "translate" in payload:
            text = cls._prompt_override(payload.get("translate"))
            if text is not None:
                merged["translate"] = text
        requested = payload.get("improve")
        if isinstance(requested, dict):
            for key, value in list(requested.items())[:MAX_IMPROVE_PROMPTS]:
                key = str(key)
                if key != "default" and not IMPROVE_PROMPT_KEY_RE.match(key):
                    continue
                text = cls._prompt_override(value)
                if text is None:
                    continue
                if text:
                    merged["improve"][key] = text
                else:
                    merged["improve"].pop(key, None)
        return merged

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
                for key in ("auto_rotate", "wireframe", "skeleton", "grid"):
                    if isinstance(viewer.get(key), bool):
                        state["viewer"][key] = viewer[key]
                for key, allowed in (
                    ("lighting", {"studio", "neutral", "contrast"}),
                    ("shading", {"textured", "clay", "wireframe"}),
                    ("projection", {"perspective", "orthographic"}),
                ):
                    if viewer.get(key) in allowed:
                        state["viewer"][key] = viewer[key]
            favorites = loaded.get("favorites")
            if isinstance(favorites, dict):
                for job_id, value in favorites.items():
                    if isinstance(job_id, str) and job_id and value is True:
                        state["favorites"][job_id] = True
            naming = loaded.get("naming")
            if isinstance(naming, dict) and isinstance(naming.get("auto"), bool):
                state["naming"]["auto"] = naming["auto"]
            language = loaded.get("language")
            if language in SUPPORTED_LANGS:
                state["language"] = language
            onboarding = loaded.get("onboarding")
            if isinstance(onboarding, dict):
                if isinstance(onboarding.get("done"), bool):
                    state["onboarding"]["done"] = onboarding["done"]
                version = onboarding.get("version")
                if isinstance(version, int) and not isinstance(version, bool) and version >= 0:
                    state["onboarding"]["version"] = version
            prompts = loaded.get("prompts")
            if isinstance(prompts, dict):
                state["prompts"] = self._merge_prompt_overrides(state["prompts"], prompts)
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
                for key in ("auto_rotate", "wireframe", "skeleton", "grid"):
                    if isinstance(viewer.get(key), bool):
                        self.ui_state["viewer"][key] = viewer[key]
                for key, allowed in (
                    ("lighting", {"studio", "neutral", "contrast"}),
                    ("shading", {"textured", "clay", "wireframe"}),
                    ("projection", {"perspective", "orthographic"}),
                ):
                    if viewer.get(key) in allowed:
                        self.ui_state["viewer"][key] = viewer[key]
            naming = payload.get("naming")
            if isinstance(naming, dict) and isinstance(naming.get("auto"), bool):
                self.ui_state.setdefault("naming", {})["auto"] = naming["auto"]
            language = payload.get("language")
            if language in SUPPORTED_LANGS:
                self.ui_state["language"] = language
            onboarding = payload.get("onboarding")
            if isinstance(onboarding, dict):
                current = self.ui_state.setdefault("onboarding", {"done": False, "version": 0})
                if isinstance(onboarding.get("done"), bool):
                    current["done"] = onboarding["done"]
                version = onboarding.get("version")
                if isinstance(version, int) and not isinstance(version, bool) and version >= 0:
                    current["version"] = version
            favorites = payload.get("favorites")
            if isinstance(favorites, dict):
                current = self.ui_state.setdefault("favorites", {})
                for job_id, value in favorites.items():
                    if not isinstance(job_id, str) or not job_id or len(job_id) > 200:
                        continue
                    if not isinstance(value, bool):
                        continue
                    if value:
                        current[job_id] = True
                    else:
                        current.pop(job_id, None)
            prompts = payload.get("prompts")
            if isinstance(prompts, dict):
                self.ui_state["prompts"] = self._merge_prompt_overrides(
                    self.ui_state.get("prompts") or {}, prompts
                )
            self._save_ui_state()
            return json.loads(json.dumps(self.ui_state))

    def _heartbeat_loop(self) -> None:
        # independent from browser polling (background tabs can be
        # frozen) — the CLI uses the heartbeat to decide submit vs local;
        # the same tick adopts jobs created by the CLI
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
        """Mark that a server with a queue is alive in this data_dir.

        The CLI checks this file (fresh < 15s) to decide between
        *submit* into the shared queue and local execution.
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
            # process died with the server; there is no way to resume
            meta["status"] = "interrupted"
            meta["updated"] = now_iso()
        elif meta.get("status") == "queued":
            # nothing survives in this process to run an old queued job
            meta["status"] = "interrupted"
            meta["updated"] = now_iso()
        if isinstance(meta.get("variations"), list):
            for variation in meta["variations"]:
                if isinstance(variation, dict) and variation.get("status") in ("queued", "running"):
                    if variation.get("status") == "running":
                        variation["status"] = "interrupted"
                        variation["finished"] = variation.get("finished") or now_iso()
                    elif meta.get("status") == "interrupted":
                        variation["status"] = "interrupted"
                        variation["finished"] = variation.get("finished") or now_iso()
        meta.setdefault("log", [])
        meta.setdefault("log_version", 0)
        meta.setdefault("log_start", 0)
        meta.setdefault("artifacts", [])
        meta.setdefault("cancel_requested", False)
        meta.setdefault("command", [])
        meta.setdefault("origin", "ui")
        meta.setdefault("phases", [])
        meta.setdefault("command_index", 0)
        meta.setdefault("phase_started", None)
        meta.setdefault("progress", None)
        meta.setdefault("started_ts", None)
        job_dir = str(meta.get("job_dir") or "")
        if not job_dir or not os.path.isabs(job_dir):
            job_dir = os.path.dirname(meta_path)
        job_dir = os.path.abspath(job_dir)
        meta["job_dir"] = job_dir
        tool_id = str(meta.get("tool") or "")
        if not meta.get("title"):
            meta["title"] = self._derive_job_title(
                tool_id, meta.get("values") or {}
            )
        tool_patterns = (self.tools.get(tool_id) or {}).get("artifacts") or []
        for artifact in meta["artifacts"]:
            if not isinstance(artifact, dict):
                continue
            artifact.setdefault("primary", False)
            artifact_name = str(artifact.get("name") or artifact.get("path") or "")
            computed_internal = (not bool(artifact.get("primary"))) and self._artifact_internal_for(
                artifact_name, tool_patterns
            )
            if computed_internal or not isinstance(artifact.get("internal"), bool):
                artifact["internal"] = computed_internal
            path = artifact.get("path")
            if not path and artifact.get("name"):
                path = os.path.join(job_dir, str(artifact["name"]))
            if path:
                path = str(path)
                if not os.path.isabs(path):
                    path = os.path.join(job_dir, path)
                artifact["path"] = os.path.abspath(path)
                # Keep name/url aligned with the actual published file: older
                # variation jobs could share the same artifact name while the
                # unique published path had a -2/-3 suffix.
                published_name = os.path.basename(artifact["path"])
                if published_name and artifact.get("name") != published_name:
                    artifact["name"] = published_name
                    artifact["url"] = (
                        f"/api/jobs/{meta.get('id')}/files/"
                        f"{urllib.parse.quote(published_name)}"
                    )
                if os.path.isfile(artifact["path"]):
                    analysis = self._inspect_file(artifact["path"])
                    artifact["capabilities"] = list(analysis.get("capabilities") or [])
                else:
                    artifact["capabilities"] = []
            else:
                artifact["capabilities"] = []
        return meta

    @staticmethod
    def _is_internal_step_meta(meta: dict[str, Any]) -> bool:
        return (
            str(meta.get("kind") or "") == "step"
            or str(meta.get("tool") or "").startswith("script.")
        )

    def _load_history_new(self) -> None:
        """Incremental rescan: jobs created outside this process (by the CLI)
        enter memory — and CLI `queued` jobs are adopted by the server queue."""
        for meta_path in sorted(glob.glob(os.path.join(self.jobs_dir, "*", "meta.json"))):
            job_id = os.path.basename(os.path.dirname(meta_path))
            if job_id in self.jobs:
                continue
            try:
                with open(meta_path, encoding="utf-8") as handle:
                    meta = json.load(handle)
            except Exception:
                continue
            if self._is_internal_step_meta(meta):
                continue
            meta = self._normalize_meta(meta, meta_path)
            if meta is None:
                continue
            if self._purge_legacy_ardy_exports(meta):
                self._save_meta(meta)
            self.jobs[meta["id"]] = meta
            self.order.append(meta["id"])

    def _load_history(self) -> None:
        metas: list[tuple[float, dict[str, Any]]] = []
        for meta_path in glob.glob(os.path.join(self.jobs_dir, "*", "meta.json")):
            try:
                with open(meta_path, encoding="utf-8") as handle:
                    meta = json.load(handle)
            except Exception:
                continue
            if self._is_internal_step_meta(meta):
                continue
            meta = self._normalize_meta(meta, meta_path)
            if meta is None:
                continue
            if self._purge_legacy_ardy_exports(meta):
                self._save_meta(meta)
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

    def _derive_job_title(self, tool_id: str, values: dict[str, Any]) -> str:
        tool_cfg = self.tools.get(tool_id) or {}
        raw_values = values if isinstance(values, dict) else {}
        with self.lock:
            auto_naming = bool((self.ui_state.get("naming") or {}).get("auto", True))
        module = self._naming_module() if auto_naming else None
        if module is not None:
            try:
                title = module.derive_job_title(
                    tool_id,
                    tool_cfg,
                    raw_values,
                    [],
                    self._job_context_for(tool_cfg, raw_values),
                )
                if title:
                    return clean_job_title(title)
            except Exception:
                pass
        for name in ("prompt", "text", "sample_query", "lyrics"):
            value = raw_values.get(name)
            if isinstance(value, (str, int, float)) and str(value).strip():
                title = clean_job_title(value)
                if title:
                    return title
        fields = tool_cfg.get("fields") or []
        keywords = ("prompt", "text", "description", "lyrics", "lyric", "instruction", "query", "name")
        for field in fields:
            if field.get("type") not in ("textarea", "text"):
                continue
            name = str(field.get("name") or "")
            label = str(field.get("label") or "").lower()
            if not any(key in name.lower() or key in label for key in keywords):
                continue
            value = raw_values.get(name)
            if isinstance(value, str) and value.strip():
                title = clean_job_title(value)
                if title:
                    return title
        for field in fields:
            if field.get("type") != "file":
                continue
            value = raw_values.get(field.get("name") or "")
            if not isinstance(value, str) or not value.strip():
                continue
            base = UUID_PREFIX_RE.sub("", os.path.basename(value))
            stem = os.path.splitext(base)[0] or base
            title = clean_job_title(stem)
            if title:
                return title
        for name in ("target_name", "source_name", "source_rig", "catalog_key"):
            value = raw_values.get(name)
            if isinstance(value, str) and value.strip():
                title = clean_job_title(value)
                if title:
                    return title
        for name in ("source_job", "reference_job"):
            ref_id = raw_values.get(name)
            ref = self.jobs.get(str(ref_id)) if ref_id else None
            if ref:
                title = clean_job_title(ref.get("title") or ref.get("label") or "")
                if title:
                    return title
        return str(tool_cfg.get("label") or tool_id)

    def _job_title(self, job: dict[str, Any]) -> str:
        title = job.get("title")
        if title:
            return str(title)
        return self._derive_job_title(
            str(job.get("tool") or ""), job.get("values") or {}
        )

    @staticmethod
    def _public_artifact(artifact: dict[str, Any]) -> dict[str, Any]:
        keys = (
            "name", "type", "size", "mime", "url", "path", "primary",
            "internal", "title", "title_source", "role", "variation",
            "animation_id", "animation_index", "animation_name", "capabilities",
        )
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
        tokens = list(getattr(self, "pending_tokens", []))
        active_ahead = 1 if getattr(self, "current_id", None) else 0
        for index, token in enumerate(tokens):
            if token[0] == job_id:
                return index + 1 + active_ahead
        position = 1
        for other_id in self.order:
            if other_id == job_id:
                break
            if self.jobs.get(other_id, {}).get("status") in ("queued",):
                position += 1
        return position

    # ------------------------------------------------------------- progress
    def _load_progress_estimates(self) -> dict[str, list[float]]:
        try:
            with open(self.progress_estimates_path, encoding="utf-8") as handle:
                data = json.load(handle)
        except Exception:
            return {}
        phases = data.get("phases") if isinstance(data, dict) else None
        if not isinstance(phases, dict):
            return {}
        estimates: dict[str, list[float]] = {}
        for key, samples in phases.items():
            if not isinstance(samples, list):
                continue
            values = [
                float(value)
                for value in samples
                if isinstance(value, (int, float)) and value > 0
            ]
            if values:
                estimates[str(key)] = values[-10:]
        return estimates

    def _save_progress_estimates(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.progress_estimates_path), exist_ok=True)
            tmp = self.progress_estimates_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as handle:
                json.dump({"version": 1, "phases": self.progress_estimates}, handle)
            os.replace(tmp, self.progress_estimates_path)
        except OSError:
            pass

    def _record_phase_duration(self, tool: str, label: str, seconds: float) -> None:
        if not label or seconds <= 0:
            return
        samples = self.progress_estimates.setdefault(f"{tool}|{label}", [])
        samples.append(round(float(seconds), 2))
        del samples[:-10]
        self._save_progress_estimates()

    def _phase_estimate(self, tool: str, label: str) -> float | None:
        samples = self.progress_estimates.get(f"{tool}|{label}") or []
        if not samples:
            return None
        return sum(samples) / len(samples)

    def _estimate_eta(
        self,
        job: dict[str, Any],
        index: int,
        weights: list[float],
        total: float,
        done: float,
        fraction: float,
        overall: float,
        engine_eta: float | None,
        elapsed: float,
    ) -> int | None:
        tool = str(job.get("tool") or "")
        phases = job.get("phases") or []
        remaining = max(0.0, total - (done + fraction * weights[index]))
        tail = 0.0
        for phase in phases[index + 1:]:
            tail += self._phase_estimate(tool, str(phase.get("label") or "")) or 0.0
        if engine_eta is not None:
            phase_elapsed = time.time() - float(job.get("phase_started") or time.time())
            per_weight = (
                phase_elapsed / (fraction * weights[index])
                if fraction > 0 and phase_elapsed > 0
                else None
            )
            if per_weight is not None:
                tail = remaining * per_weight
            return max(0, int(round(engine_eta + tail)))
        if overall >= 3.0 and elapsed >= 5.0:
            return max(0, int(round(elapsed * (100.0 - overall) / overall)))
        if fraction > 0 and remaining > 0 and elapsed > 0:
            covered = done + fraction * weights[index]
            if covered > 0:
                tail = max(tail, elapsed * remaining / covered)
        return int(round(tail)) if tail > 0 else None

    def _apply_progress(self, job: dict[str, Any], update: ProgressUpdate) -> None:
        with self.lock:
            phases = job.get("phases") or []
            weights = [max(0.0001, float(p.get("weight") or 1.0)) for p in phases] or [1.0]
            total = sum(weights)
            index = int(job.get("command_index") or 0)
            index = max(0, min(index, len(weights) - 1))
            done = sum(weights[:index])
            progress = job.get("progress")
            if not isinstance(progress, dict):
                progress = {}
            label_only = update.percent is None and update.step is None
            if label_only:
                overall = float(progress.get("percent") or 0.0)
                fraction = 0.0
            else:
                fraction = (
                    max(0.0, min(1.0, update.percent / 100.0))
                    if update.percent is not None
                    else 0.0
                )
                overall = (done + fraction * weights[index]) / total * 100.0
                progress["percent"] = round(overall, 1)
                progress["indeterminate"] = update.percent is None
            if update.label:
                progress["phase"] = update.label
            elif not progress.get("phase") and index < len(phases):
                progress["phase"] = str(phases[index].get("label") or "")
            progress["phase_index"] = index + 1
            progress["phase_total"] = len(weights)
            if update.step is not None:
                progress["step"] = update.step
            if update.steps is not None:
                progress["steps"] = update.steps
            if update.rate is not None:
                progress["rate"] = update.rate
            if not label_only:
                now = time.time()
                started_ts = float(job.get("started_ts") or now)
                eta = self._estimate_eta(
                    job, index, weights, total, done, fraction, overall,
                    update.eta, now - started_ts,
                )
                progress["eta"] = eta
                progress["eta_source"] = (
                    "engine" if update.eta is not None
                    else ("estimate" if eta is not None else None)
                )
            progress["updated"] = now_iso()
            job["progress"] = progress
            self.condition.notify_all()

    def _complete_phase(self, job: dict[str, Any], index: int) -> None:
        with self.lock:
            phases = job.get("phases") or []
            started = float(job.get("phase_started") or 0)
            if index < len(phases) and started:
                self._record_phase_duration(
                    str(job.get("tool") or ""),
                    str(phases[index].get("label") or ""),
                    time.time() - started,
                )
            job["command_index"] = index + 1
            job["phase_started"] = time.time()
            self.condition.notify_all()

    def _finish_progress(self, job: dict[str, Any], status: str) -> None:
        with self.lock:
            progress = job.get("progress")
            if not isinstance(progress, dict):
                if status != "done":
                    return
                progress = {}
            if status == "done":
                progress["percent"] = 100.0
                progress["eta"] = 0
                progress["indeterminate"] = False
            else:
                progress["eta"] = None
            progress["updated"] = now_iso()
            job["progress"] = progress
            self.condition.notify_all()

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
                "title": self._job_title(job),
                "title_source": job.get("title_source"),
                "stage": job.get("stage", ""),
                "pipeline_id": job.get("pipeline_id"),
                "parent_job_id": job.get("parent_job_id"),
                "origin": job.get("origin", "ui"),
                "kind": job.get("kind", "tool"),
                "thumbnail_url": (job.get("thumbnail") or {}).get("url"),
                "status": job.get("status", "queued"),
                "created": job.get("created"),
                "updated": job.get("updated"),
                "started": job.get("started"),
                "finished": job.get("finished"),
                "queue_position": self._queue_position(job_id),
                "progress": job.get("progress"),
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
                "preview": self._live_preview_info(job),
                "variations": self._public_variations(job),
                "variation_count": len(job.get("variations") or []),
                "ardy_editor": isinstance(job.get("variations"), list),
                "log": log,
                "log_version": job.get("log_version", 0),
            }

    def _job_summary(self, job: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": job["id"],
            "tool": job["tool"],
            "label": job.get("label", job["tool"]),
            "title": self._job_title(job),
            "title_source": job.get("title_source"),
            "stage": job.get("stage", ""),
            "pipeline_id": job.get("pipeline_id"),
            "parent_job_id": job.get("parent_job_id"),
            "origin": job.get("origin", "ui"),
            "kind": job.get("kind", "tool"),
            "thumbnail_url": (job.get("thumbnail") or {}).get("url"),
            "status": job.get("status", "queued"),
            "created": job.get("created"),
            "updated": job.get("updated"),
            "started": job.get("started"),
            "queue_position": self._queue_position(job["id"]),
            "progress": job.get("progress"),
            "workspace": job.get("workspace"),
            "outputs_dir": job.get("outputs_dir"),
            "values": job.get("values", {}),
            "artifacts": self._public_artifacts(job),
            "variations": self._public_variations(job),
            "variation_count": len(job.get("variations") or []),
            "ardy_editor": isinstance(job.get("variations"), list),
            "error": job.get("error"),
        }

    def list_jobs(
        self,
        limit: int | None = None,
        offset: int = 0,
        terminal: bool = False,
    ) -> dict[str, Any]:
        """List job summaries, newest-first.

        Without `limit`: returns everything (compat: UI polling and tests). With
        `limit`/`offset`: paginates on the server; `terminal=1` restricts to
        finished history. Returns {"jobs": [...], "total": N} — `total` counts
        the full filtered set so the client can compute "has more".
        """
        with self.lock:
            self._write_heartbeat()
            self._load_history_new()
            summaries = []
            for job_id in reversed(self.order):
                job = self.jobs[job_id]
                if job.get("kind") == "step" or str(job.get("tool") or "").startswith("script."):
                    continue
                if terminal and job.get("status", "queued") not in ("done", "error", "canceled", "interrupted"):
                    continue
                summaries.append(self._job_summary(job))
            total = len(summaries)
            summaries.sort(key=lambda item: item.get("created") or "", reverse=True)
            if limit is not None:
                start = max(0, offset)
                summaries = summaries[start : start + max(0, limit)]
            return {"jobs": summaries, "total": total}

    @staticmethod
    def _visible_artifacts(job: dict[str, Any]) -> list[dict[str, Any]]:
        media_types = ("image", "audio", "model")
        artifacts = [
            artifact
            for artifact in job.get("artifacts") or []
            if isinstance(artifact, dict)
            and not artifact.get("internal")
            and artifact.get("type") in media_types
        ]
        if job.get("tool") == "model3d.background":
            artifacts = [artifact for artifact in artifacts if artifact.get("type") == "image"]
        return artifacts

    @classmethod
    def _artifacts_for_asset_filter(
        cls, job: dict[str, Any], filter_name: str
    ) -> list[dict[str, Any]]:
        artifacts = cls._visible_artifacts(job)
        if filter_name in ("", "file"):
            return artifacts if filter_name == "" else []
        return [artifact for artifact in artifacts if artifact.get("type") == filter_name]

    def list_asset_jobs(
        self,
        limit: int = 10,
        offset: int = 0,
        filter_name: str = "",
        favorites_only: bool = False,
        tool: str = "",
        capability: str = "",
        search: str = "",
        pipeline_id: str = "",
        has_artifacts: bool = False,
        all_artifacts: bool = False,
    ) -> dict[str, Any]:
        """Assets grid paginated on the server (one card per job)."""
        if filter_name not in ("", "image", "audio", "model", "file"):
            raise ValueError(tr("Invalid asset filter"))
        needle = str(search or "").strip().lower()

        def asset_artifacts(job: dict[str, Any]) -> list[dict[str, Any]]:
            if not all_artifacts:
                return self._artifacts_for_asset_filter(job, filter_name)
            items = [
                artifact
                for artifact in (job.get("artifacts") or [])
                if isinstance(artifact, dict)
                and not artifact.get("internal")
                and artifact.get("type") in ("image", "audio", "model", "file")
            ]
            if filter_name == "file":
                return [item for item in items if item.get("type") == "file"]
            if filter_name:
                return [item for item in items if item.get("type") == filter_name]
            return items
        with self.lock:
            self._write_heartbeat()
            self._load_history_new()
            favorites = self.ui_state.get("favorites") or {}
            matching: list[dict[str, Any]] = []
            for job_id in reversed(self.order):
                job = self.jobs.get(job_id)
                if not job:
                    continue
                if job.get("kind") == "step" or str(job.get("tool") or "").startswith("script."):
                    continue
                if favorites_only and not favorites.get(job_id):
                    continue
                if tool and str(job.get("tool") or "") != tool:
                    continue
                if pipeline_id and str(job.get("pipeline_id") or "") != pipeline_id:
                    continue
                artifacts = asset_artifacts(job)
                if capability:
                    artifacts = [
                        artifact for artifact in artifacts
                        if capability in (artifact.get("capabilities") or [])
                    ]
                if needle:
                    haystack = " ".join(
                        [
                            str(job.get("title") or ""),
                            str(job.get("tool") or ""),
                            json.dumps(job.get("values") or {}, ensure_ascii=False),
                        ]
                        + [
                            " ".join(
                                [
                                    str(artifact.get("name") or ""),
                                    str(artifact.get("type") or ""),
                                    " ".join(artifact.get("capabilities") or []),
                                ]
                            )
                            for artifact in artifacts
                        ]
                    ).lower()
                    if needle not in haystack:
                        continue
                busy = job.get("status", "queued") in ("queued", "running")
                if busy:
                    artifacts = asset_artifacts(job)
                    if capability:
                        artifacts = [a for a in artifacts if capability in (a.get("capabilities") or [])]
                    if filter_name == "" and not capability and not needle and not has_artifacts:
                        matching.append(self._job_summary(job))
                    elif artifacts and (has_artifacts or capability or needle or filter_name):
                        matching.append(self._job_summary(job))
                    continue
                if has_artifacts and not artifacts:
                    continue
                if artifacts or (
                    filter_name == ""
                    and not capability
                    and not needle
                    and not has_artifacts
                ):
                    matching.append(self._job_summary(job))
            total = len(matching)
            matching.sort(key=lambda item: item.get("created") or "", reverse=True)
            start = max(0, offset)
            page = matching[start : start + max(0, limit)]
            return {"jobs": page, "total": total}

    _IMAGE_ACCEPT_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".avif", ".tif", ".tiff"}
    _AUDIO_ACCEPT_EXTS = {".wav", ".wav32", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a"}
    _MODEL_ACCEPT_EXTS = {".glb", ".gltf", ".obj", ".ply", ".fbx"}

    def _inspect_file(self, path: str) -> dict[str, Any]:
        path = os.path.abspath(path)
        try:
            stat = os.stat(path)
            key: tuple[Any, ...] = (
                path,
                int(stat.st_size),
                int(stat.st_mtime_ns),
                int(stat.st_ctime_ns),
                int(stat.st_ino),
            )
        except OSError:
            key = (path, "missing")
        with self.inspection_lock:
            cached = self._inspection_cache.get(key)
        if cached is not None:
            return cached
        analysis = inspect_asset(path)
        with self.inspection_lock:
            if len(self._inspection_cache) > 2048:
                self._inspection_cache.clear()
            self._inspection_cache[key] = analysis
        return analysis

    def _display_file_name(self, path: str) -> str:
        base = os.path.basename(path)
        if is_within(self.uploads_dir, os.path.abspath(path)):
            return re.sub(r"^[0-9a-f]{32}-", "", base, flags=re.IGNORECASE)
        return base

    @classmethod
    def _accept_constraints(cls, field: dict[str, Any]) -> tuple[set[str], set[str]]:
        exts: set[str] = set()
        kinds: set[str] = set()
        raw = str(field.get("accept") or "")
        for token in (item.strip().lower() for item in raw.split(",")):
            if not token:
                continue
            if token.startswith("."):
                exts.add(token)
            elif token.startswith("image/"):
                kinds.add("image")
            elif token.startswith("audio/"):
                kinds.add("audio")
            elif token.startswith("model/"):
                kinds.add("model")
            elif token in ("application/json", "text/json"):
                kinds.add("json")
        if not exts and not kinds:
            lowered = raw.lower()
            if "image/" in lowered:
                kinds.add("image")
            if "audio/" in lowered:
                kinds.add("audio")
        return exts, kinds

    @classmethod
    def _required_capabilities(cls, field: dict[str, Any]) -> list[str]:
        explicit = field.get("requires_capabilities")
        if isinstance(explicit, list):
            return [str(item) for item in explicit if str(item).strip()]
        exts, kinds = cls._accept_constraints(field)
        required: list[str] = []
        if "image" in kinds or exts & cls._IMAGE_ACCEPT_EXTS:
            required.append("image")
        if "audio" in kinds or exts & cls._AUDIO_ACCEPT_EXTS:
            required.append("audio")
        if "model" in kinds or exts & cls._MODEL_ACCEPT_EXTS:
            required.append("model")
        if "json" in kinds or (exts == {".json"}):
            required.append("json")
        return required

    def _validate_file_for_field(
        self, path: str, field: dict[str, Any], tool_cfg: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        label = str(field.get("label") or field.get("name") or "file")
        path = os.path.abspath(path)
        if not self._is_input_path(path):
            raise ValueError(
                tr("Input file is outside the allowed folders: {name}", name=field.get("name", label))
            )
        if not os.path.isfile(path):
            raise ValueError(
                tr("Input file not found: {name}", name=field.get("name", label))
            )
        analysis = self._inspect_file(path)
        filename = self._display_file_name(path)
        exts, kinds = self._accept_constraints(field)
        ext = os.path.splitext(filename)[1].lower()
        if exts and ext not in exts:
            raise ValueError(tr("Invalid file type for {field}: {name}", field=label, name=filename))
        if kinds and analysis.get("kind") not in kinds:
            raise ValueError(tr("Invalid file type for {field}: {name}", field=label, name=filename))
        if not analysis.get("valid"):
            reason = str(analysis.get("error") or tr("Unsupported file type: {name}", name=filename))
            raise ValueError(tr("Invalid file for {field}: {reason}", field=label, reason=reason))
        required = self._required_capabilities(field)
        missing = missing_capabilities(analysis, required)
        if missing:
            raise ValueError(
                tr(
                    "File {name} is not compatible with {field}: missing {missing}",
                    name=filename,
                    field=label,
                    missing=", ".join(missing),
                )
            )
        return analysis

    def validate_file_for_tool_field(
        self, path: str, tool_id: str, field_name: str
    ) -> dict[str, Any]:
        tool_cfg = self.tools.get(tool_id)
        if not tool_cfg:
            raise ValueError(tr("Unknown tool: {tool}", tool=tool_id))
        field = next(
            (
                item
                for item in (tool_cfg.get("fields") or [])
                if isinstance(item, dict) and item.get("name") == field_name
            ),
            None,
        )
        if field is None or field.get("type") != "file":
            raise ValueError(tr("Invalid field"))
        return self._validate_file_for_field(path, field, tool_cfg)

    def upload_path(
        self,
        name: str,
        data: bytes,
        tool_id: str = "",
        field_name: str = "",
    ) -> dict[str, Any]:
        """Grava um upload em `uploads/`, reaproveitando o arquivo de mesmo conteúdo.

        O nome carrega o digest do conteúdo: enviar o mesmo arquivo (mesmo nome)
        de novo devolve o caminho já existente em vez de duplicar os bytes.
        """
        name = safe_name(name)
        digest = hashlib.sha256(data).hexdigest()[:32]
        stored = f"{digest}-{name}"
        path = os.path.join(self.uploads_dir, stored)
        with self.upload_lock:
            if not os.path.isfile(path):
                tmp = f"{path}.{uuid.uuid4().hex}.tmp"
                with open(tmp, "wb") as handle:
                    handle.write(data)
                os.replace(tmp, path)
        if tool_id or field_name:
            if not tool_id or not field_name:
                raise ValueError(tr("Invalid field"))
            self.validate_file_for_tool_field(path, tool_id, field_name)
        analysis = self._inspect_file(path)
        return {
            "path": path,
            "name": name,
            "size": len(data),
            "analysis": analysis,
        }

    def attach_input(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Reaproveita um arquivo já existente como entrada, sem copiar.

        Aceita `{job_id, field}` (entrada usada por um job) ou
        `{job_id, artifact}` (artefato publicado por um job). O caminho
        retornado é o arquivo original, dentro de `outputs/` ou do job dir.
        """
        if not isinstance(payload, dict):
            raise ValueError(tr("Invalid field"))
        job_id = str(payload.get("job_id") or "").strip()
        with self.lock:
            known = job_id in self.jobs
        if not job_id or not known:
            raise ValueError(tr("Job not found"))
        field_name = str(payload.get("field") or "").strip()
        artifact_name = str(payload.get("artifact") or "").strip()
        if field_name:
            try:
                index = int(payload.get("index", 0))
            except (TypeError, ValueError):
                raise ValueError(tr("Invalid field")) from None
            resolved = self.input_file(job_id, field_name, index=index)
            if resolved is None:
                raise ValueError(tr("Input file not found"))
            path = resolved[0]
        elif artifact_name:
            path = self.artifact_path(job_id, artifact_name)
            if path is None:
                raise ValueError(tr("File not found"))
        else:
            raise ValueError(tr("Invalid field"))
        path = os.path.abspath(path)
        target_tool = str(payload.get("target_tool") or payload.get("tool") or "").strip()
        target_field = str(payload.get("target_field") or "").strip()
        if target_tool or target_field:
            if not target_tool or not target_field:
                raise ValueError(tr("Invalid field"))
            self.validate_file_for_tool_field(path, target_tool, target_field)
        analysis = self._inspect_file(path)
        return {
            "path": path,
            "name": os.path.basename(path),
            "size": file_size(path),
            "analysis": analysis,
        }

    def _input_roots(self) -> list[str]:
        """Diretórios de onde entradas de jobs podem vir (uploads e saídas)."""
        roots = [self.uploads_dir, self.outputs_dir, self.jobs_dir]
        scripts = getattr(self, "scripts", None)
        if scripts is not None:
            roots.append(str(scripts.runs_dir))
        for job in self.jobs.values():
            for key in ("job_dir", "outputs_dir"):
                value = job.get(key)
                if value:
                    roots.append(str(value))
            workspace = job.get("workspace")
            if workspace:
                roots.append(os.path.join(str(workspace), WORKSPACE_DIR_NAME, "outputs"))
                roots.append(os.path.join(str(workspace), WORKSPACE_DIR_NAME, "uploads"))
        return list(dict.fromkeys(roots))

    def _is_input_path(self, path: str) -> bool:
        return any(is_within(root, path) for root in self._input_roots())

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
            raise ValueError(tr("Invalid preset"))
        mapping = payload.get("map")
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError(tr("Empty bone mapping"))
        preset_id = str(payload.get("id") or "").strip() or uuid.uuid4().hex[:12]
        path = self._preset_path(preset_id)
        if path is None:
            raise ValueError(tr("Invalid preset id"))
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
        """Register an artifact generated in the browser (e.g. animated GLB).

        Tools with `ui.client = true` do not run the CLI; the frontend produces
        the file and sends it here so it enters history/assets as a `done` job.
        """
        tool_cfg = self.tools.get(tool_id)
        if not tool_cfg:
            raise ValueError(tr("Unknown tool: {tool}", tool=tool_id))
        if not (tool_cfg.get("ui") or {}).get("client"):
            raise ValueError(tr("Tool does not accept browser artifacts: {tool}", tool=tool_id))
        if not data:
            raise ValueError(tr("Empty file"))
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
            "title": self._derive_job_title(tool_id, client_meta),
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
        planned = self._plan_artifacts(job, tool_cfg)
        asset_names = self._apply_ai_names(job, tool_cfg, planned)
        artifacts, errors = self._publish_artifacts(job, tool_cfg, planned, asset_names)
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
                raise ValueError(tr("Required field: {field}", field=field.get("label", name)))
            if field.get("type") == "file" and value:
                items = value if isinstance(value, list) else [value]
                for item in items:
                    if item is None or str(item).strip() == "":
                        continue
                    self._validate_file_for_field(str(item), field, tool_cfg)
            if field.get("type") == "job" and value:
                job_id = str(value)
                with self.lock:
                    ref_job = self.jobs.get(job_id)
                if ref_job is None:
                    raise ValueError(tr("Source job not found: {job}", job=job_id))
                required = self._required_capabilities(field) or ["model"]
                compatible = False
                for artifact in self._visible_artifacts(ref_job):
                    artifact_path = artifact.get("path")
                    if not artifact_path or not os.path.isfile(str(artifact_path)):
                        continue
                    analysis = self._inspect_file(str(artifact_path))
                    if not analysis.get("valid"):
                        continue
                    if not missing_capabilities(analysis, required):
                        compatible = True
                        break
                if not compatible:
                    raise ValueError(
                        tr(
                            "Referenced job has no compatible asset for {field}: {job}",
                            field=field.get("label", name),
                            job=job_id,
                        )
                    )

        # Conditional validation of the texture stage (native shape x external mesh).
        if str(tool_cfg.get("stage") or "") == "texture":
            mode = str(values.get("texture_mode") or "shape")
            if mode == "shape":
                if not values.get("source_job"):
                    raise ValueError(tr("Select a source shape"))
            elif mode == "mesh":
                if not values.get("mesh"):
                    raise ValueError(tr("Upload a mesh to texture"))
                if not values.get("reference_job") and not values.get("reference_image"):
                    raise ValueError(tr("Provide a reference (image or source job)"))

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
    ) -> "BuiltCommands":
        fields: list[dict[str, Any]] = list(tool_cfg.get("fields") or [])
        by_name = {field["name"]: field for field in fields}
        steps = tool_cfg.get("pipeline")
        if not steps:
            steps = [{"command": tool_cfg.get("command", []), "exec": tool_cfg.get("exec")}]

        output_path = os.path.join(job_dir, f"output.{self._ext_for(tool_cfg, values)}")
        ctx = AdapterContext(
            runtime=self.runtime,
            tool_cfg=tool_cfg,
            values=values,
            advanced=advanced,
            job_dir=job_dir,
            output=output_path,
        )
        commands: list[ToolCommand] = []
        labels: list[str] = []
        exec_tools: list[str] = []
        output_handled = False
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
            exec_spec = step.get("exec") or {}
            exec_tool = str(exec_spec.get("tool") or "")
            if not exec_tool:
                raise ValueError("tool step has no exec mapping")
            exec_tools.append(exec_tool)

            adapter = None if self.mock else native_adapter_for(exec_tool)
            base_label = " ".join(str(part) for part in (step.get("command") or [])) or exec_tool
            if adapter is not None:
                step_args = field_args(
                    tool_cfg, values, {field["name"] for field in selected}
                )
                produced = adapter.commands_for_step(ctx, exec_spec, step, step_args)
                for offset, command in enumerate(produced):
                    commands.append(command)
                    labels.append(
                        self._phase_label(base_label, command.argv, offset, len(produced))
                    )
                output_handled = output_handled or bool(
                    getattr(adapter, "handles_output", False)
                )
                continue

            cmd = [self.runtime.binary(exec_tool)] + [
                str(part) for part in (exec_spec.get("args") or [])
            ]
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
            commands.append(ToolCommand(cmd))
            labels.append(base_label)

        if advanced and advanced.strip() and commands:
            commands[-1].argv.extend(shlex.split(advanced))

        output_cfg = tool_cfg.get("output") or {}
        if not output_handled and not output_cfg.get("none") and commands:
            if output_cfg.get("positional"):
                commands[-1].argv.append(output_path)
            else:
                commands[-1].argv.extend([str(output_cfg.get("arg") or "-o"), output_path])
        return BuiltCommands(commands, output_path, exec_tools, labels)

    @staticmethod
    def _phase_label(base: str, argv: list[str], offset: int, count: int) -> str:
        """Human label for one command of a pipeline step."""
        if count <= 1:
            return base
        action = ""
        for token in ("background", "shape", "texture", "post"):
            if token in argv:
                action = token
                break
        if not action:
            for part in argv:
                name = os.path.basename(str(part))
                if name.endswith(".py"):
                    action = os.path.splitext(name)[0]
                    break
        if not action:
            action = f"{offset + 1}/{count}"
        return f"{base} · {action}" if base else action

    def _build_command(
        self,
        tool_cfg: dict[str, Any],
        values: dict[str, Any],
        advanced: str,
        job_dir: str,
    ) -> tuple[list[str], str]:
        """Compatibility: returns the first command of a tool."""
        built = self._build_commands(tool_cfg, values, advanced, job_dir)
        return (built.commands[0].argv if built.commands else []), built.output

    @staticmethod
    def _public_variations(job: dict[str, Any]) -> list[dict[str, Any]]:
        variations = job.get("variations")
        if not isinstance(variations, list):
            return []
        keys = (
            "seq", "kind", "animation_id", "animation_index", "requested",
            "status", "error", "created", "started", "finished",
            "returncode", "progress",
        )
        out: list[dict[str, Any]] = []
        for variation in variations:
            if not isinstance(variation, dict):
                continue
            if str(variation.get("kind") or "") == "export":
                continue
            out.append({key: variation.get(key) for key in keys if key in variation})
        return out

    @staticmethod
    def _manifest_info(
        values: dict[str, Any],
    ) -> tuple[str, str | None, list[str], int | None]:
        raw = values.get("variation")
        kind = "generate"
        animation_id: str | None = None
        requested: list[str] = []
        animation_index: int | None = None
        data: Any = None
        if isinstance(raw, str) and raw and os.path.isfile(raw):
            try:
                with open(raw, encoding="utf-8") as handle:
                    data = json.load(handle)
            except Exception:
                data = None
        if isinstance(data, dict):
            kind = str(data.get("kind") or "generate")
            value = data.get("animationId")
            if isinstance(value, str) and value:
                animation_id = value
            req = data.get("requested")
            if isinstance(req, list):
                requested = [str(item) for item in req if isinstance(item, str)]
            if not animation_id and requested:
                animation_id = requested[0]
            animations = data.get("animations")
            if isinstance(animations, list) and animation_id:
                for index, item in enumerate(animations):
                    if isinstance(item, dict) and str(item.get("id") or "") == animation_id:
                        animation_index = index
                        break
        return kind, animation_id, requested, animation_index

    _RUNTIME_ASSET_TOOLS = {
        "vegetation.create": ("treegen",),
        "vegetation.ground": ("treegen",),
        "vegetation.tree": ("treegen",),
        "character.create": ("character",),
        "animation.ardy": ("ardy", "meshtools"),
        "animation.retarget": ("meshtools",),
        "mesh.cleanup": ("meshtools",),
        "mesh.retopo": ("meshtools",),
        "mesh.postprocess": ("meshtools",),
        "mesh.lod": ("meshtools",),
        "mesh.inspect": ("meshtools",),
        "mesh.reattach": ("meshtools",),
        "model3d.background": ("birefnet",),
    }

    # ------------------------------------------------------------ vegetation
    def _vegetation_payload_file(self, name: str) -> str:
        payload = self.runtime.payload("treegen")
        path = os.path.join(payload, name)
        if not os.path.isfile(path):
            raise RuntimeError(
                "treegen runtime is not installed "
                "(run `aigametools deps install treegen --parts runtime`)"
            )
        return path

    def _vegetation_json(self, name: str) -> Any:
        path = self._vegetation_payload_file(name)
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    def vegetation_catalog(self, query: dict[str, Any] | None = None) -> dict[str, Any]:
        params = query or {}
        records = self._vegetation_json("catalog.json")
        if not isinstance(records, list):
            raise RuntimeError("invalid treegen catalog data")
        kind = str(params.get("kind") or "").strip().lower()
        if kind == "bush":
            kind = "shrub"
        variant = str(params.get("variant") or "").strip().lower()
        scope = str(params.get("scope") or "all").strip().lower()
        if scope not in VEGETATION_CATALOG_SCOPES:
            raise ValueError(
                f"Unknown catalog scope: {scope}. Use: {', '.join(VEGETATION_CATALOG_SCOPES)}"
            )
        tags = params.get("tags") or []
        if isinstance(tags, str):
            tags = [part.strip().lower() for part in tags.split(",") if part.strip()]
        else:
            tags = [str(tag).strip().lower() for tag in tags if str(tag).strip()]
        any_tags = params.get("anyTags") or params.get("any_tags") or []
        if isinstance(any_tags, str):
            any_tags = [part.strip().lower() for part in any_tags.split(",") if part.strip()]
        else:
            any_tags = [str(tag).strip().lower() for tag in any_tags if str(tag).strip()]
        exclude_tags = params.get("excludeTags") or params.get("exclude_tags") or []
        if isinstance(exclude_tags, str):
            exclude_tags = [part.strip().lower() for part in exclude_tags.split(",") if part.strip()]
        else:
            exclude_tags = [str(tag).strip().lower() for tag in exclude_tags if str(tag).strip()]
        text = str(params.get("q") or params.get("query") or params.get("search") or "").strip().lower()
        terms = [part for part in text.replace("-", " ").split() if part]
        matched: list[dict[str, Any]] = []
        kinds: set[str] = set()
        for item in records:
            if not isinstance(item, dict):
                continue
            item_kind = str(item.get("kind") or "").lower()
            if scope == "rocks" and item_kind != "rock":
                continue
            if scope == "scenery" and item_kind not in VEGETATION_SCENERY_KINDS:
                continue
            if scope == "plants" and (
                item_kind == "rock" or item_kind in VEGETATION_SCENERY_KINDS
            ):
                continue
            if item_kind:
                kinds.add(item_kind)
            if kind and item_kind != kind:
                continue
            if variant and variant not in [str(var).lower() for var in item.get("variants") or []]:
                continue
            item_tags = [str(tag).lower() for tag in item.get("tags") or []]
            if any_tags and not any(tag in item_tags for tag in any_tags):
                continue
            if exclude_tags and any(tag in item_tags for tag in exclude_tags):
                continue
            if tags and not all(tag in item_tags for tag in tags):
                continue
            if terms:
                haystack = " ".join(
                    str(part or "")
                    for part in [
                        item.get("name"),
                        item.get("botanicalName"),
                        item.get("type"),
                        item.get("alias"),
                        " ".join(str(tag) for tag in item_tags),
                        " ".join(str(part) for part in item.get("regions") or []),
                        " ".join(str(part) for part in item.get("habitats") or []),
                        " ".join(str(part) for part in item.get("traits") or []),
                    ]
                ).lower()
                if not all(term in haystack for term in terms):
                    continue
            matched.append(item)
        try:
            offset = max(0, int(params.get("offset") or 0))
            limit = int(params["limit"]) if params.get("limit") not in (None, "") else None
        except (TypeError, ValueError):
            offset, limit = 0, None
        total = len(matched)
        if limit is not None:
            matched = matched[offset : offset + max(0, limit)]
        elif offset:
            matched = matched[offset:]
        return {
            "items": matched,
            "count": total,
            "kinds": sorted(kinds),
            "scope": scope,
        }

    def vegetation_schema(self, species: str | None = None) -> dict[str, Any]:
        schema_data = self._vegetation_json("schema.json")
        if not isinstance(schema_data, dict):
            raise RuntimeError("invalid treegen schema data")
        name = str(species or "").strip()
        if not name:
            return schema_data
        try:
            presets = self._vegetation_json("presets.json")
        except RuntimeError:
            presets = {}
        recipe = None
        exact = None
        if isinstance(presets, dict):
            if name in presets:
                recipe = presets[name]
                exact = name
            else:
                lowered = name.lower()
                for key, value in presets.items():
                    if key.lower() == lowered:
                        recipe, exact = value, key
                        break
        if recipe is None:
            matches = []
            if isinstance(presets, dict):
                matches = [key for key in presets if name.lower() in key.lower()][:8]
            raise ValueError(
                f"Unknown species: {name}."
                + (f" Try: {', '.join(matches)}" if matches else " Use /api/vegetation/catalog to search.")
            )
        merged = dict(schema_data)
        merged["species"] = exact
        merged["preset"] = recipe
        kind = "tree"
        variants: list[str] = []
        for item in self._vegetation_json("catalog.json") or []:
            if not isinstance(item, dict) or item.get("name") != exact:
                continue
            kind = str(item.get("kind") or kind).lower()
            variants = [str(v) for v in (item.get("variants") or [])]
            merged["asset"] = item
            break
        merged["kind"] = kind
        if variants:
            merged["variantChoices"] = variants
        limits_by_kind = merged.get("limitsByKind") or {}
        if isinstance(limits_by_kind, dict):
            base = limits_by_kind.get("rock") if kind == "rock" else (
                limits_by_kind.get("nature") if kind not in {"tree", "shrub", "grass", "flower", "crop", "fern"} else limits_by_kind.get("plant")
            )
            if isinstance(base, dict):
                merged["limitsBySpecies"] = dict(base)
        asset_variants = merged.get("assetVariants")
        if isinstance(asset_variants, dict) and variants:
            merged["variants"] = variants
        return merged

    def vegetation_preset(self, species: str) -> dict[str, Any]:
        if not str(species or "").strip():
            raise ValueError("species is required")
        return self.vegetation_schema(species)

    def _character_metadata_file(self, name: str) -> str:
        deps = getattr(self, "dependencies", None)
        assets_dir = (
            getattr(deps, "assets_dir", None)
            or os.environ.get("AIGAMETOOLS_INSTALL_ASSETS")
            or os.path.join(self.lib_dir, "..", "installer", "installers")
        )
        candidates = [
            os.path.join(self.runtime.payload("character"), "scripts", name),
            os.path.join(assets_dir, "character", "scripts", name),
            os.path.join(self.lib_dir, "..", "tools", "character", "runtime", "scripts", name),
        ]
        for path in candidates:
            if path and os.path.isfile(path):
                return path
        raise RuntimeError(
            "character runtime is not installed "
            "(open Settings -> Tools and download Character)"
        )

    def _character_json(self, name: str) -> Any:
        with open(self._character_metadata_file(name), encoding="utf-8") as handle:
            return json.load(handle)

    def character_catalog(self) -> dict[str, Any]:
        catalog = self._character_json("catalog.json")
        presets = self._character_json("presets.json")
        result = dict(catalog)
        result["presets"] = presets.get("presets") or []
        result["skin_tones"] = presets.get("skin_tones") or []
        result["eye_colors"] = presets.get("eye_colors") or []
        result["material_colors"] = presets.get("material_colors") or {}
        result["defaults"] = presets.get("defaults") or {}
        result["installed"] = self.dependencies.runtime_ready("character.create")
        return result

    def _sync_runtime_assets(self, tool_id: str) -> None:
        if self.mock:
            return
        runtime_tools = self._RUNTIME_ASSET_TOOLS.get(tool_id)
        if not runtime_tools:
            return
        deps = getattr(self, "dependencies", None)
        assets_dir = (
            getattr(deps, "assets_dir", None)
            or os.environ.get("AIGAMETOOLS_INSTALL_ASSETS")
            or os.path.join(self.lib_dir, "..", "installer", "installers")
        )
        if not assets_dir or not os.path.isdir(assets_dir):
            return
        for runtime_tool in runtime_tools:
            if not self.runtime.installed(runtime_tool):
                continue
            payload = self.runtime.payload(runtime_tool)
            if not payload or not os.path.isdir(payload):
                continue
            sources = [
                (
                    os.path.join(assets_dir, runtime_tool, "scripts"),
                    os.path.join(payload, "scripts"),
                    True,
                ),
                (
                    os.path.join(assets_dir, runtime_tool, "schema.json"),
                    os.path.join(payload, "schema.json"),
                    False,
                ),
            ]
            for source, destination, is_dir in sources:
                if is_dir:
                    if not os.path.isdir(source):
                        continue
                    os.makedirs(destination, exist_ok=True)
                    try:
                        names = sorted(os.listdir(source))
                    except OSError:
                        continue
                    for name in names:
                        if name == "__pycache__" or name.endswith((".pyc", ".pyo")):
                            continue
                        src_path = os.path.join(source, name)
                        if not os.path.isfile(src_path):
                            continue
                        dst_path = os.path.join(destination, name)
                        self._sync_file(src_path, dst_path)
                else:
                    if not os.path.isfile(source):
                        continue
                    self._sync_file(source, destination)

    @staticmethod
    def _sync_file(source: str, destination: str) -> None:
        try:
            with open(source, "rb") as handle:
                data = handle.read()
            if os.path.isfile(destination):
                with open(destination, "rb") as handle:
                    if handle.read() == data:
                        return
            os.makedirs(os.path.dirname(destination), exist_ok=True)
            tmp = f"{destination}.{uuid.uuid4().hex}.tmp"
            with open(tmp, "wb") as handle:
                handle.write(data)
            os.replace(tmp, destination)
        except OSError:
            pass

    def _make_variation(
        self,
        tool_cfg: dict[str, Any],
        values: dict[str, Any],
        advanced: str,
        job_dir: str,
        seq: int,
    ) -> dict[str, Any]:
        var_dir = os.path.join(job_dir, "variations", str(seq))
        os.makedirs(var_dir, exist_ok=True)
        local_values = dict(values)
        if not local_values.get("variation") and (
            local_values.get("animation") or local_values.get("editor_manifest")
        ):
            built_cli = build_cli_variation(
                local_values, var_dir, final=False, single_animation=True
            )
            if built_cli is not None:
                local_values, _manifest = built_cli
        values = local_values
        variation_path = values.get("variation")
        if isinstance(variation_path, str) and os.path.isfile(variation_path):
            try:
                shutil.copy2(variation_path, os.path.join(var_dir, "variation.json"))
            except OSError:
                pass
        built = self._build_commands(tool_cfg, values, advanced, var_dir)
        commands = [command.argv for command in built.commands]
        kind, animation_id, requested, animation_index = self._manifest_info(values)
        stage = str(tool_cfg.get("stage") or tool_cfg.get("id") or "variation")
        return {
            "seq": seq,
            "kind": kind,
            "animation_id": animation_id,
            "animation_index": animation_index,
            "requested": requested,
            "status": "queued",
            "created": now_iso(),
            "started": None,
            "finished": None,
            "error": None,
            "returncode": None,
            "progress": None,
            "values": values,
            "advanced": advanced,
            "dir": var_dir,
            "output": built.output,
            "commands": commands,
            "commands_env": [command.env for command in built.commands],
            "commands_stdin": [command.stdin for command in built.commands],
            "commands_cwd": [command.cwd for command in built.commands],
            "exec_tools": built.exec_tools,
            "phases": (
                [{"label": "mock", "weight": 1.0}]
                if self.mock
                else [
                    {"label": label, "weight": 1.0}
                    for label in (built.labels or [stage])
                ]
            ),
            "cancel_requested": False,
        }

    def _refresh_variation_job_status(self, job: dict[str, Any]) -> None:
        variations = [item for item in (job.get("variations") or []) if isinstance(item, dict)]
        pending = [item for item in variations if item.get("status") in ("queued", "running")]
        if pending:
            job["status"] = "running" if any(item.get("status") == "running" for item in pending) else "queued"
            job["finished"] = None
        elif any(item.get("status") == "done" for item in variations):
            job["status"] = "done"
            job["error"] = None
            job["finished"] = now_iso()
        elif any(item.get("status") == "error" for item in variations):
            last = next((item for item in reversed(variations) if item.get("status") == "error"), {})
            job["status"] = "error"
            job["error"] = last.get("error") or "variation failed"
            job["finished"] = now_iso()
        elif variations:
            job["status"] = "canceled"
            job["finished"] = now_iso()
        else:
            job["status"] = "done"
            job["finished"] = now_iso()
        job["updated"] = now_iso()

    def append_variation(self, job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise ValueError(tr("Job not found"))
            if not isinstance(job.get("variations"), list):
                raise ValueError(tr("Job does not accept variations"))
            tool_id = str(job.get("tool") or "")
            tool_cfg = self.tools.get(tool_id)
            if not tool_cfg:
                raise ValueError(tr("Unknown tool: {tool}", tool=tool_id))
        values = payload.get("values") or {}
        if not isinstance(values, dict):
            raise ValueError(tr("values must be an object"))
        advanced = str(payload.get("advanced") or "")
        self._validate_values(tool_cfg, values)
        self._sync_runtime_assets(str(job.get("tool") or ""))
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise ValueError(tr("Job not found"))
            variations = job.get("variations")
            if not isinstance(variations, list):
                raise ValueError(tr("Job does not accept variations"))
            self._purge_legacy_ardy_exports(job)
            job_dir = str(job["job_dir"])
            seq = int(job.get("next_variation") or len(variations))
            variation = self._make_variation(tool_cfg, values, advanced, job_dir, seq)
            job["next_variation"] = seq + 1
            variations.append(variation)
            job["status"] = (
                "running"
                if any(item.get("status") == "running" for item in variations if isinstance(item, dict))
                else "queued"
            )
            job["finished"] = None
            job["error"] = None
            job["cancel_requested"] = False
            job["updated"] = now_iso()
            self._save_meta(job)
            token = (job_id, seq)
            self.pending_tokens.append(token)
            self.work.put(token)
            self.condition.notify_all()
        return self.snapshot(job_id) or {}

    def save_ardy_editor_state(self, job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError(tr("Invalid editor state"))
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise ValueError(tr("Job not found"))
            if str(job.get("tool") or "") != "animation.ardy":
                raise ValueError(tr("Job is not an ARDY editor job"))
            job_dir = str(job.get("job_dir") or "")
        editor_state = payload.get("editorState")
        if not isinstance(editor_state, dict):
            raise ValueError(tr("Invalid editor state"))
        settings = payload.get("settings")
        target_meta = payload.get("targetMeta")
        view_mode = str(payload.get("viewMode") or "preview")
        if view_mode not in ("editor", "preview"):
            view_mode = "preview"
        stored = {
            "version": 1,
            "jobId": job_id,
            "editorState": editor_state,
            "settings": settings if isinstance(settings, dict) else {},
            "targetPath": str(payload.get("targetPath") or ""),
            "targetMeta": target_meta if isinstance(target_meta, dict) else {},
            "viewMode": view_mode,
            "editorOpen": bool(payload.get("editorOpen", True)),
            "updatedAt": int(payload.get("updatedAt") or int(time.time() * 1000)),
            "savedAt": now_iso(),
        }
        encoded = json.dumps(stored, ensure_ascii=False)
        if len(encoded) > 8 * 1024 * 1024:
            raise ValueError(tr("Editor state is too large"))
        os.makedirs(job_dir, exist_ok=True)
        path = os.path.join(job_dir, "editor-session.json")
        tmp = f"{path}.{uuid.uuid4().hex}.tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            handle.write(encoded)
        os.replace(tmp, path)
        with self.lock:
            job = self.jobs.get(job_id)
            if job:
                self._purge_legacy_ardy_exports(job)
                self._sync_ardy_draft_metadata(job, editor_state)
                job["editor_updated"] = stored["savedAt"]
                job["updated"] = now_iso()
                self._save_meta(job)
        return {"ok": True, "updatedAt": stored["updatedAt"], "savedAt": stored["savedAt"]}

    def ardy_editor_state(self, job_id: str) -> dict[str, Any]:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise ValueError(tr("Job not found"))
            if str(job.get("tool") or "") != "animation.ardy":
                raise ValueError(tr("Job is not an ARDY editor job"))
            if self._purge_legacy_ardy_exports(job):
                self._save_meta(job)
            variations = [item for item in (job.get("variations") or []) if isinstance(item, dict)]
            public_variations = self._public_variations(job)
            public_artifacts = self._public_artifacts(job)
            job_values = dict(job.get("values") or {})
            job_status = job.get("status")
            job_dir = str(job.get("job_dir") or "")
        saved: dict[str, Any] | None = None
        saved_path = os.path.join(job_dir, "editor-session.json")
        if os.path.isfile(saved_path):
            try:
                with open(saved_path, encoding="utf-8") as handle:
                    loaded = json.load(handle)
                if isinstance(loaded, dict) and isinstance(loaded.get("editorState"), dict):
                    saved = loaded
            except Exception:
                saved = None
        editor_state = saved.get("editorState") if saved else None
        if editor_state is None and not variations:
            raise ValueError(tr("Job is not an ARDY editor job"))
        fps = None
        if isinstance(editor_state, dict):
            fps = editor_state.get("fps")
        if editor_state is None:
            for variation in reversed(variations):
                var_dir = str(variation.get("dir") or "")
                manifest_path = os.path.join(var_dir, "variation.json")
                if not os.path.isfile(manifest_path):
                    continue
                try:
                    with open(manifest_path, encoding="utf-8") as handle:
                        manifest = json.load(handle)
                except Exception:
                    continue
                if not isinstance(manifest, dict):
                    continue
                state = manifest.get("editorState")
                if isinstance(state, dict):
                    editor_state = state
                    fps = state.get("fps") or manifest.get("fps")
                    break
                animations = manifest.get("animations")
                if isinstance(animations, list) and animations:
                    converted = []
                    for index, item in enumerate(animations):
                        if not isinstance(item, dict):
                            continue
                        prompts = []
                        for prompt in item.get("prompts") or []:
                            if not isinstance(prompt, dict):
                                continue
                            prompts.append(
                                {
                                    "id": f"prompt-{index}-{len(prompts)}",
                                    "startFrame": int(round(float(prompt.get("startFrame", 0)))),
                                    "endFrame": int(round(float(prompt.get("endFrame", 0)))),
                                    "text": str(prompt.get("text") or ""),
                                    "color": "#2f9e44",
                                }
                            )
                        converted.append(
                            {
                                "id": str(item.get("id") or f"anim-{index + 1}"),
                                "name": str(item.get("name") or f"Animation {index + 1}"),
                                "prompts": prompts,
                                "constraints": item.get("constraints") or [],
                            }
                        )
                    if converted:
                        editor_state = {
                            "activeAnimationId": converted[0]["id"],
                            "fps": manifest.get("fps"),
                            "animations": converted,
                        }
                        fps = manifest.get("fps")
                        break
        if editor_state is None:
            raise ValueError(tr("Job has no editor state"))
        self._populate_ardy_generated_snapshots(editor_state, variations)
        target_path = str((saved or {}).get("targetPath") or job_values.get("target") or "")
        target_meta = (saved or {}).get("targetMeta") if isinstance((saved or {}).get("targetMeta"), dict) else {}
        if target_path and not target_meta:
            target_meta = {
                "path": target_path,
                "name": os.path.basename(target_path),
                "size": file_size(target_path) if os.path.isfile(target_path) else 0,
            }
        return {
            "jobId": job_id,
            "targetPath": target_path,
            "targetMeta": target_meta,
            "fps": fps or 30,
            "editorState": editor_state,
            "settings": (saved or {}).get("settings") or {},
            "viewMode": (saved or {}).get("viewMode") or "preview",
            "editorOpen": bool((saved or {}).get("editorOpen", True)),
            "updatedAt": int((saved or {}).get("updatedAt") or 0),
            "variations": public_variations,
            "artifacts": public_artifacts,
            "status": job_status,
            "values": job_values,
        }

    def workspace_file(self, raw_path: str) -> str | None:
        if not raw_path:
            return None
        path = os.path.abspath(raw_path)
        roots = [self.uploads_dir, self.outputs_dir]
        workspace = self.workspace_dir
        if workspace:
            roots.append(os.path.join(str(workspace), WORKSPACE_DIR_NAME, "uploads"))
            roots.append(os.path.join(str(workspace), WORKSPACE_DIR_NAME, "outputs"))
        if not any(is_within(root, path) for root in roots):
            return None
        if not os.path.isfile(path):
            return None
        return path

    def new_job(self, payload: dict[str, Any]) -> dict[str, Any]:
        tool_id = str(payload.get("tool") or "")
        if tool_id == "vegetation.tree":
            tool_id = "vegetation.create"
        tool_cfg = self.tools.get(tool_id)
        if not tool_cfg:
            raise ValueError(tr("Unknown tool: {tool}", tool=tool_id))
        if (tool_cfg.get("ui") or {}).get("client") and not tool_cfg.get("server_executable"):
            raise ValueError(tr("Client-side tool does not use a CLI job: {tool}", tool=tool_id))
        values = payload.get("values") or {}
        if not isinstance(values, dict):
            raise ValueError(tr("values must be an object"))
        advanced = str(payload.get("advanced") or "")
        self._validate_values(tool_cfg, values)
        self._sync_runtime_assets(tool_id)

        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        job_dir = os.path.join(self.jobs_dir, job_id)
        os.makedirs(job_dir, exist_ok=True)

        requested_pipeline = str(
            payload.get("pipeline_id") or payload.get("run_id") or ""
        ).strip()
        requested_origin = str(payload.get("origin") or "").strip()
        variation_file = values.get("variation")
        if isinstance(variation_file, str) and variation_file:
            stage = str(tool_cfg.get("stage") or "")
            variation = self._make_variation(tool_cfg, values, advanced, job_dir, 0)
            job = {
                "id": job_id,
                "tool": tool_id,
                "label": tool_cfg.get("label", tool_id),
                "title": self._derive_job_title(tool_id, values),
                "stage": stage,
                "pipeline_id": requested_pipeline or job_id,
                "parent_job_id": None,
                "origin": requested_origin or "ui",
                "status": "queued",
                "created": now_iso(),
                "updated": now_iso(),
                "started": None,
                "started_ts": None,
                "finished": None,
                "returncode": None,
                "error": None,
                "values": values,
                "advanced": advanced,
                "command": (variation.get("commands") or [[]])[0],
                "commands": [],
                "commands_env": [],
                "commands_stdin": [],
                "commands_cwd": [],
                "exec_tools": variation.get("exec_tools") or [],
                "phases": variation.get("phases") or [],
                "command_index": 0,
                "phase_started": None,
                "progress": None,
                "output": variation.get("output"),
                "job_dir": job_dir,
                "workspace": self.workspace_dir,
                "outputs_dir": self.outputs_dir,
                "artifacts": [],
                "thumbnail": None,
                "log": [],
                "log_version": 0,
                "log_start": 0,
                "cancel_requested": False,
                "variations": [variation],
                "next_variation": 1,
            }
            token = (job_id, 0)
            with self.lock:
                self.jobs[job_id] = job
                self.order.append(job_id)
                self.pending_tokens.append(token)
                self._save_meta(job)
                self.condition.notify_all()
            self.work.put(token)
            return self.snapshot(job_id) or {}

        built = self._build_commands(tool_cfg, values, advanced, job_dir)
        commands = [command.argv for command in built.commands]
        output_path = built.output
        exec_tools = built.exec_tools

        stage = str(tool_cfg.get("stage") or "")
        source_id = str(values.get("source_job") or values.get("reference_job") or "")
        source_job = self.jobs.get(source_id) if source_id else None
        pipeline_id = requested_pipeline or job_id
        parent_job_id = None
        if source_job:
            parent_job_id = source_id
            if not requested_pipeline:
                pipeline_id = str(source_job.get("pipeline_id") or source_id)

        job: dict[str, Any] = {
            "id": job_id,
            "tool": tool_id,
            "label": tool_cfg.get("label", tool_id),
            "title": self._derive_job_title(tool_id, values),
            "stage": stage,
            "pipeline_id": pipeline_id,
            "parent_job_id": parent_job_id,
            "origin": requested_origin or "ui",
            "status": "queued",
            "created": now_iso(),
            "updated": now_iso(),
            "started": None,
            "started_ts": None,
            "finished": None,
            "returncode": None,
            "error": None,
            "values": values,
            "advanced": advanced,
            "command": commands[0] if commands else [],
            "commands": commands,
            "commands_env": [command.env for command in built.commands],
            "commands_stdin": [command.stdin for command in built.commands],
            "commands_cwd": [command.cwd for command in built.commands],
            "exec_tools": exec_tools,
            "phases": (
                [{"label": "mock", "weight": 1.0}]
                if self.mock
                else [
                    {"label": label, "weight": 1.0}
                    for label in (built.labels or [stage or tool_id])
                ]
            ),
            "command_index": 0,
            "phase_started": None,
            "progress": None,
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
        token = (job_id, None)
        with self.lock:
            self.jobs[job_id] = job
            self.order.append(job_id)
            self.pending_tokens.append(token)
            self._save_meta(job)
            self.condition.notify_all()
        self.work.put(token)
        return self.snapshot(job_id) or {}

    # ------------------------------------------------------------- scripts/steps
    def enqueue_step(self, step_id: str) -> None:
        """Queue an internal script step in the same FIFO worker as jobs."""
        self.work.put(("__step__", step_id))

    def pipeline_job_ids(self, pipeline_id: str) -> list[str]:
        with self.lock:
            return [
                job_id
                for job_id, job in self.jobs.items()
                if isinstance(job, dict)
                and (
                    str(job.get("pipeline_id") or "") == pipeline_id
                    or str(job.get("id") or "") == pipeline_id
                )
            ]

    def jobs_for_pipeline(self, pipeline_id: str) -> list[dict[str, Any]]:
        with self.lock:
            jobs = [
                job
                for job in self.jobs.values()
                if isinstance(job, dict)
                and (
                    str(job.get("pipeline_id") or "") == pipeline_id
                    or str(job.get("id") or "") == pipeline_id
                )
            ]
            jobs.sort(key=lambda item: (str(item.get("created") or ""), str(item.get("id") or "")))
            return [self._job_summary(job) for job in jobs]

    def _step_path(self, base: str, value: Any, label: str) -> str:
        raw = str(value or "").strip()
        if not raw:
            raise ValueError(f"Missing step {label}")
        path = raw if os.path.isabs(raw) else os.path.join(base, raw)
        path = os.path.abspath(path)
        if not is_within(base, path):
            raise ValueError(f"Step {label} is outside the script project: {raw}")
        return path

    def new_step_job(self, run_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValueError("Invalid step payload")
        kind = str(payload.get("kind") or "python").strip().lower()
        if kind not in ("python", "ffmpeg", "blender"):
            raise ValueError(f"Unsupported step kind: {kind}")
        info = self.scripts.step_environment(run_id)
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
        step: dict[str, Any] = {"kind": kind, "args": args, "outputs": outputs}
        if kind in ("python", "blender"):
            script_value = payload.get("script")
            code = str(payload.get("code") or "")
            if script_value:
                script_path = self._step_path(project_dir, script_value, "script")
                if not os.path.isfile(script_path):
                    raise ValueError(f"Step script not found: {script_value}")
                step["script"] = script_path
            elif kind == "python" and code:
                step["code"] = code
            else:
                raise ValueError(f"Step {kind} requires a script file" + (" or code" if kind == "python" else ""))
        else:
            if not args:
                raise ValueError("ffmpeg step requires args")
            step["args"] = args
        job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:8]
        job_dir = os.path.join(self.jobs_dir, job_id)
        os.makedirs(job_dir, exist_ok=True)
        if step.get("code"):
            inline_path = os.path.join(job_dir, "step.py")
            with open(inline_path, "w", encoding="utf-8") as handle:
                handle.write(step["code"])
            step["inline_path"] = inline_path
        label = str(payload.get("title") or f"Script {kind}")
        job: dict[str, Any] = {
            "id": job_id,
            "tool": f"script.{kind}",
            "label": label,
            "title": label,
            "stage": "step",
            "kind": "step",
            "origin": "script",
            "pipeline_id": run_id,
            "parent_job_id": payload.get("parent_job_id") or run_id,
            "status": "queued",
            "created": now_iso(),
            "updated": now_iso(),
            "started": None,
            "started_ts": None,
            "finished": None,
            "returncode": None,
            "error": None,
            "values": {"kind": kind, "args": args, "outputs": raw_outputs},
            "advanced": "",
            "step": step,
            "command": [],
            "commands": [],
            "commands_env": [],
            "commands_stdin": [],
            "commands_cwd": [],
            "exec_tools": [],
            "phases": [{"label": f"script {kind}", "weight": 1.0}],
            "command_index": 0,
            "phase_started": None,
            "progress": None,
            "output": "",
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
        token = (job_id, None)
        with self.lock:
            self.jobs[job_id] = job
            self.order.append(job_id)
            self.pending_tokens.append(token)
            self._save_meta(job)
            self.condition.notify_all()
        self.work.put(token)
        return self.snapshot(job_id) or {}

    def _step_blender_binary(self) -> str:
        payload = self.runtime.payload("meshtools")
        for candidate in (
            os.path.join(payload, "blender", "blender"),
            os.path.join(payload, "blender", "blender-bin"),
            os.path.join(payload, "..", "blender", "blender"),
        ):
            if os.access(candidate, os.X_OK):
                return os.path.abspath(candidate)
        return ""

    def _publish_step_artifacts(self, job: dict[str, Any], outputs: list[str]) -> tuple[list[dict[str, Any]], list[str]]:
        artifacts: list[dict[str, Any]] = []
        errors: list[str] = []
        slug = safe_name(str(job.get("tool") or "step").replace(".", "-"))
        for index, raw_path in enumerate(outputs):
            source = os.path.abspath(str(raw_path))
            if not os.path.isfile(source):
                errors.append(f"declared step output not found: {raw_path}")
                continue
            base_name = safe_name(os.path.basename(source))
            target = self._unique_output_path(
                f"{slug}-{job['id']}-{base_name}" if index or len(outputs) > 1 else f"{slug}-{job['id']}-{base_name}"
            )
            try:
                shutil.copy2(source, target)
            except Exception as exc:
                errors.append(f"failed to publish {base_name}: {exc}")
                continue
            analysis = self._inspect_file(target)
            artifact_type = self._artifact_type_for(os.path.basename(target), [])
            kind = str(analysis.get("kind") or "")
            if kind in ("image", "audio", "model"):
                artifact_type = kind
            ext = os.path.splitext(target)[1].lower()
            if artifact_type == "file":
                if ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".avif", ".tif", ".tiff"}:
                    artifact_type = "image"
                elif ext in {".wav", ".wav32", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a"}:
                    artifact_type = "audio"
                elif ext in {".glb", ".gltf", ".obj", ".ply", ".fbx"}:
                    artifact_type = "model"
            final_name = os.path.basename(target)
            artifacts.append(
                {
                    "name": final_name,
                    "path": os.path.abspath(target),
                    "type": artifact_type,
                    "size": file_size(target),
                    "mime": mimetypes.guess_type(target)[0] or "application/octet-stream",
                    "url": f"/api/jobs/{job['id']}/files/{urllib.parse.quote(final_name)}",
                    "primary": index == 0,
                    "internal": False,
                    "role": artifact_type if artifact_type != "file" else "file",
                    "capabilities": list(analysis.get("capabilities") or []),
                }
            )
        return artifacts, errors

    def _run_step_job(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job.get("status") != "queued":
                return
            job["status"] = "running"
            job["started"] = now_iso()
            job["started_ts"] = time.time()
            job["phase_started"] = job["started_ts"]
            job["updated"] = job["started"]
            self.current_id = job_id
            self._save_meta(job)
        step = job.get("step") or {}
        kind = str(step.get("kind") or "python")
        run_id = str(job.get("pipeline_id") or "")
        rc = 1
        err: str | None = None
        publish_errors: list[str] = []
        artifacts: list[dict[str, Any]] = []
        try:
            if kind == "blender":
                info = self.scripts.step_environment(run_id)
                env = self.scripts.step_runtime_env(run_id, "meshtools")
                project_dir = str(info["project_dir"])
                blender = self._step_blender_binary()
                if not blender:
                    raise RuntimeError("meshtools runtime is not installed (Blender is required)")
                script = str(step.get("script") or "")
                cmd = [
                    blender,
                    "--background",
                    "--factory-startup",
                    "--python-exit-code",
                    "1",
                    "--python",
                    script,
                    "--",
                    *[str(a) for a in step.get("args") or []],
                ]
                cwd = project_dir
            elif kind == "ffmpeg":
                info = self.scripts.step_environment(run_id)
                env = info["env"]
                project_dir = str(info["project_dir"])
                cmd = ["ffmpeg", *[str(a) for a in step.get("args") or []]]
                cwd = project_dir
            else:
                info = self.scripts.step_environment(run_id)
                env = info["env"]
                project_dir = str(info["project_dir"])
                script = str(step.get("inline_path") or step.get("script") or "")
                cmd = [str(info["python"]), "-u", script, *[str(a) for a in step.get("args") or []]]
                cwd = project_dir
        except Exception as exc:
            err = str(exc)
            cmd = []
            env = {}
            cwd = None
        with self.lock:
            job["command"] = cmd
        if cmd and not job.get("cancel_requested") and err is None:
            with self._queue_lock():
                rc, err = self._run_process(job, cmd, env, cwd=cwd)
            self._complete_phase(job, 0)
            if rc == 0 and err is None and not job.get("cancel_requested"):
                try:
                    artifacts, publish_errors = self._publish_step_artifacts(
                        job, list(step.get("outputs") or [])
                    )
                except Exception as exc:
                    traceback.print_exc()
                    publish_errors = [f"failed to publish step outputs: {exc}"]
        with self.lock:
            job["returncode"] = rc
            if job.get("cancel_requested"):
                job["status"] = "canceled"
                job["error"] = "Canceled"
            elif err:
                job["status"] = "error"
                job["error"] = err
            elif publish_errors:
                job["status"] = "error"
                job["error"] = "; ".join(publish_errors)
            elif rc == 0:
                job["status"] = "done"
            else:
                job["status"] = "error"
                job["error"] = f"process exited with code {rc}"
            job["artifacts"] = artifacts
            job["finished"] = now_iso()
            job["updated"] = job["finished"]
            self._finish_progress(job, str(job["status"]))
            self.current_id = None
            self._save_meta(job)
            self.condition.notify_all()

    def cancel(self, job_id: str) -> dict[str, Any] | None:
        proc = None
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return None
            variations = job.get("variations")
            if isinstance(variations, list):
                if job.get("status") in ("done", "error", "canceled", "interrupted"):
                    return self.snapshot(job_id)
                job["cancel_requested"] = True
                for variation in variations:
                    if isinstance(variation, dict) and variation.get("status") == "queued":
                        variation["status"] = "canceled"
                        variation["finished"] = now_iso()
                        variation["error"] = tr("Canceled")
                        variation["cancel_requested"] = True
                if job.get("status") == "queued":
                    self.pending_tokens = [tok for tok in self.pending_tokens if tok[0] != job_id]
                    self._refresh_variation_job_status(job)
                    job["status"] = "canceled"
                    job["finished"] = job.get("finished") or now_iso()
                    self._save_meta(job)
                    self.condition.notify_all()
                    return self.snapshot(job_id)
                self.pending_tokens = [tok for tok in self.pending_tokens if tok[0] != job_id]
                job["updated"] = now_iso()
                proc = self.current_proc if self.current_id == job_id else None
                self._save_meta(job)
                if proc is None:
                    self._refresh_variation_job_status(job)
                    self._save_meta(job)
                    self.condition.notify_all()
                    return self.snapshot(job_id)
            elif job.get("status") == "queued":
                job["status"] = "canceled"
                job["updated"] = now_iso()
                job["finished"] = job["updated"]
                self._save_meta(job)
                self.condition.notify_all()
                self.pending_tokens = [tok for tok in self.pending_tokens if tok[0] != job_id]
                return self.snapshot(job_id)
            elif job.get("status") == "running":
                job["cancel_requested"] = True
                job["updated"] = now_iso()
                proc = self.current_proc if self.current_id == job_id else None
            else:
                return self.snapshot(job_id)
        if proc is not None:
            self._terminate(proc)
        return self.snapshot(job_id)

    def _ardy_asset_roots(self, job: dict[str, Any]) -> list[str]:
        roots = [self.jobs_dir, self.outputs_dir]
        workspace = job.get("workspace")
        if workspace:
            roots.append(os.path.join(str(workspace), WORKSPACE_DIR_NAME, "outputs"))
        return roots

    def _unlink_ardy_asset(self, path: Any, roots: list[str]) -> bool:
        if not path:
            return False
        resolved = os.path.abspath(str(path))
        if not os.path.isfile(resolved):
            return False
        if not any(is_within(root, resolved) for root in roots):
            return False
        try:
            os.unlink(resolved)
            return True
        except OSError:
            return False

    def _remove_ardy_variation_assets(
        self, job: dict[str, Any], seqs: set[int]
    ) -> bool:
        if not seqs:
            return False
        roots = self._ardy_asset_roots(job)
        job_dir = os.path.abspath(str(job.get("job_dir") or ""))
        changed = False
        kept_artifacts: list[dict[str, Any]] = []
        for artifact in job.get("artifacts") or []:
            if not isinstance(artifact, dict):
                continue
            variation = artifact.get("variation")
            if isinstance(variation, (int, float)) and int(variation) in seqs:
                self._unlink_ardy_asset(artifact.get("path"), roots)
                changed = True
                continue
            kept_artifacts.append(artifact)
        if changed:
            job["artifacts"] = kept_artifacts
        for variation in job.get("variations") or []:
            if not isinstance(variation, dict):
                continue
            seq = variation.get("seq")
            if not isinstance(seq, (int, float)) or int(seq) not in seqs:
                continue
            var_dir = str(variation.get("dir") or "")
            if not var_dir:
                continue
            var_dir = os.path.abspath(var_dir)
            if (
                var_dir != job_dir
                and os.path.isdir(var_dir)
                and (
                    is_within(self.jobs_dir, var_dir)
                    or is_within(job_dir, var_dir)
                )
            ):
                shutil.rmtree(var_dir, ignore_errors=True)
                changed = True
        return changed

    def _purge_legacy_ardy_exports(self, job: dict[str, Any]) -> bool:
        if (
            str(job.get("tool") or "") != "animation.ardy"
            or not isinstance(job.get("variations"), list)
        ):
            return False
        roots = self._ardy_asset_roots(job)
        job_dir = os.path.abspath(str(job.get("job_dir") or ""))
        changed = False
        by_animation: dict[str, list[int]] = {}
        for item in job.get("variations") or []:
            if not isinstance(item, dict):
                continue
            if str(item.get("kind") or "") == "export":
                continue
            animation_id = item.get("animation_id")
            seq = item.get("seq")
            if (
                animation_id
                and isinstance(seq, (int, float))
                and item.get("status") == "done"
            ):
                by_animation.setdefault(str(animation_id), []).append(int(seq))
        superseded: set[int] = set()
        for animation_id, done_seqs in by_animation.items():
            latest = max(done_seqs)
            for item in job.get("variations") or []:
                if not isinstance(item, dict):
                    continue
                seq = item.get("seq")
                if (
                    isinstance(seq, (int, float))
                    and int(seq) != latest
                    and str(item.get("animation_id") or "") == animation_id
                    and item.get("status") not in ("queued", "running")
                ):
                    superseded.add(int(seq))
        if superseded:
            changed = self._remove_ardy_variation_assets(job, superseded) or changed
        export_variations = [
            item
            for item in job.get("variations") or []
            if isinstance(item, dict) and str(item.get("kind") or "") == "export"
        ]
        export_seqs = {
            int(item["seq"])
            for item in export_variations
            if isinstance(item.get("seq"), (int, float))
            and item.get("status") not in ("queued", "running")
        }
        kept_artifacts: list[dict[str, Any]] = []
        for artifact in job.get("artifacts") or []:
            if not isinstance(artifact, dict):
                continue
            variation = artifact.get("variation")
            legacy = variation == "export-client" or (
                isinstance(variation, (int, float))
                and int(variation) in export_seqs
            )
            if not legacy:
                kept_artifacts.append(artifact)
                continue
            self._unlink_ardy_asset(artifact.get("path"), roots)
            changed = True
        if changed:
            job["artifacts"] = kept_artifacts
        if export_seqs:
            changed = (
                self._remove_ardy_variation_assets(job, export_seqs) or changed
            )
            job["variations"] = [
                item
                for item in job.get("variations") or []
                if not (
                    isinstance(item, dict)
                    and isinstance(item.get("seq"), (int, float))
                    and int(item["seq"]) in export_seqs
                )
            ]
        exports_dir = os.path.join(job_dir, "exports")
        if (
            job_dir
            and not any(
                item.get("status") in ("queued", "running")
                for item in export_variations
            )
            and os.path.isdir(exports_dir)
            and is_within(job_dir, exports_dir)
        ):
            shutil.rmtree(exports_dir, ignore_errors=True)
            changed = True
        return changed

    def _sync_ardy_draft_metadata(
        self, job: dict[str, Any], editor_state: dict[str, Any]
    ) -> bool:
        animations = editor_state.get("animations")
        if not isinstance(animations, list):
            return False
        info: dict[str, tuple[int, str]] = {}
        for index, animation in enumerate(animations):
            if not isinstance(animation, dict) or not animation.get("id"):
                continue
            info[str(animation["id"])] = (
                index,
                str(animation.get("name") or "Animation"),
            )
        seq_to_animation: dict[int, str] = {}
        for variation in job.get("variations") or []:
            if not isinstance(variation, dict):
                continue
            seq = variation.get("seq")
            animation_id = variation.get("animation_id")
            if isinstance(seq, (int, float)) and animation_id:
                seq_to_animation[int(seq)] = str(animation_id)
        changed = False
        for artifact in job.get("artifacts") or []:
            if (
                not isinstance(artifact, dict)
                or artifact.get("type") != "model"
                or not artifact.get("internal")
            ):
                continue
            animation_id = artifact.get("animation_id")
            if not animation_id:
                variation = artifact.get("variation")
                if isinstance(variation, (int, float)):
                    animation_id = seq_to_animation.get(int(variation))
            if not animation_id or str(animation_id) not in info:
                continue
            index, name = info[str(animation_id)]
            updates = {
                "animation_id": str(animation_id),
                "animation_index": index,
                "animation_name": name,
                "title": name,
                "title_source": "ardy-tab",
            }
            if any(artifact.get(key) != value for key, value in updates.items()):
                artifact.update(updates)
                changed = True
        return changed

    def _populate_ardy_generated_snapshots(
        self,
        editor_state: dict[str, Any],
        variations: list[dict[str, Any]],
    ) -> None:
        animations = editor_state.get("animations")
        if not isinstance(animations, list):
            return
        snapshots: dict[tuple[int, str], dict[str, Any]] = {}
        for variation in variations:
            if not isinstance(variation, dict):
                continue
            if str(variation.get("kind") or "") == "export":
                continue
            seq = variation.get("seq")
            if not isinstance(seq, (int, float)):
                continue
            var_dir = str(variation.get("dir") or "")
            manifest_path = os.path.join(var_dir, "variation.json")
            if not os.path.isfile(manifest_path):
                continue
            try:
                with open(manifest_path, encoding="utf-8") as handle:
                    manifest = json.load(handle)
            except Exception:
                continue
            if not isinstance(manifest, dict):
                continue
            state = manifest.get("editorState")
            manifest_animations = (
                state.get("animations")
                if isinstance(state, dict) and isinstance(state.get("animations"), list)
                else manifest.get("animations")
            )
            if not isinstance(manifest_animations, list):
                continue
            for item in manifest_animations:
                if not isinstance(item, dict) or not item.get("id"):
                    continue
                snapshots[(int(seq), str(item["id"]))] = {
                    "prompts": copy.deepcopy(item.get("prompts") or []),
                    "constraints": copy.deepcopy(item.get("constraints") or []),
                    "inPlace": bool(item.get("inPlace") or item.get("in_place")),
                }
        for animation in animations:
            if not isinstance(animation, dict) or animation.get("generated"):
                continue
            clip = animation.get("clip")
            if not isinstance(clip, dict):
                continue
            seq = clip.get("variationId")
            animation_id = animation.get("id")
            if not isinstance(seq, (int, float)) or not animation_id:
                continue
            snapshot = snapshots.get((int(seq), str(animation_id)))
            if snapshot:
                animation["generated"] = snapshot

    def delete_ardy_animation(self, job_id: str, animation_id: str) -> dict[str, Any]:
        """Delete one editor animation and all generated assets tied to it.

        The editor job itself is kept so the tab can be replaced by a fresh empty
        animation without invalidating the session or its target model.
        """
        animation_id = str(animation_id or "")
        if not animation_id:
            raise ValueError(tr("Animation id is required"))
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                raise ValueError(tr("Job not found"))
            if str(job.get("tool") or "") != "animation.ardy":
                raise ValueError(tr("Job is not an ARDY editor job"))
            self._purge_legacy_ardy_exports(job)
            variations = job.get("variations")
            if not isinstance(variations, list):
                raise ValueError(tr("Job is not an ARDY editor job"))
            target_vars: list[dict[str, Any]] = []
            export_vars: list[dict[str, Any]] = []
            for item in variations:
                if not isinstance(item, dict):
                    continue
                requested = item.get("requested") or []
                if (
                    str(item.get("animation_id") or "") == animation_id
                    or animation_id in requested
                ):
                    target_vars.append(item)
                elif str(item.get("kind") or "") == "export":
                    export_vars.append(item)
            removed_vars = [*target_vars, *export_vars]
            if any(item.get("status") in ("queued", "running") for item in removed_vars):
                raise ValueError(
                    tr("Cannot delete an animation while its variation is generating")
                )
            removed_seqs = {
                int(item["seq"])
                for item in removed_vars
                if isinstance(item.get("seq"), (int, float))
            }
            job_dir = os.path.abspath(str(job.get("job_dir") or ""))
            roots = [self.jobs_dir, self.outputs_dir]
            workspace = job.get("workspace")
            if workspace:
                roots.append(os.path.join(str(workspace), WORKSPACE_DIR_NAME, "outputs"))

            kept_artifacts: list[dict[str, Any]] = []
            for artifact in job.get("artifacts") or []:
                if not isinstance(artifact, dict):
                    continue
                variation = artifact.get("variation")
                remove = (
                    (
                        isinstance(variation, (int, float))
                        and int(variation) in removed_seqs
                    )
                    or variation == "export-client"
                    or (variation is None and artifact.get("primary") and not artifact.get("internal"))
                )
                if not remove:
                    kept_artifacts.append(artifact)
                    continue
                path = artifact.get("path")
                if path:
                    path = os.path.abspath(str(path))
                    if os.path.isfile(path) and any(
                        is_within(root, path) for root in roots
                    ):
                        try:
                            os.unlink(path)
                        except OSError:
                            pass
            job["artifacts"] = kept_artifacts

            for item in removed_vars:
                var_dir = str(item.get("dir") or "")
                if not var_dir:
                    continue
                var_dir = os.path.abspath(var_dir)
                if (
                    var_dir != job_dir
                    and os.path.isdir(var_dir)
                    and (is_within(self.jobs_dir, var_dir) or is_within(job_dir, var_dir))
                ):
                    shutil.rmtree(var_dir, ignore_errors=True)

            job["variations"] = [
                item
                for item in variations
                if not (
                    isinstance(item, dict)
                    and isinstance(item.get("seq"), (int, float))
                    and int(item["seq"]) in removed_seqs
                )
            ]
            self.pending_tokens = [
                token
                for token in self.pending_tokens
                if not (
                    isinstance(token, tuple)
                    and len(token) >= 2
                    and token[0] == job_id
                    and isinstance(token[1], (int, float))
                    and int(token[1]) in removed_seqs
                )
            ]
            self._refresh_variation_job_status(job)
            job["updated"] = now_iso()

            session_path = os.path.join(job_dir, "editor-session.json")
            if os.path.isfile(session_path):
                try:
                    with open(session_path, encoding="utf-8") as handle:
                        saved = json.load(handle)
                    state = saved.get("editorState") if isinstance(saved, dict) else None
                    if isinstance(state, dict) and isinstance(state.get("animations"), list):
                        remaining = [
                            item
                            for item in state["animations"]
                            if not (
                                isinstance(item, dict)
                                and str(item.get("id") or "") == animation_id
                            )
                        ]
                        state["animations"] = remaining
                        if str(state.get("activeAnimationId") or "") == animation_id:
                            state["activeAnimationId"] = (
                                str(remaining[0].get("id"))
                                if remaining and isinstance(remaining[0], dict)
                                else None
                            )
                        tmp = f"{session_path}.{uuid.uuid4().hex}.tmp"
                        with open(tmp, "w", encoding="utf-8") as handle:
                            json.dump(saved, handle, ensure_ascii=False)
                        os.replace(tmp, session_path)
                except Exception:
                    pass

            self._save_meta(job)
            snapshot = self.snapshot(job_id) or {}
        return snapshot

    def delete_job(self, job_id: str, delete_files: bool = True) -> bool:
        """Remove a terminal job from history/assets.

        Always removes the record (memory + meta.json) so the job does not
        reappear on rescan. With `delete_files`, also deletes the job folder and
        the published artifacts inside the allowed directories.
        """
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return False
            if job.get("status") in ("queued", "running"):
                raise ValueError(tr("Cannot remove a running job; cancel it first"))
            if delete_files:
                roots = [self.jobs_dir, self.outputs_dir]
                workspace = job.get("workspace")
                if workspace:
                    roots.append(os.path.join(str(workspace), WORKSPACE_DIR_NAME, "outputs"))
                record_dir = os.path.abspath(os.path.join(self.jobs_dir, job_id))
                if is_within(self.jobs_dir, record_dir) and os.path.isdir(record_dir):
                    shutil.rmtree(record_dir, ignore_errors=True)
                job_dir = str(job.get("job_dir") or "")
                if job_dir:
                    job_dir = os.path.abspath(job_dir)
                    if (
                        job_dir != record_dir
                        and is_within(self.jobs_dir, job_dir)
                        and os.path.isdir(job_dir)
                    ):
                        shutil.rmtree(job_dir, ignore_errors=True)
                for artifact in job.get("artifacts") or []:
                    if not isinstance(artifact, dict):
                        continue
                    path = artifact.get("path")
                    if not path:
                        continue
                    path = os.path.abspath(str(path))
                    if not os.path.isfile(path):
                        continue
                    if any(is_within(root, path) for root in roots):
                        try:
                            os.unlink(path)
                        except OSError:
                            pass
                thumb = (job.get("thumbnail") or {}).get("path")
                if thumb:
                    thumb_path = os.path.abspath(str(thumb))
                    if os.path.isfile(thumb_path) and any(
                        is_within(root, thumb_path) for root in roots
                    ):
                        try:
                            os.unlink(thumb_path)
                        except OSError:
                            pass
            else:
                meta_path = os.path.join(self.jobs_dir, job_id, "meta.json")
                if is_within(self.jobs_dir, meta_path) and os.path.isfile(meta_path):
                    try:
                        os.unlink(meta_path)
                    except OSError:
                        pass
            self.jobs.pop(job_id, None)
            self._clear_live_preview(job_id)
            self.order = [item for item in self.order if item != job_id]
            self.pending_tokens = [tok for tok in self.pending_tokens if tok[0] != job_id]
            favorites = self.ui_state.setdefault("favorites", {})
            if job_id in favorites:
                favorites.pop(job_id, None)
                self._save_ui_state()
            return True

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

    def _append_log(
        self, job: dict[str, Any], stream: str, text: str, progress: bool = False
    ) -> None:
        with self.lock:
            n = job.get("log_version", 0)
            entry: dict[str, Any] = {"n": n, "stream": stream, "text": text}
            if progress:
                entry["progress"] = True
            job.setdefault("log", []).append(entry)
            job["log_version"] = n + 1
            self.condition.notify_all()
            if len(job["log"]) > MAX_LOG_LINES:
                drop = len(job["log"]) - MAX_LOG_LINES
                del job["log"][:drop]
                job["log_start"] = job.get("log_start", 0) + drop

    def _handle_stream_line(
        self, job: dict[str, Any], stream_name: str, text: str, label: str = ""
    ) -> None:
        text = strip_ansi(text).rstrip()
        if not text.strip():
            return
        if label:
            text = f"[{label}] {text}"
        update = parse_line(text)
        if update is not None:
            self._apply_progress(job, update)
            self._append_log(job, stream_name, text, progress=True)
            return
        phase = parse_phase(str(job.get("tool") or ""), text)
        if phase:
            self._apply_progress(job, ProgressUpdate(label=phase))
        self._append_log(job, stream_name, text)

    def _read_stream(self, job: dict[str, Any], stream, name: str, label: str = "") -> None:
        """Read a process pipe, splitting lines on both \\n and \\r.

        Several engines (stable-diffusion.cpp) redraw their progress bar with
        carriage returns, so a plain readline() would only deliver one huge
        line at the end.
        """
        try:
            fd = stream.fileno()
        except (AttributeError, OSError, ValueError):
            fd = None
        if fd is None:
            try:
                for line in iter(stream.readline, ""):
                    self._handle_stream_line(job, name, line, label)
            except Exception:
                pass
            finally:
                try:
                    stream.close()
                except Exception:
                    pass
            return
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        pending = ""
        try:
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
                    self._handle_stream_line(job, name, part, label)
            pending += decoder.decode(b"", final=True)
            if pending:
                self._handle_stream_line(job, name, pending, label)
        finally:
            try:
                stream.close()
            except Exception:
                pass

    def _job_cwd(self, job: dict[str, Any]) -> str:
        return str(job["job_dir"])

    def _resolve_job_output(self, job: dict[str, Any]) -> str:
        output = str(job.get("output") or "")
        if not output:
            return ""
        if not os.path.isabs(output):
            output = os.path.join(str(job.get("job_dir") or ""), output)
        return os.path.abspath(output)

    def _run_process(
        self, job: dict[str, Any], cmd: list[str], env: dict[str, str], label: str = "",
        cwd: str | None = None, stdin_data: str | None = None,
    ) -> tuple[int, str | None]:
        proc: subprocess.Popen[str] | None = None
        rc = 1
        err: str | None = None
        try:
            proc = subprocess.Popen(
                cmd,
                cwd=cwd or job["job_dir"],
                env=env,
                stdin=subprocess.PIPE if stdin_data is not None else subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                start_new_session=True,
            )
            if stdin_data is not None and proc.stdin is not None:
                try:
                    proc.stdin.write(stdin_data)
                    proc.stdin.close()
                except (BrokenPipeError, OSError):
                    pass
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
            err = f"command not found: {exc}"
        except Exception as exc:
            err = f"failed to run: {exc}"
        finally:
            with self.lock:
                self.current_proc = None
        return rc, err

    @staticmethod
    def _artifact_spec_for(
        rel: str, patterns: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        basename = os.path.basename(rel)
        for spec in patterns:
            pattern = str(spec.get("glob") or "")
            if not pattern:
                continue
            if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(basename, pattern):
                return spec
        return None

    @classmethod
    def _artifact_type_for(cls, rel: str, patterns: list[dict[str, Any]]) -> str:
        spec = cls._artifact_spec_for(rel, patterns)
        return str((spec or {}).get("type") or "file")

    @staticmethod
    def _artifact_internal_for(name: str, patterns: list[dict[str, Any]]) -> bool:
        basename = os.path.basename(name)
        lower = basename.lower()
        for spec in patterns:
            if not spec.get("internal"):
                continue
            pattern = str(spec.get("glob") or "").replace("\\", "/")
            if not pattern:
                continue
            if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(basename, pattern):
                return True
            if "/" not in pattern and basename.endswith(pattern):
                return True
            if "/" in pattern:
                # Published auxiliaries flatten the relative path:
                # shape/x/preview.glb -> <slug>-<id>-shape-x-preview.glb
                flat_pattern = pattern.replace("/", "-")
                if re.search(fnmatch.translate(flat_pattern), name):
                    return True
        return (
            lower.endswith(".json")
            or lower.endswith("-input.png")
            or lower.endswith("-preview.png")
            or lower.endswith("-thumbnail.png")
        )

    def _unique_output_path(self, name: str) -> str:
        base, ext = os.path.splitext(name)
        candidate = os.path.join(self.outputs_dir, name)
        n = 2
        while os.path.exists(candidate):
            candidate = os.path.join(self.outputs_dir, f"{base}-{n}{ext}")
            n += 1
        return candidate

    def _naming_module(self) -> Any | None:
        return load_naming_module(self.lib_dir, self.ui_dir)

    def _prompt_ai_module(self) -> Any | None:
        return load_prompt_ai_module(self.lib_dir, self.ui_dir)

    def prompt_defaults(self) -> dict[str, Any]:
        """Built-in naming/translation/improvement prompts for the settings UI."""
        payload: dict[str, Any] = {
            "naming": {"job": "", "asset": "", "variables": {"job": [], "asset": []}},
            "translate": "",
            "improve": {},
        }
        naming = self._naming_module()
        if naming is not None:
            defaults = naming.default_prompts()
            payload["naming"] = {
                "job": str(defaults.get("job") or ""),
                "asset": str(defaults.get("asset") or ""),
                "variables": defaults.get("variables")
                or payload["naming"]["variables"],
            }
        prompt_ai = self._prompt_ai_module()
        if prompt_ai is not None:
            defaults = prompt_ai.default_prompts()
            payload["translate"] = str(defaults.get("translate") or "")
            payload["improve"] = defaults.get("improve") or {}
        return payload

    def prompt_overrides(self) -> dict[str, Any]:
        with self.lock:
            return json.loads(json.dumps(self.ui_state.get("prompts") or {}))

    def prompt_translate(self, payload: dict[str, Any]) -> dict[str, Any]:
        module = self._prompt_ai_module()
        if module is None:
            raise RuntimeError(tr("Prompt module unavailable"))
        deps = getattr(self, "dependencies", None)
        prompts = self.prompt_overrides()
        with self.prompt_lock:
            text = module.translate_prompt(
                payload.get("text"),
                data_dir=self.data_dir,
                runtimes_dir=getattr(deps, "runtimes_dir", None),
                tools_dir=os.environ.get("AIGAMETOOLS_TOOLS_DIR"),
                system=str(prompts.get("translate") or "") or None,
            )
        return {"ok": True, "text": text}

    def prompt_improve(self, payload: dict[str, Any]) -> dict[str, Any]:
        module = self._prompt_ai_module()
        if module is None:
            raise RuntimeError(tr("Prompt module unavailable"))
        tool_id = payload.get("tool_id")
        field = payload.get("field")
        if not isinstance(tool_id, str) or not tool_id:
            raise module.PromptAIError(tr("Invalid tool"), 400)
        if not isinstance(field, str) or not field:
            raise module.PromptAIError(tr("Invalid field"), 400)
        tool = self.tools.get(tool_id)
        if not isinstance(tool, dict):
            raise module.PromptAIError(tr("Unknown tool"), 400)
        field_cfg = next(
            (item for item in (tool.get("fields") or []) if isinstance(item, dict) and item.get("name") == field),
            None,
        )
        if field_cfg is None or field_cfg.get("type") != "textarea":
            raise module.PromptAIError(tr("Field does not accept prompt improvement"), 400)
        deps = getattr(self, "dependencies", None)
        native_command: list[str] | None = None
        native_env: dict[str, str] | None = None
        if self.runtime.installed("acestepmusic"):
            native_command = [self.runtime.binary("acestepmusic"), "format-input"]
            native_env = self.runtime.env_for("acestepmusic")
        prompts = self.prompt_overrides()
        with self.prompt_lock:
            text, provider = module.improve_prompt(
                payload.get("text"),
                tool_id,
                field,
                data_dir=self.data_dir,
                runtimes_dir=getattr(deps, "runtimes_dir", None),
                tools_dir=os.environ.get("AIGAMETOOLS_TOOLS_DIR"),
                native_command=native_command,
                native_env=native_env,
                tool_label=str(tool.get("label") or tool_id),
                translate_system=str(prompts.get("translate") or "") or None,
                guides=dict(prompts.get("improve") or {}),
            )
        return {"ok": True, "text": text, "provider": provider}

    def _job_context_for(
        self, tool_cfg: dict[str, Any], values: dict[str, Any]
    ) -> dict[str, str]:
        """Referenced job ids mapped to a human-readable title/prompt."""
        context: dict[str, str] = {}
        for field in tool_cfg.get("fields") or []:
            if not isinstance(field, dict) or field.get("type") != "job":
                continue
            job_id = values.get(field.get("name"))
            if not isinstance(job_id, str) or not job_id:
                continue
            with self.lock:
                ref = self.jobs.get(job_id) or {}
                title = str(ref.get("title") or "").strip()
                ref_values = ref.get("values") or {}
            prompt = next(
                (
                    str(ref_values[key]).strip()
                    for key in ("prompt", "text", "lyrics", "sample_query")
                    if isinstance(ref_values.get(key), str) and ref_values.get(key).strip()
                ),
                "",
            )
            if not title:
                title = prompt
            elif prompt and prompt not in title:
                title = f"{title} ({prompt})"
            if title:
                context[job_id] = title
        return context

    def _apply_ai_names(
        self,
        job: dict[str, Any],
        tool_cfg: dict[str, Any],
        planned: list[dict[str, Any]],
        used: set[str] | None = None,
        skip_rels: set[str] | None = None,
    ) -> dict[str, Any]:
        with self.lock:
            auto = bool((self.ui_state.get("naming") or {}).get("auto", True))
        if not auto:
            return {}
        if not planned:
            return {}
        module = self._naming_module()
        if module is None:
            return {}
        deps = getattr(self, "dependencies", None)
        with self.lock:
            prompts = dict((self.ui_state.get("prompts") or {}).get("naming") or {})
            base_name = str(job.get("ai_base_name") or "")
            base_title = str(job.get("ai_base_title") or "")
        try:
            job_name, asset_names = module.generate_names(
                str(job.get("tool") or ""),
                tool_cfg,
                job.get("values") or {},
                planned,
                data_dir=self.data_dir,
                runtimes_dir=getattr(deps, "runtimes_dir", None)
                or os.path.join(self.data_dir, "runtimes"),
                tools_dir=os.environ.get("AIGAMETOOLS_TOOLS_DIR"),
                log=lambda text: self._append_log(job, "stdout", text),
                should_stop=lambda: bool(job.get("cancel_requested")),
                used=used,
                skip_rels=skip_rels,
                prompts=prompts,
                job_context=self._job_context_for(tool_cfg, job.get("values") or {}),
                base_name=base_name,
                base_title=base_title,
            )
        except Exception as exc:
            self._append_log(job, "stderr", f"AI naming unavailable: {exc}")
            return {}
        if isinstance(job_name, dict) and job_name.get("title"):
            with self.lock:
                job["title"] = str(job_name["title"])
                job["title_source"] = str(job_name.get("source") or "programmatic")
        if not base_name and asset_names:
            first = next(iter(asset_names.values()))
            with self.lock:
                if isinstance(first, dict):
                    job["ai_base_name"] = str(first.get("stem") or "")
                    job["ai_base_title"] = str(first.get("title") or "")
                else:
                    job["ai_base_name"] = str(first)
        return asset_names

    @staticmethod
    def _artifact_role(rel: str, artifact_type: str, is_primary: bool, tool_id: str) -> str:
        lower = rel.lower()
        if "normal" in lower:
            return "normal-map"
        if "thumbnail" in lower or "preview" in lower:
            return "preview"
        if "texture" in lower:
            return "texture" if artifact_type == "image" else "model"
        if "lod" in lower:
            return "lod"
        if artifact_type == "model":
            return "model" if is_primary else "mesh"
        if artifact_type == "image":
            return "cutout" if tool_id == "model3d.background" else "image"
        return artifact_type

    def _plan_artifacts(
        self, job: dict[str, Any], tool_cfg: dict[str, Any]
    ) -> list[dict[str, Any]]:
        """Discover and classify generated artifacts without publishing them."""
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
                if LIVE_PREVIEW_DIR in rel.replace("\\", "/").split("/"):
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

        def explicit_internal(rel: str) -> bool:
            spec = self._artifact_spec_for(rel, patterns) or {}
            return bool(spec.get("internal"))

        # Respects the order of `output.globs`: the first matching pattern wins.
        # This prevents a raw shape (`shape/*/mesh.glb`) from shadowing the
        # textured model (`texture/*/model.glb`) merely by alphabetical order.
        # Artifacts explicitly marked internal never become the primary output.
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
                None,
            )
        if primary_rel is None:
            primary_rel = next(
                (rel for rel, _path in sources if not explicit_internal(rel)),
                None,
            )

        module = self._naming_module()
        tool_id = str(job.get("tool") or "")
        planned: list[dict[str, Any]] = []
        for rel, path in sources:
            is_primary = rel == primary_rel
            spec = self._artifact_spec_for(rel, patterns) or {}
            artifact_type = str(spec.get("type") or "file")
            internal = self._artifact_internal_for(rel, patterns) and not is_primary
            if is_primary and artifact_type == "file":
                out_ext = os.path.splitext(rel)[1].lower() or (
                    "." + str(output_cfg.get("ext") or "").lstrip(".").lower()
                )
                if out_ext in {".glb", ".gltf", ".obj", ".fbx"}:
                    artifact_type = "model"
                elif out_ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}:
                    artifact_type = "image"
                elif out_ext in {".wav", ".mp3", ".flac", ".opus", ".aac"}:
                    artifact_type = "audio"
            ext = os.path.splitext(path)[1]
            nameable = bool(
                module
                and not internal
                and module.nameable_asset(tool_id, rel, artifact_type)
            )
            planned.append(
                {
                    "rel": rel,
                    "path": path,
                    "primary": is_primary,
                    "artifact_type": artifact_type,
                    "internal": internal,
                    "ext": ext,
                    "nameable": nameable,
                    "role": str(spec.get("role") or self._artifact_role(rel, artifact_type, is_primary, tool_id)),
                }
            )
        return planned

    def _publish_artifacts(
        self,
        job: dict[str, Any],
        tool_cfg: dict[str, Any],
        planned: list[dict[str, Any]] | None = None,
        asset_names: dict[str, Any] | None = None,
        move: bool | None = None,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        if planned is None:
            planned = self._plan_artifacts(job, tool_cfg)
        names = asset_names or {}
        keep_job_dir = bool(tool_cfg.get("keep_job_dir"))
        if move is None:
            move = not keep_job_dir
        slug = safe_name(str(job.get("tool") or "job").replace(".", "-"))
        artifacts: list[dict[str, Any]] = []
        errors: list[str] = []
        for item in planned:
            rel = str(item.get("rel") or "")
            path = str(item.get("path") or "")
            is_primary = bool(item.get("primary"))
            artifact_type = str(item.get("artifact_type") or "file")
            ext = str(item.get("ext") or os.path.splitext(path)[1])
            name_entry = names.get(rel) if item.get("nameable") else None
            asset_slug = None
            asset_title = None
            asset_source = "ai"
            if isinstance(name_entry, dict):
                asset_slug = str(name_entry.get("stem") or "")
                asset_title = str(name_entry.get("title") or "") or None
                asset_source = str(name_entry.get("source") or "programmatic")
            elif isinstance(name_entry, str) and name_entry:
                asset_slug = name_entry
                asset_title = name_entry
            artifact_prefix = str(job.get("artifact_prefix") or "")
            if asset_slug:
                final_name = f"{asset_slug}{ext}" if ext else asset_slug
            elif is_primary:
                final_name = f"{slug}-{job['id']}{ext}" if ext else f"{slug}-{job['id']}"
            else:
                final_name = f"{slug}-{job['id']}-{artifact_prefix}{flatten_rel(rel)}"
                if not os.path.splitext(final_name)[1] and ext:
                    final_name += ext
            target = self._unique_output_path(final_name)
            moved = True
            try:
                if os.path.abspath(path) != os.path.abspath(target):
                    if move:
                        shutil.move(path, target)
                    else:
                        shutil.copy2(path, target)
            except Exception as exc:
                moved = False
                errors.append(f"failed to publish {rel}: {exc}")
                target = path
                final_name = rel
            analysis = self._inspect_file(target)
            artifact: dict[str, Any] = {
                "name": final_name,
                "path": os.path.abspath(target),
                "type": artifact_type,
                "internal": bool(item.get("internal")),
                "size": file_size(target),
                "mime": mimetypes.guess_type(target)[0] or "application/octet-stream",
                "url": f"/api/jobs/{job['id']}/files/{urllib.parse.quote(final_name)}",
                "primary": is_primary and moved,
                "role": item.get("role"),
                "rel": rel,
                "capabilities": list(analysis.get("capabilities") or []),
            }
            if asset_slug and moved:
                artifact["title"] = asset_title or asset_slug
                artifact["title_source"] = asset_source
            artifacts.append(artifact)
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
        if not self.runtime.installed("trellis2model"):
            return
        binary = self.runtime.binary("trellis2model")
        if not os.path.exists(binary):
            return
        thumb = os.path.join(job["job_dir"], "thumbnail.png")
        cmd = [
            binary,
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
                env=self.runtime.env_for("trellis2model"),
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
        """Exclusive execution lock for the serialized generation queue."""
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

    def input_file(
        self, job_id: str, field_name: str, index: int = 0
    ) -> tuple[str, str] | None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return None
            tool_cfg = self.tools.get(str(job.get("tool") or ""), {})
            field = next(
                (
                    item
                    for item in (tool_cfg.get("fields") or [])
                    if item.get("name") == field_name
                ),
                None,
            )
            if not field or field.get("type") != "file":
                return None
            values = job.get("values") or {}
            raw = values.get(field_name)
            if isinstance(raw, list):
                if index < 0 or index >= len(raw):
                    return None
                raw = raw[index]
            elif index != 0:
                return None
            if not isinstance(raw, str) or not raw.strip():
                return None
            path = str(raw)
            if not os.path.isabs(path):
                path = os.path.join(str(job.get("job_dir") or ""), path)
            path = os.path.abspath(path)
            if not self._is_input_path(path):
                return None
            if not os.path.isfile(path):
                return None
            mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
            return path, mime

    @staticmethod
    def _is_complete_png(data: bytes) -> bool:
        return (
            len(data) >= 33
            and data.startswith(PNG_SIGNATURE)
            and data[12:16] == b"IHDR"
            and data.endswith(PNG_IEND)
        )

    @staticmethod
    def _live_preview_path(job: dict[str, Any]) -> str | None:
        job_dir = os.path.abspath(str(job.get("job_dir") or ""))
        if not job_dir:
            return None
        directory = os.path.abspath(os.path.join(job_dir, LIVE_PREVIEW_DIR))
        path = os.path.abspath(os.path.join(directory, LIVE_PREVIEW_NAME))
        if not is_within(job_dir, directory) or not is_within(directory, path):
            return None
        return path

    def _live_preview_info(self, job: dict[str, Any]) -> dict[str, Any] | None:
        path = self._live_preview_path(job)
        if not path:
            return None
        try:
            stat = os.stat(path)
        except OSError:
            return None
        if not os.path.isfile(path):
            return None
        return {
            "url": f"/api/jobs/{urllib.parse.quote(str(job.get('id') or ''))}/preview",
            "version": f"{stat.st_mtime_ns}-{stat.st_size}",
            "updated": stat.st_mtime,
        }

    def _cached_live_preview(self, job_id: str) -> bytes | None:
        with self._preview_lock:
            cached = self._preview_cache.get(job_id)
        return cached[1] if cached else None

    def live_preview_bytes(self, job_id: str) -> bytes | None:
        with self.lock:
            job = self.jobs.get(job_id)
        if not job:
            return None
        path = self._live_preview_path(job)
        if not path or not os.path.isfile(path):
            return None
        try:
            stat = os.stat(path)
        except OSError:
            return self._cached_live_preview(job_id)
        signature = (stat.st_mtime_ns, stat.st_size)
        with self._preview_lock:
            cached = self._preview_cache.get(job_id)
        if cached and cached[0] == signature:
            return cached[1]
        try:
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            return cached[1] if cached else None
        if not self._is_complete_png(data):
            return cached[1] if cached else None
        with self._preview_lock:
            self._preview_cache[job_id] = (signature, data)
        return data

    def _clear_live_preview(self, job_id: str, job: dict[str, Any] | None = None) -> None:
        with self._preview_lock:
            self._preview_cache.pop(job_id, None)
        if job is None:
            return
        path = self._live_preview_path(job)
        if path:
            shutil.rmtree(os.path.dirname(path), ignore_errors=True)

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
            item = self.work.get()
            if item is None:
                return
            if isinstance(item, tuple) and len(item) == 2 and item[0] == "__step__":
                step_id = str(item[1])
                try:
                    self.scripts.run_step(step_id)
                except Exception:
                    traceback.print_exc()
                finally:
                    self.work.task_done()
                continue
            if isinstance(item, tuple):
                job_id, variation_seq = item
            else:
                job_id, variation_seq = str(item), None
            with self.lock:
                self.pending_tokens = [
                    token for token in self.pending_tokens
                    if not (token[0] == job_id and token[1] == variation_seq)
                ]
            try:
                if variation_seq is None:
                    self._run_job(job_id)
                else:
                    self._run_variation(job_id, int(variation_seq))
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
        if tool_id == "model3d.background":
            return "birefnet"
        if tool_id.startswith("model3d."):
            return "trellis2model"
        if tool_id == "rig.manual":
            return "meshtools"
        if tool_id.startswith("rig."):
            return "skintokensrig"
        if tool_id == "mesh.postprocess":
            return "trellis2model"
        if tool_id.startswith("mesh."):
            return "meshtools"
        if tool_id in ("animation.retarget", "animation.create"):
            return "meshtools"
        if tool_id == "animation.ardy":
            return "ardy"
        if tool_id == "character.create":
            return "character"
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
        """Prepare the job with artifacts from the chosen source / pre-cut images."""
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
                raise ValueError(tr("Source shape not found"))
            if source.get("status") != "done":
                raise ValueError(tr("The source shape has not finished yet"))
            source_dir = str(source["job_dir"])
            shape_dir = self._newest_shape_dir(source_dir)
            if not shape_dir:
                raise ValueError(
                    tr("The source job has no reusable shape (integrated-mode jobs do not keep the shape)")
                )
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
                raise ValueError(tr("Reference job not found"))
            if reference.get("status") != "done":
                raise ValueError(tr("The reference job has not finished yet"))
            self._copy_tree(
                os.path.join(str(reference["job_dir"]), "background"),
                os.path.join(job_dir, "background"),
            )

    def _start_artifact_watcher(
        self,
        job: dict[str, Any],
        tool_cfg: dict[str, Any],
        published: dict[str, dict[str, Any]],
        used_names: set[str],
    ) -> tuple[threading.Thread, threading.Event]:
        stop = threading.Event()
        thread = threading.Thread(
            target=self._artifact_watch_loop,
            args=(job, tool_cfg, published, used_names, stop),
            name="aigametools-artifacts",
            daemon=True,
        )
        thread.start()
        return thread, stop

    def _artifact_watch_loop(
        self,
        job: dict[str, Any],
        tool_cfg: dict[str, Any],
        published: dict[str, dict[str, Any]],
        used_names: set[str],
        stop: threading.Event,
    ) -> None:
        stable: dict[str, tuple[int, int]] = {}
        while not stop.is_set():
            try:
                self._publish_ready_artifacts(
                    job, tool_cfg, published, used_names, stable, stop
                )
            except Exception:
                traceback.print_exc()
            stop.wait(ARTIFACT_SCAN_INTERVAL)

    def _publish_ready_artifacts(
        self,
        job: dict[str, Any],
        tool_cfg: dict[str, Any],
        published: dict[str, dict[str, Any]],
        used_names: set[str],
        stable: dict[str, tuple[int, int]],
        stop: threading.Event | None = None,
    ) -> None:
        """Publish variants that already look finished while the job runs.

        A file only becomes ready after two consecutive scans with the same
        size/mtime. Internal pipeline files are skipped so later commands can
        still consume them from the job dir.
        """
        planned = self._plan_artifacts(job, tool_cfg)
        patterns = tool_cfg.get("artifacts") or []
        current: dict[str, tuple[int, int]] = {}
        ready: list[dict[str, Any]] = []
        for item in planned:
            rel = str(item.get("rel") or "")
            if not rel or rel in published or item.get("internal"):
                continue
            # A pipeline intermediate can be the temporary "primary" while the
            # final output does not exist yet; never publish it early.
            if self._artifact_internal_for(rel, patterns):
                continue
            lower = rel.lower()
            if lower.endswith(UNSTABLE_FILE_SUFFIXES) or os.path.basename(lower).startswith("."):
                continue
            try:
                stat = os.stat(str(item.get("path") or ""))
            except OSError:
                continue
            signature = (int(stat.st_size), int(stat.st_mtime_ns))
            current[rel] = signature
            if stable.get(rel) == signature:
                ready.append(item)
        stable.clear()
        stable.update(current)
        for item in ready:
            if stop is not None and stop.is_set():
                break
            self._publish_partial_artifact(job, tool_cfg, planned, item, published, used_names)

    def _publish_partial_artifact(
        self,
        job: dict[str, Any],
        tool_cfg: dict[str, Any],
        planned: list[dict[str, Any]],
        item: dict[str, Any],
        published: dict[str, dict[str, Any]],
        used_names: set[str],
    ) -> None:
        rel = str(item.get("rel") or "")
        asset_names: dict[str, Any] = {}
        if item.get("nameable"):
            name = self._name_partial_asset(job, tool_cfg, planned, item, used_names)
            if name:
                asset_names[rel] = name
        artifacts, errors = self._publish_artifacts(
            job, tool_cfg, planned=[item], asset_names=asset_names, move=False
        )
        if errors or not artifacts:
            for error in errors:
                self._append_log(job, "stderr", error)
            return
        artifact = artifacts[0]
        with self.lock:
            job.setdefault("artifacts", [])
            job["artifacts"].append(artifact)
            job["artifacts"].sort(
                key=lambda entry: (not entry.get("primary"), entry.get("name") or "")
            )
            job["updated"] = now_iso()
            published[rel] = artifact
            self._save_meta(job)
            self.condition.notify_all()

    def _name_partial_asset(
        self,
        job: dict[str, Any],
        tool_cfg: dict[str, Any],
        planned: list[dict[str, Any]],
        descriptor: dict[str, Any],
        used_names: set[str],
    ) -> dict[str, Any] | None:
        with self.lock:
            auto = bool((self.ui_state.get("naming") or {}).get("auto", True))
        if not auto:
            return None
        module = self._naming_module()
        if module is None:
            return None
        deps = getattr(self, "dependencies", None)
        with self.lock:
            prompts = dict((self.ui_state.get("prompts") or {}).get("naming") or {})
            base_name = str(job.get("ai_base_name") or "")
            base_title = str(job.get("ai_base_title") or "")
            job_name = str(job.get("title") or "")
        try:
            name = module.generate_asset_name(
                str(job.get("tool") or ""),
                tool_cfg,
                job.get("values") or {},
                planned,
                descriptor,
                data_dir=self.data_dir,
                runtimes_dir=getattr(deps, "runtimes_dir", None)
                or os.path.join(self.data_dir, "runtimes"),
                tools_dir=os.environ.get("AIGAMETOOLS_TOOLS_DIR"),
                used=used_names,
                log=lambda text: self._append_log(job, "stdout", text),
                should_stop=lambda: bool(job.get("cancel_requested")),
                prompts=prompts,
                job_context=self._job_context_for(tool_cfg, job.get("values") or {}),
                job_name=job_name,
                base_name=base_name,
                base_title=base_title,
            )
        except Exception as exc:
            self._append_log(job, "stderr", f"AI naming unavailable: {exc}")
            return None
        if name and not base_name:
            with self.lock:
                if isinstance(name, dict):
                    job["ai_base_name"] = str(name.get("stem") or "")
                    job["ai_base_title"] = str(name.get("title") or "")
                else:
                    job["ai_base_name"] = str(name)
        return name

    def _merge_published_artifacts(
        self,
        tool_cfg: dict[str, Any],
        planned: list[dict[str, Any]],
        published: dict[str, dict[str, Any]],
        new_artifacts: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Merge early-published variants with the final publication pass."""
        keep_job_dir = bool(tool_cfg.get("keep_job_dir"))
        by_rel = {str(item.get("rel") or ""): item for item in planned}
        merged = list(new_artifacts)
        for rel, artifact in published.items():
            item = by_rel.get(rel) or {}
            source = str(item.get("path") or "")
            target = str(artifact.get("path") or "")
            if source and target and os.path.abspath(source) != os.path.abspath(target):
                if os.path.isfile(source):
                    try:
                        shutil.copy2(source, target)
                        artifact["size"] = file_size(target)
                    except Exception:
                        pass
                if not keep_job_dir:
                    try:
                        os.unlink(source)
                    except OSError:
                        pass
            merged.append(artifact)
        primary_rel = next(
            (str(item.get("rel") or "") for item in planned if item.get("primary")), None
        )
        if primary_rel:
            for artifact in merged:
                artifact["primary"] = artifact.get("rel") == primary_rel
        merged.sort(key=lambda entry: (not entry.get("primary"), entry.get("name") or ""))
        return merged

    def _run_variation(self, job_id: str, seq: int) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job:
                return
            variation = next(
                (
                    item for item in (job.get("variations") or [])
                    if isinstance(item, dict) and item.get("seq") == seq
                ),
                None,
            )
            if not variation:
                return
            if variation.get("status") != "queued":
                self._refresh_variation_job_status(job)
                self._save_meta(job)
                self.condition.notify_all()
                return
            if job.get("cancel_requested") or variation.get("cancel_requested"):
                variation["status"] = "canceled"
                variation["finished"] = now_iso()
                variation["error"] = tr("Canceled")
                self._refresh_variation_job_status(job)
                self._save_meta(job)
                self.condition.notify_all()
                return
            started_at = now_iso()
            variation["status"] = "running"
            variation["started"] = started_at
            variation["error"] = None
            variation["returncode"] = None
            job["status"] = "running"
            job["error"] = None
            job["finished"] = None
            if not job.get("started"):
                job["started"] = started_at
                job["started_ts"] = time.time()
            job["updated"] = started_at
            job["phase_started"] = time.time()
            job["command_index"] = 0
            job["progress"] = None
            job["phases"] = variation.get("phases") or []
            job["command"] = (variation.get("commands") or [[]])[0]
            self.current_id = job_id
            self.current_variation = seq
            self._save_meta(job)
            tool_cfg = self.tools.get(job["tool"], {})
            variation_dir = str(variation.get("dir") or os.path.join(str(job["job_dir"]), "variations", str(seq)))
            variation_output = str(variation.get("output") or os.path.join(variation_dir, "output.glb"))
            variation_values = variation.get("values") or {}
            variation_advanced = str(variation.get("advanced") or "")

        var_job: dict[str, Any] = {
            **job,
            "job_dir": variation_dir,
            "output": variation_output,
            "values": variation_values,
            "advanced": variation_advanced,
            "artifacts": [],
            "exec_tools": variation.get("exec_tools") or [],
            "artifact_prefix": f"v{seq}-",
        }

        if self.mock:
            env = os.environ.copy()
            commands = [[sys.executable, self.mock_tool, tool_cfg.get("id", job["tool"]), variation_dir]]
            env["MOCK_SPEC"] = json.dumps(
                {
                    "tool": job["tool"],
                    "values": variation_values,
                    "advanced": variation_advanced,
                },
                ensure_ascii=False,
            )
        else:
            env = self.runtime.env_for_tools(list(variation.get("exec_tools") or []))
            commands = [
                [str(part) for part in command]
                for command in (variation.get("commands") or [])
            ]
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        env.setdefault("PYTHONUNBUFFERED", "1")
        env["AIGAMETOOLS_DATA_DIR"] = self.data_dir
        env["AIGAMETOOLS_JOB_ID"] = job_id

        rc = 0
        err: str | None = None
        try:
            self._prepare_stage_inputs(var_job)
        except Exception as exc:
            err = str(exc)
            rc = rc or 1
        if not self.mock and err is None and not self.dependencies.runtime_ready(job["tool"]):
            err = self.dependencies.missing_runtime_error(job["tool"])
            rc = rc or 1
            self._append_log(job, "stderr", err)

        if not job.get("cancel_requested") and err is None and rc == 0:
            with self._queue_lock():
                try:
                    command_envs = variation.get("commands_env") or []
                    command_stdins = variation.get("commands_stdin") or []
                    command_cwds = variation.get("commands_cwd") or []
                    for index, command in enumerate(commands):
                        if job.get("cancel_requested") or variation.get("cancel_requested"):
                            break
                        if not command:
                            continue
                        with self.lock:
                            job["command_index"] = index
                            job["phase_started"] = time.time()
                        cmd_env = env
                        if index < len(command_envs) and command_envs[index]:
                            cmd_env = env.copy()
                            cmd_env.update({str(key): str(value) for key, value in command_envs[index].items()})
                        cmd_cwd = self._job_cwd(var_job)
                        if index < len(command_cwds) and command_cwds[index]:
                            cmd_cwd = str(command_cwds[index])
                        stdin_data = command_stdins[index] if index < len(command_stdins) else None
                        rc, err = self._run_process(
                            job, command, cmd_env, cwd=cmd_cwd, stdin_data=stdin_data
                        )
                        self._complete_phase(job, index)
                        if err or rc != 0:
                            break
                finally:
                    pass

        artifacts: list[dict[str, Any]] = []
        publish_errors: list[str] = []
        if rc == 0 and err is None and not job.get("cancel_requested") and not variation.get("cancel_requested"):
            try:
                planned = self._plan_artifacts(var_job, tool_cfg)
                artifacts, publish_errors = self._publish_artifacts(
                    var_job, tool_cfg, planned, {}
                )
                for artifact in artifacts:
                    artifact["variation"] = seq
                    if str(variation.get("kind") or "generate") != "export":
                        artifact["animation_id"] = variation.get("animation_id")
                        artifact["animation_index"] = variation.get("animation_index")
            except Exception as exc:
                traceback.print_exc()
                publish_errors = [f"failed to publish artifacts: {exc}"]

        with self.lock:
            if job.get("cancel_requested") or variation.get("cancel_requested"):
                variation["status"] = "canceled"
                variation["error"] = tr("Canceled")
            elif err:
                variation["status"] = "error"
                variation["error"] = err
            elif rc == 0 and not publish_errors:
                variation["status"] = "done"
                variation["error"] = None
            elif publish_errors:
                variation["status"] = "error"
                variation["error"] = "; ".join(publish_errors)
            else:
                variation["status"] = "error"
                variation["error"] = f"process exited with code {rc}"
            variation["returncode"] = rc
            variation["finished"] = now_iso()
            variation["progress"] = job.get("progress")
            if job.get("cancel_requested"):
                for other in job.get("variations") or []:
                    if isinstance(other, dict) and other.get("status") == "queued":
                        other["status"] = "canceled"
                        other["finished"] = now_iso()
                        other["error"] = tr("Canceled")
                        other["cancel_requested"] = True
            if artifacts:
                existing = [item for item in (job.get("artifacts") or []) if isinstance(item, dict)]
                existing.extend(artifacts)
                existing.sort(key=lambda item: (not bool(item.get("primary")), str(item.get("name") or "")))
                job["artifacts"] = existing
                animation_id = variation.get("animation_id")
                if (
                    variation.get("status") == "done"
                    and str(variation.get("kind") or "generate") != "export"
                    and animation_id
                ):
                    superseded = {
                        int(other["seq"])
                        for other in job.get("variations") or []
                        if isinstance(other, dict)
                        and other is not variation
                        and isinstance(other.get("seq"), (int, float))
                        and int(other["seq"]) < seq
                        and other.get("status") not in ("queued", "running")
                        and str(other.get("animation_id") or "") == str(animation_id)
                    }
                    if superseded:
                        self._remove_ardy_variation_assets(job, superseded)
            job["returncode"] = rc
            self._refresh_variation_job_status(job)
            self._finish_progress(job, "done" if variation.get("status") == "done" else "error")
            self.current_id = None
            self.current_variation = None
            self._save_meta(job)
            self.condition.notify_all()

    def _run_job(self, job_id: str) -> None:
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job.get("status") != "queued":
                return
            job["status"] = "running"
            job["started"] = now_iso()
            job["started_ts"] = time.time()
            job["phase_started"] = job["started_ts"]
            job["command_index"] = 0
            job["updated"] = job["started"]
            self.current_id = job_id
            self._save_meta(job)
            tool_cfg = self.tools.get(job["tool"], {})

        if self.mock:
            env = os.environ.copy()
            commands = [[sys.executable, self.mock_tool, job["tool"], job["job_dir"]]]
            env["MOCK_SPEC"] = json.dumps(
                {"tool": job["tool"], "values": job.get("values", {}), "advanced": job.get("advanced", "")},
                ensure_ascii=False,
            )
        else:
            env = self.runtime.env_for_tools(list(job.get("exec_tools") or []))
            commands = [
                [str(part) for part in command]
                for command in (job.get("commands") or [job.get("command", [])])
            ]
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        env.setdefault("PYTHONUNBUFFERED", "1")
        env["AIGAMETOOLS_DATA_DIR"] = self.data_dir
        env["AIGAMETOOLS_JOB_ID"] = job_id

        job_cwd = self._job_cwd(job)

        stdout_path = os.path.join(job["job_dir"], "stdout.log")
        stderr_path = os.path.join(job["job_dir"], "stderr.log")
        rc = 0
        err: str | None = None

        try:
            self._prepare_stage_inputs(job)
        except Exception as exc:
            err = str(exc)
            rc = rc or 1

        # Container mode: the tool needs the runtime chosen in the settings
        # screen. We never install runtimes silently during a job.
        if not self.mock and err is None and not self.dependencies.runtime_ready(job["tool"]):
            err = self.dependencies.missing_runtime_error(job["tool"])
            rc = rc or 1
            self._append_log(job, "stderr", err)

        watcher_thread: threading.Thread | None = None
        watcher_stop: threading.Event | None = None
        published: dict[str, dict[str, Any]] = {}
        used_names: set[str] = set()

        if not job.get("cancel_requested") and err is None and rc == 0:
            # one generation at a time in the same data dir
            with self._queue_lock():
                watcher_thread, watcher_stop = self._start_artifact_watcher(
                    job, tool_cfg, published, used_names
                )
                try:
                    command_envs = job.get("commands_env") or []
                    command_stdins = job.get("commands_stdin") or []
                    command_cwds = job.get("commands_cwd") or []
                    for index, command in enumerate(commands):
                        if job.get("cancel_requested"):
                            break
                        if not command:
                            continue
                        with self.lock:
                            job["command_index"] = index
                            job["phase_started"] = time.time()
                        cmd_env = env
                        if index < len(command_envs) and command_envs[index]:
                            cmd_env = env.copy()
                            cmd_env.update(
                                {str(key): str(value) for key, value in command_envs[index].items()}
                            )
                        cmd_cwd = job_cwd
                        if index < len(command_cwds) and command_cwds[index]:
                            cmd_cwd = str(command_cwds[index])
                        stdin_data = command_stdins[index] if index < len(command_stdins) else None
                        rc, err = self._run_process(
                            job, command, cmd_env, cwd=cmd_cwd, stdin_data=stdin_data
                        )
                        self._complete_phase(job, index)
                        if err or rc != 0:
                            break
                finally:
                    watcher_stop.set()
                    watcher_thread.join()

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
            planned = self._plan_artifacts(job, tool_cfg)
            asset_names: dict[str, Any] = {}
            if rc == 0 and err is None and not job.get("cancel_requested"):
                asset_names = self._apply_ai_names(
                    job,
                    tool_cfg,
                    planned,
                    used=used_names,
                    skip_rels=set(published),
                )
            remaining = [
                item for item in planned if str(item.get("rel") or "") not in published
            ]
            new_artifacts, publish_errors = self._publish_artifacts(
                job, tool_cfg, remaining, asset_names
            )
            artifacts = self._merge_published_artifacts(
                tool_cfg, planned, published, new_artifacts
            )
        except Exception as exc:
            traceback.print_exc()
            artifacts = list(published.values())
            publish_errors = [f"failed to publish artifacts: {exc}"]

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
                job["error"] = f"process exited with code {rc}"
            if publish_errors:
                job["status"] = "error"
                detail = "; ".join(publish_errors)
                job["error"] = f"{job['error']}; {detail}" if job.get("error") else detail
            job["finished"] = now_iso()
            job["updated"] = job["finished"]
            job["artifacts"] = artifacts
            self._finish_progress(job, str(job["status"]))
            self.current_id = None
            self._save_meta(job)
            self.condition.notify_all()
        self._clear_live_preview(job_id, job)

    def stop(self) -> None:
        scripts = getattr(self, "scripts", None)
        if scripts is not None:
            try:
                scripts.stop()
            except Exception:
                pass
        deps = getattr(self, "dependencies", None)
        if deps is not None:
            deps.stop()
        proc = None
        with self.lock:
            proc = self.current_proc
        if proc is not None:
            self._terminate(proc)
        self.work.put(None)


_INSTALLER_MODULES: dict[str, Any] = {}


_NAMING_MODULES: dict[str, Any] = {}


_PROMPT_AI_MODULES: dict[str, Any] = {}


def load_prompt_ai_module(cli_dir: str, ui_dir: str = "") -> Any | None:
    """Import cli/prompt_ai.py without requiring it on sys.path."""
    candidates = [os.path.join(cli_dir, "prompt_ai.py")]
    if ui_dir:
        candidates.append(os.path.join(os.path.abspath(os.path.join(ui_dir, "..", "lib")), "prompt_ai.py"))
        candidates.append(os.path.join(ui_dir, "prompt_ai.py"))
    for path in candidates:
        if not os.path.isfile(path):
            continue
        cached = _PROMPT_AI_MODULES.get(path)
        if cached is not None:
            return cached
        import importlib.util

        spec = importlib.util.spec_from_file_location("aigametools_prompt_ai", path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _PROMPT_AI_MODULES[path] = module
        return module
    return None


def load_naming_module(cli_dir: str, ui_dir: str = "") -> Any | None:
    """Import cli/naming.py without requiring it on sys.path."""
    candidates = [os.path.join(cli_dir, "naming.py")]
    if ui_dir:
        candidates.append(os.path.join(os.path.abspath(os.path.join(ui_dir, "..", "lib")), "naming.py"))
        candidates.append(os.path.join(ui_dir, "naming.py"))
    for path in candidates:
        if not os.path.isfile(path):
            continue
        cached = _NAMING_MODULES.get(path)
        if cached is not None:
            return cached
        import importlib.util

        spec = importlib.util.spec_from_file_location("aigametools_naming", path)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _NAMING_MODULES[path] = module
        return module
    return None


def load_installer_module(cli_dir: str) -> Any | None:
    """Import cli/installer.py without requiring it on sys.path."""
    path = os.path.join(cli_dir, "installer.py")
    if not os.path.isfile(path):
        return None
    cached = _INSTALLER_MODULES.get(path)
    if cached is not None:
        return cached
    import importlib.util

    spec = importlib.util.spec_from_file_location("aigametools_installer", path)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _INSTALLER_MODULES[path] = module
    return module


class DependencyManager:
    """Owns the on-demand runtime/model install queue (container and AppImage shell)."""

    ACTIVE_STATES = ("queued", "running", "paused")

    def __init__(self, manager: "JobManager") -> None:
        self.manager = manager
        self.mode = manager.mode or "container"
        self.embedded = bool(getattr(manager, "embedded", False))
        self.data_dir = manager.data_dir
        installer_candidates = [
            os.environ.get("AIGAMETOOLS_INSTALLER_DIR") or "",
            os.path.abspath(os.path.join(manager.lib_dir, "..", "installer")),
            os.path.abspath(os.path.join(manager.ui_dir, "..", "installer")),
        ]
        self.installer_dir = next(
            (
                path
                for path in installer_candidates
                if path and os.path.isfile(os.path.join(path, "installer.py"))
            ),
            installer_candidates[1],
        )
        # Backwards-compatible alias used by other helpers.
        self.cli_dir = self.installer_dir
        self.runtimes_dir = os.environ.get("AIGAMETOOLS_RUNTIMES_DIR") or os.path.join(
            self.data_dir, "runtimes"
        )
        self.assets_dir = os.environ.get("AIGAMETOOLS_INSTALL_ASSETS") or os.path.join(
            self.installer_dir, "installers"
        )
        manifest_candidates = [
            os.path.join(self.installer_dir, "dependencies.json"),
            os.path.join(manager.ui_dir, "dependencies.json"),
        ]
        self.manifest_path = next(
            (path for path in manifest_candidates if os.path.isfile(path)),
            manifest_candidates[0],
        )
        self.installer_path = os.path.join(self.installer_dir, "installer.py")
        self.recipes_dir = os.path.join(self.installer_dir, "recipes")
        self.log_dir = os.path.join(self.data_dir, "setup", "logs")
        # One cancel file per operation so parallel downloads never share one.
        self.cancel_file = os.path.join(self.data_dir, "setup", "cancel")
        self.state_path = os.path.join(self.data_dir, "setup", "state.json")
        os.makedirs(self.log_dir, exist_ok=True)
        self.lock = threading.RLock()
        self.operations: dict[str, dict[str, Any]] = {}
        self.queue: list[dict[str, Any]] = []
        self.history: list[dict[str, Any]] = []
        self.tokens: dict[str, str] = {}
        self.threads: dict[str, threading.Thread] = {}
        self.procs: dict[str, subprocess.Popen[str]] = {}
        self.monitor_stops: dict[str, threading.Event] = {}
        self._manifest: dict[str, Any] | None = None
        self._load_state()

    # ------------------------------------------------------------ manifest/status
    @property
    def cancel_dir(self) -> str:
        return self.cancel_file

    @cancel_dir.setter
    def cancel_dir(self, value: str) -> None:
        self.cancel_file = value

    def module(self) -> Any | None:
        return load_installer_module(self.cli_dir)

    # ------------------------------------------------------------ state/queue
    def _op_snapshot(self, op: dict[str, Any] | None) -> dict[str, Any] | None:
        if op is None:
            return None
        keys = (
            "id", "kind", "tool", "parts", "status", "progress", "bytes_done",
            "bytes_total", "speed", "eta", "step", "error", "created", "started",
            "finished", "cancel_requested", "paused", "purge", "log_path",
            "depends_on", "pid",
        )
        return {key: op.get(key) for key in keys if key in op}

    def _persist(self) -> None:
        with self.lock:
            payload = {
                "operations": [
                    self._op_snapshot(op) for op in self.operations.values()
                ],
                "queue": [self._op_snapshot(op) for op in self.queue],
                "history": [self._op_snapshot(op) for op in self.history[:20]],
                "pids": {
                    op_id: proc.pid
                    for op_id, proc in self.procs.items()
                    if proc.poll() is None
                },
            }
            tmp = (
                f"{self.state_path}.{os.getpid()}.{threading.get_ident()}.tmp"
            )
            try:
                os.makedirs(os.path.dirname(self.state_path), exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, indent=1, ensure_ascii=False)
                os.replace(tmp, self.state_path)
            except OSError:
                pass

    def _load_state(self) -> None:
        try:
            with open(self.state_path, encoding="utf-8") as handle:
                data = json.load(handle)
        except Exception:
            return
        if not isinstance(data, dict):
            return
        history = data.get("history")
        if isinstance(history, list):
            self.history = [op for op in history if isinstance(op, dict)][:20]
        leftovers: list[dict[str, Any]] = []
        operations = data.get("operations")
        if isinstance(operations, list):
            leftovers.extend(op for op in operations if isinstance(op, dict))
        # Old format: a single active operation.
        active = data.get("active")
        if isinstance(active, dict):
            leftovers.append(active)
        queue = data.get("queue")
        if isinstance(queue, list):
            leftovers.extend(op for op in queue if isinstance(op, dict))
        seen: set[str] = set()
        pids: list[int] = []
        for op in leftovers:
            op = dict(op)
            op_id = str(op.get("id") or "")
            if op_id:
                if op_id in seen:
                    continue
                seen.add(op_id)
            pid = op.get("pid")
            if isinstance(pid, int) and pid > 0:
                pids.append(pid)
            op["status"] = "interrupted"
            op["finished"] = op.get("finished") or now_iso()
            op["error"] = op.get("error") or "interrupted when the server restarted"
            op.pop("logs", None)
            self.history.insert(0, op)
        del self.history[20:]
        stored_pids = data.get("pids")
        if isinstance(stored_pids, dict):
            pids.extend(pid for pid in stored_pids.values() if isinstance(pid, int) and pid > 0)
        legacy_pid = data.get("pid")
        if isinstance(legacy_pid, int) and legacy_pid > 0:
            pids.append(legacy_pid)
        for pid in dict.fromkeys(pids):
            self._kill_orphan(pid)
        if leftovers:
            self._persist()

    def _kill_orphan(self, pid: int) -> None:
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as handle:
                cmdline = handle.read().decode("utf-8", "replace")
        except OSError:
            return
        if "installer.py" not in cmdline:
            return
        for sig in (signal.SIGCONT, signal.SIGTERM):
            try:
                os.killpg(pid, sig)
            except (ProcessLookupError, PermissionError):
                try:
                    os.kill(pid, sig)
                except OSError:
                    pass

    @staticmethod
    def _path_size(path: str) -> int:
        total = 0
        for root, _dirs, files in os.walk(path, onerror=lambda _exc: None):
            for name in files:
                try:
                    total += os.lstat(os.path.join(root, name)).st_size
                except OSError:
                    continue
        return total

    def manifest(self) -> dict[str, Any]:
        with self.lock:
            if self._manifest is not None:
                return self._manifest
        module = self.module()
        if module is None:
            if not os.path.isfile(self.manifest_path):
                raise RuntimeError(tr("Dependency manifest not found"))
            with open(self.manifest_path, encoding="utf-8") as handle:
                loaded = json.load(handle)
        else:
            loaded = module.load_manifest(Path(self.manifest_path))
        self._manifest = loaded
        return loaded

    def _embedded_status(self, manifest: dict[str, Any]) -> dict[str, Any]:
        tools = []
        for tool_id, cfg in manifest.get("tools", {}).items():
            entry: dict[str, Any] = {
                "id": tool_id,
                "label": cfg.get("label") or tool_id,
                "description": cfg.get("description") or "",
                "icon": cfg.get("icon") or "tool",
                "category": cfg.get("category") or "",
                "ui_tools": cfg.get("ui_tools") or [],
                "model": cfg.get("model") or {},
                "hardware": cfg.get("hardware") or {},
                "requires_token": bool(cfg.get("requires_token")),
                "token_parts": cfg.get("token_parts") or [],
                "token_hint": cfg.get("token_hint") or "",
                "token_url": cfg.get("token_url") or "",
                "mode": "appimage",
                "parts": {},
                "status": "embedded",
                "installed_size": 0,
                "total_size": 0,
                "embedded": True,
            }
            for key in ("runtime", "models"):
                part = cfg.get(key)
                if not isinstance(part, dict):
                    entry["parts"][key] = {"required": False, "status": "not-required"}
                    continue
                size = int(part.get("size") or 0)
                entry["parts"][key] = {
                    "required": True,
                    "label": part.get("label") or key,
                    "target": tr("(embedded in the AppImage)"),
                    "size": size,
                    "status": "embedded",
                    "missing": [],
                    "recipes": part.get("recipe") or "",
                    "installed": True,
                    "installed_size": size,
                }
                entry["installed_size"] += size
                entry["total_size"] += size
            tools.append(entry)
        return {
            "ok": True,
            "mode": "appimage",
            "embedded": True,
            "installable": False,
            "data_dir": self.data_dir,
            "runtimes_dir": self.runtimes_dir,
            "tools": tools,
        }

    def status(self, since: int | None = None) -> dict[str, Any]:
        manifest = self.manifest()
        if self.embedded:
            payload = self._embedded_status(manifest)
        else:
            module = self.module()
            if module is None:
                raise RuntimeError(tr("Dependency installer not found"))
            payload = module.status_payload(
                manifest,
                Path(self.data_dir),
                Path(self.runtimes_dir),
                self.mode,
                embedded=False,
            )
        with self.lock:
            operations = [
                self._public_op(op, since) for op in self.operations.values()
            ]
            queued = [self._public_op(op, None) for op in self.queue]
            history = [self._public_op(op, None) for op in self.history[:8]]
            payload["embedded"] = self.embedded
            payload["installable"] = not self.embedded
            # `active` keeps the old single-operation clients working; new
            # clients read `operations` (all parallel downloads).
            payload["active"] = operations[0] if operations else None
            payload["operations"] = operations
            payload["queue"] = queued
            payload["history"] = history
            first = operations[0] if operations else None
            payload["canceled"] = bool(first and first.get("status") == "canceled")
        return payload

    def _public_op(self, op: dict[str, Any] | None, since: int | None) -> dict[str, Any] | None:
        if op is None:
            return None
        with self.lock:
            data = {key: value for key, value in op.items() if key != "logs"}
            step = data.get("step")
            if step:
                text = str(step)
                if text.startswith("downloading "):
                    data["step"] = tr("downloading") + " " + text[len("downloading "):]
                else:
                    data["step"] = tr(text)
            logs = [entry for entry in op.get("logs", []) if isinstance(entry, dict)]
            if since is not None:
                logs = [entry for entry in logs if int(entry.get("n") or 0) > since]
            data["logs"] = [entry.get("text", "") for entry in logs]
            data["log_seq"] = int(op.get("log_seq") or 0)
        return data

    def tool_metadata(self, tool_id: str) -> dict[str, Any] | None:
        cfg = self.manifest().get("tools", {}).get(tool_id)
        if not isinstance(cfg, dict):
            return None
        return cfg

    def summary(self) -> dict[str, int]:
        try:
            payload = self.status()
        except Exception:
            return {"total": 0, "installed": 0, "missing": 0, "active": 0, "queued": 0}
        tools = payload.get("tools", [])
        installed = sum(1 for item in tools if item.get("status") in ("installed", "embedded"))
        missing = sum(1 for item in tools if item.get("status") in ("missing", "partial"))
        active = sum(
            1
            for op in payload.get("operations") or []
            if op and op.get("status") in self.ACTIVE_STATES
        )
        queued = len(payload.get("queue") or [])
        return {
            "total": len(tools),
            "installed": installed,
            "missing": missing,
            "active": active,
            "queued": queued,
        }

    # ------------------------------------------------------------ runtime readiness
    def runtime_tool_for(self, ui_tool: str) -> str | None:
        return self.manager._fetch_tool_for(ui_tool)

    def _missing_part_keys(self, tool_id: str, keys: Any = None) -> list[str]:
        cfg = self.tool_metadata(tool_id)
        if not cfg:
            return []
        module = self.module()
        if module is None:
            return []
        missing: list[str] = []
        for key in keys or ("runtime", "models"):
            part = cfg.get(key)
            if not isinstance(part, dict):
                continue
            target = module.resolve_part_target(
                Path(self.data_dir), Path(self.runtimes_dir), part
            )
            if module.part_status(part, target) != "installed":
                missing.append(str(key))
        return missing

    def missing_dependencies(self, ui_tool: str) -> list[str]:
        if self.embedded:
            return []
        tool_id = self.runtime_tool_for(ui_tool)
        if not tool_id:
            return []
        ui_cfg = self.manager.tools.get(ui_tool) or {}
        missing = self._missing_part_keys(
            tool_id, ui_cfg.get("dep_parts") or ("runtime", "models")
        )
        for required in self._required_tools(tool_id):
            for part in self._missing_part_keys(required):
                missing.append(f"{required}:{part}")
        return missing

    def runtime_ready(self, ui_tool: str) -> bool:
        return not self.missing_dependencies(ui_tool)

    def missing_runtime_error(self, ui_tool: str) -> str:
        tool_id = self.runtime_tool_for(ui_tool)
        cfg = self.tool_metadata(tool_id or "") or {}
        label = cfg.get("label") or tool_id or ui_tool
        missing = self.missing_dependencies(ui_tool)
        direct = [part for part in missing if ":" not in part]
        required_parts: dict[str, list[str]] = {}
        for token in missing:
            if ":" not in token:
                continue
            name, part = token.split(":", 1)
            required_parts.setdefault(name, []).append(part)

        def describe(parts: list[str]) -> str:
            if len(parts) > 1:
                return "runtime and weights"
            return "runtime" if parts and parts[0] == "runtime" else "weights"

        messages: list[str] = []
        if direct:
            messages.append(f"'{label}' is not installed ({describe(direct)})")
        for name, parts in required_parts.items():
            required_label = (self.tool_metadata(name) or {}).get("label") or name
            messages.append(f"'{required_label}' is not installed ({describe(parts)})")
        detail = "; ".join(messages) or f"'{label}' is not ready"
        return (
            f"Dependency {detail}. "
            "Open Settings → Tools and download it before generating."
        )

    # ------------------------------------------------------------ install/remove
    def _validate(self, tool_id: str, parts: Any, token: str | None) -> tuple[list[str], bool]:
        module = self.module()
        cfg = self.tool_metadata(tool_id)
        if module is None or cfg is None:
            raise ValueError(tr("Unknown tool: {tool}", tool=tool_id))
        if isinstance(parts, list):
            parts_arg = ",".join(str(item) for item in parts)
        else:
            parts_arg = str(parts or "all")
        requested = module.requested_parts(cfg, parts_arg)
        if not requested:
            raise ValueError(tr("{tool} has no installable dependencies", tool=tool_id))
        needs_token = module.token_required(cfg, requested)
        if needs_token and not token:
            raise ValueError(cfg.get("token_hint") or tr("{tool} requires an external token", tool=tool_id))
        return requested, needs_token

    def _new_op(
        self,
        kind: str,
        tool_id: str,
        parts: list[str],
        purge: bool = False,
    ) -> dict[str, Any]:
        op: dict[str, Any] = {
            "id": uuid.uuid4().hex,
            "kind": kind,
            "tool": tool_id,
            "parts": parts,
            "status": "queued",
            "progress": 0.0,
            "bytes_done": 0,
            "bytes_total": 0,
            "speed": 0.0,
            "eta": None,
            "step": "preparing" if kind == "install" else "preparing removal",
            "file": None,
            "file_done": 0,
            "file_total": 0,
            "logs": [],
            "log_seq": 0,
            "error": None,
            "created": now_iso(),
            "started": None,
            "finished": None,
            "cancel_requested": False,
            "paused": False,
            "purge": purge,
        }
        op["log_path"] = os.path.join(
            self.log_dir,
            f"{kind}-{tool_id}-{time.strftime('%Y%m%d-%H%M%S')}-{op['id'][:6]}.log",
        )
        return op

    def _part_installed(self, tool_id: str, part: str) -> bool:
        return self._part_state(tool_id, part) == "installed"

    def _part_state(self, tool_id: str, part: str) -> str:
        cfg = self.tool_metadata(tool_id) or {}
        part_cfg = cfg.get(part)
        module = self.module()
        if not isinstance(part_cfg, dict) or module is None:
            return "missing"
        target = module.resolve_part_target(
            Path(self.data_dir), Path(self.runtimes_dir), part_cfg
        )
        return module.part_status(part_cfg, target)

    def _runtime_tool_installed(self, tool_id: str) -> bool:
        cfg = self.tool_metadata(tool_id) or {}
        checked = False
        for key in ("runtime", "models"):
            if not isinstance(cfg.get(key), dict):
                continue
            checked = True
            if not self._part_installed(tool_id, key):
                return False
        return checked

    def _required_tools(self, tool_id: str, seen: set[str] | None = None) -> list[str]:
        """Runtime tools required by `tool_id`, dependencies first."""
        seen = set() if seen is None else seen
        if tool_id in seen:
            return []
        seen.add(tool_id)
        cfg = self.tool_metadata(tool_id) or {}
        result: list[str] = []
        for required in cfg.get("requires") or []:
            name = str(required)
            for item in self._required_tools(name, seen):
                if item not in result:
                    result.append(item)
            if name not in result:
                result.append(name)
        return result

    def dependents_of(self, tool_id: str) -> list[str]:
        result: list[str] = []
        for name, cfg in (self.manifest().get("tools") or {}).items():
            if not isinstance(cfg, dict):
                continue
            if tool_id in [str(item) for item in cfg.get("requires") or []]:
                result.append(name)
        return result

    def removal_blockers(self, tool_id: str) -> list[dict[str, Any]]:
        """Installed/pending dependents that prevent removing `tool_id`."""
        blockers: list[dict[str, Any]] = []
        for name in self.dependents_of(tool_id):
            other = self.tool_metadata(name) or {}
            installed_parts = [
                key
                for key in ("runtime", "models")
                if isinstance(other.get(key), dict)
                and self._part_state(name, key) in ("installed", "partial")
            ]
            pending = bool(self._pending_parts(name))
            if installed_parts or pending:
                blockers.append(
                    {
                        "id": name,
                        "label": other.get("label") or name,
                        "parts": installed_parts,
                        "pending": pending,
                    }
                )
        return blockers

    def _pending_ops(self) -> list[dict[str, Any]]:
        return [*self.operations.values(), *self.queue]

    def _pending_parts(self, tool_id: str) -> set[str]:
        parts: set[str] = set()
        for item in self._pending_ops():
            if (
                item.get("tool") == tool_id
                and item.get("kind") == "install"
                and item.get("status") in self.ACTIVE_STATES
            ):
                parts.update(str(part) for part in item.get("parts") or [])
        return parts

    def _dependency_state(self, tool_id: str) -> str:
        """installed | pending | missing | failed for a required tool."""
        if self._runtime_tool_installed(tool_id):
            return "installed"
        for item in self._pending_ops():
            if (
                item.get("tool") == tool_id
                and item.get("kind") == "install"
                and item.get("status") in self.ACTIVE_STATES
            ):
                return "pending"
        for item in self.history:
            if item.get("tool") == tool_id and item.get("kind") == "install":
                return "failed" if item.get("status") in ("error", "canceled") else "missing"
        return "missing"

    def _ensure_required_ops(self, tool_id: str) -> int:
        """Queue missing required runtimes (caller holds the lock)."""
        module = self.module()
        if module is None:
            return 0
        added = 0
        for required in self._required_tools(tool_id):
            if self._runtime_tool_installed(required):
                continue
            cfg = self.tool_metadata(required)
            if not cfg:
                continue
            pending = self._pending_parts(required)
            missing = [
                part for part in module.requested_parts(cfg, "all") if part not in pending
            ]
            if not missing:
                continue
            try:
                required_parts, _ = self._validate(required, missing, None)
            except ValueError:
                continue
            required_op = self._new_op("install", required, required_parts)
            required_op["depends_on"] = self._required_tools(required)
            self.queue.append(required_op)
            added += 1
        return added

    def start_install(
        self, tool_id: str, parts: Any, token: str | None
    ) -> dict[str, Any]:
        if self.embedded:
            raise ValueError(tr("This AppImage already includes all dependencies"))
        requested, _ = self._validate(tool_id, parts, token)
        with self.lock:
            pending = self._pending_parts(tool_id)
            if pending:
                requested = [part for part in requested if part not in pending]
                if not requested:
                    # Already downloading/queued: idempotent.
                    return self.status()
            op = self._new_op("install", tool_id, requested)
            op["depends_on"] = self._required_tools(tool_id)
            # Required runtimes (e.g. Qwen for FLUX/TRELLIS) install first.
            self._ensure_required_ops(tool_id)
            if token:
                self.tokens[op["id"]] = token
            self.queue.append(op)
            self._persist()
        self._schedule()
        return self.status()

    def start_remove(self, tool_id: str, parts: Any, purge: bool = False) -> dict[str, Any]:
        if self.embedded:
            raise ValueError(tr("This AppImage does not allow removing embedded dependencies"))
        module = self.module()
        cfg = self.tool_metadata(tool_id)
        if module is None or cfg is None:
            raise ValueError(tr("Unknown tool: {tool}", tool=tool_id))
        if isinstance(parts, list):
            parts_arg = ",".join(str(item) for item in parts)
        else:
            parts_arg = str(parts or "all")
        requested = module.requested_parts(cfg, parts_arg)
        with self.lock:
            blockers = self.removal_blockers(tool_id)
            if blockers:
                names = ", ".join(item["label"] for item in blockers)
                raise ValueError(
                    tr(
                        "Cannot remove {tool}: required by {dependents}",
                        tool=cfg.get("label") or tool_id,
                        dependents=names,
                    )
                )
            if any(
                item.get("tool") == tool_id and item.get("status") in self.ACTIVE_STATES
                for item in self._pending_ops()
            ):
                raise ValueError(tr("{tool} is already queued", tool=tool_id))
            op = self._new_op("remove", tool_id, requested, purge=purge)
            self.queue.append(op)
            self._persist()
        self._schedule()
        return self.status()

    def _append_log(self, op: dict[str, Any], text: str) -> None:
        with self.lock:
            seq = int(op.get("log_seq") or 0) + 1
            op["log_seq"] = seq
            logs = op.setdefault("logs", [])
            logs.append({"n": seq, "text": text[:4000]})
            if len(logs) > 400:
                del logs[:100]
            path = op.get("log_path")
        if path:
            try:
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(text + "\n")
            except OSError:
                pass

    def _handle_line(self, op: dict[str, Any], text: str) -> None:
        if not text:
            return
        if text.startswith("{"):
            try:
                event = json.loads(text)
            except json.JSONDecodeError:
                event = None
            if isinstance(event, dict) and event.get("event"):
                self._handle_event(op, event)
                return
        self._append_log(op, text)

    def _handle_event(self, op: dict[str, Any], event: dict[str, Any]) -> None:
        name = event.get("event")
        log_text: str | None = None
        with self.lock:
            if name == "step":
                op["step"] = str(event.get("name") or "")
                if not op.get("paused"):
                    op["status"] = "running"
                log_text = f"==> {op['step']}"
            elif name == "progress":
                value = event.get("percent")
                if isinstance(value, (int, float)) and not op.get("bytes_total"):
                    op["progress"] = max(0.0, min(100.0, float(value)))
                if event.get("message"):
                    op["step"] = str(event["message"])
                    log_text = f"==> {op['step']}"
            elif name == "file":
                try:
                    op["file_done"] = int(event.get("done") or 0)
                    op["file_total"] = int(event.get("total") or 0)
                except (TypeError, ValueError):
                    pass
                op["file"] = str(event.get("name") or "")
                if op["file"]:
                    op["step"] = f"downloading {op['file']}"
            elif name == "log":
                text = str(event.get("text") or "")
                if text:
                    self._append_log(op, text)
                return
            elif name == "done":
                if not op.get("cancel_requested"):
                    op["status"] = "done"
                    op["progress"] = 100.0
            elif name == "error":
                op["status"] = "error"
                op["error"] = str(event.get("error") or "installation failed")
                log_text = f"[error] {op['error']}"
        if log_text:
            self._append_log(op, log_text)

    @staticmethod
    def _signal_group(proc: subprocess.Popen[str], sig: int) -> None:
        try:
            os.killpg(proc.pid, sig)
        except (ProcessLookupError, PermissionError):
            try:
                os.kill(proc.pid, sig)
            except OSError:
                pass

    def _schedule(self) -> None:
        """Start every runnable queued operation (downloads run in parallel)."""
        while True:
            with self.lock:
                changed = False
                for op in list(self.queue):
                    if op.get("status") != "queued":
                        continue
                    states = {
                        dep: self._dependency_state(dep)
                        for dep in op.get("depends_on") or []
                    }
                    failed = next(
                        (dep for dep, state in states.items() if state == "failed"), None
                    )
                    if failed is not None:
                        self.queue.remove(op)
                        op["status"] = "error"
                        op["error"] = tr("Required dependency failed: {tool}", tool=failed)
                        op["finished"] = now_iso()
                        self.history.insert(0, op)
                        del self.history[20:]
                        self.tokens.pop(op["id"], None)
                        changed = True
                        continue
                    if any(state in ("pending", "missing") for state in states.values()):
                        if self._ensure_required_ops(op.get("tool") or ""):
                            changed = True
                        continue
                    self.queue.remove(op)
                    op["status"] = "running"
                    op["started"] = op.get("started") or now_iso()
                    self.operations[op["id"]] = op
                    thread = threading.Thread(
                        target=self._run_operation,
                        args=(op,),
                        name=f"aigametools-deps-{op['id'][:6]}",
                        daemon=True,
                    )
                    self.threads[op["id"]] = thread
                    thread.start()
                    changed = True
                if changed:
                    self._persist()
            if not changed:
                return

    def _run_operation(self, op: dict[str, Any]) -> None:
        token = self.tokens.pop(op["id"], None)
        try:
            self._run_op(op, token)
        except Exception as exc:
            with self.lock:
                if op.get("status") not in ("done", "canceled", "error"):
                    op["status"] = "error"
                    op["error"] = str(exc)
        finally:
            with self.lock:
                if op.get("status") in ("running", "paused"):
                    op["status"] = "canceled" if op.get("cancel_requested") else "error"
                    if op["status"] == "error":
                        op["error"] = op.get("error") or "operation interrupted"
                op["finished"] = now_iso()
                op["paused"] = False
                self.operations.pop(op["id"], None)
                self.threads.pop(op["id"], None)
                self.procs.pop(op["id"], None)
                self.monitor_stops.pop(op["id"], None)
                self.history.insert(0, op)
                del self.history[20:]
                self._persist()
            self._schedule()

    def _cancel_file(self, op: dict[str, Any]) -> str:
        return os.path.join(self.cancel_dir, f"{op['id']}.cancel")

    def _run_op(self, op: dict[str, Any], token: str | None) -> None:
        args = [op["kind"], op["tool"], "--parts", ",".join(op["parts"])]
        if op["kind"] == "remove" and op.get("purge"):
            args.append("--purge")
        cancel_file = self._cancel_file(op)
        os.makedirs(self.cancel_dir, exist_ok=True)
        try:
            os.unlink(cancel_file)
        except FileNotFoundError:
            pass
        if op.get("cancel_requested"):
            return
        cmd = [
            sys.executable,
            self.installer_path,
            "--data-dir",
            self.data_dir,
            "--runtimes-dir",
            self.runtimes_dir,
            "--assets-dir",
            self.assets_dir,
            "--manifest",
            self.manifest_path,
            "--recipes-dir",
            self.recipes_dir,
            "--cancel-file",
            cancel_file,
            "--events",
            *args,
        ]
        env = os.environ.copy()
        env["AIGAMETOOLS_MODE"] = self.mode
        env["AIGAMETOOLS_EMBEDDED"] = "1" if self.embedded else "0"
        env["AIGAMETOOLS_DATA_DIR"] = self.data_dir
        env["AIGAMETOOLS_RUNTIMES_DIR"] = self.runtimes_dir
        env["AIGAMETOOLS_INSTALL_ASSETS"] = self.assets_dir
        env["PYTHONUNBUFFERED"] = "1"
        env.pop("HF_TOKEN", None)
        if token:
            env["HF_TOKEN"] = token

        proc = subprocess.Popen(
            cmd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=True,
        )
        with self.lock:
            self.procs[op["id"]] = proc
            op["pid"] = proc.pid
            paused = bool(op.get("paused"))
            self._persist()
        if paused:
            self._signal_group(proc, signal.SIGSTOP)
        monitor_stop = threading.Event()
        self.monitor_stops[op["id"]] = monitor_stop
        monitor = None
        if op["kind"] == "install":
            monitor = threading.Thread(
                target=self._monitor,
                args=(op, proc),
                name=f"aigametools-deps-progress-{op['id'][:6]}",
                daemon=True,
            )
            monitor.start()
        assert proc.stdout is not None
        for line in proc.stdout:
            self._handle_line(op, line.rstrip("\n"))
        proc.stdout.close()
        rc = proc.wait()
        monitor_stop.set()
        if monitor is not None:
            monitor.join(timeout=3)
        with self.lock:
            if op.get("cancel_requested"):
                op["status"] = "canceled"
            elif rc != 0 and op.get("status") != "error":
                op["status"] = "error"
                op["error"] = op.get("error") or f"installer exited with code {rc}"
            elif rc == 0 and op.get("status") != "error":
                op["status"] = "done"
                op["progress"] = 100.0
            self.procs.pop(op["id"], None)
            self.monitor_stops.pop(op["id"], None)
        try:
            os.unlink(cancel_file)
        except FileNotFoundError:
            pass

    def _part_targets(self, op: dict[str, Any]) -> list[tuple[str, int]]:
        module = self.module()
        cfg = self.tool_metadata(op["tool"]) or {}
        targets: list[tuple[str, int]] = []
        for part in op.get("parts") or []:
            part_cfg = cfg.get(part)
            if not isinstance(part_cfg, dict):
                continue
            try:
                target = (
                    module.resolve_part_target(
                        Path(self.data_dir), Path(self.runtimes_dir), part_cfg
                    )
                    if module
                    else Path(self.data_dir)
                )
            except Exception:
                continue
            targets.append((str(target), int(part_cfg.get("size") or 0)))
        return targets

    def _monitor(self, op: dict[str, Any], proc: subprocess.Popen[str]) -> None:
        targets = self._part_targets(op)
        if not targets:
            return
        total = sum(size for _, size in targets)
        with self.lock:
            op["bytes_total"] = total
        last_done = 0
        last_time = time.time()
        speed = 0.0
        stop = self.monitor_stops.get(op["id"])
        while stop is not None and not stop.wait(1.0):
            if proc.poll() is not None:
                break
            with self.lock:
                if op["id"] not in self.operations:
                    break
                if op.get("paused"):
                    last_time = time.time()
                    continue
            done = 0
            for target, size in targets:
                current = self._path_size(target)
                done += min(current, size) if size > 0 else current
            now = time.time()
            elapsed = max(0.001, now - last_time)
            instant = max(0, done - last_done) / elapsed
            speed = instant if speed <= 0 else speed * 0.7 + instant * 0.3
            last_done = done
            last_time = now
            with self.lock:
                op["bytes_done"] = done
                op["speed"] = speed
                if total > 0:
                    op["progress"] = max(
                        float(op.get("progress") or 0), min(99.0, done * 100.0 / total)
                    )
                    op["eta"] = int((total - done) / speed) if speed > 0 and total > done else None

    def _matching_ops(
        self, target: str | None, statuses: tuple[str, ...]
    ) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for op in self._pending_ops():
            if op.get("status") not in statuses:
                continue
            if target and target not in (op.get("tool"), op.get("id")):
                continue
            result.append(op)
        return result

    def pause(self, target: str | None = None) -> dict[str, Any]:
        procs: list[subprocess.Popen[str]] = []
        with self.lock:
            ops = self._matching_ops(target, ("queued", "running"))
            if not ops:
                if self._matching_ops(target, ("paused",)):
                    raise ValueError(tr("Operation cannot be paused right now"))
                raise ValueError(tr("No operation in progress"))
            for op in ops:
                op["paused"] = True
                op["status"] = "paused"
                op["step"] = "paused by the user"
                proc = self.procs.get(op["id"])
                if proc is not None:
                    procs.append(proc)
            self._persist()
        for proc in procs:
            if proc.poll() is None:
                self._signal_group(proc, signal.SIGSTOP)
        return self.status()

    def resume(self, target: str | None = None) -> dict[str, Any]:
        procs: list[subprocess.Popen[str]] = []
        with self.lock:
            ops = self._matching_ops(target, ("paused",))
            if not ops:
                raise ValueError(tr("Operation is not paused"))
            for op in ops:
                op["paused"] = False
                running = op["id"] in self.operations
                op["status"] = "running" if running else "queued"
                op["step"] = "resuming" if running else "preparing"
                proc = self.procs.get(op["id"])
                if proc is not None:
                    procs.append(proc)
            self._persist()
        for proc in procs:
            if proc.poll() is None:
                self._signal_group(proc, signal.SIGCONT)
        self._schedule()
        return self.status()

    def cancel(self, target: str | None = None) -> dict[str, Any]:
        procs: list[subprocess.Popen[str]] = []
        cancel_files: list[str] = []
        with self.lock:
            ops = self._matching_ops(target, ("queued", "running", "paused"))
            if not ops:
                raise ValueError(
                    tr("Operation not found") if target else tr("No operation in progress")
                )
            for op in ops:
                queued = next(
                    (item for item in self.queue if item.get("id") == op.get("id")), None
                )
                if queued is not None:
                    self.queue.remove(queued)
                    queued["status"] = "canceled"
                    queued["finished"] = now_iso()
                    self.history.insert(0, queued)
                    del self.history[20:]
                    self.tokens.pop(queued["id"], None)
                    continue
                op["cancel_requested"] = True
                op["step"] = "canceling"
                proc = self.procs.get(op["id"])
                if proc is not None:
                    procs.append(proc)
                cancel_files.append(self._cancel_file(op))
            self._persist()
        for path in cancel_files:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            try:
                Path(path).touch()
            except OSError:
                pass
        for proc in procs:
            if proc.poll() is None:
                self._signal_group(proc, signal.SIGCONT)
                self._signal_group(proc, signal.SIGTERM)
        if procs:
            def force() -> None:
                time.sleep(15)
                for proc in procs:
                    if proc.poll() is None:
                        self._signal_group(proc, signal.SIGKILL)

            threading.Thread(
                target=force, name="aigametools-deps-kill", daemon=True
            ).start()
        return self.status()

    def stop(self) -> None:
        with self.lock:
            queued = list(self.queue)
            self.queue.clear()
            for op in queued:
                op["status"] = "canceled"
                op["finished"] = now_iso()
                self.history.insert(0, op)
                self.tokens.pop(op["id"], None)
            del self.history[20:]
            active_ids = list(self.operations.keys())
        for op_id in active_ids:
            try:
                self.cancel(op_id)
            except Exception:
                pass
        for thread in list(self.threads.values()):
            if thread.is_alive() and thread is not threading.current_thread():
                thread.join(timeout=5)
        with self.lock:
            procs = list(self.procs.values())
        for proc in procs:
            if proc.poll() is None:
                self._signal_group(proc, signal.SIGKILL)


class UIHandler(BaseHTTPRequestHandler):
    server_version = f"aigametools-ui/{APP_VERSION}"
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

    def _serve_animation_catalog(self, path: str) -> bool:
        rel = urllib.parse.urlparse(path).path.lstrip("/")
        prefix = "animation-catalog/"
        if not rel.startswith(prefix):
            return False
        sub = rel[len(prefix):]
        base = os.environ.get("AIGAMETOOLS_ANIMATION_CATALOG_DIR") or os.path.join(
            self.manager.data_dir, "animation-catalog"
        )
        target = os.path.join(base, sub)
        if not is_within(base, target) or not os.path.isfile(target):
            return False
        ext = os.path.splitext(target)[1].lower()
        if ext not in WEB_STATIC_EXTS:
            self._send_error_json(tr("File type not allowed"), 403)
            return True
        ctype = None
        if ext == ".glb":
            ctype = "model/gltf-binary"
        elif ext == ".gltf":
            ctype = "model/gltf+json"
        elif ext == ".svg":
            ctype = "image/svg+xml"
        self._send_file(target, ctype, max_age=3600)
        return True

    def _serve_web(self, path: str) -> None:
        """Serve files from the compiled frontend directory (dist)."""
        if self._serve_animation_catalog(path):
            return
        parsed_path = urllib.parse.urlparse(path).path
        segments = [segment for segment in parsed_path.split("/") if segment]
        type_ids = {
            str(item.get("id"))
            for item in (self.manager.config.get("types") or [])
            if isinstance(item, dict) and item.get("id")
        }
        if (
            len(segments) == 2
            and segments[0] in type_ids
            and re.fullmatch(r"[A-Za-z0-9._-]+", segments[1])
        ):
            index = os.path.join(self.web_dir, "index.html")
            if os.path.isfile(index):
                self._send_file(index, "text/html; charset=utf-8")
                return
            body = frontend_missing_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        rel = parsed_path.lstrip("/")
        if not rel or rel.endswith("/"):
            rel += "index.html"
        target = os.path.join(self.web_dir, rel)
        if not is_within(self.web_dir, target):
            self._send_error_json(tr("Path not allowed"), 403)
            return
        ext = os.path.splitext(target)[1].lower()
        if ext not in WEB_STATIC_EXTS:
            self._send_error_json(tr("File type not allowed"), 403)
            return
        if ext == ".html" and not os.path.isfile(target) and rel != "index.html":
            self._send_error_json(tr("File not found"), 404)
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
            body = frontend_missing_html().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        self._send_error_json(tr("File not found"), 404)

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

    def _send_file(
        self,
        path: str,
        content_type: str | None = None,
        download: bool = False,
        max_age: int | None = None,
    ) -> None:
        if not os.path.isfile(path):
            self._send_error_json(tr("File not found"), 404)
            return
        size = file_size(path)
        ctype = content_type or mimetypes.guess_type(path)[0] or "application/octet-stream"
        start = 0
        end = size - 1
        partial = False
        range_header = (self.headers.get("Range") or "").strip()
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
            if match and (match.group(1) or match.group(2)):
                start_text, end_text = match.groups()
                if not start_text:
                    suffix = int(end_text)
                    if suffix > 0:
                        start = max(0, size - suffix)
                        end = size - 1
                        partial = True
                else:
                    start = int(start_text)
                    end = int(end_text) if end_text else size - 1
                    if start < size and start <= end:
                        end = min(end, size - 1)
                        partial = True
                    else:
                        partial = False
                if not partial:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            else:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        length = end - start + 1 if partial else size
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if partial:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if max_age is not None:
            self.send_header("Cache-Control", f"public, max-age={int(max_age)}")
        else:
            self.send_header("Cache-Control", "no-store")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{os.path.basename(path)}"')
        self.end_headers()
        if length <= 0:
            return
        with open(path, "rb") as handle:
            if start:
                handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def _read_body(self, limit: int) -> bytes:
        length = int(self.headers.get("Content-Length") or "0")
        if length < 0 or length > limit:
            raise ValueError(tr("Request body too large"))
        data = self.rfile.read(length)
        if len(data) != length:
            raise ValueError(tr("Incomplete body"))
        return data

    def _read_json(self) -> dict[str, Any]:
        raw = self._read_body(MAX_JSON_BODY)
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception as exc:
            raise ValueError(tr("Invalid JSON: {exc}", exc=exc)) from exc
        if not isinstance(payload, dict):
            raise ValueError(tr("JSON must be an object"))
        return payload


    def _cli_meta(self) -> dict[str, Any]:
        manager = self.manager
        return {
            "api_version": API_VERSION,
            "server_version": APP_VERSION,
            "server_commit": APP_COMMIT,
            "mode": manager.mode or "container",
            "tools_version": manager.config.get("version"),
            "workspace": manager.workspace_dir,
            "outputs": manager.outputs_dir,
            "uploads": manager.uploads_dir,
            "data_dir": manager.data_dir,
            "features": ["scripts"],
        }

    def _stream_step(self, run_id: str, step_id: str, since: int) -> None:
        manager = self.manager.scripts
        with manager.condition:
            step = manager.steps.get(step_id)
            if not step or step.get("run_id") != run_id:
                self._send_error_json(tr("Step not found"), 404)
                return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        cursor = max(0, since)
        last_status: Any = None
        try:
            while True:
                with manager.condition:
                    step = manager.steps.get(step_id)
                    if not step or step.get("run_id") != run_id:
                        break
                    status = step.get("status", "queued")
                    logs = [
                        entry for entry in (step.get("log") or [])
                        if int(entry.get("n", 0)) >= cursor
                    ]
                    terminal = status in TERMINAL_STATES
                    events: list[dict[str, Any]] = []
                    if status != last_status:
                        events.append(
                            {
                                "type": "snapshot",
                                "id": step_id,
                                "tool": step.get("tool"),
                                "title": step.get("title"),
                                "status": status,
                                "queue_position": 0,
                                "progress": None,
                            }
                        )
                        last_status = status
                    for entry in logs:
                        events.append(
                            {
                                "type": "log",
                                "n": entry.get("n"),
                                "stream": entry.get("stream"),
                                "text": entry.get("text"),
                            }
                        )
                        cursor = max(cursor, int(entry.get("n") or 0) + 1)
                    if terminal:
                        events.append(
                            {
                                "type": "done",
                                "id": step_id,
                                "status": status,
                                "returncode": step.get("returncode"),
                                "error": step.get("error"),
                                "title": step.get("title"),
                                "progress": None,
                                "artifacts": manager._step_artifacts(step),
                            }
                        )
                    if not events and not terminal:
                        manager.condition.wait(timeout=2.0)
                        continue
                for event in events:
                    self.wfile.write(
                        (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
                    )
                    self.wfile.flush()
                if terminal:
                    break
        except (BrokenPipeError, ConnectionResetError):
            return

    def _stream_script(self, run_id: str, since: int) -> None:
        manager = self.manager.scripts
        with manager.condition:
            if run_id not in manager.runs:
                self._send_error_json(tr("Script not found"), 404)
                return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        cursor = max(0, since)
        try:
            while True:
                with manager.condition:
                    run = manager.runs.get(run_id)
                    if not run:
                        return
                    status = run.get("status", "queued")
                    chunks = [
                        chunk for chunk in (run.get("chunks") or [])
                        if int(chunk.get("n", 0)) >= cursor
                    ]
                    terminal = status in TERMINAL_STATES
                    done = None
                    if terminal:
                        done = {
                            "type": "done",
                            "id": run_id,
                            "status": status,
                            "exit_code": run.get("exit_code"),
                            "error": run.get("error"),
                            "artifacts": manager._public_artifacts(run),
                            "downloads": manager._public_downloads(run),
                        }
                    if not chunks and not terminal:
                        manager.condition.wait(timeout=2.0)
                        continue
                for chunk in chunks:
                    event = {
                        "type": "chunk",
                        "n": chunk.get("n"),
                        "stream": chunk.get("stream"),
                        "data": chunk.get("data"),
                    }
                    self.wfile.write((json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8"))
                    self.wfile.flush()
                    cursor = max(cursor, int(chunk.get("n") or 0) + 1)
                if done is not None:
                    self.wfile.write((json.dumps(done, ensure_ascii=False) + "\n").encode("utf-8"))
                    self.wfile.flush()
                    break
        except (BrokenPipeError, ConnectionResetError):
            return

    def _read_script_envelope(self) -> tuple[dict[str, Any], bytes]:
        body = self._read_body(MAX_UPLOAD + 2 * 1024 * 1024)
        if len(body) < 4:
            raise ValueError("Invalid script archive envelope")
        meta_len = int.from_bytes(body[:4], "big")
        if meta_len <= 0 or 4 + meta_len > len(body) or meta_len > MAX_JSON_BODY * 4:
            raise ValueError("Invalid script metadata length")
        try:
            meta = json.loads(body[4 : 4 + meta_len].decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"Invalid script metadata: {exc}") from exc
        if not isinstance(meta, dict):
            raise ValueError("Script metadata must be an object")
        return meta, body[4 + meta_len :]

    def _stream_job(self, job_id: str, since: int) -> None:
        """Stream job updates as NDJSON until a terminal state."""
        manager = self.manager
        with manager.condition:
            if manager.snapshot(job_id) is None:
                self._send_error_json(tr("Job not found"), 404)
                return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        cursor = max(0, since)
        last_status: Any = None
        last_queue: Any = None
        last_progress: Any = None
        try:
            while True:
                with manager.condition:
                    snap = manager.snapshot(job_id, since=cursor)
                    if snap is None:
                        break
                    status = snap.get("status")
                    queue_position = snap.get("queue_position")
                    progress = snap.get("progress")
                    progress_key = (
                        json.dumps(progress, sort_keys=True) if progress else None
                    )
                    terminal = status in TERMINAL_STATES
                    events: list[dict[str, Any]] = []
                    if (
                        status != last_status
                        or queue_position != last_queue
                        or progress_key != last_progress
                    ):
                        events.append(
                            {
                                "type": "snapshot",
                                "id": job_id,
                                "tool": snap.get("tool"),
                                "title": snap.get("title"),
                                "status": status,
                                "queue_position": queue_position,
                                "progress": progress,
                            }
                        )
                        last_status = status
                        last_queue = queue_position
                        last_progress = progress_key
                    for entry in snap.get("log") or []:
                        events.append(
                            {
                                "type": "log",
                                "n": entry.get("n"),
                                "stream": entry.get("stream"),
                                "text": entry.get("text"),
                            }
                        )
                        cursor = max(cursor, int(entry.get("n") or 0) + 1)
                    if terminal:
                        events.append(
                            {
                                "type": "done",
                                "id": job_id,
                                "status": status,
                                "returncode": snap.get("returncode"),
                                "error": snap.get("error"),
                                "title": snap.get("title"),
                                "progress": progress,
                                "artifacts": snap.get("artifacts") or [],
                            }
                        )
                    if not events and not terminal:
                        manager.condition.wait(timeout=2.0)
                        continue
                for event in events:
                    self.wfile.write(
                        (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")
                    )
                    self.wfile.flush()
                if terminal:
                    break
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_GET(self) -> None:  # noqa: N802
        set_request_lang(parse_accept_language(self.headers.get("Accept-Language")))
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if path == "/tools.json":
                self._send_file(os.path.join(self.manager.lib_dir, "tools.json"), "application/json; charset=utf-8")
                return
            if path == "/tools.pt-BR.json":
                overlay = os.path.join(self.manager.lib_dir, "tools.pt-BR.json")
                if os.path.isfile(overlay):
                    self._send_file(overlay, "application/json; charset=utf-8")
                    return
                self._send_error_json(tr("File not found"), 404)
                return
            if path.startswith("/api/"):
                if path == "/api/workspace/file":
                    raw = query.get("path", [""])[0]
                    resolved = self.manager.workspace_file(raw)
                    if not resolved:
                        self._send_error_json(tr("File not found"), 404)
                        return
                    self._send_file(resolved)
                    return
                if path == "/api/health":
                    try:
                        disk = shutil.disk_usage(self.manager.data_dir)
                        disk_payload = {
                            "total": disk.total,
                            "used": disk.used,
                            "free": disk.free,
                        }
                    except OSError:
                        disk_payload = None
                    self._send_json(
                        {
                            "ok": True,
                            "time": now_iso(),
                            "mode": self.manager.mode or "container",
                            "embedded": self.manager.embedded,
                            "installable": not self.manager.embedded,
                            "version": APP_VERSION,
                            "commit": APP_COMMIT,
                            "tools_version": self.manager.config.get("version"),
                            "workspace": self.manager.workspace_dir,
                            "uploads_dir": self.manager.uploads_dir,
                            "outputs_dir": self.manager.outputs_dir,
                            "data_dir": self.manager.data_dir,
                            "runtimes_dir": self.manager.dependencies.runtimes_dir,
                            "tools_count": len(self.manager.tools),
                            "dependencies": self.manager.dependencies.summary(),
                            "disk": disk_payload,
                            "device": gpu_device_info(),
                        }
                    )
                    return
                if path == "/api/update":
                    self._send_json(self.manager.update_checker.status())
                    return
                if path == "/api/system":
                    self._send_json(system_metrics())
                    return
                if path == "/api/cli/meta":
                    self._send_json(self._cli_meta())
                    return
                if path == "/api/scripts":
                    try:
                        limit = int(query.get("limit", [None])[0]) if query.get("limit", [None])[0] else None
                        offset = int(query.get("offset", ["0"])[0] or "0")
                    except ValueError:
                        self._send_error_json(tr("Invalid limit/offset"), 400)
                        return
                    self._send_json(self.manager.scripts.list_runs(limit=limit, offset=offset))
                    return
                match = re.fullmatch(r"/api/scripts/([^/]+)/stream", path)
                if match:
                    run_id = urllib.parse.unquote(match.group(1))
                    since = int(query.get("since", ["0"])[0] or "0")
                    self._stream_script(run_id, since)
                    return
                match = re.fullmatch(r"/api/scripts/([^/]+)/files/(.+)", path)
                if match:
                    run_id = urllib.parse.unquote(match.group(1))
                    name = urllib.parse.unquote(match.group(2))
                    target = self.manager.scripts.artifact_file(run_id, name)
                    if target is None:
                        self._send_error_json(tr("File not found"), 404)
                    else:
                        self._send_file(target, download=query.get("download", ["0"])[0] == "1")
                    return
                match = re.fullmatch(r"/api/scripts/([^/]+)/downloads/([^/]+)/file", path)
                if match:
                    run_id = urllib.parse.unquote(match.group(1))
                    download_id = urllib.parse.unquote(match.group(2))
                    target = self.manager.scripts.download_file_path(run_id, download_id)
                    if target is None:
                        self._send_error_json(tr("File not found"), 404)
                    else:
                        self._send_file(target, download=True)
                    return
                match = re.fullmatch(r"/api/scripts/([^/]+)/downloads", path)
                if match:
                    run_id = urllib.parse.unquote(match.group(1))
                    try:
                        self._send_json({"downloads": self.manager.scripts.list_downloads(run_id)})
                    except ValueError as exc:
                        self._send_error_json(str(exc), 404)
                    return
                match = re.fullmatch(r"/api/scripts/([^/]+)/steps/([^/]+)/stream", path)
                if match:
                    run_id = urllib.parse.unquote(match.group(1))
                    step_id = urllib.parse.unquote(match.group(2))
                    since = int(query.get("since", ["0"])[0] or "0")
                    self._stream_step(run_id, step_id, since)
                    return
                match = re.fullmatch(r"/api/scripts/([^/]+)/steps/([^/]+)", path)
                if match:
                    run_id = urllib.parse.unquote(match.group(1))
                    step_id = urllib.parse.unquote(match.group(2))
                    snapshot = self.manager.scripts.step_snapshot(run_id, step_id)
                    if snapshot is None:
                        self._send_error_json(tr("Step not found"), 404)
                    else:
                        self._send_json(snapshot)
                    return
                match = re.fullmatch(r"/api/scripts/([^/]+)", path)
                if match:
                    run_id = urllib.parse.unquote(match.group(1))
                    snapshot = self.manager.scripts.snapshot(run_id)
                    if snapshot is None:
                        self._send_error_json(tr("Script not found"), 404)
                    else:
                        self._send_json(snapshot)
                    return
                if path == "/api/dependencies":
                    since_raw = query.get("since", [None])[0]
                    try:
                        since = int(since_raw) if since_raw not in (None, "") else None
                    except ValueError:
                        self._send_error_json(tr("Invalid since"), 400)
                        return
                    self._send_json(self.manager.dependencies.status(since))
                    return
                match = re.fullmatch(r"/api/dependencies/([^/]+)", path)
                if match:
                    tool_id = urllib.parse.unquote(match.group(1))
                    payload = self.manager.dependencies.status()
                    tools = [item for item in payload.get("tools", []) if item.get("id") == tool_id]
                    if not tools:
                        self._send_error_json(tr("Dependency not found"), 404)
                    else:
                        payload["tools"] = tools
                        self._send_json(payload)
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
                if path == "/api/prompts/defaults":
                    self._send_json(self.manager.prompt_defaults())
                    return
                if path == "/api/presets/bonemap":
                    self._send_json({"presets": self.manager.list_bonemap_presets()})
                    return
                if path == "/api/assets":
                    try:
                        limit = int(query.get("limit", ["10"])[0] or "10")
                        offset = int(query.get("offset", ["0"])[0] or "0")
                    except ValueError:
                        self._send_error_json(tr("Invalid limit/offset"), 400)
                        return
                    filter_name = query.get("filter", [""])[0] or query.get("type", [""])[0] or ""
                    favorites_only = query.get("favorites", ["0"])[0] not in ("0", "", "false", "False")
                    try:
                        payload = self.manager.list_asset_jobs(
                            limit=max(1, min(100, limit)),
                            offset=max(0, offset),
                            filter_name=filter_name,
                            favorites_only=favorites_only,
                            tool=query.get("tool", [""])[0] or "",
                            capability=query.get("capability", [""])[0] or "",
                            search=query.get("q", [""])[0] or query.get("search", [""])[0] or "",
                            pipeline_id=query.get("pipeline_id", [""])[0] or "",
                            has_artifacts=query.get("has_artifacts", ["0"])[0] not in ("0", "", "false", "False"),
                            all_artifacts=query.get("all_artifacts", ["0"])[0] not in ("0", "", "false", "False"),
                        )
                    except ValueError as exc:
                        self._send_error_json(str(exc), 400)
                        return
                    self._send_json(payload)
                    return
                if path == "/api/vegetation/catalog":
                    try:
                        params = {
                            key: values[0]
                            for key, values in query.items()
                            if values
                        }
                        self._send_json(self.manager.vegetation_catalog(params))
                    except (RuntimeError, ValueError) as exc:
                        self._send_error_json(str(exc), 400)
                    return
                if path == "/api/vegetation/schema":
                    try:
                        species = (query.get("species") or [""])[0]
                        self._send_json(self.manager.vegetation_schema(species))
                    except (RuntimeError, ValueError) as exc:
                        self._send_error_json(str(exc), 400)
                    return
                if path == "/api/vegetation/preset":
                    try:
                        species = (query.get("species") or [""])[0]
                        self._send_json(self.manager.vegetation_preset(species))
                    except (RuntimeError, ValueError) as exc:
                        self._send_error_json(str(exc), 400)
                    return
                if path == "/api/character/catalog":
                    try:
                        self._send_json(self.manager.character_catalog())
                    except (RuntimeError, ValueError) as exc:
                        self._send_error_json(str(exc), 400)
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
                match = re.fullmatch(r"/api/jobs/([^/]+)/ardy-editor", path)
                if match:
                    job_id = urllib.parse.unquote(match.group(1))
                    self._send_json(self.manager.ardy_editor_state(job_id))
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)", path)
                if match:
                    since = int(query.get("since", ["0"])[0] or "0")
                    snapshot = self.manager.snapshot(match.group(1), since=since)
                    if snapshot is None:
                        self._send_error_json(tr("Job not found"), 404)
                    else:
                        self._send_json(snapshot)
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)/stream", path)
                if match:
                    since = int(query.get("since", ["0"])[0] or "0")
                    self._stream_job(match.group(1), since)
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)/preview", path)
                if match:
                    job_id = urllib.parse.unquote(match.group(1))
                    data = self.manager.live_preview_bytes(job_id)
                    if data is None:
                        self._send_error_json(tr("Preview not found"), 404)
                    else:
                        self.send_response(200)
                        self.send_header("Content-Type", "image/png")
                        self.send_header("Content-Length", str(len(data)))
                        self.send_header("Cache-Control", "no-store")
                        self.end_headers()
                        self.wfile.write(data)
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)/thumbnail", path)
                if match:
                    target = self.manager.thumbnail_path(match.group(1))
                    if target is None:
                        self._send_error_json(tr("Thumbnail not found"), 404)
                    else:
                        self._send_file(target, "image/png")
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)/inputs/(.+)", path)
                if match:
                    job_id = match.group(1)
                    field_name = urllib.parse.unquote(match.group(2))
                    try:
                        index = int(query.get("index", ["0"])[0])
                    except ValueError:
                        self._send_error_json(tr("Invalid field"), 400)
                        return
                    resolved = self.manager.input_file(job_id, field_name, index=index)
                    if resolved is None:
                        self._send_error_json(tr("Input file not found"), 404)
                        return
                    target, mime = resolved
                    self._send_file(
                        target,
                        mime,
                        download=query.get("download", ["0"])[0] == "1",
                    )
                    return
                match = re.fullmatch(r"/api/jobs/([^/]+)/files/(.+)", path)
                if match:
                    job_id = match.group(1)
                    name = urllib.parse.unquote(match.group(2))
                    snapshot = self.manager.snapshot(job_id)
                    if snapshot is None:
                        self._send_error_json(tr("Job not found"), 404)
                        return
                    target = self.manager.artifact_path(job_id, name)
                    if target is None:
                        self._send_error_json(tr("File not found"), 404)
                        return
                    roots = [self.manager.outputs_dir]
                    for key in ("outputs_dir", "job_dir"):
                        value = snapshot.get(key)
                        if value:
                            roots.append(str(value))
                    workspace = snapshot.get("workspace")
                    if workspace:
                        roots.append(
                            os.path.join(str(workspace), WORKSPACE_DIR_NAME, "outputs")
                        )
                    if not any(is_within(root, target) for root in roots):
                        self._send_error_json(tr("File type not allowed"), 403)
                        return
                    self._send_file(target, download=query.get("download", ["0"])[0] == "1")
                    return
                self._send_error_json(tr("Route not found"), 404)
                return
            self._serve_web(path)
        except Exception as exc:
            self._send_error_json(tr("Internal error: {exc}", exc=exc), 500)

    def do_POST(self) -> None:  # noqa: N802
        set_request_lang(parse_accept_language(self.headers.get("Accept-Language")))
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            if path == "/api/upload":
                name = self.headers.get("X-Filename") or query.get("name", ["upload.bin"])[0]
                name = urllib.parse.unquote(name)
                data = self._read_body(MAX_UPLOAD)
                tool_id = query.get("tool", [""])[0]
                field_name = query.get("field", [""])[0]
                self._send_json(
                    self.manager.upload_path(name, data, tool_id=tool_id, field_name=field_name)
                )
                return
            if path == "/api/assets/attach":
                payload = self._read_json()
                self._send_json(self.manager.attach_input(payload))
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
            if path == "/api/prompts/translate":
                payload = self._read_json()
                try:
                    result = self.manager.prompt_translate(payload)
                except Exception as exc:
                    status = getattr(exc, "status", None)
                    if isinstance(status, int):
                        self._send_error_json(str(exc), status)
                        return
                    raise
                self._send_json(result)
                return
            if path == "/api/prompts/improve":
                payload = self._read_json()
                try:
                    result = self.manager.prompt_improve(payload)
                except Exception as exc:
                    status = getattr(exc, "status", None)
                    if isinstance(status, int):
                        self._send_error_json(str(exc), status)
                        return
                    raise
                self._send_json(result)
                return
            if path == "/api/scripts":
                meta, archive = self._read_script_envelope()
                snapshot = self.manager.scripts.create_run(meta, archive)
                self._send_json(snapshot, 201)
                return
            match = re.fullmatch(r"/api/scripts/([^/]+)/cancel", path)
            if match:
                run_id = urllib.parse.unquote(match.group(1))
                snapshot = self.manager.scripts.cancel_run(run_id)
                if snapshot is None:
                    self._send_error_json(tr("Script not found"), 404)
                else:
                    self._send_json(snapshot)
                return
            match = re.fullmatch(r"/api/scripts/([^/]+)/steps", path)
            if match:
                run_id = urllib.parse.unquote(match.group(1))
                payload = self._read_json()
                snapshot = self.manager.scripts.create_step(run_id, payload)
                self._send_json(snapshot, 201)
                return
            match = re.fullmatch(r"/api/scripts/([^/]+)/steps/([^/]+)/cancel", path)
            if match:
                run_id = urllib.parse.unquote(match.group(1))
                step_id = urllib.parse.unquote(match.group(2))
                snapshot = self.manager.scripts.cancel_step(run_id, step_id)
                if snapshot is None:
                    self._send_error_json(tr("Step not found"), 404)
                else:
                    self._send_json(snapshot)
                return
            match = re.fullmatch(r"/api/scripts/([^/]+)/downloads", path)
            if match:
                run_id = urllib.parse.unquote(match.group(1))
                payload = self._read_json()
                download = self.manager.scripts.register_download(run_id, payload)
                self._send_json(download, 201)
                return
            match = re.fullmatch(r"/api/scripts/([^/]+)/artifacts", path)
            if match:
                run_id = urllib.parse.unquote(match.group(1))
                payload = self._read_json()
                artifact = self.manager.scripts.publish_artifact(run_id, payload)
                self._send_json(artifact, 201)
                return
            if path == "/api/assets/inspect":
                payload = self._read_json()
                raw_path = str(payload.get("path") or "").strip()
                if not raw_path:
                    raise ValueError(tr("Invalid field"))
                if not os.path.isabs(raw_path):
                    raw_path = os.path.join(self.manager.workspace_dir, raw_path)
                inspected_path = os.path.abspath(raw_path)
                if not self.manager._is_input_path(inspected_path):
                    raise ValueError(tr("Input file is outside the allowed folders: {name}", name=raw_path))
                if not os.path.isfile(inspected_path):
                    raise ValueError(tr("Input file not found: {name}", name=raw_path))
                self._send_json({"path": inspected_path, "analysis": self.manager._inspect_file(inspected_path)})
                return
            if path == "/api/jobs":
                payload = self._read_json()
                snapshot = self.manager.new_job(payload)
                self._send_json(snapshot, 201)
                return
            match = re.fullmatch(r"/api/jobs/([^/]+)/variations", path)
            if match:
                job_id = urllib.parse.unquote(match.group(1))
                payload = self._read_json()
                snapshot = self.manager.append_variation(job_id, payload)
                self._send_json(snapshot, 201)
                return
            match = re.fullmatch(r"/api/jobs/([^/]+)/cancel", path)
            if match:
                snapshot = self.manager.cancel(match.group(1))
                if snapshot is None:
                    self._send_error_json(tr("Job not found"), 404)
                else:
                    self._send_json(snapshot)
                return
            match = re.fullmatch(r"/api/dependencies/([^/]+)/install", path)
            if match:
                payload = self._read_json()
                tool_id = urllib.parse.unquote(match.group(1))
                token = payload.get("token")
                if token is not None and not isinstance(token, str):
                    raise ValueError(tr("Invalid token"))
                parts = payload.get("parts", "all")
                self._send_json(
                    self.manager.dependencies.start_install(
                        tool_id, parts, token or None
                    ),
                    202,
                )
                return
            match = re.fullmatch(r"/api/dependencies/([^/]+)/remove", path)
            if match:
                payload = self._read_json()
                tool_id = urllib.parse.unquote(match.group(1))
                self._send_json(
                    self.manager.dependencies.start_remove(
                        tool_id, payload.get("parts", "all"), bool(payload.get("purge"))
                    ),
                    202,
                )
                return
            match = re.fullmatch(r"/api/dependencies/operations/([^/]+)/(cancel|pause|resume)", path)
            if match:
                op_id = urllib.parse.unquote(match.group(1))
                deps = self.manager.dependencies
                action = match.group(2)
                if action == "pause":
                    self._send_json(deps.pause(op_id), 202)
                elif action == "resume":
                    self._send_json(deps.resume(op_id), 202)
                else:
                    self._send_json(deps.cancel(op_id), 202)
                return
            match = re.fullmatch(r"/api/dependencies/([^/]+)/(pause|resume)", path)
            if match:
                tool_id = urllib.parse.unquote(match.group(1))
                deps = self.manager.dependencies
                if match.group(2) == "pause":
                    self._send_json(deps.pause(tool_id), 202)
                else:
                    self._send_json(deps.resume(tool_id), 202)
                return
            match = re.fullmatch(r"/api/dependencies/([^/]+)/cancel", path)
            if match:
                tool_id = urllib.parse.unquote(match.group(1))
                self._send_json(self.manager.dependencies.cancel(tool_id), 202)
                return
            self._send_error_json(tr("Route not found"), 404)
        except ValueError as exc:
            self._send_error_json(str(exc), 400)
        except Exception as exc:
            self._send_error_json(tr("Internal error: {exc}", exc=exc), 500)

    def do_PUT(self) -> None:  # noqa: N802
        set_request_lang(parse_accept_language(self.headers.get("Accept-Language")))
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            match = re.fullmatch(r"/api/jobs/([^/]+)/ardy-editor", path)
            if match:
                job_id = urllib.parse.unquote(match.group(1))
                payload = self._read_json()
                self._send_json(self.manager.save_ardy_editor_state(job_id, payload))
                return
            self._send_error_json(tr("Route not found"), 404)
        except ValueError as exc:
            self._send_error_json(str(exc), 400)
        except Exception as exc:
            self._send_error_json(tr("Internal error: {exc}", exc=exc), 500)

    def do_DELETE(self) -> None:  # noqa: N802
        set_request_lang(parse_accept_language(self.headers.get("Accept-Language")))
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        try:
            match = re.fullmatch(r"/api/scripts/([^/]+)", path)
            if match:
                run_id = urllib.parse.unquote(match.group(1))
                raw_delete_files = query.get("delete_files", ["1"])[0]
                delete_files = raw_delete_files not in ("0", "false", "False", "")
                try:
                    ok = self.manager.scripts.delete_run(run_id, delete_files=delete_files)
                except ValueError as exc:
                    self._send_error_json(str(exc), 409)
                    return
                if ok:
                    self._send_json({"ok": True})
                else:
                    self._send_error_json(tr("Script not found"), 404)
                return
            match = re.fullmatch(r"/api/presets/bonemap/([^/]+)", path)
            if match:
                ok = self.manager.delete_bonemap_preset(urllib.parse.unquote(match.group(1)))
                if ok:
                    self._send_json({"ok": True})
                else:
                    self._send_error_json(tr("Preset not found"), 404)
                return
            match = re.fullmatch(
                r"/api/jobs/([^/]+)/ardy-animations/([^/]+)", path
            )
            if match:
                job_id = urllib.parse.unquote(match.group(1))
                animation_id = urllib.parse.unquote(match.group(2))
                try:
                    snapshot = self.manager.delete_ardy_animation(
                        job_id, animation_id
                    )
                except ValueError as exc:
                    self._send_error_json(str(exc), 409)
                    return
                self._send_json(snapshot)
                return
            match = re.fullmatch(r"/api/jobs/([^/]+)", path)
            if match:
                job_id = urllib.parse.unquote(match.group(1))
                raw_delete_files = query.get("delete_files", ["1"])[0]
                delete_files = raw_delete_files not in ("0", "false", "False", "")
                try:
                    ok = self.manager.delete_job(job_id, delete_files=delete_files)
                except ValueError as exc:
                    self._send_error_json(str(exc), 409)
                    return
                if ok:
                    self._send_json({"ok": True})
                else:
                    self._send_error_json(tr("Job not found"), 404)
                return
            self._send_error_json(tr("Route not found"), 404)
        except Exception as exc:
            self._send_error_json(tr("Internal error: {exc}", exc=exc), 500)


def create_server(
    host: str, port: int, manager: JobManager, ui_dir: str, web_dir: str | None = None
) -> ThreadingHTTPServer:
    httpd = ThreadingHTTPServer((host, port), UIHandler)
    httpd.daemon_threads = True
    httpd.manager = manager  # type: ignore[attr-defined]
    try:
        port = int(httpd.server_address[1])
        if not os.environ.get("AIGAMETOOLS_INTERNAL_API_URL"):
            manager.api_url = f"http://127.0.0.1:{port}"
    except Exception:
        pass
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
    parser.add_argument("--open", action="store_true", help="open the browser on start")
    parser.add_argument("--mock", action="store_true", help="use simulated tools (development)")
    parser.add_argument("--data-dir", default=os.environ.get("AIGAMETOOLS_DATA_DIR"))
    parser.add_argument(
        "--workspace",
        "--output-dir",
        dest="workspace",
        default=os.environ.get("AIGAMETOOLS_WORKSPACE"),
        help="directory where the UI was invoked (default: current directory)",
    )
    parser.add_argument("--ui-dir", default=os.path.dirname(os.path.abspath(__file__)))
    parser.add_argument("--web-dir", default=None, help="compiled frontend directory (default: ui-dir/dist)")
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
    print(f"data: {data_dir}", flush=True)
    print(f"workspace: {manager.workspace_dir}", flush=True)
    print(f"uploads: {manager.uploads_dir}", flush=True)
    print(f"outputs: {manager.outputs_dir}", flush=True)
    print(f"frontend: {httpd.web_dir}", flush=True)  # type: ignore[attr-defined]
    if mock:
        print("mode: mock (no real tools)", flush=True)
    if args.open:
        threading.Thread(target=lambda: (time.sleep(0.6), webbrowser.open(url)), daemon=True).start()
    try:
        httpd.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nshutting down...", flush=True)
    finally:
        manager.stop()
        httpd.shutdown()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
