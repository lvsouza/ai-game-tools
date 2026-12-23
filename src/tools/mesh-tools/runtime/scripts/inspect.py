# SPDX-License-Identifier: GPL-3.0-or-later
"""Report mesh quality: watertight, non-manifold edges, components and rig.

By default the imported mesh is welded first (glTF splits vertices on
normal/UV seams, which makes every exported GLB look fragmented). The raw
statistics are kept under ``raw`` for reference.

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
    ap.add_argument("--weld", action=argparse.BooleanOptionalAction, default=True,
                    help="merge split vertices before measuring (default: on)")
    ap.add_argument("--json", action="store_true", help="print JSON (default when no -o)")
    return ap


def object_rows() -> list[dict]:
    return [{"name": obj.name, **mt.mesh_stats(obj)} for obj in mt.mesh_objects()]


def rig_stats() -> dict:
    """Skin weight coverage: unweighted vertices and influences per vertex."""
    vertices = 0
    unweighted = 0
    max_influences = 0
    bones: set[str] = set()
    for obj in mt.mesh_objects():
        if not obj.vertex_groups:
            continue
        names = {group.index: group.name for group in obj.vertex_groups}
        for vertex in obj.data.vertices:
            vertices += 1
            groups = [item for item in vertex.groups if item.weight > 1e-6]
            if not groups:
                unweighted += 1
            max_influences = max(max_influences, len(groups))
            bones.update(names.get(item.group, str(item.group)) for item in groups)
    return {
        "weighted_vertices": vertices - unweighted,
        "unweighted_vertices": unweighted,
        "max_influences": max_influences,
        "weighted_bones": len(bones),
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    mt.reset_scene()
    mt.import_mesh(args.input)
    raw = {
        "stats": mt.aggregate_stats(),
        "objects": object_rows(),
    }
    weld_distance = mt.weld_objects() if args.weld else 0.0
    report = {
        "input": str(Path(args.input).resolve()),
        "rig": mt.has_rig(),
        "rig_stats": rig_stats(),
        "welded": bool(args.weld),
        "weld_distance": weld_distance,
        "raw": raw,
        "stats": mt.aggregate_stats(),
        "objects": object_rows(),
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
