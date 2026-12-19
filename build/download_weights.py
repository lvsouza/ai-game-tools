#!/usr/bin/env python3
"""Download and verify the model weights required by the AppImage build.

Runs inside the small aigametools-downloader container. All paths are relative to
the mounted project root (/work). The HF token is read from
src/tools/trellis2/.env and is never printed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = Path(__file__).resolve().parent / "weights.json"
ENV_PATH = ROOT / "src" / "tools" / "trellis2" / ".env"
META_CACHE = ROOT / ".build-aigametools" / "hf-meta" / "hub"
MARKERS = ROOT / ".build-aigametools" / "markers"


def log(text: str) -> None:
    print(text, flush=True)


def human(n: int | float) -> str:
    n = float(n)
    if n >= 1024**3:
        return f"{n / 1024**3:.2f} GiB"
    if n >= 1024**2:
        return f"{n / 1024**2:.1f} MiB"
    if n >= 1024:
        return f"{n / 1024:.0f} KiB"
    return f"{int(n)} B"


def dir_size(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for base, _dirs, files in os.walk(path):
        for name in files:
            p = Path(base) / name
            if p.is_symlink():
                continue
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_token() -> str | None:
    if not ENV_PATH.is_file():
        return None
    for line in ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("HF_TOKEN="):
            value = line.split("=", 1)[1].strip()
            return value or None
    return None


def load_config() -> dict[str, Any]:
    with open(CONFIG_PATH, encoding="utf-8") as handle:
        return json.load(handle)


def present(path: Path) -> bool:
    if path.is_dir():
        return any(path.iterdir())
    return path.is_file() and path.stat().st_size > 0


def check_required(paths: list[str]) -> list[str]:
    missing = []
    for rel in paths:
        if not present(ROOT / rel):
            missing.append(rel)
    return missing


def snapshot_dir(hf_home: Path, repo: str, revision: str | None = None) -> Path | None:
    base = hf_home / "hub" / ("models--" + repo.replace("/", "--"))
    snapshots = base / "snapshots"
    if not snapshots.is_dir():
        return None
    if revision:
        candidate = snapshots / revision
        if candidate.is_dir():
            return candidate
    dirs = [p for p in snapshots.iterdir() if p.is_dir()]
    return sorted(dirs, key=lambda p: p.stat().st_mtime)[-1] if dirs else None


def verify_tool(key: str, cfg: dict[str, Any]) -> tuple[bool, list[str]]:
    kind = cfg.get("kind")
    missing: list[str] = []
    if kind == "snapshots":
        missing = check_required(cfg.get("required") or [])
    elif kind == "hf_cache":
        hf_home = ROOT / cfg["hf_home"]
        if key == "trellis":
            for repo in cfg.get("repos", []):
                snap = snapshot_dir(hf_home, repo["repo"], repo.get("revision"))
                if snap is None or not any(snap.iterdir()):
                    missing.append(f"{repo['repo']}@{repo.get('revision', 'main')}")
        else:
            snap = snapshot_dir(hf_home, cfg["repo"])
            if snap is None:
                missing.append(f"{cfg['repo']} (no snapshot)")
            else:
                for rel in cfg.get("required") or []:
                    if not present(snap / rel):
                        missing.append(f"{cfg['repo']}:{rel}")
    elif kind == "files":
        missing = check_required(cfg.get("required") or [])
    elif kind == "local" and key == "flux":
        models = ROOT / cfg["models_dir"]
        for spec in cfg.get("files", []):
            path = models / spec["file"]
            if not path.is_file():
                missing.append(str(path.relative_to(ROOT)))
                continue
            if path.stat().st_size != int(spec["size"]):
                missing.append(f"{path.relative_to(ROOT)} (tamanho)")
                continue
            if sha256(path) != spec["sha256"]:
                missing.append(f"{path.relative_to(ROOT)} (sha256)")
    elif kind == "local" and key == "piper":
        voices = ROOT / cfg["voices_dir"]
        for name in cfg.get("voices", []):
            if not present(voices / name):
                missing.append(str((voices / name).relative_to(ROOT)))
    return (not missing, missing)


def hf_snapshot(repo: str, *, local_dir: Path | None = None, cache_dir: Path | None = None,
                revision: str | None = None, ignore: list[str] | None = None,
                token: str | None = None, force: bool = False) -> None:
    from huggingface_hub import snapshot_download

    kwargs: dict[str, Any] = {
        "repo_id": repo,
        "revision": revision,
        "token": token,
        "max_workers": 8,
        "force_download": force,
    }
    if local_dir is not None:
        local_dir.mkdir(parents=True, exist_ok=True)
        kwargs["local_dir"] = str(local_dir)
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        kwargs["cache_dir"] = str(cache_dir)
    if ignore:
        kwargs["ignore_patterns"] = ignore
    log(f"  [hf] {repo}" + (f"@{revision}" if revision else ""))
    snapshot_download(**kwargs)


def hf_file(repo: str, filename: str, target_dir: Path, token: str | None, force: bool) -> None:
    from huggingface_hub import hf_hub_download

    target_dir.mkdir(parents=True, exist_ok=True)
    META_CACHE.mkdir(parents=True, exist_ok=True)
    log(f"  [file] {repo}/{filename}")
    hf_hub_download(
        repo_id=repo,
        filename=filename,
        local_dir=str(target_dir),
        cache_dir=str(META_CACHE),
        token=token,
        force_download=force,
    )


def hf_snapshot_mirror(mirror_repo: str, official_repo: str, revision: str, hf_home: Path,
                       force: bool) -> None:
    """Download a public mirror into the official HF cache snapshot directory.

    TRELLIS's model_weights.Item.present() looks only at
    hub/models--<official>/snapshots/<revision>/<file> sizes, so real files in
    that directory are enough. Used for the gated DINOv3 repo.
    """
    target = (
        hf_home
        / "hub"
        / ("models--" + official_repo.replace("/", "--"))
        / "snapshots"
        / revision
    )
    target.mkdir(parents=True, exist_ok=True)
    log(f"  [mirror] {mirror_repo} -> {official_repo}@{revision}")
    hf_snapshot(mirror_repo, local_dir=target, cache_dir=META_CACHE, token=None, force=force)
    model = target / "model.safetensors"
    expected_sha = "dcb2e45127cccbf1601e5f42fef165eea275c8e5213197e8dcf3f48822718179"
    if not model.is_file():
        raise RuntimeError(f"DINOv3 mirror without model.safetensors: {target}")
    if model.stat().st_size != 1212559808:
        raise RuntimeError(f"unexpected DINOv3 size: {model.stat().st_size}")
    if sha256(model) != expected_sha:
        raise RuntimeError("DINOv3 SHA-256 does not match the official one")
    for name in ("config.json", "preprocessor_config.json", "LICENSE.md", "README.md"):
        if not (target / name).is_file():
            raise RuntimeError(f"missing file in DINOv3 mirror: {name}")
    log("  [mirror] DINOv3 verified (official SHA-256)")


def hardlink_flux(cfg: dict[str, Any]) -> None:
    models = ROOT / cfg["models_dir"]
    app_models = ROOT / cfg["app_models_dir"]
    app_models.mkdir(parents=True, exist_ok=True)
    for spec in cfg.get("files", []):
        src = models / spec["file"]
        dst = app_models / spec["file"]
        if not src.is_file():
            raise RuntimeError(f"canonical FLUX missing: {src}")
        if dst.exists():
            if dst.is_file() and dst.stat().st_size == src.stat().st_size:
                dst.unlink()
            else:
                raise RuntimeError(f"unexpected FLUX destination: {dst}")
        try:
            os.link(src, dst)
            log(f"  [hardlink] {dst.relative_to(ROOT)}")
        except OSError:
            shutil.copy2(src, dst)
            log(f"  [copy] {dst.relative_to(ROOT)}")
    old = ROOT / cfg["remove_dir"]
    if old.exists():
        if not verify_tool("flux", cfg)[0]:
            raise RuntimeError("invalid canonical FLUX; not removing the old folder")
        shutil.rmtree(old)
        log(f"  [remove] {old.relative_to(ROOT)}")


def download_tool(key: str, cfg: dict[str, Any], token: str | None, force: bool) -> None:
    kind = cfg.get("kind")
    if kind == "snapshots":
        for spec in cfg.get("snapshots", []):
            target = ROOT / spec["target"]
            hf_snapshot(
                spec["repo"],
                local_dir=target,
                cache_dir=META_CACHE,
                revision=spec.get("revision"),
                token=token,
                force=force,
            )
    elif kind == "hf_cache":
        hf_home = ROOT / cfg["hf_home"]
        cache = hf_home / "hub"
        if key == "trellis":
            for repo in cfg.get("repos", []):
                mirror = repo.get("mirror")
                if mirror:
                    hf_snapshot_mirror(
                        mirror,
                        repo["repo"],
                        repo["revision"],
                        hf_home,
                        force,
                    )
                    continue
                if repo.get("gated") and not token:
                    raise RuntimeError(f"{repo['repo']} is gated; set HF_TOKEN in src/tools/trellis2/.env")
                hf_snapshot(
                    repo["repo"],
                    cache_dir=cache,
                    revision=repo.get("revision"),
                    token=token,
                    force=force,
                )
        else:
            hf_snapshot(cfg["repo"], cache_dir=cache, token=token, force=force)
    elif kind == "files":
        for spec in cfg.get("files", []):
            hf_file(spec["repo"], spec["filename"], ROOT / spec["target_dir"], token, force)
        snap = cfg.get("snapshot")
        if snap:
            hf_snapshot(
                snap["repo"],
                local_dir=ROOT / snap["target"],
                cache_dir=META_CACHE,
                ignore=snap.get("ignore_patterns"),
                token=token,
                force=force,
            )
    elif kind == "local":
        if key == "flux":
            hardlink_flux(cfg)
        # piper is only verified
    else:
        raise RuntimeError(f"unknown type in {key}: {kind}")


def write_marker(key: str, cfg: dict[str, Any], ok: bool, missing: list[str]) -> None:
    MARKERS.mkdir(parents=True, exist_ok=True)
    payload = {
        "tool": key,
        "label": cfg.get("label", key),
        "ok": ok,
        "missing": missing,
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    with open(MARKERS / f"{key}.json", "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=1, ensure_ascii=False)


def main() -> int:
    parser = argparse.ArgumentParser(prog="download-weights", description="Download and verify build weights")
    parser.add_argument("tools", nargs="*", help="tools (ace, moss, skin, trellis, flux, piper, qwen3)")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--only", default="")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--no-verify", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    config = load_config()
    tools_cfg: dict[str, Any] = config.get("tools", {})
    token = read_token()
    if token:
        os.environ["HF_TOKEN"] = token
    META_CACHE.mkdir(parents=True, exist_ok=True)

    requested: list[str] = list(args.tools)
    if args.only:
        requested += [x.strip() for x in args.only.split(",") if x.strip()]
    if args.all or not requested:
        requested = list(tools_cfg.keys())
    requested = list(dict.fromkeys(requested))
    unknown = [x for x in requested if x not in tools_cfg]
    if unknown:
        print(f"error: unknown tools: {', '.join(unknown)}", file=sys.stderr)
        return 2

    if not args.verify and not args.dry_run:
        free = shutil.disk_usage(ROOT).free
        if free < 60 * 1024**3:
            print(f"error: insufficient free space: {human(free)} (minimum 60 GiB)", file=sys.stderr)
            return 1

    results = []
    failed = 0
    for key in requested:
        cfg = tools_cfg[key]
        log(f"\n==> {key}: {cfg.get('label', key)}")
        if args.dry_run:
            ok, missing = verify_tool(key, cfg)
            results.append({"tool": key, "status": "would-download" if not ok else "already-present",
                            "missing": missing, "kind": cfg.get("kind")})
            continue
        if not args.verify:
            try:
                download_tool(key, cfg, token, args.force)
            except Exception as exc:
                failed = 1
                results.append({"tool": key, "status": "error", "error": str(exc)})
                log(f"  [error] {exc}")
                continue
        ok, missing = verify_tool(key, cfg)
        if not ok and not args.no_verify:
            failed = 1
            results.append({"tool": key, "status": "incomplete", "missing": missing})
            log(f"  [incomplete] {', '.join(missing)}")
        else:
            size = 0
            if key == "flux":
                size = dir_size(ROOT / cfg["models_dir"])
            elif key == "piper":
                size = dir_size(ROOT / cfg["voices_dir"])
            elif key in ("moss", "trellis"):
                size = dir_size(ROOT / cfg["hf_home"])
            elif key == "skin":
                size = dir_size(ROOT / "src/tools/skin-tokens/data")
            elif key == "ace":
                size = dir_size(ROOT / "src/tools/ace-step-1.5/checkpoints")
            elif key == "qwen3":
                size = dir_size(ROOT / "src/tools/local-llm/models")
            results.append({"tool": key, "status": "installed" if not args.verify else "verified",
                            "size_bytes": size})
            log(f"  [ok] {human(size)}")
        write_marker(key, cfg, ok, missing)

    free = shutil.disk_usage(ROOT).free
    payload = {"ok": failed == 0, "results": results, "free_bytes": free,
               "dry_run": args.dry_run, "verify_only": args.verify}
    if args.json:
        print(json.dumps(payload, indent=1, ensure_ascii=False))
    else:
        log("\n==> summary")
        for item in results:
            extra = item.get("error") or (", ".join(item.get("missing", [])) if item.get("missing") else "")
            log(f"  {item['tool']:<8} {item['status']:<16} {extra}")
        log(f"  free space: {human(free)}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
