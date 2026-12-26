"""Generate and validate one Python example for every TreeGen object kind.

Run inside the container (or `aigametools py vegetation_kinds.py`). Each kind
from `aigametools.vegetation.kinds()` is generated through the public Python
SDK, checked for a valid GLB, and copied with a manifest into the output
directory (default: validation-results/vegetation-examples).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path

import aigametools


def validate_glb(path: str) -> None:
    with open(path, "rb") as handle:
        head = handle.read(4)
    if head != b"glTF":
        raise RuntimeError(f"not a GLB file: {path}")


def validate_png(path: str) -> None:
    with open(path, "rb") as handle:
        head = handle.read(8)
    if head != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError(f"not a PNG file: {path}")


def save_artifact(artifact, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    download = getattr(artifact, "download", None)
    if callable(download):
        try:
            download(str(destination))
            return
        except Exception:
            pass
    shutil.copy2(str(artifact.path), destination)


def digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def artifact_by_suffix(artifacts, suffixes):
    for artifact in artifacts:
        name = str(getattr(artifact, "name", ""))
        path = str(getattr(artifact, "path", ""))
        if path and any(name.lower().endswith(suffix) for suffix in suffixes):
            return artifact
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", action="append", help="Only generate this kind (repeatable)")
    parser.add_argument(
        "--output-dir",
        default=os.environ.get("AIGAMETOOLS_EXAMPLES_DIR", "validation-results/vegetation-examples"),
    )
    parser.add_argument("--no-snapshot", action="store_true", help="Only export GLB for each kind")
    parser.add_argument("--no-install", action="store_true", help="Skip automatic runtime install")
    args = parser.parse_args()

    if not args.no_install:
        aigametools.deps.ensure("treegen", parts="runtime")

    kinds = aigametools.vegetation.kinds()
    requested = None
    run_ground = not args.kind
    if args.kind:
        requested = [kind.lower() for kind in args.kind]
        run_ground = "ground" in requested
        wanted_kinds = [kind for kind in requested if kind != "ground"]
        missing = [kind for kind in wanted_kinds if kind not in kinds]
        if missing:
            raise SystemExit(f"Unknown kind(s): {', '.join(missing)}")
        kinds = wanted_kinds
    catalog = aigametools.vegetation.catalog()
    by_kind: dict[str, dict] = {}
    for item in catalog:
        kind = str(item.get("kind") or "")
        if kind and kind not in by_kind:
            by_kind[kind] = item

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest.json"
    manifest = {"kinds": {}, "ground": None}
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest.setdefault("kinds", {})
        except Exception:
            pass

    failures: list[str] = []
    exports = ["glb"] if args.no_snapshot else ["glb", "snapshot"]
    options = {"snapshot": {"width": 256, "height": 256}}

    for kind in kinds:
        item = by_kind.get(kind)
        if item is None:
            failures.append(f"{kind}: no catalog item")
            print(f"[{kind}] SKIP: no catalog item")
            continue
        species = str(item["name"])
        print(f"[{kind}] generating {species} ...", flush=True)
        job = aigametools.vegetation.create(
            kind=kind,
            species=species,
            seed=42,
            exports=exports,
            options=options,
            quiet=True,
            raise_on_error=False,
        )
        if job.status != "done":
            failures.append(f"{kind}: {job.status}: {job.error}")
            print(f"[{kind}] FAILED: {job.error}")
            continue
        artifacts = list(getattr(job, "artifacts", []) or [])
        model = artifact_by_suffix(artifacts, (".glb",))
        snapshot = artifact_by_suffix(artifacts, (".png",))
        if model is None:
            failures.append(f"{kind}: no GLB artifact")
            print(f"[{kind}] FAILED: no GLB artifact")
            continue
        kind_dir = out_dir / kind
        kind_dir.mkdir(parents=True, exist_ok=True)
        glb_copy = kind_dir / f"{kind}.glb"
        save_artifact(model, glb_copy)
        validate_glb(str(glb_copy))
        entry = {
            "kind": kind,
            "species": species,
            "job_id": job.id,
            "status": job.status,
            "artifacts": [getattr(a, "name", "") for a in artifacts],
            "glb": str(glb_copy),
            "glb_bytes": glb_copy.stat().st_size,
            "glb_sha256": digest(str(glb_copy)),
        }
        if snapshot is not None:
            png_copy = kind_dir / f"{kind}.png"
            save_artifact(snapshot, png_copy)
            validate_png(str(png_copy))
            entry["snapshot"] = str(png_copy)
            entry["snapshot_bytes"] = png_copy.stat().st_size
        manifest["kinds"][kind] = entry
        print(f"[{kind}] OK {glb_copy} ({glb_copy.stat().st_size} bytes)")

    if run_ground:
        print("[ground] generating scenic grass tile ...", flush=True)
        job = aigametools.vegetation.ground(
            preset="meadow",
            seed=734,
            size=4,
            resolution=256,
            quiet=True,
            raise_on_error=False,
        )
        if job.status != "done":
            failures.append(f"ground: {job.status}: {job.error}")
            print(f"[ground] FAILED: {job.error}")
        else:
            artifacts = list(getattr(job, "artifacts", []) or [])
            ground_dir = out_dir / "ground"
            ground_dir.mkdir(parents=True, exist_ok=True)
            copied = {}
            for artifact in artifacts:
                name = str(getattr(artifact, "name", ""))
                if not name:
                    continue
                dest = ground_dir / name
                try:
                    save_artifact(artifact, dest)
                except Exception:
                    continue
                if name.lower().endswith(".glb"):
                    validate_glb(str(dest))
                elif name.lower().endswith(".png"):
                    validate_png(str(dest))
                copied[name] = {"path": str(dest), "bytes": dest.stat().st_size, "sha256": digest(str(dest))}
            manifest["ground"] = {"job_id": job.id, "status": job.status, "artifacts": copied}
            print(f"[ground] OK {len(copied)} artifacts")

    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"manifest: {manifest_path}")
    if failures:
        print("FAILURES:")
        for failure in failures:
            print(" -", failure)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
