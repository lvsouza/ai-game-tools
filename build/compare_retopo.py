#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare retopology engines (voxel baseline, QuadriFlow, AutoRemesher) on GLBs.

It generates a small, visually distinct corpus when the input folder is empty,
runs every engine to the same face budget, renders shaded + wireframe previews
and writes ``report.json``/``report.md`` with the objective metrics.

Examples:
    python3 build/compare_retopo.py
    python3 build/compare_retopo.py --input-dir my/models --target-faces 8000
    python3 build/compare_retopo.py --engines quadriflow
    AUTOREMESHER_BIN=/path/to/autoremesher python3 build/compare_retopo.py
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "src" / "tools" / "mesh-tools" / "runtime" / "scripts"
BENCH = ROOT / "build" / "retopo_bench.py"
DEFAULT_BLENDER = (
    Path.home()
    / ".aigametools/state/runtimes/meshtools/usr/share/meshtools/blender/blender"
)
DEFAULT_OUT = ROOT / ".build-aigametools" / "retopo-compare"


def last_json(text: str):
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{") or line.startswith("["):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return None


def find_blender(explicit: str | None) -> Path:
    for candidate in (explicit, os.environ.get("MESHTOOLS_BLENDER"), str(DEFAULT_BLENDER), shutil.which("blender")):
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return Path(candidate)
    raise SystemExit("Blender not found. Install the meshtools runtime or pass --blender.")


def find_autoremesher(explicit: str | None) -> Path | None:
    candidates = [explicit, os.environ.get("AUTOREMESHER_BIN"), shutil.which("autoremesher")]
    runtime = Path.home() / ".aigametools/state/runtimes/autoremesher"
    if runtime.is_dir():
        candidates.extend(str(path) for path in sorted(runtime.rglob("autoremesher")) if path.is_file())
    for candidate in candidates:
        if candidate and Path(candidate).is_file() and os.access(candidate, os.X_OK):
            return Path(candidate)
    return None


def blender(blender_bin: Path, script: Path, *args: object, timeout: int = 900) -> str:
    cmd = [
        str(blender_bin),
        "--background",
        "--factory-startup",
        "--python-exit-code",
        "1",
        "--python",
        str(script),
        "--",
        *[str(arg) for arg in args],
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"blender failed ({proc.returncode}): {proc.stderr[-2000:]}")
    return proc.stdout


def bench(blender_bin: Path, *args: object, timeout: int = 900):
    return last_json(blender(blender_bin, BENCH, *args, timeout=timeout))


def ensure_fixtures(blender_bin: Path, input_dir: Path) -> list[Path]:
    input_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(input_dir.glob("*.glb"))
    if existing:
        return existing
    print(f"[corpus] generating fixtures in {input_dir}")
    bench(blender_bin, "fixtures", input_dir)
    return sorted(input_dir.glob("*.glb"))


def run_quadriflow(
    blender_bin: Path, source: Path, output: Path, target: int, timeout: int
) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    blender(
        blender_bin,
        SCRIPTS / "retopo.py",
        source,
        "-o",
        output,
        "--target-faces",
        target,
        "--quadriflow-timeout",
        timeout,
    )
    report_path = output.with_suffix(".report.json")
    report = json.loads(report_path.read_text()) if report_path.is_file() else {}
    return {"seconds": round(time.time() - started, 2), "report": report}


def run_baseline(blender_bin: Path, source: Path, output: Path, target: int) -> dict:
    started = time.time()
    result = bench(blender_bin, "baseline", source, output, "--target-faces", target) or {}
    result["seconds"] = round(time.time() - started, 2)
    return result


def run_autoremesher(
    blender_bin: Path, binary: Path, source: Path, output: Path, target: int, tmp: Path
) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp.mkdir(parents=True, exist_ok=True)
    obj_in = tmp / f"{source.stem}.obj"
    obj_out = tmp / f"{source.stem}_quad.obj"
    bench(blender_bin, "to-obj", source, obj_in)
    started = time.time()
    env = dict(os.environ)
    env.pop("QT_QPA_PLATFORM", None)
    proc = subprocess.run(
        [
            str(binary),
            "--input",
            str(obj_in),
            "--output",
            str(obj_out),
            "--target-quads",
            str(max(1, target // 2)),
        ],
        capture_output=True,
        text=True,
        timeout=900,
        env=env,
    )
    if proc.returncode != 0 or not obj_out.is_file():
        raise RuntimeError(f"autoremesher failed ({proc.returncode}): {proc.stderr[-1500:]}")
    seconds = round(time.time() - started, 2)
    obj_stats = bench(blender_bin, "stats", obj_out) or {}
    bench(blender_bin, "from-obj", obj_out, output)
    report = {
        "seconds": seconds,
        "stdout": proc.stdout[-1500:],
        "quads_ratio": obj_stats.get("quads_ratio"),
    }
    return report


def previews(blender_bin: Path, output: Path, preview_dir: Path) -> None:
    preview_dir.mkdir(parents=True, exist_ok=True)
    bench(blender_bin, "preview", output, preview_dir / f"{output.stem}_shaded.png")
    bench(blender_bin, "preview", output, preview_dir / f"{output.stem}_wire.png", "--wire")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input-dir", default=str(DEFAULT_OUT / "input"))
    ap.add_argument("--output-dir", default=str(DEFAULT_OUT))
    ap.add_argument("--target-faces", type=int, default=4000)
    ap.add_argument("--engines", default="baseline,quadriflow,autoremesher")
    ap.add_argument("--blender")
    ap.add_argument("--autoremesher")
    ap.add_argument("--skip-previews", action="store_true")
    ap.add_argument(
        "--quadriflow-timeout",
        type=int,
        default=120,
        help="seconds before a QuadriFlow attempt is killed and retried",
    )
    args = ap.parse_args(argv)

    blender_bin = find_blender(args.blender)
    autoremesher = find_autoremesher(args.autoremesher)
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    sources = ensure_fixtures(blender_bin, input_dir)

    engines = [name.strip() for name in args.engines.split(",") if name.strip()]
    if "autoremesher" in engines and not autoremesher:
        print("[skip] autoremesher not found (set AUTOREMESHER_BIN or --autoremesher)")
        engines.remove("autoremesher")

    rows: list[dict] = []
    for source in sources:
        for engine in engines:
            output = output_dir / "meshes" / f"{source.stem}_{engine}.glb"
            print(f"[{engine}] {source.name}", flush=True)
            try:
                if engine == "baseline":
                    extra = run_baseline(blender_bin, source, output, args.target_faces)
                elif engine == "quadriflow":
                    extra = run_quadriflow(
                        blender_bin, source, output, args.target_faces, args.quadriflow_timeout
                    )
                elif engine == "autoremesher":
                    if autoremesher is None:
                        raise RuntimeError("autoremesher binary not found")
                    extra = run_autoremesher(
                        blender_bin, autoremesher, source, output, args.target_faces, output_dir / "tmp"
                    )
                else:
                    raise ValueError(f"unknown engine: {engine}")
            except Exception as exc:  # keep going: one failed engine must not kill the run
                rows.append({"input": source.name, "engine": engine, "error": str(exc)})
                print(f"  error: {exc}")
                continue
            stats = bench(blender_bin, "stats", output, "--reference", source) or {}
            report = extra.get("report") or {}
            quads_ratio = extra.get("quads_ratio")
            if quads_ratio is None:
                quads_ratio = report.get("quads_ratio")
            if quads_ratio is None:
                quads_ratio = stats.get("quads_ratio")
            row = {
                "input": source.name,
                "engine": engine,
                "output": str(output.relative_to(output_dir)),
                "seconds": extra.get("seconds"),
                "faces": stats.get("faces"),
                "vertices": stats.get("vertices"),
                "quads_ratio": quads_ratio,
                "watertight": stats.get("watertight"),
                "non_manifold_edges": stats.get("non_manifold_edges"),
                "boundary_edges": stats.get("boundary_edges"),
                "components": stats.get("components"),
                "uv": bool(report.get("uv")),
                "error_mean": (stats.get("error") or {}).get("mean"),
                "error_max": (stats.get("error") or {}).get("max"),
            }
            rows.append(row)
            if not args.skip_previews:
                previews(blender_bin, output, output_dir / "previews")

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "report.json").write_text(json.dumps(rows, indent=1))
    lines = [
        "| Input | Engine | Faces | Quads | Watertight | Non-manifold | Components | Err mean | Time (s) |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        if row.get("error"):
            lines.append(f"| {row['input']} | {row['engine']} | error | | | | | | |")
            continue
        err = row.get("error_mean")
        lines.append(
            "| {input} | {engine} | {faces} | {quads:.0%} | {watertight} | {non_manifold_edges} | "
            "{components} | {err} | {seconds} |".format(
                quads=float(row.get("quads_ratio") or 0),
                err=f"{err:.5f}" if isinstance(err, (int, float)) else "-",
                **row,
            )
        )
    report = "\n".join(lines) + "\n"
    (output_dir / "report.md").write_text(report)
    print()
    print(report)
    print(f"artifacts: {output_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
