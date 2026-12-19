# SPDX-License-Identifier: GPL-3.0-or-later
"""Report mesh quality: watertight, non-manifold edges, components and rig.

Usage:
    meshtools inspect INPUT.glb [--json] [-o report.json]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common as mt  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="meshtools inspect", description=__doc__)
    ap.add_argument("input", help="mesh to inspect (.glb/.gltf/.obj/.fbx)")
    ap.add_argument("-o", "--output", help="write the report JSON to this path")
    ap.add_argument("--job", help="job directory (UI); writes inspect.json there")
    ap.add_argument("--out-dir", help="output directory")
    ap.add_argument("--json", action="store_true", help="print JSON (default when no -o)")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    mt.reset_scene()
    mt.import_mesh(args.input)
    report = {
        "input": str(Path(args.input).resolve()),
        "rig": mt.has_rig(),
        "stats": mt.aggregate_stats(),
        "objects": [
            {"name": obj.name, **mt.mesh_stats(obj)} for obj in mt.mesh_objects()
        ],
    }

    if args.output:
        path = Path(args.output)
        mt.write_json(path, report)
        print(str(path))
    elif args.job or args.out_dir:
        out_dir = mt.resolve_output_dir(args.job, args.out_dir, None)
        path = out_dir / "inspect.json"
        mt.write_json(path, report)
        print(str(path))
    else:
        import json
        print(json.dumps(report, indent=1, default=str))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(mt.script_args()))
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
