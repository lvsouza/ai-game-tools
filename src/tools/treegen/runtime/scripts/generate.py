#!/usr/bin/env python3
"""TreeGen job runner.

Builds the JSON spec from tool values and executes the Node host (V8 +
headless-gl for WebGL2 operations). The Node host validates the recipe, runs
all requested exports and writes files directly into the job directory.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from recipe import build_spec  # noqa: E402
from pngcheck import validate_smoke_dir  # noqa: E402

PAYLOAD = os.path.dirname(HERE)


def _read_values(path: str | None) -> dict[str, Any]:
    if path:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    return json.load(sys.stdin)


def _node_env(host: str) -> dict[str, str]:
    env = os.environ.copy()
    gl_release = os.path.join(os.path.dirname(os.path.abspath(host)), "node_modules", "gl", "build", "Release")
    if os.path.isdir(gl_release):
        current = env.get("LD_LIBRARY_PATH", "")
        parts = [item for item in current.split(os.pathsep) if item] if current else []
        if gl_release not in parts:
            env["LD_LIBRARY_PATH"] = os.pathsep.join([gl_release] + parts)
    return env


def _run_node(args: list[str], *, stdin_text: str | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--node", default=os.environ.get("TREEGEN_NODE") or "node")
    parser.add_argument("--host", default=os.path.join(PAYLOAD, "node", "host.mjs"))
    known, _ = parser.parse_known_args(args)
    node = known.node
    host = known.host
    if not os.path.isfile(host):
        print(f"treegen: host bundle not found: {host}", file=sys.stderr)
        return 1
    memory = os.environ.get("TREEGEN_NODE_MEMORY_MB") or os.environ.get("TREEGEN_MEMORY_MB") or "4096"
    try:
        memory_mb = int(str(memory).strip() or "4096")
    except ValueError:
        memory_mb = 4096
    cmd = [node, f"--max-old-space-size={memory_mb}", host]
    if args:
        cmd.extend(args)
    try:
        completed = subprocess.run(
            cmd,
            input=stdin_text,
            text=True,
            env=_node_env(host),
        )
    except FileNotFoundError:
        print(
            "treegen: Node.js runtime is not installed "
            "(run `aigametools deps install nodejs --parts runtime`)",
            file=sys.stderr,
        )
        return 1
    return int(completed.returncode or 0)


def main(argv: list[str] | None = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    # Node flags (--node/--host) are parsed by _run_node; local flags drive modes.
    parser = argparse.ArgumentParser(description="Headless TreeGen runtime (Node host)")
    parser.add_argument("--host", default=os.path.join(PAYLOAD, "node", "host.mjs"))
    parser.add_argument("--node", default=os.environ.get("TREEGEN_NODE") or "node")
    parser.add_argument("--job-dir")
    parser.add_argument("--output", help="Compatibility output path (unused: exports name files)")
    parser.add_argument("--values", help="JSON values file (default: stdin)")
    parser.add_argument("--build-data", metavar="OUT_DIR", help="Generate catalog/schema/presets JSON")
    parser.add_argument("--schema", nargs="?", const="*", help="Print global schema or a species schema")
    parser.add_argument("--catalog", nargs="?", const="{}", help="Print catalog JSON for a query object")
    parser.add_argument("--preset", help="Print resolved preset recipe for a species")
    parser.add_argument("--smoke", help="Generate a tiny test export to OUT_DIR")
    parser.add_argument("--cpu-only", action="store_true", help="Smoke test without the WebGL renderer")
    args, _unknown = parser.parse_known_args(raw_argv)

    node_args: list[str] = ["--node", str(args.node), "--host", str(args.host)]
    try:
        if args.build_data:
            return _run_node([*node_args, "--build-data", args.build_data])
        if args.schema is not None:
            if args.schema == "*":
                return _run_node([*node_args, "--schema"])
            return _run_node([*node_args, "--schema", str(args.schema)])
        if args.catalog is not None:
            return _run_node([*node_args, "--catalog", str(args.catalog)])
        if args.preset:
            return _run_node([*node_args, "--preset", str(args.preset)])
        if args.smoke:
            extra = ["--cpu-only"] if args.cpu_only else []
            rc = _run_node([*node_args, "--smoke", args.smoke, *extra])
            if rc == 0:
                try:
                    validate_smoke_dir(args.smoke)
                except Exception as exc:
                    print(f"treegen: smoke artifact validation failed: {exc}", file=sys.stderr)
                    return 1
            return rc
        if not args.job_dir:
            raise ValueError("--job-dir is required")
        payload = _read_values(args.values)
        if isinstance(payload, dict) and isinstance(payload.get("values"), dict):
            payload = payload["values"]
        spec = build_spec(payload)
        return _run_node(
            [*node_args, "--job-dir", args.job_dir],
            stdin_text=json.dumps(spec, ensure_ascii=False),
        )
    except Exception as exc:
        print(f"treegen: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
