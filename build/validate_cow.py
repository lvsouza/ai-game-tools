#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""End-to-end 3D production validation on cow.glb.

Treats Cow_LOD0 as a fresh TRELLIS output and walks the production pipeline:
extract -> clean -> retopo -> texture transfer -> rig -> animation -> LODs.
Every stage writes an instructively named GLB plus report, inspect JSON and
shaded/wireframe previews under .build-aigametools/cow-validation/.

Examples:
    python3 build/validate_cow.py                      # everything
    python3 build/validate_cow.py --stages raw,clean,retopo
    python3 build/validate_cow.py --stages rig,anim,lod --force
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "src/lib"
sys.path.insert(0, str(LIB))

from adapters.base import find_python  # noqa: E402
from runtime import ToolRuntime  # noqa: E402

COW = ROOT / "cow.glb"
OUT = ROOT / ".build-aigametools" / "cow-validation"
SCRIPTS = ROOT / "src/tools/mesh-tools/runtime/scripts"
COW_STAGE = ROOT / "build" / "cow_stage.py"
BENCH = ROOT / "build" / "retopo_bench.py"

RAW = "cow_00_raw_from_trellis.glb"
ALT = "cow_alt_00_cleanup_original_rig.glb"
CLEAN = "cow_01_cleaned_preserve_uv.glb"
RETOPO = "cow_02_retopo_quads_3k.glb"
POST = "cow_02b_cumesh_repaired.glb"
TEXTURED = "cow_03_retopo_textured.glb"
TEXTURED_AI = "cow_03b_retopo_textured_trellis.glb"
RIGGED = "cow_04_retopo_textured_rigged.glb"
ANIMATED = "cow_05_rigged_idle_animation.glb"
LOD0 = "cow_06_final_lod0_hero.glb"
LOD1 = "cow_06_final_lod1_desktop.glb"
LOD2 = "cow_06_final_lod2_mobile.glb"
REATTACHED = "cow_07_reattach_animated_to_retopo.glb"

ALL_STAGES = ["raw", "alt", "clean", "retopo", "post", "texture", "texture_ai", "rig", "anim", "lod", "reattach"]


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("0.0.0.0", 0))
        return int(sock.getsockname()[1])


def glb_summary(path: Path) -> dict:
    import struct

    try:
        data = path.read_bytes()
    except OSError:
        return {}
    if len(data) < 20 or data[:4] != b"glTF":
        return {}
    total = struct.unpack_from("<I", data, 8)[0]
    offset, doc = 12, None
    while offset + 8 <= min(len(data), total + 8):
        length, kind = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk = data[offset:offset + length]
        offset += length
        if kind == 0x4E4F534A:
            doc = json.loads(chunk.decode("utf-8").rstrip("\x00 "))
            break
    if not isinstance(doc, dict):
        return {}
    materials = doc.get("materials") or []
    return {
        "meshes": len(doc.get("meshes") or []),
        "materials": len(materials),
        "images": len(doc.get("images") or []),
        "skins": len(doc.get("skins") or []),
        "animations": len(doc.get("animations") or []),
        "has_normal_texture": any(bool(m.get("normalTexture")) for m in materials),
    }


