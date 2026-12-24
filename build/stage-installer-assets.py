#!/usr/bin/env python3
"""Stage the small installer assets for the slim container.

Only project-owned wrappers, patches, shims and docs are copied. Third-party
runtimes and weights are never included; the container downloads them on demand.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "src" / "installer" / "dependencies.json"


def copy_asset(source: Path, dest: Path) -> None:
    if not source.exists():
        raise SystemExit(f"missing asset: {source}")
    if source.is_dir():
        shutil.copytree(source, dest, dirs_exist_ok=True)
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, dest)
        if os.access(source, os.X_OK):
            dest.chmod(dest.stat().st_mode | 0o111)


def main(argv: list[str]) -> int:
    dest_root = Path(argv[1]).resolve() if len(argv) > 1 else ROOT / ".build-aigametools" / "installers"
    if dest_root.exists():
        # Clear the contents in place: deleting the directory itself would
        # invalidate Docker bind mounts pointing to it while the dev container
        # is running.
        for child in dest_root.iterdir():
            if child.is_dir() and not child.is_symlink():
                shutil.rmtree(child)
            else:
                child.unlink()
    else:
        dest_root.mkdir(parents=True)
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    missing: list[str] = []
    for tool, cfg in data.get("tools", {}).items():
        specs = [spec for spec in (cfg.get("assets") or []) if isinstance(spec, dict)]
        for spec in specs:
            source = (ROOT / str(spec.get("from") or "")).resolve()
            dest = (dest_root / str(spec.get("to") or "")).resolve()
            try:
                dest.relative_to(dest_root)
            except ValueError:
                raise SystemExit(f"invalid asset destination: {dest}") from None
            copy_asset(source, dest)
        for spec in specs:
            dest = (dest_root / str(spec.get("to") or "")).resolve()
            if not dest.exists():
                missing.append(f"{tool}:{spec.get('to')}")
    if missing:
        raise SystemExit("assets missing from the staged package: " + ", ".join(missing))
    common = dest_root / "common"
    common.mkdir(parents=True, exist_ok=True)
    constraints = ROOT / "build" / "constraints-common.txt"
    if constraints.is_file():
        shutil.copy2(constraints, common / "constraints-common.txt")
    print(dest_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
