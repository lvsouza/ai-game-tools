#!/usr/bin/env python3
"""Headless treegen job runner.

Reads tool values JSON from stdin, validates the TreeGen recipe in JS, runs
the requested exports through the bundled upstream exporter code and writes
the artifacts into the job directory.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from host import HostError, TreeGenHost, build_data  # noqa: E402
from recipe import build_spec  # noqa: E402


def _read_values(path: str | None) -> dict[str, Any]:
    if path:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)
    return json.load(sys.stdin)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Headless TreeGen runtime")
    parser.add_argument("--host", default=os.path.join(os.path.dirname(HERE), "host.js"))
    parser.add_argument("--job-dir")
    parser.add_argument("--output", help="Compatibility output path (unused: exports name files)")
    parser.add_argument("--values", help="JSON values file (default: stdin)")
    parser.add_argument("--build-data", metavar="OUT_DIR", help="Generate catalog/schema/presets JSON")
    parser.add_argument("--schema", nargs="?", const="*", help="Print global schema or a species schema")
    parser.add_argument("--catalog", nargs="?", const="{}", help="Print catalog JSON for a query object")
    parser.add_argument("--preset", help="Print resolved preset recipe for a species")
    parser.add_argument("--smoke", help="Generate a tiny test export to OUT_DIR")
    args = parser.parse_args(argv)

    try:
        if args.build_data:
            summary = build_data(args.host, args.build_data)
            print(json.dumps({"ok": True, "build_data": summary}, ensure_ascii=False))
            return 0
        if args.schema is not None:
            payload = {} if args.schema == "*" else {"species": args.schema}
            host = TreeGenHost(args.host)
            try:
                print(json.dumps(host.rpc("schema", payload), ensure_ascii=False, indent=1))
            finally:
                host.close()
            return 0
        if args.catalog is not None:
            query = json.loads(args.catalog or "{}")
            host = TreeGenHost(args.host)
            try:
                print(json.dumps(host.rpc("catalog", query), ensure_ascii=False, indent=1))
            finally:
                host.close()
            return 0
        if args.preset:
            host = TreeGenHost(args.host)
            try:
                print(json.dumps(host.rpc("preset", {"species": args.preset}), ensure_ascii=False, indent=1))
            finally:
                host.close()
            return 0
        if args.smoke:
            os.makedirs(args.smoke, exist_ok=True)
            host = TreeGenHost(args.host)
            try:
                result = host.run(
                    {
                        "recipe": {"species": "Blue Fescue", "seed": 1, "height": 0.5},
                        "exports": ["engine"],
                        "options": {"engine": {"profile": "mobile", "count": 1, "collision": "none"}},
                    },
                    args.smoke,
                )
            finally:
                host.close()
            print(json.dumps({"ok": True, "smoke": result.get("species"), "exports": result.get("exports")}, ensure_ascii=False))
            return 0

        if not args.job_dir:
            raise ValueError("--job-dir is required")
        payload = _read_values(args.values)
        if isinstance(payload, dict) and isinstance(payload.get("values"), dict):
            payload = payload["values"]
        spec = build_spec(payload)
        host = TreeGenHost(args.host)
        try:
            summary = host.run(spec, args.job_dir)
        except Exception:
            host.cleanup_outputs()
            raise
        finally:
            host.close()
        print(
            json.dumps(
                {
                    "ok": True,
                    "species": summary.get("species"),
                    "seed": summary.get("seed"),
                    "height": summary.get("height"),
                    "stats": summary.get("stats"),
                    "exports": summary.get("exports"),
                    "files": summary.get("files"),
                    "elapsed_seconds": summary.get("elapsed_seconds"),
                },
                ensure_ascii=False,
            )
        )
        return 0
    except HostError as exc:
        print(f"treegen: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"treegen: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
