#!/usr/bin/env python3
"""Seed the dev container state with read-only symlinks to the AppImage staging.

The dev container uses a writable state volume (/data/state). Prebuilt runtimes
and models from .build-aigametools/AppDir are exposed through symlinks so they
are immediately available, while remove/redownload operations still write real
directories inside /data/state. Removal markers in <data>/.removed prevent
removed parts from being re-seeded on container restart.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any


def lexical_path(path: Path | str) -> Path:
    return Path(os.path.abspath(os.path.expanduser(str(path))))


def resolve_part_target(
    data_dir: Path, runtimes_dir: Path, part: dict[str, Any]
) -> Path:
    env_name = str(part.get("target_env") or "").strip()
    if env_name:
        override = os.environ.get(env_name, "").strip()
        if override:
            return lexical_path(override)
    target = str(part.get("target") or "")
    if target.startswith("runtimes/"):
        return lexical_path(runtimes_dir / target[len("runtimes/"):])
    return lexical_path(data_dir / target)


def removal_marker(data_dir: Path, tool: str, part: str) -> Path:
    return lexical_path(data_dir) / ".removed" / f"{tool}.{part}"


def tree_has_content(path: Path) -> bool:
    for root, _dirs, files in os.walk(path):
        if files:
            return True
        for name in _dirs:
            if (Path(root) / name).is_symlink():
                return True
    return False


def seed_link(target: Path, source: Path, marker: Path) -> bool:
    """Symlink target -> source unless removed or a real non-empty install exists."""
    if marker.exists() or not source.exists():
        return False
    if target.is_symlink():
        return False
    if target.exists():
        if target.is_dir():
            try:
                if tree_has_content(target):
                    return False
                shutil.rmtree(target)
            except OSError:
                return False
        else:
            return False
    target.parent.mkdir(parents=True, exist_ok=True)
    os.symlink(str(source), str(target), target_is_directory=source.is_dir())
    return True


def seed_state(
    data_dir: Path,
    runtimes_dir: Path,
    staging_dir: Path,
    staging_catalog: Path,
    manifest: dict[str, Any],
) -> list[str]:
    created: list[str] = []
    for tool, cfg in (manifest.get("tools") or {}).items():
        if not isinstance(cfg, dict):
            continue
        runtime = cfg.get("runtime")
        if isinstance(runtime, dict):
            marker = removal_marker(data_dir, tool, "runtime")
            source = staging_dir / tool
            target = resolve_part_target(data_dir, runtimes_dir, runtime)
            if seed_link(target, source, marker):
                created.append(f"runtime:{tool}")

        models = cfg.get("models")
        if not isinstance(models, dict):
            continue
        marker = removal_marker(data_dir, tool, "models")
        if marker.exists():
            continue
        target = resolve_part_target(data_dir, runtimes_dir, models)
        if tool == "animationcatalog":
            if seed_link(target, staging_catalog, marker):
                created.append(f"models:{tool}")
            continue
        share = staging_dir / tool / "usr" / "share" / tool
        if not share.is_dir():
            continue
        required = [str(item) for item in (models.get("required") or []) if item]
        components = sorted({item.split("/", 1)[0] for item in required if item.split("/", 1)[0]})
        for component in components:
            source = share / component
            if seed_link(target / component, source, marker):
                created.append(f"models:{tool}/{component}")
    return created


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    data_dir = lexical_path(
        os.environ.get("AIGAMETOOLS_DATA_DIR") or "/data/state"
    )
    runtimes_dir = lexical_path(
        os.environ.get("AIGAMETOOLS_RUNTIMES_DIR") or (data_dir / "runtimes")
    )
    staging_dir = lexical_path(
        os.environ.get("AIGAMETOOLS_STAGING_TOOLS_DIR")
        or "/opt/aigametools/staging"
    )
    staging_catalog = lexical_path(
        os.environ.get("AIGAMETOOLS_STAGING_ANIMATION_CATALOG")
        or "/opt/aigametools/staging-animation-catalog"
    )
    manifest_path = Path(
        os.environ.get("AIGAMETOOLS_MANIFEST")
        or "/opt/aigametools/cli/dependencies.json"
    )
    if not manifest_path.is_file():
        # Fallback for running the script from a checkout:
        here = Path(__file__).resolve().parent
        manifest_path = here.parent / "src" / "cli" / "dependencies.json"
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    created = seed_state(
        data_dir, runtimes_dir, staging_dir, staging_catalog, manifest
    )
    if "--verbose" in args and created:
        print("dev-seed: " + ", ".join(created), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
