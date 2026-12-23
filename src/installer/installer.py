#!/usr/bin/env python3
"""On-demand runtime/model installer for the slim container and AppImage shell.

Both the container and the slim AppImage use this module to install only what
the user chooses. An old full/offline AppImage sets AIGAMETOOLS_EMBEDDED=1 and
never installs anything.

Recipes are small shell scripts under ``recipes/``. They receive a normalized
asset directory with the project wrappers/patches and write only inside the
data dir passed by the caller.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Iterator

HERE = Path(__file__).resolve().parent
DEFAULT_MANIFEST = HERE / "dependencies.json"
DEFAULT_RECIPES = HERE / "recipes"
PROJECT_ROOT = HERE.parent.parent
PART_KEYS = ("runtime", "models")


def log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def human_size(value: int | float | None) -> str:
    size = int(value or 0)
    if size >= 1024**3:
        return f"{size / 1024**3:.2f} GB"
    if size >= 1024**2:
        return f"{size / 1024**2:.1f} MB"
    if size >= 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size} B"


def load_manifest(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data.get("tools"), dict):
        raise ValueError(f"invalid manifest: {path}")
    return data


def tool_config(manifest: dict[str, Any], tool: str) -> dict[str, Any]:
    cfg = manifest.get("tools", {}).get(tool)
    if not isinstance(cfg, dict):
        raise ValueError(f"unknown tool: {tool}")
    return cfg


def lexical_path(path: Path | str) -> Path:
    """Absolute path without resolving symlinks (state dirs may hold them)."""
    return Path(os.path.abspath(os.path.expanduser(str(path))))


def resolve_target(data_dir: Path, target: str) -> Path:
    path = Path(target)
    if path.is_absolute():
        return lexical_path(path)
    return lexical_path(data_dir / path)


def resolve_part_target(data_dir: Path, runtimes_dir: Path, part: dict[str, Any]) -> Path:
    env_name = str(part.get("target_env") or "").strip()
    if env_name:
        override = os.environ.get(env_name, "").strip()
        if override:
            return lexical_path(override)
    target = str(part.get("target") or "")
    if target.startswith("runtimes/"):
        return lexical_path(runtimes_dir / target[len("runtimes/"):])
    return resolve_target(data_dir, target)


def is_within(base: Path, target: Path) -> bool:
    try:
        target.relative_to(base.resolve())
        return True
    except ValueError:
        return False


def is_within_lexical(base: Path, target: Path) -> bool:
    try:
        base_abs = os.path.abspath(str(base))
        target_abs = os.path.abspath(str(target))
        return os.path.commonpath([base_abs, target_abs]) == base_abs
    except ValueError:
        return False


def removal_marker(data_dir: Path, tool: str, part: str) -> Path:
    return Path(os.path.abspath(str(data_dir))) / ".removed" / f"{tool}.{part}"


def mark_removed(data_dir: Path, tool: str, part: str) -> None:
    marker = removal_marker(data_dir, tool, part)
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + "\n", encoding="utf-8")


def clear_removed(data_dir: Path, tool: str, part: str) -> None:
    try:
        removal_marker(data_dir, tool, part).unlink()
    except FileNotFoundError:
        pass


def required_present(target: Path, item: str) -> bool:
    if any(char in item for char in "*?["):
        return any(target.glob(item))
    return (target / item).exists()


def part_status(part: dict[str, Any], target: Path) -> str:
    if not target.exists():
        return "missing"
    required = [str(item) for item in part.get("required") or []]
    if not required:
        return "installed"
    missing = [item for item in required if not required_present(target, item)]
    return "installed" if not missing else "partial"


def missing_paths(part: dict[str, Any], target: Path) -> list[str]:
    required = [str(item) for item in part.get("required") or []]
    return [item for item in required if not required_present(target, item)]


def mode_from_env() -> str:
    mode = os.environ.get("AIGAMETOOLS_MODE", "").strip()
    if mode:
        return mode
    return "container"


def embedded_from_env() -> bool:
    return os.environ.get("AIGAMETOOLS_EMBEDDED", "").strip() == "1"


def status_payload(
    manifest: dict[str, Any],
    data_dir: Path,
    runtimes_dir: Path,
    mode: str,
    only: list[str] | None = None,
    embedded: bool | None = None,
) -> dict[str, Any]:
    if embedded is None:
        embedded = embedded_from_env()
    tools = manifest.get("tools", {})
    selected = only or list(tools.keys())
    result: list[dict[str, Any]] = []
    for tool in selected:
        cfg = tools.get(tool)
        if not isinstance(cfg, dict):
            continue
        entry: dict[str, Any] = {
            "id": tool,
            "label": cfg.get("label") or tool,
            "description": cfg.get("description") or "",
            "icon": cfg.get("icon") or "tool",
            "category": cfg.get("category") or "",
            "ui_tools": cfg.get("ui_tools") or [],
            "model": cfg.get("model") or {},
            "hardware": cfg.get("hardware") or {},
            "requires_token": bool(cfg.get("requires_token")),
            "requires": [str(item) for item in cfg.get("requires") or []],
            "token_parts": cfg.get("token_parts") or [],
            "token_hint": cfg.get("token_hint") or "",
            "token_url": cfg.get("token_url") or "",
            "mode": mode,
            "parts": {},
            "status": "missing",
            "installed_size": 0,
            "total_size": 0,
            "embedded": embedded,
        }
        statuses: list[str] = []
        for key in PART_KEYS:
            part = cfg.get(key)
            if not isinstance(part, dict):
                entry["parts"][key] = {"required": False, "status": "not-required"}
                continue
            target = resolve_part_target(data_dir, runtimes_dir, part)
            state = "embedded" if embedded and target.exists() else part_status(part, target)
            statuses.append(state)
            size = int(part.get("size") or 0)
            installed = target.exists()
            entry["parts"][key] = {
                "required": True,
                "label": part.get("label") or key,
                "target": str(target),
                "size": size,
                "status": state,
                "missing": [] if state in ("installed", "embedded") else missing_paths(part, target),
                "recipes": part.get("recipe") or "",
                "installed": installed,
            }
            entry["total_size"] += size
            if state in ("installed", "embedded"):
                entry["installed_size"] += size
                entry["parts"][key]["installed_size"] = size
            else:
                entry["parts"][key]["installed_size"] = 0

        if not statuses:
            entry["status"] = "not-required"
        elif all(state in ("installed", "embedded") for state in statuses):
            entry["status"] = "embedded" if embedded else "installed"
        elif any(state in ("installed", "embedded") for state in statuses):
            entry["status"] = "partial"
        else:
            entry["status"] = "missing"
        result.append(entry)
    return {
        "ok": True,
        "mode": mode,
        "embedded": embedded,
        "installable": not embedded,
        "data_dir": str(data_dir),
        "runtimes_dir": str(runtimes_dir),
        "tools": result,
    }


def requested_parts(cfg: dict[str, Any], parts: str | None) -> list[str]:
    available = [key for key in PART_KEYS if isinstance(cfg.get(key), dict)]
    if not parts or parts == "all":
        return available
    requested = [item.strip() for item in parts.split(",") if item.strip()]
    unknown = [item for item in requested if item not in available]
    if unknown:
        raise ValueError(f"invalid part: {', '.join(unknown)} (available: {', '.join(available) or 'none'})")
    return requested


def token_required(cfg: dict[str, Any], parts: list[str]) -> bool:
    if not cfg.get("requires_token"):
        return False
    required = [str(item) for item in cfg.get("token_parts") or []]
    return any(part in required for part in parts)


def required_tools(manifest: dict[str, Any], tool: str, seen: set[str] | None = None) -> list[str]:
    """Transitive requirements in install order (dependencies first)."""
    seen = seen if seen is not None else set()
    cfg = tool_config(manifest, tool)
    order: list[str] = []
    for item in cfg.get("requires") or []:
        name = str(item)
        if not name or name in seen:
            continue
        seen.add(name)
        order.extend(required_tools(manifest, name, seen))
        order.append(name)
    return order


def dependents(manifest: dict[str, Any], tool: str) -> list[str]:
    result: list[str] = []
    for name, cfg in (manifest.get("tools") or {}).items():
        if not isinstance(cfg, dict):
            continue
        if tool in [str(item) for item in cfg.get("requires") or []]:
            result.append(name)
    return result


_HELD_LOCKS: dict[str, int] = {}
_HELD_LOCKS_GUARD = threading.Lock()


@contextlib.contextmanager
def file_lock(path: Path) -> Iterator[None]:
    """Exclusive flock, reentrant inside the same process."""
    key = str(path)
    with _HELD_LOCKS_GUARD:
        depth = _HELD_LOCKS.get(key, 0)
        _HELD_LOCKS[key] = depth + 1
    handle = None
    try:
        if depth == 0:
            path.parent.mkdir(parents=True, exist_ok=True)
            handle = open(path, "w", encoding="utf-8")
            fcntl.flock(handle, fcntl.LOCK_EX)
            handle.write(f"{os.getpid()}\n")
            handle.flush()
        yield
    finally:
        with _HELD_LOCKS_GUARD:
            remaining = _HELD_LOCKS.get(key, 1) - 1
            if remaining > 0:
                _HELD_LOCKS[key] = remaining
            else:
                _HELD_LOCKS.pop(key, None)
        if handle is not None:
            fcntl.flock(handle, fcntl.LOCK_UN)
            handle.close()


def target_lock(data_dir: Path, target: Path):
    """Serializes installs/removals that write to the same target directory."""
    digest = hashlib.sha1(str(target).encode("utf-8")).hexdigest()[:16]
    return file_lock(Path(data_dir) / "setup" / "locks" / f"target-{digest}.lock")


def cache_lock(data_dir: Path):
    """Serializes shared installer caches (assets, hostdeps, uv...)."""
    return file_lock(Path(data_dir) / "setup" / "cache.lock")


def copy_asset(source: Path, dest: Path) -> None:
    if source.is_dir():
        shutil.copytree(source, dest, dirs_exist_ok=True)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        if os.access(source, os.X_OK):
            dest.chmod(dest.stat().st_mode | 0o111)


def prepare_assets(
    tool: str,
    cfg: dict[str, Any],
    data_dir: Path,
    assets_dir: Path | None,
    source_root: Path | None,
) -> tuple[Path, Path]:
    """Return (assets_root, common_assets).

    A normalized installers root (containing ``<assets>/<tool>/...``) is used
    when present, which is how the container image ships the small wrappers and
    patches; missing entries for a tool fail with a clear rebuild message. In a
    plain dev checkout the assets are copied from the manifest into the cache.
    """
    use_packaged_assets = assets_dir is not None and (
        assets_dir.is_dir() or bool(os.environ.get("AIGAMETOOLS_INSTALL_ASSETS", "").strip())
    )
    if use_packaged_assets:
        assert assets_dir is not None
        root = assets_dir.resolve()
        missing: list[str] = []
        for spec in cfg.get("assets") or []:
            if not isinstance(spec, dict):
                continue
            rel = str(spec.get("to") or "")
            if rel and not (root / rel).exists():
                missing.append(rel)
        if missing:
            raise RuntimeError(
                f"packaged assets for '{tool}' missing in {root}: "
                f"{', '.join(missing[:6])}; rebuild the container image/context"
            )
        common = (root / "common").resolve()
        common.mkdir(parents=True, exist_ok=True)
        if not (common / "constraints-common.txt").is_file():
            source = (source_root or PROJECT_ROOT) / "build" / "constraints-common.txt"
            if source.is_file():
                shutil.copy2(source, common / "constraints-common.txt")
        return root, common

    root = (source_root or PROJECT_ROOT).resolve()
    cache = data_dir / "cache" / "installers" / tool
    if cache.exists():
        shutil.rmtree(cache)
    cache.mkdir(parents=True, exist_ok=True)
    for spec in cfg.get("assets") or []:
        if not isinstance(spec, dict):
            continue
        source = (root / str(spec.get("from") or "")).resolve()
        dest = (cache / str(spec.get("to") or "")).resolve()
        if not is_within(cache, dest):
            raise RuntimeError(f"invalid asset destination: {dest}")
        if not source.exists():
            raise RuntimeError(f"asset missing in the project: {source}")
        copy_asset(source, dest)

    common = data_dir / "cache" / "installers" / "common"
    common.mkdir(parents=True, exist_ok=True)
    constraints = root / "build" / "constraints-common.txt"
    if constraints.is_file():
        shutil.copy2(constraints, common / "constraints-common.txt")
    return cache, common


def recipe_env(
    tool: str,
    cfg: dict[str, Any],
    part: str,
    part_cfg: dict[str, Any],
    data_dir: Path,
    runtimes_dir: Path,
    assets: Path,
    common: Path,
    token: str | None,
    gpu_arch: str,
    max_jobs: str,
) -> dict[str, str]:
    target = resolve_target(data_dir, str(part_cfg.get("target") or ""))
    env = os.environ.copy()
    cache = data_dir / "cache"
    env.update(
        {
            "PYTHONUNBUFFERED": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "AIGAMETOOLS_MODE": env.get("AIGAMETOOLS_MODE", "container"),
            "AIGAMETOOLS_DATA_DIR": str(data_dir),
            "AIGAMETOOLS_RUNTIMES_DIR": str(runtimes_dir),
            "AIGAMETOOLS_INSTALL_ASSETS": str(assets),
            "AIGAMETOOLS_COMMON_ASSETS": str(common),
            "HF_HOME": str(cache / "hf"),
            "HF_HUB_CACHE": str(cache / "hf" / "hub"),
            "PIP_CACHE_DIR": str(cache / "pip"),
            "UV_CACHE_DIR": str(cache / "uv"),
            "XDG_CACHE_HOME": str(cache / "xdg"),
            "TMPDIR": str(cache / "tmp"),
            "TOOL_ID": tool,
            "TOOL_LABEL": str(cfg.get("label") or tool),
            "PART": part,
            "TARGET": str(target),
            "DATA": str(data_dir),
            "MODELS": str(resolve_target(data_dir, str((cfg.get("models") or {}).get("target") or "")))
            if isinstance(cfg.get("models"), dict)
            else "",
            "ROOT": str(resolve_part_target(data_dir, runtimes_dir, cfg["runtime"]))
            if isinstance(cfg.get("runtime"), dict)
            else "",
            "ASSETS": str(assets),
            "COMMON_ASSETS": str(common),
            "CACHE": str(data_dir / "cache"),
            "GPU_ARCH": gpu_arch,
            "MAX_JOBS": max_jobs,
        }
    )
    env.pop("HF_TOKEN", None)
    if token:
        env["HF_TOKEN"] = token
    return env


class EventWriter:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled
        self.started = time.time()
        self.lock = threading.Lock()

    def emit(self, event: str, **payload: Any) -> None:
        with self.lock:
            if self.enabled:
                data = {"event": event, **payload}
                print(json.dumps(data, ensure_ascii=False), flush=True)
            elif event == "log":
                print(payload.get("text", ""), flush=True)
            elif event == "step":
                print(f"==> {payload.get('name', '')}", flush=True)

    def log(self, text: str) -> None:
        if not text:
            return
        self.emit("log", text=text)


def stream_process(
    cmd: list[str],
    env: dict[str, str],
    writer: EventWriter,
    cancel_file: Path | None = None,
) -> int:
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
    assert proc.stdout is not None
    stop_watch = threading.Event()

    def request_stop() -> None:
        try:
            os.killpg(proc.pid, signal.SIGCONT)
        except ProcessLookupError:
            return
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    def watch_cancel() -> None:
        while not stop_watch.wait(1.0):
            if cancel_file is not None and cancel_file.exists():
                request_stop()
                return

    watcher = None
    if cancel_file is not None:
        watcher = threading.Thread(target=watch_cancel, name="aigametools-cancel", daemon=True)
        watcher.start()
    try:
        for line in proc.stdout:
            text = line.rstrip("\n")
            if text.startswith("@@STEP "):
                writer.emit("step", name=text[7:].strip())
            elif text.startswith("@@PROGRESS "):
                rest = text[11:].strip()
                value, _, message = rest.partition(" ")
                try:
                    percent = max(0.0, min(100.0, float(value)))
                except ValueError:
                    percent = None
                writer.emit("progress", percent=percent, message=message.strip())
            elif text.startswith("@@FILE "):
                rest = text[7:].strip()
                done, _, remainder = rest.partition(" ")
                total, _, name = remainder.partition(" ")
                writer.emit("file", done=done, total=total, name=name.strip())
            else:
                writer.log(text)
            if cancel_file is not None and cancel_file.exists():
                request_stop()
        proc.stdout.close()
        return proc.wait()
    finally:
        stop_watch.set()
        if proc.stdout is not None and not proc.stdout.closed:
            proc.stdout.close()
        if proc.poll() is None:
            request_stop()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass


def install_part(
    tool: str,
    cfg: dict[str, Any],
    part: str,
    part_cfg: dict[str, Any],
    recipes_dir: Path,
    data_dir: Path,
    runtimes_dir: Path,
    assets: Path,
    common: Path,
    token: str | None,
    gpu_arch: str,
    max_jobs: str,
    writer: EventWriter,
    cancel_file: Path | None,
) -> dict[str, Any]:
    recipe_name = str(part_cfg.get("recipe") or "")
    recipe = (recipes_dir / recipe_name).resolve()
    if not recipe_name or not is_within(recipes_dir, recipe) or not recipe.is_file():
        raise RuntimeError(f"missing recipe for {tool}/{part}: {recipe_name}")
    target = resolve_part_target(data_dir, runtimes_dir, part_cfg)
    if not is_within_lexical(data_dir, target) and not is_within_lexical(runtimes_dir, target):
        raise RuntimeError(f"destination outside the data dir: {target}")
    with target_lock(data_dir, target):
        return _install_part_locked(
            tool, cfg, part, part_cfg, recipe, target, data_dir, runtimes_dir,
            assets, common, token, gpu_arch, max_jobs, writer, cancel_file,
        )


def _install_part_locked(
    tool: str,
    cfg: dict[str, Any],
    part: str,
    part_cfg: dict[str, Any],
    recipe: Path,
    target: Path,
    data_dir: Path,
    runtimes_dir: Path,
    assets: Path,
    common: Path,
    token: str | None,
    gpu_arch: str,
    max_jobs: str,
    writer: EventWriter,
    cancel_file: Path | None,
) -> dict[str, Any]:
    current = part_status(part_cfg, target)
    if current == "installed":
        clear_removed(data_dir, tool, part)
        writer.emit("step", name=f"{tool}/{part} already installed")
        return {"part": part, "status": "already-installed", "target": str(target)}
    clear_removed(data_dir, tool, part)
    if target.is_symlink():
        target.unlink()

    writer.emit(
        "step",
        name=f"installing {tool}/{part} ({human_size(part_cfg.get('size'))})",
        part=part,
    )
    target.mkdir(parents=True, exist_ok=True)
    (data_dir / "cache" / "tmp").mkdir(parents=True, exist_ok=True)
    env = recipe_env(
        tool, cfg, part, part_cfg, data_dir, runtimes_dir, assets, common,
        token, gpu_arch, max_jobs,
    )
    rc = stream_process(["bash", str(recipe)], env, writer, cancel_file)
    if rc != 0:
        raise RuntimeError(f"{tool}/{part}: recipe exited with code {rc}")
    state = part_status(part_cfg, target)
    if state != "installed":
        missing = missing_paths(part_cfg, target)
        raise RuntimeError(
            f"{tool}/{part}: incomplete download; missing: {', '.join(missing[:6]) or 'expected files'}"
        )
    clear_removed(data_dir, tool, part)
    marker = {
        "tool": tool,
        "part": part,
        "target": str(target),
        "size": int(part_cfg.get("size") or 0),
        "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(target / ".installed.json", "w", encoding="utf-8") as handle:
        json.dump(marker, handle, indent=1, ensure_ascii=False)
    writer.emit("step", name=f"{tool}/{part} installed")
    return {"part": part, "status": "installed", "target": str(target)}


def install(
    manifest: dict[str, Any],
    tool: str,
    parts_arg: str | None,
    data_dir: Path,
    runtimes_dir: Path,
    recipes_dir: Path,
    assets_dir: Path | None,
    source_root: Path | None,
    token: str | None,
    gpu_arch: str,
    max_jobs: str,
    writer: EventWriter,
    cancel_file: Path | None,
) -> dict[str, Any]:
    cfg = tool_config(manifest, tool)
    parts = requested_parts(cfg, parts_arg)
    if not parts:
        raise RuntimeError(f"{tool} has no installable parts")
    if token_required(cfg, parts) and not token:
        raise RuntimeError(
            f"{tool} requires a token ({cfg.get('token_hint') or 'external token'})"
        )

    def install_one(name: str, wanted: list[str], skip_installed: bool) -> list[dict[str, Any]]:
        tool_cfg = tool_config(manifest, name)
        if token_required(tool_cfg, wanted) and not token:
            raise RuntimeError(
                f"{name} requires a token ({tool_cfg.get('token_hint') or 'external token'})"
            )
        with cache_lock(data_dir):
            assets, common = prepare_assets(name, tool_cfg, data_dir, assets_dir, source_root)
        results: list[dict[str, Any]] = []
        for part in wanted:
            part_cfg = tool_cfg.get(part)
            if not isinstance(part_cfg, dict):
                continue
            target = resolve_part_target(data_dir, runtimes_dir, part_cfg)
            if skip_installed and part_status(part_cfg, target) == "installed":
                writer.emit("step", name=f"{name}/{part} already installed (required by {tool})")
                continue
            results.append(
                install_part(
                    name, tool_cfg, part, part_cfg, recipes_dir, data_dir,
                    runtimes_dir, assets, common, token, gpu_arch,
                    max_jobs, writer, cancel_file,
                )
            )
        return results

    results: list[dict[str, Any]] = []
    for dependency in required_tools(manifest, tool):
        dep_cfg = tool_config(manifest, dependency)
        dep_parts = requested_parts(dep_cfg, "all")
        if dep_parts:
            results.extend(install_one(dependency, dep_parts, skip_installed=True))
    results.extend(install_one(tool, parts, skip_installed=False))
    return {"tool": tool, "parts": results, "status": "installed"}


def remove(
    manifest: dict[str, Any],
    tool: str,
    parts_arg: str | None,
    data_dir: Path,
    runtimes_dir: Path,
    writer: EventWriter,
    purge: bool = False,
) -> dict[str, Any]:
    cfg = tool_config(manifest, tool)
    parts = requested_parts(cfg, parts_arg)
    for other in dependents(manifest, tool):
        writer.log(f"warning: {other} requires {tool}; it may stop working after this removal")
    removed = []
    for part in parts:
        part_cfg = cfg.get(part)
        if not isinstance(part_cfg, dict):
            continue
        target = resolve_part_target(data_dir, runtimes_dir, part_cfg)
        if not is_within_lexical(data_dir, target) and not is_within_lexical(runtimes_dir, target):
            raise RuntimeError(f"refusing to remove outside the data dir: {target}")
        with target_lock(data_dir, target):
            if target.is_symlink():
                writer.emit("step", name=f"removing {tool}/{part}: {target}")
                target.unlink()
            elif target.exists():
                writer.emit("step", name=f"removing {tool}/{part}: {target}")
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            mark_removed(data_dir, tool, part)
            removed.append({"part": part, "target": str(target)})
    if purge:
        with cache_lock(data_dir):
            for extra in (data_dir / "cache" / "installers" / tool, data_dir / "cache" / tool):
                if extra.is_symlink():
                    extra.unlink()
                elif extra.is_dir():
                    shutil.rmtree(extra, ignore_errors=True)
                elif extra.exists():
                    extra.unlink()
    return {"tool": tool, "parts": removed, "status": "removed", "purged": purge}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="aigametools deps", description="Install runtimes and weights on demand")
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--recipes-dir", default=str(DEFAULT_RECIPES))
    parser.add_argument("--data-dir", default=os.environ.get("AIGAMETOOLS_DATA_DIR"))
    parser.add_argument("--runtimes-dir", default=os.environ.get("AIGAMETOOLS_RUNTIMES_DIR"))
    parser.add_argument("--assets-dir", default=os.environ.get("AIGAMETOOLS_INSTALL_ASSETS"))
    parser.add_argument("--source-root", default=os.environ.get("AIGAMETOOLS_SOURCE_ROOT"))
    parser.add_argument("--events", action="store_true", help="progress as JSON-lines")
    parser.add_argument("--json", action="store_true", help="JSON output (status/remove)")
    parser.add_argument("--token", default=None, help="HF token (not persisted)")
    parser.add_argument("--gpu-arch", default=os.environ.get("GPU_ARCH", "gfx1102"))
    parser.add_argument("--max-jobs", default=os.environ.get("MAX_JOBS", str(min(os.cpu_count() or 4, 8))))
    parser.add_argument("--cancel-file", default=None)
    sub = parser.add_subparsers(dest="command", required=True)

    status = sub.add_parser("status")
    status.add_argument("tools", nargs="*")
    status.add_argument("--json", action="store_true")

    inst = sub.add_parser("install")
    inst.add_argument("tool")
    inst.add_argument("--parts", default="all", help="runtime,models or all")
    inst.add_argument("--token", default=None, help="HF token (not persisted)")
    inst.add_argument("--json", action="store_true")

    rem = sub.add_parser("remove")
    rem.add_argument("tool")
    rem.add_argument("--parts", default="all")
    rem.add_argument("--purge", action="store_true", help="also remove the tool caches")
    rem.add_argument("--json", action="store_true")

    return parser.parse_args(argv)


def default_data_dir() -> Path:
    return Path(
        os.environ.get(
            "AIGAMETOOLS_DATA_DIR",
            os.path.join(os.path.expanduser("~"), ".local", "share", "aigametools"),
        )
    ).resolve()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    manifest = load_manifest(Path(args.manifest))
    data_dir = Path(args.data_dir).resolve() if args.data_dir else default_data_dir()
    runtimes_dir = (
        Path(args.runtimes_dir).resolve()
        if args.runtimes_dir
        else data_dir / "runtimes"
    )
    mode = mode_from_env()
    writer = EventWriter(bool(args.events))
    cancel_file = Path(args.cancel_file).resolve() if args.cancel_file else None

    try:
        if args.command == "status":
            payload = status_payload(manifest, data_dir, runtimes_dir, mode, list(args.tools) or None)
            print(json.dumps(payload, indent=1 if not args.json else None, ensure_ascii=False))
            return 0
        if mode == "appimage" and embedded_from_env():
            raise RuntimeError("this AppImage is offline and already includes all dependencies")
        if args.command == "install":
            writer.emit("start", tool=args.tool, data_dir=str(data_dir))
            token = args.token or os.environ.get("HF_TOKEN") or None
            result = install(
                manifest, args.tool, args.parts, data_dir, runtimes_dir,
                Path(args.recipes_dir).resolve(), Path(args.assets_dir).resolve() if args.assets_dir else None,
                Path(args.source_root).resolve() if args.source_root else None,
                token, args.gpu_arch, str(args.max_jobs),
                writer, cancel_file,
            )
            writer.emit("done", **result)
            return 0
        if args.command == "remove":
            result = remove(
                manifest, args.tool, args.parts, data_dir, runtimes_dir, writer, args.purge
            )
            if args.json and not args.events:
                print(json.dumps(result, indent=1, ensure_ascii=False))
            writer.emit("done", **result)
            return 0
        raise RuntimeError(f"unknown command: {args.command}")
    except Exception as exc:
        if args.events:
            writer.emit("error", error=str(exc))
        else:
            log(f"error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
