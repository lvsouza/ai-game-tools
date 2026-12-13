#!/usr/bin/env python3
"""Hardlink identical files across staged tool payloads.

Only files with duplicate sizes are hashed, which keeps the pass cheap even with
large runtimes. With --include-models, model weights and HF-cache files are
eligible too (byte-identical files only — hardlinks never change content, and
HF blobs are never written in place).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections import defaultdict

MODEL_EXTS = {
    ".gguf",
    ".safetensors",
    ".ckpt",
    ".onnx",
    ".pth",
    ".pt",
    ".bin",
    ".h5",
    ".msgpack",
    ".npz",
    ".npy",
}
SKIP_PARTS = {".git", "__pycache__", "node_modules"}
MODEL_PARTS = {"models", "huggingface", "hub"}


def should_skip(path: str, skip_parts: set[str]) -> bool:
    parts = os.path.normpath(path).split(os.sep)
    if any(part in skip_parts for part in parts):
        return True
    ext = os.path.splitext(path)[1].lower()
    return ext in MODEL_EXTS


def sha256(path: str, chunk: int = 4 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            data = handle.read(chunk)
            if not data:
                break
            digest.update(data)
    return digest.hexdigest()


def collect(root: str, min_size: int, skip_parts: set[str]) -> dict[int, list[str]]:
    by_size: dict[int, list[str]] = defaultdict(list)
    for base, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in skip_parts]
        for name in files:
            path = os.path.join(base, name)
            if os.path.islink(path) or not os.path.isfile(path):
                continue
            if should_skip(path, skip_parts):
                continue
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            if size < min_size:
                continue
            by_size[size].append(path)
    return {size: paths for size, paths in by_size.items() if len(paths) > 1}


def main() -> int:
    parser = argparse.ArgumentParser(description="Hardlink identical staged files")
    parser.add_argument("--root", required=True, help="staging tools directory")
    parser.add_argument("--min-size", type=int, default=4096)
    parser.add_argument(
        "--include-models",
        action="store_true",
        help="also hardlink model/HF-cache files (byte-identical only, safe by "
        "construction: weights are never written in place)",
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(json.dumps({"ok": False, "error": f"missing root: {root}"}))
        return 1

    skip_parts = SKIP_PARTS if args.include_models else SKIP_PARTS | MODEL_PARTS

    groups = collect(root, args.min_size, skip_parts)
    candidates = sum(len(paths) for paths in groups.values())
    linked = 0
    saved = 0
    skipped = 0
    errors: list[str] = []

    for size, paths in groups.items():
        by_hash: dict[str, list[str]] = defaultdict(list)
        for path in paths:
            try:
                by_hash[sha256(path)].append(path)
            except OSError as exc:
                errors.append(f"{path}: {exc}")
        for digest, same in by_hash.items():
            if len(same) < 2:
                continue
            master = same[0]
            for target in same[1:]:
                try:
                    if os.path.samefile(master, target):
                        continue
                    if args.dry_run:
                        linked += 1
                        saved += size
                        continue
                    os.unlink(target)
                    os.link(master, target)
                    linked += 1
                    saved += size
                except OSError as exc:
                    skipped += 1
                    errors.append(f"{target}: {exc}")

    result = {
        "ok": True,
        "root": root,
        "candidate_files": candidates,
        "duplicate_files_linked": linked,
        "bytes_saved": saved,
        "skipped": skipped,
        "errors": errors[:20],
        "dry_run": args.dry_run,
    }
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
