#!/usr/bin/env python3
"""Lazy weight downloader for the container mode.

This script is deliberately independent from the per-tool runtimes: it only uses
stdlib and invokes each tool's own Python/environment for Hugging Face downloads.
The AppImage does not use it (everything is embedded).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DEFAULT_CONFIG = HERE / "fetch.json"


def log(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def human_size(value: int) -> str:
    if value >= 1024**3:
        return f"{value / 1024**3:.2f} GB"
    if value >= 1024**2:
        return f"{value / 1024**2:.1f} MB"
    if value >= 1024:
        return f"{value / 1024:.0f} KB"
    return f"{value} B"


def load_config(path: Path) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def tool_python(tools_dir: Path, tool: str) -> str | None:
    roots = [
        tools_dir / tool / "usr" / "share" / tool / "python" / "bin",
        tools_dir / tool / "usr" / "python" / "bin",
        tools_dir / tool / "usr" / "bin",
    ]
    for root in roots:
        if not root.is_dir():
            continue
        for name in ("python3", "python3.12", "python3.11", "python"):
            candidate = root / name
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return None


def target_path(data_dir: Path, cfg: dict[str, Any]) -> Path:
    return (data_dir / str(cfg.get("target"))).resolve()


def required_present(target: Path, required: list[str]) -> bool:
    if not required:
        return target.exists()
    for rel in required:
        if not (target / rel).exists():
            return False
    return True


def marker_path(target: Path) -> Path:
    return target / ".models-installed.json"


def is_complete(target: Path, cfg: dict[str, Any], force: bool) -> bool:
    if force:
        return False
    if marker_path(target).is_file():
        return True
    kind = cfg.get("kind")
    if kind == "files":
        for spec in cfg.get("files", []):
            path = target / spec["file"]
            if not path.is_file():
                return False
            size = spec.get("size")
            if size is not None and path.stat().st_size != int(size):
                return False
        return True
    if kind in ("hf_snapshot", "script", "module"):
        return required_present(target, list(cfg.get("required") or []))
    if kind == "voices":
        return target.is_dir() and any(target.glob("*.onnx"))
    return False


def write_marker(target: Path, tool: str, cfg: dict[str, Any]) -> None:
    target.mkdir(parents=True, exist_ok=True)
    with open(marker_path(target), "w", encoding="utf-8") as handle:
        json.dump(
            {
                "tool": tool,
                "kind": cfg.get("kind"),
                "installed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            },
            handle,
            indent=1,
        )


def verify_file(path: Path, spec: dict[str, Any]) -> bool:
    if not path.is_file():
        return False
    size = spec.get("size")
    if size is not None and path.stat().st_size != int(size):
        return False
    sha = spec.get("sha256")
    if sha:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != sha:
            return False
    return True


def download_file(url: str, dest: Path, spec: dict[str, Any], token: str | None = None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if verify_file(dest, spec):
        log(f"  [ok] {dest.name}")
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    headers = {"User-Agent": "aigametools-fetch/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    log(f"  [download] {dest.name}")
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response, open(tmp, "wb") as out:
        total = int(response.headers.get("Content-Length") or spec.get("size") or 0)
        done = 0
        last = 0.0
        while True:
            chunk = response.read(8 * 1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            now = time.time()
            if now - last > 2:
                last = now
                if total:
                    log(f"    {human_size(done)} / {human_size(total)} ({done * 100 // total}%)")
                else:
                    log(f"    {human_size(done)}")
    if not verify_file(tmp, spec):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"verificação falhou para {dest.name}")
    tmp.replace(dest)
    log(f"  [ok] {dest.name} ({human_size(dest.stat().st_size)})")


def run_hf_snapshot(python: str, repo: str, target: Path, token: str | None) -> None:
    target.mkdir(parents=True, exist_ok=True)
    code = (
        "import sys\n"
        "from huggingface_hub import snapshot_download\n"
        "snapshot_download(repo_id=sys.argv[1], local_dir=sys.argv[2], token=sys.argv[3] or None)\n"
    )
    env = os.environ.copy()
    if token:
        env["HF_TOKEN"] = token
    log(f"  [hf] {repo} -> {target}")
    subprocess.run([python, "-c", code, repo, str(target), token or ""], check=True, env=env)


def run_script(
    python: str,
    script: Path,
    cwd: Path,
    args: list[str],
    target: Path,
    env_extra: dict[str, str],
    token: str | None,
) -> None:
    env = os.environ.copy()
    if token:
        env["HF_TOKEN"] = token
    for key, value in env_extra.items():
        env[key] = value.replace("$TARGET", str(target))
    target.mkdir(parents=True, exist_ok=True)
    log(f"  [script] {script} {' '.join(args)}")
    subprocess.run([python, str(script), *args], cwd=str(cwd), check=True, env=env)


def run_module(
    python: str,
    module: str,
    target: Path,
    env_extra: dict[str, str],
    token: str | None,
) -> None:
    env = os.environ.copy()
    if token:
        env["HF_TOKEN"] = token
    for key, value in env_extra.items():
        env[key] = value.replace("$TARGET", str(target))
    target.mkdir(parents=True, exist_ok=True)
    log(f"  [module] {module}")
    subprocess.run([python, "-m", module], check=True, env=env)


def download_voices(tools_dir: Path, target: Path, voices: list[str]) -> None:
    piper = tools_dir / "pipertts" / "usr" / "bin" / "pipertts"
    if not piper.is_file():
        raise RuntimeError(f"pipertts não encontrado em {piper}")
    data_dir = target.parent
    env = os.environ.copy()
    env["PIPERTTS_ROOT"] = str(tools_dir / "pipertts")
    env["PIPERTTS_DATA_DIR"] = str(data_dir)
    for voice in voices:
        log(f"  [voice] {voice}")
        subprocess.run([str(piper), "voices", "download", voice, "--force"], check=True, env=env)


def fetch_tool(
    tool: str,
    cfg: dict[str, Any],
    data_dir: Path,
    tools_dir: Path,
    force: bool,
    dry_run: bool,
    token: str | None,
) -> dict[str, Any]:
    target = target_path(data_dir, cfg)
    kind = cfg.get("kind")
    status: dict[str, Any] = {"tool": tool, "kind": kind, "target": str(target)}
    if is_complete(target, cfg, force):
        status["status"] = "already-installed"
        return status
    if kind == "todo":
        status["status"] = "pending"
        status["note"] = cfg.get("note", "não implementado")
        return status
    if dry_run:
        status["status"] = "would-download"
        return status

    python = tool_python(tools_dir, tool)
    if kind == "files":
        for spec in cfg.get("files", []):
            download_file(spec["url"], target / spec["file"], spec, token)
    elif kind == "hf_snapshot":
        if not python:
            raise RuntimeError(f"python do {tool} não encontrado em {tools_dir}")
        run_hf_snapshot(python, cfg["repo"], target, token)
    elif kind == "script":
        if not python:
            raise RuntimeError(f"python do {tool} não encontrado em {tools_dir}")
        cwd = (tools_dir / cfg["cwd"]).resolve() if cfg.get("cwd") else (tools_dir / tool).resolve()
        if not cwd.exists():
            cwd = (tools_dir / tool).resolve()
        script = cwd / cfg["script"]
        run_script(python, script, cwd, list(cfg.get("args") or []), target, dict(cfg.get("env") or {}), token)
    elif kind == "module":
        if not python:
            raise RuntimeError(f"python do {tool} não encontrado em {tools_dir}")
        run_module(python, cfg["module"], target, dict(cfg.get("env") or {}), token)
    elif kind == "voices":
        download_voices(tools_dir, target, list(cfg.get("voices") or []))
    else:
        raise RuntimeError(f"tipo de fetch desconhecido para {tool}: {kind}")

    if not is_complete(target, cfg, False):
        raise RuntimeError(f"download incompleto para {tool}; arquivos esperados não estão em {target}")
    write_marker(target, tool, cfg)
    status["status"] = "installed"
    return status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aigametools fetch", description="Baixa pesos sob demanda (modo container)")
    parser.add_argument("tools", nargs="*", help="ferramentas (vazio com --all)")
    parser.add_argument("--all", action="store_true", help="baixar todas as ferramentas")
    parser.add_argument("--force", action="store_true", help="rebaixar mesmo se já instalado")
    parser.add_argument("--dry-run", action="store_true", help="apenas mostrar o plano")
    parser.add_argument("--json", action="store_true", help="saída JSON")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--data-dir", default=os.environ.get("AIGAMETOOLS_DATA_DIR"))
    parser.add_argument("--tools-dir", default=os.environ.get("AIGAMETOOLS_TOOLS_DIR"))
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir or os.path.join(os.path.expanduser("~"), ".local", "share", "aigametools")).resolve()
    tools_dir = Path(args.tools_dir or os.path.join(str(HERE), "..", "tools")).resolve()
    token = os.environ.get("HF_TOKEN") or None
    config = load_config(Path(args.config))
    tools: list[str] = list(args.tools)
    if args.all or not tools:
        tools = list(config.get("tools", {}).keys())

    results = []
    failed = 0
    for tool in tools:
        cfg = config.get("tools", {}).get(tool)
        if not cfg:
            results.append({"tool": tool, "status": "unknown-tool"})
            failed = 1
            continue
        try:
            result = fetch_tool(tool, cfg, data_dir, tools_dir, args.force, args.dry_run, token)
        except Exception as exc:
            result = {"tool": tool, "status": "error", "error": str(exc)}
            failed = 1
        results.append(result)
        if not args.json:
            log(f"[{tool}] {result.get('status')}" + (f": {result.get('error')}" if result.get("error") else ""))

    payload = {"ok": failed == 0, "dry_run": args.dry_run, "data_dir": str(data_dir), "results": results}
    if args.json:
        print(json.dumps(payload, indent=1, ensure_ascii=False))
    elif not args.dry_run:
        print(json.dumps(payload, indent=1, ensure_ascii=False))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
