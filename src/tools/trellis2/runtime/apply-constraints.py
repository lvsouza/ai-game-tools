#!/usr/bin/env python3
"""Align requirement files with /work/constraints-common.txt.

Rewrites `name==pin` entries (normalized package names) so the TRELLIS.2 lock
file cannot conflict with the shared pins used by every aigametools runtime.
Entries that the shared file does not pin are left untouched.
"""
from __future__ import annotations

import os
import re
import sys

CONS = os.environ.get("AIGAMETOOLS_CONSTRAINTS", "/work/constraints-common.txt")


def normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def main() -> int:
    pins: dict[str, str] = {}
    for raw in open(CONS, encoding="utf-8"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "==" not in line:
            continue
        name, pin = line.split("==", 1)
        pins[normalize(name)] = pin.strip()

    changed_any = False
    for path in sys.argv[1:]:
        try:
            text = open(path, encoding="utf-8").read()
        except OSError:
            continue
        out_lines = []
        changed = False
        for line in text.splitlines():
            m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^;\s]+)\s*(;.*)?$", line)
            if m and normalize(m.group(1)) in pins:
                want = f"{m.group(1)}=={pins[normalize(m.group(1))]}{m.group(3) or ''}"
                if want != line:
                    changed = True
                line = want
            out_lines.append(line)
        if changed:
            open(path, "w", encoding="utf-8").write("\n".join(out_lines) + "\n")
            changed_any = True
            print(f"aligned with common constraints: {path}")
    if not changed_any:
        print("requirements already aligned with common constraints")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
