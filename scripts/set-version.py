#!/usr/bin/env python3
"""Synchronize the project release version across all manifest files."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_FILE = ROOT / "VERSION"
CARGO_TOML = ROOT / "src" / "cli" / "Cargo.toml"
CARGO_LOCK = ROOT / "src" / "cli" / "Cargo.lock"
PACKAGE_JSON = ROOT / "src" / "ui" / "web" / "package.json"
PACKAGE_LOCK = ROOT / "src" / "ui" / "web" / "package-lock.json"
SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)


def update_cargo_toml(version: str) -> None:
    text = CARGO_TOML.read_text(encoding="utf-8")
    updated, count = re.subn(
        r'(?m)^(version\s*=\s*)"[^"]*"',
        rf'\1"{version}"',
        text,
        count=1,
    )
    if count != 1:
        raise SystemExit(f"could not update package version in {CARGO_TOML}")
    CARGO_TOML.write_text(updated, encoding="utf-8")


def update_cargo_lock(version: str) -> None:
    text = CARGO_LOCK.read_text(encoding="utf-8")
    pattern = re.compile(
        r'(?ms)(\[\[package\]\]\nname = "aigametools"\nversion = )"[^"]*"'
    )
    updated, count = pattern.subn(rf'\1"{version}"', text, count=1)
    if count != 1:
        raise SystemExit(f"could not update aigametools package in {CARGO_LOCK}")
    CARGO_LOCK.write_text(updated, encoding="utf-8")


def update_json(path: Path, version: str, lock: bool = False) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    data["version"] = version
    if lock:
        packages = data.get("packages")
        if not isinstance(packages, dict) or "" not in packages:
            raise SystemExit(f"missing root package entry in {path}")
        packages[""]["version"] = version
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(f"usage: {argv[0]} <semver>", file=sys.stderr)
        return 2
    version = argv[1].strip()
    if not SEMVER_RE.match(version):
        print(f"invalid semantic version: {version!r}", file=sys.stderr)
        return 2
    VERSION_FILE.write_text(version + "\n", encoding="utf-8")
    update_cargo_toml(version)
    update_cargo_lock(version)
    update_json(PACKAGE_JSON, version)
    update_json(PACKAGE_LOCK, version, lock=True)
    print(f"version synced: {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
