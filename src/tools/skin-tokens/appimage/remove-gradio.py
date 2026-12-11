#!/usr/bin/env python3
"""Remove the Gradio web UI from the SkinTokens source at build time.

The CLI path (`demo.py --input ...`) is kept. Only the module-level Gradio import,
the Gradio temp-dir line and the `--gradio` entry point are removed, plus the
`gradio` requirement. The dead UI functions stay in place (they are never called).
"""

from __future__ import annotations

import argparse
import os
import re


def strip_demo(path: str) -> None:
    with open(path, encoding="utf-8") as handle:
        lines = handle.readlines()
    out: list[str] = []
    skip_import = re.compile(r"^\s*(import\s+gradio|from\s+gradio\b)")
    skip_temp = re.compile(r"^\s*gr\.TEMP_DIR\s*=")
    skip_arg = re.compile(r"^\s*parser\.add_argument\(\s*[\"']--gradio[\"']")
    for line in lines:
        if skip_import.match(line) or skip_temp.match(line) or skip_arg.match(line):
            continue
        out.append(line)
    text = "".join(out)
    text = text.replace(
        "    if args.gradio or not args.input:\n        launch_gradio()\n    else:\n        run_cli(args)\n",
        "    if not args.input:\n        parser.error(\"--input é obrigatório; a UI web foi removida (use aigametools ui)\")\n    run_cli(args)\n",
    )
    if "args.gradio" in text:
        # Fallback for slightly different upstream formatting.
        text = re.sub(
            r"if\s+args\.gradio\s+or\s+not\s+args\.input:\s*\n\s*launch_gradio\(\)\s*\n\s*else:\s*\n\s*run_cli\(args\)",
            "if not args.input:\n        parser.error(\"--input é obrigatório; a UI web foi removida (use aigametools ui)\")\n    run_cli(args)",
            text,
        )
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def strip_requirements(path: str) -> None:
    with open(path, encoding="utf-8") as handle:
        lines = handle.readlines()
    out = [line for line in lines if line.strip().lower() not in {"gradio", "gradio-client", "gradio_client"}]
    with open(path, "w", encoding="utf-8") as handle:
        handle.writelines(out)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("src", help="SkinTokens checkout root")
    args = parser.parse_args()
    demo = os.path.join(args.src, "demo.py")
    requirements = os.path.join(args.src, "requirements.txt")
    if not os.path.isfile(demo):
        raise SystemExit(f"missing demo.py: {demo}")
    strip_demo(demo)
    if os.path.isfile(requirements):
        strip_requirements(requirements)
    print("removed Gradio from SkinTokens source")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
