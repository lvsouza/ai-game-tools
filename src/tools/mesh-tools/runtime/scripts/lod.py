# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate level-of-detail GLBs (with optional normal-map baking).

Usage:
    meshtools lod INPUT.glb [-o LOD0.glb] [--preset desktop] [--levels 3] [options]
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common as mt  # noqa: E402

PRESETS = {
    "mobile": [0.15, 0.05, 0.02],
    "desktop": [0.5, 0.25, 0.125],
    "hero": [0.75, 0.5, 0.3],
}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="meshtools lod", description=__doc__)
    ap.add_argument("input", help="mesh to process (.glb/.gltf/.obj/.fbx)")
    ap.add_argument("-o", "--output", help="LOD0 output GLB (siblings <base>_lodN.glb)")
    ap.add_argument("--job", help="job directory (UI); alias for --out-dir")
    ap.add_argument("--out-dir", help="output directory")
    ap.add_argument("--levels", type=int, default=3, help="total levels including LOD0 (2-6)")
    ap.add_argument("--preset", choices=["mobile", "desktop", "hero", "custom"], default="desktop")
    ap.add_argument("--method", choices=["ratio", "faces"], default="ratio")
    ap.add_argument("--ratios", help="comma-separated ratios for LOD1..N (custom)")
    ap.add_argument("--faces", help="comma-separated face targets for LOD1..N (custom)")
    ap.add_argument("--bake-normals", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--normal-resolution", type=int, default=1024, choices=[512, 1024, 2048])
    ap.add_argument("--cleanup", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--json", action="store_true", help="print the manifest as JSON")
    return ap


def parse_list(text: str) -> list[float]:
    return [float(part.strip()) for part in text.split(",") if part.strip()]


def level_ratios(args, base_faces: int) -> list[float]:
    count = max(0, args.levels - 1)
    if args.method == "faces":
        targets = parse_list(args.faces or "")
        if len(targets) < count:
            targets = PRESETS.get(args.preset, PRESETS["desktop"])[:count]
            targets = [base_faces * ratio for ratio in targets]
        return [max(0.0001, min(1.0, target / max(base_faces, 1))) for target in targets[:count]]

    if args.ratios:
        ratios = parse_list(args.ratios)
    else:
        ratios = list(PRESETS.get(args.preset, PRESETS["desktop"]))
    if len(ratios) < count:
        ratios += [ratios[-1] * 0.5 if ratios else 0.1] * (count - len(ratios))
    return [max(0.0001, min(1.0, ratio)) for ratio in ratios[:count]]


def duplicate_meshes(sources: list, index: int) -> list:
    copies = []
    for src in sources:
        dup = src.copy()
        dup.data = src.data.copy()
        dup.name = f"{src.name}_lod{index}"
        collections = list(src.users_collection) or [bpy.context.scene.collection]
        for coll in collections:
            coll.objects.link(dup)
        copies.append(dup)
    return copies


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    args.levels = max(2, min(6, args.levels))

    mt.reset_scene()
    mt.report_progress(0.05, "importing mesh")
    mt.import_mesh(args.input)

    out_dir = mt.resolve_output_dir(args.job, args.out_dir, args.output).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    base = mt.output_stem(args.output, args.input)
    if args.output:
        lod0_path = Path(args.output).resolve()
    else:
        lod0_path = out_dir / f"{base}_lod0.glb"

    if args.cleanup:
        for obj in mt.mesh_objects():
            mt.report_progress(0.1, f"cleanup {obj.name}")
            mt.log(f"cleanup before LOD: {obj.name}")
            mt.cleanup_mesh(
                obj,
                merge_distance=max(mt.object_max_dimension(obj) * 1e-5, 1e-7),
                fill_holes=True,
                remove_interior=True,
                remove_degenerate=True,
                remove_loose=True,
                recalc_normals=True,
                max_hole_sides=64,
            )

    high = mt.mesh_objects()
    base_stats = mt.aggregate_stats(high)
    base_faces = base_stats["faces"]
    ratios = level_ratios(args, base_faces)
    total_levels = len(ratios) + 1

    def rel(path: Path) -> str:
        return os.path.relpath(str(path), str(out_dir))

    manifest: dict = {
        "source": str(Path(args.input).resolve()),
        "base": base,
        "preset": args.preset,
        "method": args.method,
        "levels": [],
        "warnings": [],
        "lods": [],
    }
    manifest["levels"].append(
        {
            "index": 0,
            "file": rel(lod0_path),
            "ratio": 1.0,
            **base_stats,
        }
    )

    mt.export_glb(lod0_path, objects=high, animations=True)
    lod0_summary = mt.glb_summary(lod0_path)
    manifest["levels"][0]["glb"] = lod0_summary
    if base_stats.get("animations") and not lod0_summary.get("animations"):
        manifest["warnings"].append("LOD0: source has animations but the GLB has none")
    manifest["lods"].append(rel(lod0_path))
    mt.report_progress(1.0 / total_levels, "LOD0")

    has_rig = mt.has_rig()
    for index, ratio in enumerate(ratios, start=1):
        mt.report_progress(index / total_levels, f"LOD{index}")
        low = duplicate_meshes(high, index)
        mt.log(f"LOD{index}: ratio {ratio:.4f} (~{int(base_faces * ratio)} faces)")
        decimated = []
        for obj in low:
            if mt.decimate_to_ratio(obj, ratio):
                decimated.append(obj.name)
            else:
                manifest["warnings"].append(f"LOD{index}: {obj.name} not decimated")
        if has_rig:
            for obj in low:
                if obj.name in decimated and obj.vertex_groups:
                    mt.normalize_weights(obj)

        normal_map = False
        normal_maps = []
        if args.bake_normals:
            for src, dst in zip(high, low):
                if dst.name not in decimated:
                    continue
                image_path = out_dir / f"{base}_lod{index}_{src.name}_normal.png"
                if mt.bake_normal_pair(
                    src, dst,
                    resolution=args.normal_resolution,
                    image_path=image_path,
                ):
                    normal_map = True
                    normal_maps.append(rel(image_path))
            if not normal_map:
                manifest["warnings"].append(f"LOD{index}: normal bake skipped")

        lod_path = lod0_path.with_name(f"{base}_lod{index}.glb")
        stats = mt.aggregate_stats(low)
        mt.export_glb(lod_path, objects=low, animations=True)
        summary = mt.glb_summary(lod_path)
        if normal_map and not summary.get("has_normal_texture"):
            manifest["warnings"].append(
                f"LOD{index}: normal map was baked but is missing from the exported GLB"
            )
        if base_stats.get("animations") and not summary.get("animations"):
            manifest["warnings"].append(
                f"LOD{index}: source has {base_stats['animations']} animations but the GLB has none"
            )
        if has_rig and not summary.get("skins"):
            manifest["warnings"].append(f"LOD{index}: skin was lost from the exported GLB")
        manifest["levels"].append(
            {
                "index": index,
                "file": rel(lod_path),
                "ratio": ratio,
                "normal_map": normal_map,
                "normal_maps": normal_maps,
                "rig": has_rig,
                "animations": summary.get("animations", 0),
                "skins": summary.get("skins", 0),
                "faces": stats["faces"],
                "vertices": stats["vertices"],
                "triangles": stats["triangles"],
                "watertight": stats["watertight"],
                "glb": summary,
            }
        )
        manifest["lods"].append(rel(lod_path))

        for obj in low:
            bpy.data.objects.remove(obj, do_unlink=True)

    manifest["levels_total"] = total_levels
    manifest_path = out_dir / "lods.json"
    mt.write_json(manifest_path, manifest)
    mt.report_progress(1.0, "done")

    if args.json:
        import json
        print(json.dumps(manifest, indent=1, default=str))
    else:
        mt.log(f"done: {total_levels} levels -> {out_dir}")
        print(str(manifest_path))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(mt.script_args()))
    except mt.MeshToolsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