class Pipeline:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.out = Path(args.out).resolve()
        self.glb_dir = self.out / "glb"
        self.reports = self.out / "reports"
        self.previews = self.out / "previews"
        self.logs = self.out / "logs"
        self.jobs = self.out / "jobs"
        for folder in (self.glb_dir, self.reports, self.previews, self.logs, self.jobs):
            folder.mkdir(parents=True, exist_ok=True)
        self.data = Path(
            args.data_dir or os.environ.get("AIGAMETOOLS_DATA_DIR") or Path.home() / ".aigametools/state"
        ).expanduser()
        self.runtime = ToolRuntime(
            data_dir=str(self.data),
            tools_dir=str(self.data / "tools"),
            runtimes_dir=str(self.data / "runtimes"),
            home_dir=str(ROOT),
        )
        self.blender = (
            Path(self.runtime.payload("meshtools")) / "blender" / "blender"
        )
        if args.blender:
            self.blender = Path(args.blender)
        if not self.blender.is_file():
            raise SystemExit(f"Blender not found: {self.blender}")
        self.entries: list[dict] = []
        self.gates: list[dict] = []

    # ------------------------------------------------------------------ utils
    def glb(self, name: str) -> Path:
        return self.glb_dir / name

    def run(self, label: str, cmd: list[str], *, env: dict | None = None, cwd: Path | None = None, timeout: int | None = None) -> str:
        self.logs.mkdir(parents=True, exist_ok=True)
        log_path = self.logs / f"{label}.log"
        started = time.time()
        printable = " ".join(str(part) for part in cmd)
        with log_path.open("w", encoding="utf-8") as log:
            log.write(f"$ {printable}\n\n")
            log.flush()
            proc = subprocess.run(
                cmd,
                env=env,
                cwd=str(cwd) if cwd else None,
                timeout=timeout,
                capture_output=True,
                text=True,
            )
            log.write(proc.stdout or "")
            log.write(proc.stderr or "")
        elapsed = round(time.time() - started, 1)
        if proc.returncode != 0:
            tail = ((proc.stderr or "") + (proc.stdout or ""))[-1200:]
            raise RuntimeError(f"{label} failed ({proc.returncode}) after {elapsed}s: {tail}")
        print(f"  {label}: ok ({elapsed}s)")
        return proc.stdout or ""

    def blender_script(self, script: Path, *args: object, label: str, timeout: int = 1800) -> str:
        env = self.runtime.env_for("meshtools")
        cmd = [
            str(self.blender),
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(script),
            "--",
            *[str(arg) for arg in args],
        ]
        return self.run(label, cmd, env=env, timeout=timeout)

    def trellis(self, *args: object, label: str, timeout: int = 3600) -> str:
        env = self.runtime.env_for("trellis2model")
        payload = Path(self.runtime.payload("trellis2model"))
        python, site = self.resolve_python(payload)
        if site:
            env["PYTHONPATH"] = site + os.pathsep + env.get("PYTHONPATH", "")
        cmd = [python, "-m", "stages.cli", *[str(arg) for arg in args]]
        return self.run(label, cmd, env=env, cwd=payload / "src", timeout=timeout)

    def resolve_python(self, payload: Path) -> tuple[str, str]:
        """Runtime python, remapping the container venv when running on the host."""
        python = Path(find_python(str(payload)))
        if python.exists():
            return str(python), ""
        cfg = payload / "python" / "pyvenv.cfg"
        home = ""
        if cfg.is_file():
            for line in cfg.read_text().splitlines():
                if line.strip().startswith("home"):
                    home = line.split("=", 1)[1].strip()
        if home.startswith("/data/state"):
            home = str(self.data) + home[len("/data/state"):]
        def python_in(root: Path) -> Path | None:
            return next(
                (path for path in sorted((root / "bin").glob("python3*")) if path.is_file()),
                None,
            )

        home_dir = Path(home)
        if home_dir.name == "bin":
            home_dir = home_dir.parent
        base = python_in(home_dir)
        if base is None:
            # The venv records an unversioned name (cpython-3.11); the cache
            # may store the patch release (cpython-3.11.18).
            parts = home_dir.name.split("-")
            if len(parts) >= 2:
                for sibling in sorted(home_dir.parent.glob(f"{parts[0]}-{parts[1]}*")):
                    if sibling.is_dir() and (found := python_in(sibling)):
                        base = found
                        break
        if base is None:
            raise RuntimeError(f"python not found for {payload} (looked in {home})")
        site = next(iter(sorted((payload / "python" / "lib").glob("python3*/site-packages"))), None)
        return str(base), str(site) if site else ""

    def rig(self, source: Path, target: Path, label: str) -> str:
        env = self.runtime.env_for("skintokensrig")
        payload = Path(self.runtime.payload("skintokensrig"))
        python, site = self.resolve_python(payload)
        if site:
            env["PYTHONPATH"] = site + os.pathsep + env.get("PYTHONPATH", "")
        env.update(
            {
                "RIG_DEVICE": "auto",
                "RIG_AUTO_CPU_FALLBACK": "1",
                "SKINTOKENS_BPY_PORT": str(free_port()),
            }
        )
        cmd = [
            python,
            str(payload / "src" / "demo.py"),
            "--input",
            str(source),
            "--output",
            str(target),
            "--use_transfer",
            "--top_k",
            "5",
            "--top_p",
            "0.95",
            "--temperature",
            "1.0",
            "--repetition_penalty",
            "2.0",
            "--num_beams",
            "10",
        ]
        return self.run(label, cmd, env=env, cwd=self.rig_cwd(), timeout=self.args.gpu_timeout)

    def rig_cwd(self) -> Path:
        """Workdir with both the app package and the checkpoints visible."""
        payload = Path(self.runtime.payload("skintokensrig"))
        data_src = self.data / "tools" / "skintokensrig" / "src"
        if not data_src.is_dir():
            return payload / "src"
        cwd = self.jobs / "rig-cwd"
        shutil.rmtree(cwd, ignore_errors=True)
        cwd.mkdir(parents=True, exist_ok=True)
        runtime_src = payload / "src"
        for entry in runtime_src.iterdir():
            if entry.name in (".git", "__pycache__"):
                continue
            target = entry
            if entry.name in ("experiments", "models") and (data_src / entry.name).is_dir():
                target = data_src / entry.name
            (cwd / entry.name).symlink_to(target, target_is_directory=entry.is_dir())
        return cwd

    # ------------------------------------------------------------- validation
    def inspect(self, path: Path, label: str) -> dict:
        report = self.reports / f"inspect_{label}.json"
        self.blender_script(SCRIPTS / "inspect.py", path, "-o", report, label=f"inspect-{label}", timeout=600)
        return json.loads(report.read_text()) if report.is_file() else {}

    def preview(self, path: Path, label: str) -> None:
        self.blender_script(
            BENCH, "preview", path, self.previews / f"{label}_shaded.png", label=f"preview-{label}-shaded", timeout=600
        )
        self.blender_script(
            BENCH,
            "preview",
            path,
            self.previews / f"{label}_wire.png",
            "--wire",
            label=f"preview-{label}-wire",
            timeout=600,
        )

    def record(self, stage: str, name: str, path: Path, status: str = "done", note: str = "") -> None:
        entry: dict = {"stage": stage, "file": name, "status": status, "note": note}
        if path.is_file():
            entry["glb"] = glb_summary(path)
        self.entries.append(entry)
        if path.is_file() and stage not in ("inspect",):
            try:
                self.inspect(path, Path(name).stem)
                self.preview(path, Path(name).stem)
            except Exception as exc:  # previews/reports must not hide the artifact
                entry["note"] = (note + f" inspect/preview failed: {exc}").strip()

    def gate(self, name: str, ok: bool | None, detail: str) -> None:
        self.gates.append({"gate": name, "result": "PASS" if ok else "FAIL" if ok is False else "SKIP", "detail": detail})

    def wants(self, stage: str) -> bool:
        return stage in self.args.stages

    def fail(self, stage: str, name: str, error: Exception) -> None:
        self.entries.append({"stage": stage, "file": name, "status": "error", "note": str(error)[:600]})
        print(f"  {stage}: ERROR {error}")

    def reuse(self, stage: str, name: str) -> bool:
        path = self.glb(name)
        if path.is_file() and not self.args.force:
            print(f"  {stage}: reusing {name}")
            self.record(stage, name, path, status="reused")
            return True
        return False

    # ----------------------------------------------------------------- stages
    def stage_raw(self) -> None:
        if not self.wants("raw") or self.reuse("raw", RAW):
            return
        try:
            raw = self.glb(RAW)
            self.blender_script(COW_STAGE, "extract", self.args.cow, raw, "--object", "Cow_LOD0", label="raw-extract")
            self.blender_script(
                COW_STAGE, "render-textured", raw, self.out / "ref" / "cow_reference_front.png", label="raw-reference"
            )
            self.record("raw", RAW, raw)
            report_path = self.reports / f"inspect_{Path(RAW).stem}.json"
            if report_path.is_file():
                data = json.loads(report_path.read_text())
                raw_stats, stats = data["raw"]["stats"], data["stats"]
                self.gate(
                    "inspect weld separates glTF seams",
                    stats.get("components", 999) <= 5
                    and raw_stats.get("components", 0) > stats.get("components", 0),
                    f"components {raw_stats.get('components')} -> {stats.get('components')}; "
                    f"boundary {raw_stats.get('boundary_edges')} -> {stats.get('boundary_edges')}",
                )
        except Exception as exc:
            self.fail("raw", RAW, exc)

    def stage_alt(self) -> None:
        if not self.wants("alt") or self.reuse("alt", ALT):
            return
        try:
            job = self.jobs / "alt"
            job.mkdir(parents=True, exist_ok=True)
            self.blender_script(
                SCRIPTS / "cleanup.py",
                self.args.cow,
                "--job",
                job,
                "--objects",
                "Cow_LOD0,Cow_LOD1",
                "--skip-objects",
                "Cow_LOD2,Icosphere",
                "--max-hole-sides",
                "64",
                label="alt-cleanup",
            )
            produced = sorted(job.glob("*_clean.glb"), key=lambda p: p.stat().st_mtime)[-1]
            ALT_path = self.glb(ALT)
            shutil.copy2(produced, ALT_path)
            report = produced.with_suffix(".report.json")
            if report.is_file():
                shutil.copy2(report, self.reports / f"{Path(ALT).stem}.report.json")
                data = json.loads(report.read_text())
                self.gate(
                    "alt keeps rig/UV/animation",
                    bool(data.get("rig_after")) and data["after"].get("animations", 0) >= 1 and data["after"].get("materials", 0) >= 1,
                    f"rig={data.get('rig_after')} anims={data['after'].get('animations')} mats={data['after'].get('materials')}",
                )
                self.gate(
                    "alt closes boundary edges",
                    data["after"].get("boundary_edges", 0) < data["before"].get("boundary_edges", 0),
                    f"{data['before'].get('boundary_edges')} -> {data['after'].get('boundary_edges')}",
                )
            self.record("alt", ALT, ALT_path)
        except Exception as exc:
            self.fail("alt", ALT, exc)

    def stage_clean(self) -> None:
        if not self.wants("clean") or self.reuse("clean", CLEAN):
            return
        try:
            job = self.jobs / "clean"
            job.mkdir(parents=True, exist_ok=True)
            self.blender_script(
                SCRIPTS / "cleanup.py",
                self.glb(RAW),
                "--job",
                job,
                "--max-hole-sides",
                "64",
                label="clean",
            )
            produced = sorted(job.glob("*_clean.glb"), key=lambda p: p.stat().st_mtime)[-1]
            CLEAN_path = self.glb(CLEAN)
            shutil.copy2(produced, CLEAN_path)
            report = produced.with_suffix(".report.json")
            if report.is_file():
                shutil.copy2(report, self.reports / f"{Path(CLEAN).stem}.report.json")
            self.record("clean", CLEAN, CLEAN_path)
        except Exception as exc:
            self.fail("clean", CLEAN, exc)

    def stage_retopo(self) -> None:
        if not self.wants("retopo") or self.reuse("retopo", RETOPO):
            return
        try:
            out = self.glb(RETOPO)
            self.blender_script(
                SCRIPTS / "retopo.py",
                self.glb(CLEAN),
                "-o",
                out,
                "--target-faces",
                str(self.args.target_faces),
                "--quadriflow-timeout",
                str(self.args.quadriflow_timeout),
                label="retopo",
                timeout=1800,
            )
            report = out.with_suffix(".report.json")
            if report.is_file():
                shutil.copy2(report, self.reports / f"{Path(RETOPO).stem}.report.json")
                data = json.loads(report.read_text())
                self.gate(
                    "retopo is quad and watertight",
                    data.get("quads_ratio", 0) >= 0.99 and data["after"].get("watertight") is True,
                    f"quads={data.get('quads_ratio')} watertight={data['after'].get('watertight')} faces={data['after'].get('faces')}",
                )
                error = data.get("error") or {}
                self.gate(
                    "retopo shape error",
                    (error.get("mean") or 1.0) < 0.02,
                    f"mean={error.get('mean')} max={error.get('max')}",
                )
            self.record("retopo", RETOPO, out)
            obj_path = out.with_suffix(".obj")
            if obj_path.is_file():
                faces = quads = 0
                for line in obj_path.read_text(errors="ignore").splitlines():
                    if line.startswith("f "):
                        faces += 1
                        quads += len(line.split()) == 5
                self.gate(
                    "quad OBJ export",
                    faces > 0 and quads == faces,
                    f"{quads}/{faces} quads",
                )
            extras = [out.with_suffix(ext).is_file() for ext in (".obj", ".fbx", ".blend")]
            self.gate("quad FBX/BLEND exports", all(extras), f"obj/fbx/blend={extras}")
        except Exception as exc:
            self.fail("retopo", RETOPO, exc)

    def stage_post(self) -> None:
        if not self.wants("post") or self.reuse("post", POST):
            return
        try:
            out = self.glb(POST)
            cmd = [
                self.args.cli,
                "mesh",
                "postprocess",
                str(self.glb(RAW)),
                "-o",
                str(out),
                "--repair",
                "--fill-holes",
                "0.03",
                "--simplify",
                str(self.args.post_simplify),
                "--unwrap",
                *(["--force"] if self.args.force else []),
            ]
            stdout = self.run("postprocess", cmd, timeout=1800)
            self.record("post", POST, out)
            report_paths = [
                line.split("result: ", 1)[1].strip()
                for line in stdout.splitlines()
                if line.startswith("result: ") and line.strip().endswith(".report.json")
            ]
            if report_paths:
                data = json.loads(Path(report_paths[-1]).read_text())
                before, after = data.get("before") or {}, data.get("after") or {}
                shutil.copy2(report_paths[-1], self.reports / f"{Path(POST).stem}.postprocess.json")
                self.gate(
                    "CuMesh repair removes non-manifold edges",
                    after.get("non_manifold_edges") == 0
                    and after.get("components", 999) <= before.get("components", 0),
                    f"non-manifold {before.get('non_manifold_edges')} -> {after.get('non_manifold_edges')}; "
                    f"components {before.get('components')} -> {after.get('components')}; "
                    f"boundary {before.get('boundary_edges')} -> {after.get('boundary_edges')}",
                )
        except Exception as exc:
            self.fail("post", POST, exc)

    def stage_texture(self) -> None:
        if not self.wants("texture") or self.reuse("texture", TEXTURED):
            return
        try:
            out = self.glb(TEXTURED)
            self.blender_script(
                COW_STAGE,
                "texture-transfer",
                self.glb(RAW),
                self.glb(RETOPO),
                out,
                "--resolution",
                str(self.args.texture_size),
                label="texture-transfer",
                timeout=3600,
            )
            summary = glb_summary(out)
            self.gate(
                "textured retopo has PBR maps",
                summary.get("images", 0) >= 1 and summary.get("materials", 0) >= 1,
                f"images={summary.get('images')} materials={summary.get('materials')} normal={summary.get('has_normal_texture')}",
            )
            self.record("texture", TEXTURED, out)
        except Exception as exc:
            self.fail("texture", TEXTURED, exc)

    def stage_texture_ai(self) -> None:
        if not self.wants("texture_ai") or self.reuse("texture_ai", TEXTURED_AI):
            return
        try:
            reference = self.out / "ref" / "cow_reference_front.png"
            stdout = self.run(
                "texture-ai-background",
                [
                    self.args.cli,
                    "model3d",
                    "background",
                    str(reference),
                    "-o",
                    str(self.out / "ref" / "cow_reference_cutout.png"),
                    "--force",
                    "--json",
                ],
                timeout=3600,
            )
            start, end = stdout.find("{"), stdout.rfind("}")
            background = json.loads(stdout[start:end + 1])
            job_id = background.get("id")
            if not job_id:
                raise RuntimeError("background job id not found")
            inspect_path = self.reports / f"inspect_{Path(RETOPO).stem}.json"
            faces = 200000
            if inspect_path.is_file():
                faces = json.loads(inspect_path.read_text())["stats"].get("faces") or faces
            out = self.glb(TEXTURED_AI)
            self.run(
                "texture-ai",
                [
                    self.args.cli,
                    "model3d",
                    "texture",
                    "--texture-mode",
                    "mesh",
                    "--mesh",
                    str(self.glb(RETOPO)),
                    "--reference-job",
                    job_id,
                    "--faces",
                    str(faces),
                    "--texture-size",
                    "2048",
                    "--advanced",
                    "--opt resolution=1024 --opt remesh=false",
                    "-o",
                    str(out),
                    "--force",
                ],
                timeout=3600,
            )
            summary = glb_summary(out)
            self.gate(
                "TRELLIS texture-mesh produces PBR maps",
                summary.get("images", 0) >= 1 and summary.get("materials", 0) >= 1,
                f"images={summary.get('images')} materials={summary.get('materials')} "
                f"normal={summary.get('has_normal_texture')} faces={faces}",
            )
            self.record("texture_ai", TEXTURED_AI, out)
        except Exception as exc:
            self.fail("texture_ai", TEXTURED_AI, exc)

    def stage_rig(self) -> None:
        if not self.wants("rig") or self.reuse("rig", RIGGED):
            return
        try:
            out = self.glb(RIGGED)
            self.rig(self.glb(TEXTURED), out, "rig")
            summary = glb_summary(out)
            self.gate("rig has skin", summary.get("skins", 0) >= 1, f"skins={summary.get('skins')}")
            self.record("rig", RIGGED, out)
        except Exception as exc:
            self.fail("rig", RIGGED, exc)

    def stage_anim(self) -> None:
        if not self.wants("anim") or self.reuse("anim", ANIMATED):
            return
        try:
            out = self.glb(ANIMATED)
            self.blender_script(
                SCRIPTS / "animation.py",
                "create",
                self.glb(RIGGED),
                "--source",
                self.args.cow,
                "--clips",
                self.args.clips,
                "--map",
                "auto",
                "-o",
                out,
                label="anim",
                timeout=1800,
            )
            summary = glb_summary(out)
            self.gate("animation retargeted", summary.get("animations", 0) >= 1, f"animations={summary.get('animations')}")
            self.record("anim", ANIMATED, out)
            self.blender_script(
                COW_STAGE,
                "render-animation",
                out,
                self.previews / "anim_new",
                label="anim-render-new",
                timeout=1800,
            )
            self.blender_script(
                COW_STAGE,
                "render-animation",
                out,
                self.previews / "anim_new_bones",
                "--bones",
                label="anim-render-new-bones",
                timeout=1800,
            )
            if Path(self.args.cow).is_file():
                self.blender_script(
                    COW_STAGE,
                    "render-animation",
                    self.args.cow,
                    self.previews / "anim_source_cow",
                    "--object",
                    "Cow_LOD0",
                    label="anim-render-source",
                    timeout=1800,
                )
                review = subprocess.run(
                    [
                        sys.executable,
                        str(ROOT / "build" / "review_animation.py"),
                        "--source",
                        str(self.previews / "anim_source_cow"),
                        "--target",
                        str(self.previews / "anim_new_bones"),
                        "--iou-target",
                        str(self.previews / "anim_new"),
                        "--out",
                        str(self.out / "review"),
                    ],
                    capture_output=True,
                    text=True,
                )
                if review.returncode == 0:
                    metrics = json.loads((self.out / "review" / "silhouette.json").read_text())
                    aligned = [item["aligned"] for item in metrics.values()]
                    mean = sum(aligned) / len(aligned) if aligned else 0.0
                    self.gate(
                        "animation visual similarity",
                        mean >= 0.7,
                        f"aligned silhouette IoU mean {mean:.3f} (below 0.7 = keep experimental)",
                    )
                else:
                    self.gate("animation visual similarity", None, review.stderr[-300:])
            rig_report = self.reports / f"inspect_{Path(RIGGED).stem}.json"
            if rig_report.is_file():
                rig = json.loads(rig_report.read_text()).get("rig_stats") or {}
                total = (rig.get("weighted_vertices") or 0) + (rig.get("unweighted_vertices") or 0)
                unweighted = rig.get("unweighted_vertices") or 0
                self.gate(
                    "rig weights cover the mesh",
                    total > 0
                    and unweighted <= max(1, int(total * 0.01))
                    and (rig.get("max_influences") or 0) <= 8,
                    f"unweighted={unweighted}/{total} max_influences={rig.get('max_influences')} bones={rig.get('weighted_bones')}",
                )
        except Exception as exc:
            self.fail("anim", ANIMATED, exc)

    def stage_lod(self) -> None:
        if not self.wants("lod"):
            return
        if all(self.glb(name).is_file() for name in (LOD0, LOD1, LOD2)) and not self.args.force:
            for name in (LOD0, LOD1, LOD2):
                self.record("lod", name, self.glb(name), status="reused")
            return
        try:
            job = self.jobs / "lod"
            job.mkdir(parents=True, exist_ok=True)
            self.blender_script(
                SCRIPTS / "lod.py",
                self.glb(ANIMATED),
                "--job",
                job,
                "--levels",
                "3",
                "--preset",
                "desktop",
                "--bake-normals",
                label="lod",
                timeout=3600,
            )
            manifest_path = job / "lods.json"
            manifest = json.loads(manifest_path.read_text())
            names = (LOD0, LOD1, LOD2)
            for level, name in zip(manifest["levels"], names):
                source = job / level["file"]
                shutil.copy2(source, self.glb(name))
                summary = glb_summary(self.glb(name))
                if level["index"] > 0:
                    self.gate(
                        f"{name} normal map",
                        summary.get("has_normal_texture") is True,
                        f"normal={summary.get('has_normal_texture')}",
                    )
            shutil.copy2(manifest_path, self.reports / "cow_06_lods.json")
            for name in names:
                self.record("lod", name, self.glb(name))
        except Exception as exc:
            self.fail("lod", LOD0, exc)

    # ----------------------------------------------------------------- output
    def stage_reattach(self) -> None:
        if not self.wants("reattach") or self.reuse("reattach", REATTACHED):
            return
        try:
            job = self.jobs / "reattach"
            job.mkdir(parents=True, exist_ok=True)
            self.blender_script(
                SCRIPTS / "transfer.py",
                self.glb(ANIMATED),
                self.glb(RETOPO),
                "--job",
                job,
                "--weights",
                "--texture",
                "--animation",
                "--resolution",
                str(self.args.texture_size),
                label="reattach",
                timeout=3600,
            )
            produced = sorted(job.glob("*_reattach.glb"), key=lambda p: p.stat().st_mtime)[-1]
            out = self.glb(REATTACHED)
            shutil.copy2(produced, out)
            report = produced.with_suffix(".report.json")
            if report.is_file():
                shutil.copy2(report, self.reports / f"{Path(REATTACHED).stem}.reattach.json")
                data = json.loads(report.read_text())
                for warning in data.get("warnings") or []:
                    self.gate(f"reattach warning: {warning}", None, warning)
            summary = glb_summary(out)
            self.gate(
                "reattach keeps skin, animation and texture",
                summary.get("skins", 0) >= 1
                and summary.get("animations", 0) >= 1
                and summary.get("images", 0) >= 1,
                f"skins={summary.get('skins')} animations={summary.get('animations')} "
                f"images={summary.get('images')} materials={summary.get('materials')}",
            )
            self.record("reattach", REATTACHED, out)
        except Exception as exc:
            self.fail("reattach", REATTACHED, exc)

    def manifest(self) -> None:
        lines = [
            "# Cow 3D production validation",
            "",
            f"Input: `{Path(self.args.cow).name}` - `Cow_LOD0` treated as a fresh TRELLIS output.",
            "",
            "| Stage | File | Status | Notes |",
            "|---|---|---|---|",
        ]
        for entry in self.entries:
            lines.append(
                f"| {entry['stage']} | `{entry['file']}` | {entry['status']} | {entry.get('note', '')} |"
            )
        lines += [
            "",
            "Pipeline: raw -> clean -> retopo (QuadriFlow) -> texture transfer (bake) -> rig -> animation -> LODs.",
            "",
            "- `cow_00_raw_from_trellis.glb`: Cow_LOD0 extracted, texture kept, rig/LODs/helpers removed.",
            "- `cow_alt_00_cleanup_original_rig.glb`: control; cleanup of the original rigged asset (LOD0+LOD1 only).",
            "- `cow_01_cleaned_preserve_uv.glb`: repair without retopology (UV/texture kept).",
            "- `cow_02_retopo_quads_3k.glb`: QuadriFlow, 3000 quad target, projected and unwrapped.",
            "- `cow_02b_cumesh_repaired.glb`: CuMesh repair of the raw mesh (non-manifold, holes, simplify, unwrap).",
            "- `cow_03_retopo_textured.glb`: original texture + normal baked from the raw mesh onto the new topology.",
            "- `cow_04_retopo_textured_rigged.glb`: SkinTokens rig on the textured retopo.",
            "- `cow_05_rigged_idle_animation.glb`: `Cow|Idle` retargeted onto the new rig.",
            "- `cow_06_final_lod{0,1,2}_*.glb`: LOD chain with normal maps.",
            "",
            "Reports: `reports/`. Previews: `previews/` (shaded and wireframe). Logs: `logs/`.",
        ]
        (self.out / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

        gate_lines = ["# Validation gates", "", "| Gate | Result | Detail |", "|---|---|---|"]
        for gate in self.gates:
            gate_lines.append(f"| {gate['gate']} | {gate['result']} | {gate['detail']} |")
        (self.out / "GATES.md").write_text("\n".join(gate_lines) + "\n", encoding="utf-8")

    def run_all(self) -> int:
        steps = [
            ("raw", self.stage_raw),
            ("alt", self.stage_alt),
            ("clean", self.stage_clean),
            ("retopo", self.stage_retopo),
            ("post", self.stage_post),
            ("texture", self.stage_texture),
            ("texture_ai", self.stage_texture_ai),
            ("rig", self.stage_rig),
            ("anim", self.stage_anim),
            ("lod", self.stage_lod),
            ("reattach", self.stage_reattach),
        ]
        for name, step in steps:
            if not self.wants(name):
                continue
            print(f"[{name}]")
            step()
        self.manifest()
        errors = [entry for entry in self.entries if entry["status"] == "error"]
        print(f"\nartifacts: {self.out}")
        if errors:
            print(f"{len(errors)} stage(s) failed; see MANIFEST.md")
            return 1
        return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cow", default=str(COW))
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--data-dir", help="aigametools state dir (default: ~/.aigametools/state)")
    ap.add_argument("--blender")
    ap.add_argument("--stages", default="all", help="comma list: raw,alt,clean,retopo,texture,rig,anim,lod")
    ap.add_argument("--target-faces", type=int, default=3000)
    ap.add_argument("--cli", default="aigametools", help="CLI used for container-side stages")
    ap.add_argument("--post-simplify", type=int, default=5000)
    ap.add_argument("--texture-size", type=int, default=2048)
    ap.add_argument("--quadriflow-timeout", type=int, default=120)
    ap.add_argument("--gpu-timeout", type=int, default=3600)
    ap.add_argument("--clips", default="all")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    if args.stages == "all":
        args.stages = ALL_STAGES
    else:
        args.stages = [name.strip() for name in args.stages.split(",") if name.strip()]
        unknown = set(args.stages) - set(ALL_STAGES)
        if unknown:
            ap.error(f"unknown stages: {sorted(unknown)}")
    args.cow = str(Path(args.cow).resolve())
    if not Path(args.cow).is_file() and {"raw", "alt", "anim"} & set(args.stages):
        ap.error(f"cow not found: {args.cow} (needed by raw/alt/anim)")
    return Pipeline(args).run_all()


if __name__ == "__main__":
    sys.exit(main())
