#!/usr/bin/env python3
"""Patch the TRELLIS.2 sources for the aigametools runtime.

- Keep the session/runs directory outside the read-only AppImage
  (TRELLIS2MODEL_RUNS_DIR, exported by the CLI).
- Allow `generate.py --preprocessed` for already-cutout inputs.
- Print the stage progress as `[progress] <fraction> <text>` so the server can
  show a percentage and an ETA.
"""

from __future__ import annotations

import pathlib
import sys


def patch_file(path: pathlib.Path, replacements: list[tuple[str, str]]) -> None:
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    if "TRELLIS2MODEL_RUNS_DIR" in text:
        print(f"{path.name}: already patched")
        return
    for old, new in replacements:
        if old not in text:
            raise SystemExit(f"PATCH FAILED: anchor not found in {path}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")
    print(f"{path.name}: runs-dir patch applied")


def patch_generate_preprocessed(src: pathlib.Path) -> None:
    """Allow `generate.py --preprocessed` to skip rembg on already-cutout inputs."""
    path = src / "generate.py"
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    if "--preprocessed" in text:
        print(f"{path.name}: preprocessed patch already applied")
        return
    replacements = [
        (
            '    ap.add_argument("--rembg-dtype", default="fp16", choices=["fp16", "fp32"])',
            '    ap.add_argument("--rembg-dtype", default="fp16", choices=["fp16", "fp32"])\n'
            '    ap.add_argument("--preprocessed", action="store_true",\n'
            '                    help="image already has alpha/background removed; skip rembg preprocess")',
        ),
        (
            "texture_size=args.texture_size, decimation=args.decimation, normal_map=args.normal_map,",
            "texture_size=args.texture_size, decimation=args.decimation, preprocessed=args.preprocessed,\n"
            "                             normal_map=args.normal_map,",
        ),
    ]
    for old, new in replacements:
        if old not in text:
            raise SystemExit(f"PATCH FAILED: anchor not found in {path}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")
    print(f"{path.name}: preprocessed patch applied")


def patch_cli_progress(src: pathlib.Path) -> None:
    """Print the coarse stage progress already computed by the stages code.

    The server parses the ``[progress] <fraction> <text>`` lines to show a
    percentage and an ETA for TRELLIS.2 jobs.
    """
    path = src / "stages" / "cli.py"
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    if "_report_progress" in text:
        print(f"{path.name}: progress patch already applied")
        return
    anchor = "    job = Job(job_dir, reg, runtime)\n"
    if anchor not in text:
        raise SystemExit(f"PATCH FAILED: anchor not found in {path}")
    text = text.replace(
        anchor,
        anchor
        + "\n"
        + "    def _report_progress(fraction, text=\"\"):\n"
        + "        print(f\"[progress] {float(fraction):.3f} {text}\", file=sys.stderr, flush=True)\n",
        1,
    )
    replacements = [
        (
            "folder = job.run_texture(a.model, params, shape=shape, background=a.background, verbose=a.verbose)",
            "folder = job.run_texture(a.model, params, shape=shape, background=a.background,\n"
            "                                 progress=_report_progress, verbose=a.verbose)",
        ),
        (
            "folder = job.run_post(a.model, texture=a.texture, background=a.background, verbose=a.verbose, **extra)",
            "folder = job.run_post(a.model, texture=a.texture, background=a.background,\n"
            "                              progress=_report_progress, verbose=a.verbose, **extra)",
        ),
        (
            "background=a.background, verbose=a.verbose)",
            "background=a.background, progress=_report_progress, verbose=a.verbose)",
        ),
        (
            "folder = job.run_background(a.model, verbose=a.verbose)",
            "folder = job.run_background(a.model, progress=_report_progress, verbose=a.verbose)",
        ),
    ]
    for old, new in replacements:
        if old not in text:
            raise SystemExit(f"PATCH FAILED: anchor not found in {path}")
        text = text.replace(old, new, 1)
    path.write_text(text, encoding="utf-8")
    print(f"{path.name}: progress patch applied")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch-runs-dir.py SRC", file=sys.stderr)
        return 2
    src = pathlib.Path(sys.argv[1]).resolve()
    patch_file(
        src / "generate.py",
        [
            (
                '    session = ROOT / "runs" / time.strftime("%Y%m%d-%H%M%S")',
                '    runs_root = Path(os.environ.get("TRELLIS2MODEL_RUNS_DIR", ROOT / "runs"))\n'
                '    session = runs_root / time.strftime("%Y%m%d-%H%M%S")',
            )
        ],
    )
    patch_file(
        src / "engine.py",
        [
            (
                '        self.session = Path(session) if session else ROOT / "runs" / time.strftime("%Y%m%d-%H%M%S")',
                '        runs_root = Path(os.environ.get("TRELLIS2MODEL_RUNS_DIR", ROOT / "runs"))\n'
                '        self.session = Path(session) if session else runs_root / time.strftime("%Y%m%d-%H%M%S")',
            )
        ],
    )
    patch_file(
        src / "models" / "pixal3d" / "engine.py",
        [
            (
                '        self.session = Path(session) if session else base.ROOT / "runs" / time.strftime("%Y%m%d-%H%M%S")',
                '        runs_root = Path(os.environ.get("TRELLIS2MODEL_RUNS_DIR", base.ROOT / "runs"))\n'
                '        self.session = Path(session) if session else runs_root / time.strftime("%Y%m%d-%H%M%S")',
            )
        ],
    )
    patch_generate_preprocessed(src)
    patch_cli_progress(src)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
