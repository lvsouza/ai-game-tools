#!/usr/bin/env python3
"""Unit tests for the native tool adapters (no GPU, no weights)."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

UI_DIR = os.path.dirname(os.path.abspath(__file__))
LIB_DIR = os.path.abspath(os.path.join(UI_DIR, "..", "lib"))
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)

from adapters import native_adapter_for  # noqa: E402
from adapters.base import AdapterContext, field_args  # noqa: E402
from ardy_variation import build_cli_variation, parse_animation_specs  # noqa: E402
from runtime import ToolRuntime  # noqa: E402
from trellis_profiles import detect_capacity, resolve_work_profile  # noqa: E402

with open(os.path.join(LIB_DIR, "tools.json"), encoding="utf-8") as _handle:
    TOOLS = json.load(_handle)["tools"]


def touch_executable(path: str, body: str = "#!/bin/sh\nexit 0\n") -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    os.chmod(path, 0o755)


def touch(path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(b"")


class AdapterTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.base = tempfile.mkdtemp(prefix="aigametools-adapters-")
        self.state = os.path.join(self.base, "state")
        self.runtimes = os.path.join(self.state, "runtimes")
        self.home = os.path.join(self.base, "home")
        os.makedirs(self.home, exist_ok=True)
        self.runtime = ToolRuntime(
            data_dir=self.state,
            tools_dir=os.path.join(self.home, "tools"),
            runtimes_dir=self.runtimes,
            home_dir=self.home,
            bundle=self.home,
            python=sys.executable,
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.base, ignore_errors=True)

    def context(self, tool_id: str, values: dict, output: str | None = None) -> AdapterContext:
        tool_cfg = TOOLS[tool_id]
        job_dir = os.path.join(self.base, "job")
        os.makedirs(job_dir, exist_ok=True)
        ext = (tool_cfg.get("output") or {}).get("ext") or "bin"
        return AdapterContext(
            runtime=self.runtime,
            tool_cfg=tool_cfg,
            values=values,
            advanced="",
            job_dir=job_dir,
            output=output or os.path.join(job_dir, f"output.{ext}"),
        )

    def run_adapter(self, runtime_tool: str, tool_id: str, values: dict, spec_args=None, args=None):
        adapter = native_adapter_for(runtime_tool)
        self.assertIsNotNone(adapter)
        self.last_context = self.context(tool_id, values)
        return adapter.commands_for_step(
            self.last_context,
            {"tool": runtime_tool, "args": spec_args or ["generate"]},
            {},
            list(args or []),
        )

    def test_every_runtime_tool_has_an_adapter(self) -> None:
        for tool in (
            "pipertts", "mosssfx", "acestepmusic", "skintokensrig",
            "trellis2model", "birefnet", "fluximage", "meshtools", "ardy", "treegen",
            "character",
        ):
            self.assertIsNotNone(native_adapter_for(tool), tool)

    def test_ardy_generate_and_retarget(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy", "animation.ardy", {"target": "/tmp/hero.glb", "prompt": "A person waves."}
        )
        self.assertEqual(len(commands), 2)
        generate, retarget = commands
        self.assertTrue(generate.argv[1].endswith("ardy_generate.py"))
        self.assertEqual(generate.argv[generate.argv.index("--prompt") + 1], "A person waves.")
        self.assertTrue(generate.argv[generate.argv.index("--output") + 1].endswith("motion.npz"))
        self.assertEqual(generate.cwd, os.path.join(ardy_payload, "src"))
        self.assertIn("ardy_motion.py", " ".join(retarget.argv))
        self.assertEqual(retarget.argv[retarget.argv.index("--target") + 1], "/tmp/hero.glb")
        self.assertTrue(retarget.argv[retarget.argv.index("--output") + 1].endswith("output.glb"))

    def test_ardy_low_vram_flags(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {
                "target": "/tmp/hero.glb",
                "prompt": "A person waves.",
                "text_encoder": "nf4",
                "offload": True,
                "auto_cpu_fallback": False,
            },
        )
        argv = commands[0].argv
        self.assertEqual(argv[argv.index("--text-encoder") + 1], "nf4")
        self.assertIn("--offload", argv)
        self.assertIn("--no-auto-cpu-fallback", argv)

    def test_ardy_loop_flag(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {"target": "/tmp/hero.glb", "prompt": "A person walks.", "loop": True},
        )
        self.assertIn("--loop", commands[-1].argv)

    def test_ardy_in_place_and_ground_flags(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {
                "target": "/tmp/hero.glb",
                "prompt": "A person walks.",
                "in_place": True,
                "align_ground": True,
            },
        )
        retarget = commands[-1]
        self.assertIn("--in-place", retarget.argv)
        self.assertIn("--align-ground", retarget.argv)

    def test_ardy_cli_animation_in_place_manifest(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {
                "target": "/tmp/hero.glb",
                "animation": ["Walk=A person walks."],
                "duration": 2,
                "model": "soma",
                "in_place": True,
            },
        )
        generate = commands[0]
        manifest_path = generate.argv[generate.argv.index("--variation") + 1]
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertTrue(manifest["animations"][0]["inPlace"])

    def test_ardy_prompt_duration_limit_is_configurable(self) -> None:
        with self.assertRaises(ValueError):
            parse_animation_specs(["Walk=A person walks.@11"], 5.0, 30)
        animations = parse_animation_specs(
            ["Walk=A person walks.@30"], 5.0, 30, max_seconds=30
        )
        self.assertEqual(animations[0]["frames"], 900)
        self.assertEqual(animations[0]["prompts"][0]["endFrame"], 900)

    def test_ardy_editor_manifest_max_prompt_seconds(self) -> None:
        manifest_path = os.path.join(self.base, "editor-long.json")
        with open(manifest_path, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "version": 2,
                    "maxPromptSeconds": 30,
                    "animations": [
                        {
                            "id": "anim-1",
                            "name": "Long walk",
                            "fps": 30,
                            "frames": 900,
                            "prompts": [
                                {
                                    "startFrame": 0,
                                    "endFrame": 900,
                                    "text": "A person walks slowly.",
                                }
                            ],
                            "markers": [],
                        }
                    ],
                },
                handle,
            )
        folder = os.path.join(self.base, "variation-long")
        result = build_cli_variation(
            {"model": "soma", "editor_manifest": manifest_path}, folder
        )
        self.assertIsNotNone(result)
        assert result is not None
        values, manifest = result
        self.assertTrue(values["variation"].endswith("cli-variation.json"))
        self.assertEqual(manifest["maxPromptSeconds"], 30)
        self.assertEqual(manifest["animations"][0]["frames"], 900)

    def test_ardy_cli_animation_max_prompt_seconds_manifest(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {
                "target": "/tmp/hero.glb",
                "animation": ["Long=A person walks slowly.@30"],
                "max_prompt_seconds": 30,
                "model": "soma",
            },
        )
        generate, _retarget = commands
        self.assertIn("--max-prompt-seconds", generate.argv)
        self.assertEqual(
            generate.argv[generate.argv.index("--max-prompt-seconds") + 1], "30"
        )
        manifest_path = generate.argv[generate.argv.index("--variation") + 1]
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(manifest["maxPromptSeconds"], 30)
        self.assertEqual(manifest["animations"][0]["frames"], 900)

    def test_ardy_timeline_only_runs_blender(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {"target": "/tmp/hero.glb", "timeline": "/tmp/timeline.json"},
        )
        self.assertEqual(len(commands), 1)
        self.assertIn("ardy_motion.py", " ".join(commands[0].argv))
        self.assertIn("--timeline", commands[0].argv)

    def test_ardy_batch_generates_once_and_retargets_drafts(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {
                "target": "/tmp/hero.glb",
                "batch": "/tmp/ardy-batch.json",
                "model": "soma",
                "profile": "low-vram",
            },
        )
        self.assertEqual(len(commands), 2)
        generate, retarget = commands
        self.assertEqual(generate.argv[generate.argv.index("--batch") + 1], "/tmp/ardy-batch.json")
        self.assertTrue(generate.argv[generate.argv.index("--output-dir") + 1].endswith("clips"))
        self.assertEqual(retarget.argv[retarget.argv.index("--batch") + 1], os.path.join(self.last_context.job_dir, "clips", "manifest.json"))
        self.assertTrue(retarget.argv[retarget.argv.index("--output") + 1].endswith(os.path.join("drafts", "preview.glb")))

    def test_ardy_variation_generate_and_export(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        manifest = os.path.join(self.base, "variation.json")
        with open(manifest, "w", encoding="utf-8") as handle:
            json.dump({"kind": "generate", "animationId": "a1", "animations": [], "requested": ["a1"]}, handle)
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {"target": "/tmp/hero.glb", "variation": manifest, "model": "soma"},
        )
        self.assertEqual(len(commands), 2)
        generate, retarget = commands
        self.assertEqual(generate.argv[generate.argv.index("--variation") + 1], manifest)
        self.assertIn("--batch", retarget.argv)
        self.assertTrue(retarget.argv[retarget.argv.index("--output") + 1].endswith(os.path.join("drafts", "preview.glb")))

        export_manifest = os.path.join(self.base, "export-variation.json")
        with open(export_manifest, "w", encoding="utf-8") as handle:
            json.dump(
                {"kind": "export", "timeline": {"version": 2, "fps": 30, "clips": []}},
                handle,
            )
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {"target": "/tmp/hero.glb", "variation": export_manifest},
        )
        self.assertEqual(len(commands), 1)
        self.assertIn("--timeline", commands[0].argv)
        self.assertTrue(commands[0].argv[commands[0].argv.index("--output") + 1].endswith("output.glb"))

    def test_ardy_cli_animation_fields_generate_final_glb(self) -> None:
        ardy_payload = os.path.join(self.runtimes, "ardy", "usr", "share", "ardy")
        touch_executable(os.path.join(ardy_payload, "python", "bin", "python3.11"))
        touch(os.path.join(ardy_payload, "scripts", "ardy_generate.py"))
        mt_payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(mt_payload, "blender", "blender"))
        touch(os.path.join(mt_payload, "scripts", "ardy_motion.py"))
        commands = self.run_adapter(
            "ardy",
            "animation.ardy",
            {
                "target": "/tmp/hero.glb",
                "animation": [
                    "Idle=A person stands idle.",
                    "Walk=A person walks.|A person turns.@2",
                ],
                "duration": 3,
                "model": "soma",
            },
        )
        self.assertEqual(len(commands), 2)
        generate, retarget = commands
        manifest_path = generate.argv[generate.argv.index("--variation") + 1]
        self.assertTrue(manifest_path.endswith("cli-variation.json"))
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual([item["name"] for item in manifest["animations"]], ["Idle", "Walk"])
        self.assertEqual(len(manifest["animations"][1]["prompts"]), 2)
        self.assertEqual(manifest["animations"][1]["prompts"][1]["endFrame"] - manifest["animations"][1]["prompts"][1]["startFrame"], 60)
        self.assertIn("--batch", retarget.argv)
        self.assertTrue(retarget.argv[retarget.argv.index("--output") + 1].endswith("output.glb"))

    def test_audio_editor_builds_ffmpeg_filter(self) -> None:
        commands = self.run_adapter(
            "ffmpeg",
            "audio.editor",
            {
                "audio": "/tmp/input.wav",
                "trim_start": 0.5,
                "trim_end": 4.0,
                "cuts": json.dumps([{"start": 1.0, "end": 2.0}]),
                "gain_db": -3,
                "eq_low_db": 2,
                "eq_mid_db": -1,
                "eq_high_db": 1.5,
                "normalize": True,
                "format": "mp3",
            },
        )
        self.assertEqual(len(commands), 1)
        argv = commands[0].argv
        self.assertTrue(argv[0].endswith("ffmpeg") or argv[0] == "ffmpeg")
        self.assertIn("-filter:a", argv)
        chain = argv[argv.index("-filter:a") + 1]
        self.assertIn("aselect=", chain)
        self.assertIn("gte(t,0.5)", chain)
        self.assertIn("lte(t,4)", chain)
        self.assertIn("lt(t,1)+gt(t,2)", chain)
        self.assertIn("bass=g=2:f=100", chain)
        self.assertIn("equalizer=f=1000:t=q:w=1:g=-1", chain)
        self.assertIn("treble=g=1.5:f=8000", chain)
        self.assertIn("volume=-3dB", chain)
        self.assertIn("loudnorm=I=-16:TP=-1.5:LRA=11", chain)
        self.assertIn("aresample=48000", chain)
        self.assertIn("alimiter=limit=0.84", chain)
        self.assertIn("libmp3lame", argv)
        self.assertEqual(argv[-1], self.last_context.output)

    def test_audio_editor_renders_with_ffmpeg(self) -> None:
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg not available")
        import subprocess
        import wave

        source = os.path.join(self.base, "source.wav")
        with wave.open(source, "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(8000)
            handle.writeframes(b"\x00\x00" * 8000)
        output = os.path.join(self.base, "rendered.wav")
        commands = self.run_adapter(
            "ffmpeg",
            "audio.editor",
            {
                "audio": source,
                "trim_start": 0.1,
                "trim_end": 0.6,
                "cuts": json.dumps([{"start": 0.2, "end": 0.3}]),
                "gain_db": -3,
                "eq_low_db": 2,
                "normalize": True,
                "format": "wav",
            },
        )
        argv = [*commands[0].argv[:-1], output]
        result = subprocess.run(argv, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(os.path.isfile(output))
        self.assertGreater(os.path.getsize(output), 44)

    def test_pipertts_uses_voice_and_stdin(self) -> None:
        prefix = os.path.join(self.runtimes, "pipertts")
        touch_executable(os.path.join(prefix, "usr", "python", "bin", "python3"))
        os.makedirs(os.path.join(prefix, "usr", "pylib", "piper_tts"), exist_ok=True)
        voice = os.path.join(self.state, "tools", "pipertts", "voices", "pt_BR-cadu-medium.onnx")
        touch(voice)
        commands = self.run_adapter("pipertts", "audio.speak", {"text": "hello", "language": "pt_BR"})
        self.assertEqual(len(commands), 1)
        argv = commands[0].argv
        self.assertEqual(argv[1:4], ["-m", "piper_tts", "-m"])
        self.assertEqual(argv[4], voice)
        self.assertEqual(argv[-2:], ["-f", self.last_context.output])
        self.assertEqual(commands[0].stdin, "hello")

    def test_mosssfx_runs_generate_script(self) -> None:
        payload = os.path.join(self.runtimes, "mosssfx", "usr", "share", "mosssfx")
        touch_executable(os.path.join(payload, "python", "bin", "python3.12"))
        touch(os.path.join(payload, "src", "generate.py"))
        commands = self.run_adapter("mosssfx", "audio.effect", {"prompt": "rain"})
        self.assertTrue(commands[0].argv[1].endswith("src/generate.py"))
        self.assertEqual(commands[0].argv[-2], "-o")

    def test_acestepmusic_runs_cli_generate(self) -> None:
        payload = os.path.join(self.runtimes, "acestepmusic", "usr", "share", "acestepmusic")
        touch_executable(os.path.join(payload, "python", "bin", "python3.12"))
        touch(os.path.join(payload, "src", "cli_generate.py"))
        commands = self.run_adapter("acestepmusic", "audio.music", {"prompt": "rock"})
        self.assertTrue(commands[0].argv[1].endswith("src/cli_generate.py"))
        self.assertEqual(commands[0].argv[-2], "-o")

    def test_skintokens_rig(self) -> None:
        payload = os.path.join(self.runtimes, "skintokensrig", "usr", "share", "skintokensrig")
        touch_executable(os.path.join(payload, "python", "bin", "python3.11"))
        touch(os.path.join(payload, "src", "demo.py"))
        touch(os.path.join(payload, "scripts", "canonicalize_glb.py"))
        commands = self.run_adapter("skintokensrig", "rig.create", {"input": "/tmp/in.glb"})
        self.assertEqual(len(commands), 2)
        argv = commands[0].argv
        self.assertTrue(argv[1].endswith("src/demo.py"))
        self.assertEqual(argv[2:4], ["--input", "/tmp/in.glb"])
        self.assertEqual(argv[4], "--output")
        self.assertTrue(commands[0].env["SKINTOKENS_BPY_PORT"].isdigit())
        self.assertEqual(commands[0].cwd, os.path.join(self.runtime.payload("skintokensrig"), "src"))
        self.assertTrue(commands[1].argv[1].endswith("scripts/canonicalize_glb.py"))
        self.assertEqual(commands[1].argv[2], commands[0].argv[5])

    def test_skintokens_rig_can_skip_canonicalization(self) -> None:
        payload = os.path.join(self.runtimes, "skintokensrig", "usr", "share", "skintokensrig")
        touch_executable(os.path.join(payload, "python", "bin", "python3.11"))
        touch(os.path.join(payload, "src", "demo.py"))
        touch(os.path.join(payload, "scripts", "canonicalize_glb.py"))
        commands = self.run_adapter(
            "skintokensrig",
            "rig.create",
            {"input": "/tmp/in.glb", "canonicalize_bones": False},
        )
        self.assertEqual(len(commands), 1)

    def test_trellis_generate(self) -> None:
        payload = os.path.join(self.runtimes, "trellis2model", "usr", "share", "trellis2model")
        touch_executable(os.path.join(payload, "python", "bin", "python3.12"))
        touch(os.path.join(payload, "src", "generate.py"))
        commands = self.run_adapter("trellis2model", "model3d.create", {"image": "/tmp/in.png"})
        argv = commands[0].argv
        self.assertTrue(argv[1].endswith("src/generate.py"))
        self.assertEqual(argv[2], "/tmp/in.png")
        self.assertTrue(argv[3].endswith("output.glb"))

    def test_trellis_shape_post_repair(self) -> None:
        payload = os.path.join(self.runtimes, "trellis2model", "usr", "share", "trellis2model")
        touch_executable(os.path.join(payload, "python", "bin", "python3.12"))
        adapter = native_adapter_for("trellis2model")
        ctx = self.context(
            "model3d.shape",
            {"image": "/tmp/in.png", "pipeline": "512", "post_repair": True},
        )
        commands = adapter.commands_for_step(
            ctx,
            {"tool": "trellis2model", "args": ["shape"]},
            {"fields": ["image", "pipeline", "post_repair"]},
            [],
        )
        self.assertEqual(len(commands), 3, [cmd.argv for cmd in commands])
        post = commands[-1].argv
        self.assertIn("mesh_postprocess.py", " ".join(post))
        self.assertIn("--shape-newest", post)
        self.assertIn("--job", post)

    def test_trellis_postprocess_mesh(self) -> None:
        payload = os.path.join(self.runtimes, "trellis2model", "usr", "share", "trellis2model")
        touch_executable(os.path.join(payload, "python", "bin", "python3.12"))
        touch(os.path.join(payload, "src", "mesh_postprocess.py"))
        commands = self.run_adapter(
            "trellis2model", "mesh.postprocess", {"mesh": "/tmp/in.glb"}, spec_args=["postprocess"]
        )
        argv = commands[0].argv
        self.assertTrue(argv[1].endswith("src/mesh_postprocess.py"))
        self.assertIn("--job", argv)
        self.assertEqual(commands[0].cwd, os.path.join(payload, "src"))

    def test_fluximage_builds_sdcli_args(self) -> None:
        prefix = os.path.join(self.runtimes, "fluximage")
        touch_executable(os.path.join(prefix, "usr", "bin", "sd-cli"))
        models = os.path.join(self.state, "tools", "fluximage", "models")
        for name in (
            "flux-2-klein-4b-Q8_0.gguf",
            "flux2-vae.safetensors",
        ):
            touch(os.path.join(models, name))
        shared = os.path.join(self.state, "tools", "qwen3", "models")
        touch(os.path.join(shared, "Qwen3-4B-Q8_0.gguf"))
        commands = self.run_adapter(
            "fluximage", "image.create", {"prompt": "a fox", "preset": "fast"}
        )
        argv = commands[0].argv
        self.assertTrue(argv[0].endswith("usr/bin/sd-cli"))
        self.assertIn("--diffusion-model", argv)
        self.assertIn("--llm", argv)
        self.assertEqual(argv[argv.index("--width") + 1], "768")
        self.assertEqual(argv[argv.index("--height") + 1], "768")
        self.assertEqual(argv[argv.index("-p") + 1], "a fox")
        self.assertEqual(argv[-2], "-o")

        commands = self.run_adapter(
            "fluximage",
            "image.edit",
            {
                "ref_image": "/tmp/person.png",
                "ref_images": ["/tmp/jacket.png", "/tmp/scene.png"],
                "prompt": "compose image 1 with image 2",
            },
        )
        argv = commands[0].argv
        refs = [argv[index + 1] for index, value in enumerate(argv) if value == "-r"]
        self.assertEqual(refs, ["/tmp/person.png", "/tmp/jacket.png", "/tmp/scene.png"])

    def test_fluximage_live_preview_args(self) -> None:
        prefix = os.path.join(self.runtimes, "fluximage")
        touch_executable(os.path.join(prefix, "usr", "bin", "sd-cli"))
        models = os.path.join(self.state, "tools", "fluximage", "models")
        for name in (
            "flux-2-klein-4b-Q8_0.gguf",
            "flux2-vae.safetensors",
        ):
            touch(os.path.join(models, name))
        shared = os.path.join(self.state, "tools", "qwen3", "models")
        touch(os.path.join(shared, "Qwen3-4B-Q8_0.gguf"))

        commands = self.run_adapter(
            "fluximage", "image.create", {"prompt": "a fox", "preset": "fast"}
        )
        argv = commands[0].argv
        self.assertEqual(argv[argv.index("--preview") + 1], "proj")
        self.assertEqual(
            argv[argv.index("--preview-path") + 1],
            os.path.join(self.last_context.job_dir, ".live", "preview.png"),
        )
        self.assertNotIn("--preview-interval", argv)

        commands = self.run_adapter(
            "fluximage",
            "image.create",
            {"prompt": "a fox", "preview": "vae", "preview_interval": 2},
        )
        argv = commands[0].argv
        self.assertEqual(argv[argv.index("--preview") + 1], "vae")
        self.assertEqual(argv[argv.index("--preview-interval") + 1], "2")

        commands = self.run_adapter(
            "fluximage", "image.create", {"prompt": "a fox", "preview": "none"}
        )
        self.assertNotIn("--preview", commands[0].argv)

        commands = self.run_adapter(
            "fluximage", "image.create", {"prompt": "a fox", "batch": 2}
        )
        self.assertNotIn("--preview", commands[0].argv)

    def test_birefnet_builds_background_command(self) -> None:
        prefix = os.path.join(self.runtimes, "birefnet")
        touch_executable(os.path.join(prefix, "usr", "share", "birefnet", "python", "bin", "python3.12"))
        touch(os.path.join(prefix, "usr", "share", "birefnet", "scripts", "background.py"))
        commands = self.run_adapter(
            "birefnet",
            "model3d.background",
            {"image": "/tmp/photo.png", "dtype": "fp32"},
        )
        argv = commands[0].argv
        self.assertTrue(argv[0].endswith("usr/share/birefnet/python/bin/python3.12"))
        self.assertTrue(argv[1].endswith("usr/share/birefnet/scripts/background.py"))
        self.assertEqual(argv[argv.index("--image") + 1], "/tmp/photo.png")
        self.assertEqual(argv[argv.index("--job") + 1], self.last_context.job_dir)
        self.assertEqual(argv[argv.index("--dtype") + 1], "fp32")
        self.assertNotIn("trellis2model", " ".join(argv))

    def test_meshtools_runs_blender_script(self) -> None:
        payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(payload, "blender", "blender"))
        touch(os.path.join(payload, "scripts", "cleanup.py"))
        commands = self.run_adapter("meshtools", "mesh.cleanup", {"mesh": "/tmp/in.glb"}, spec_args=["cleanup"])
        argv = commands[0].argv
        self.assertTrue(argv[0].endswith("blender/blender"))
        self.assertIn("--background", argv)
        self.assertIn("cleanup.py", " ".join(argv))
        self.assertIn("--job", argv)

    def test_meshtools_env_exports_python_helper(self) -> None:
        python_path = os.path.join(self.runtimes, "meshtools", "usr", "python", "bin", "python3")
        touch_executable(python_path)
        env = self.runtime.env_for("meshtools")
        self.assertEqual(env.get("MESHTOOLS_PYTHON"), python_path)

    def test_meshtools_retopo_and_inspect_scripts(self) -> None:
        payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(payload, "blender", "blender"))
        touch(os.path.join(payload, "scripts", "retopo.py"))
        touch(os.path.join(payload, "scripts", "inspect.py"))
        retopo = self.run_adapter(
            "meshtools", "mesh.retopo", {"mesh": "/tmp/in.glb"}, spec_args=["retopo"]
        )
        self.assertIn("retopo.py", " ".join(retopo[0].argv))
        inspect_cmd = self.run_adapter(
            "meshtools", "mesh.inspect", {"mesh": "/tmp/in.glb"}, spec_args=["inspect"]
        )
        self.assertIn("inspect.py", " ".join(inspect_cmd[0].argv))
        self.assertNotIn("-o", inspect_cmd[0].argv)

    def test_meshtools_transfer_script(self) -> None:
        payload = os.path.join(self.runtimes, "meshtools", "usr", "share", "meshtools")
        touch_executable(os.path.join(payload, "blender", "blender"))
        touch(os.path.join(payload, "scripts", "transfer.py"))
        values = {
            "source": "/tmp/source.glb",
            "target": "/tmp/target.glb",
            "weights": True,
            "texture": True,
            "animation": True,
            "resolution": "2048",
            "max_influences": 4,
        }
        commands = self.run_adapter(
            "meshtools",
            "mesh.reattach",
            values,
            spec_args=["transfer"],
            args=field_args(TOOLS["mesh.reattach"], values),
        )
        argv = commands[0].argv
        self.assertIn("transfer.py", " ".join(argv))
        self.assertLess(argv.index("/tmp/source.glb"), argv.index("/tmp/target.glb"))
        self.assertIn("--weights", argv)
        self.assertIn("--texture", argv)
        self.assertIn("--animation", argv)
        self.assertNotIn("-o", argv)


    def _trellis_payload(self) -> str:
        payload = os.path.join(self.runtimes, "trellis2model", "usr", "share", "trellis2model")
        touch_executable(os.path.join(payload, "python", "bin", "python3.12"))
        touch(os.path.join(payload, "src", "generate.py"))
        touch(os.path.join(payload, "src", "stages", "cli.py"))
        return payload

    def _trellis_step(self, tool_id: str, values: dict, spec_args: list[str], step: dict):
        self._trellis_payload()
        adapter = native_adapter_for("trellis2model")
        ctx = self.context(tool_id, values)
        return adapter.commands_for_step(
            ctx, {"tool": "trellis2model", "args": spec_args}, step, []
        )

    def test_trellis_work_profile_current_is_unchanged(self) -> None:
        payload = self._trellis_payload()
        image = "/tmp/in.png"
        values = {
            "image": image, "pipeline": "512", "steps": 12, "texture_size": "1024",
            "decimation": 200000, "normal_map": True, "remove_hidden": True,
            "simplifier": "auto", "profile": "low-vram", "stream": True, "attn": "sdpa",
            "decode_tiles": "auto", "bvh": "gpu", "texture_fill": "gpu",
        }
        baseline = self.run_adapter("trellis2model", "model3d.create", dict(values))[0].argv
        for requested in (None, "current"):
            current = dict(values)
            if requested:
                current["work_profile"] = requested
            argv = self.run_adapter("trellis2model", "model3d.create", current)[0].argv
            self.assertEqual(argv, baseline)
            self.assertNotIn("--decode-tile-voxels", argv)

    def test_trellis_auto_keeps_current_when_hardware_fits(self) -> None:
        values = {"image": "/tmp/in.png", "work_profile": "auto",
                  "texture_size": "2048", "decimation": 200000}
        with mock.patch.dict(os.environ, {"AIGAMETOOLS_VRAM_GB": "8", "AIGAMETOOLS_RAM_GB": "16"}):
            argv = self.run_adapter("trellis2model", "model3d.create", values)[0].argv
        self.assertEqual(argv[argv.index("--texture-size") + 1], "2048")
        self.assertEqual(argv[argv.index("--decimation") + 1], "200000")
        self.assertNotIn("--decode-tiles", argv)
        self.assertNotIn("--bvh", argv)

    def test_trellis_auto_on_6gb_keeps_quality_with_lossless_flags(self) -> None:
        values = {"image": "/tmp/in.png", "work_profile": "auto",
                  "texture_size": "1024", "decimation": 200000}
        with mock.patch.dict(os.environ, {"AIGAMETOOLS_VRAM_GB": "6", "AIGAMETOOLS_RAM_GB": "8"}):
            argv = self.run_adapter("trellis2model", "model3d.create", values)[0].argv
        self.assertEqual(argv[argv.index("--texture-size") + 1], "1024")
        self.assertEqual(argv[argv.index("--decimation") + 1], "200000")
        self.assertEqual(argv[argv.index("--decode-tiles") + 1], "force")
        self.assertEqual(argv[argv.index("--decode-tile-voxels") + 1], "500000")
        self.assertEqual(argv[argv.index("--bvh") + 1], "cpu")

    def test_trellis_economy_and_emergency_caps(self) -> None:
        values = {"image": "/tmp/in.png", "work_profile": "economy",
                  "texture_size": "2048", "decimation": 200000}
        argv = self.run_adapter("trellis2model", "model3d.create", values)[0].argv
        self.assertEqual(argv[argv.index("--texture-size") + 1], "1024")
        self.assertEqual(argv[argv.index("--decimation") + 1], "100000")
        self.assertEqual(argv[argv.index("--decode-tiles") + 1], "force")

        emergency = {"image": "/tmp/in.png", "work_profile": "emergency",
                     "pipeline": "1024_cascade", "texture_size": "4096", "decimation": 500000}
        argv = self.run_adapter("trellis2model", "model3d.create", emergency)[0].argv
        self.assertEqual(argv[argv.index("--pipeline") + 1], "512")
        self.assertEqual(argv[argv.index("--texture-size") + 1], "1024")
        self.assertEqual(argv[argv.index("--decimation") + 1], "50000")
        self.assertEqual(argv[argv.index("--decode-tile-voxels") + 1], "250000")

    def test_trellis_auto_capacity_tiers(self) -> None:
        cases = [
            ({"AIGAMETOOLS_VRAM_GB": "8", "AIGAMETOOLS_RAM_GB": "16"}, "current", None),
            ({"AIGAMETOOLS_VRAM_GB": "6", "AIGAMETOOLS_RAM_GB": "8"}, "current", "force"),
            ({"AIGAMETOOLS_VRAM_GB": "4", "AIGAMETOOLS_RAM_GB": "8"}, "economy", "force"),
            ({"AIGAMETOOLS_VRAM_GB": "4", "AIGAMETOOLS_RAM_GB": "4"}, "emergency", "force"),
        ]
        for env, profile, tiles in cases:
            with mock.patch.dict(os.environ, env):
                plan = resolve_work_profile("auto", capacity=detect_capacity())
            self.assertEqual(plan.profile, profile, env)
            self.assertEqual(plan.lossless_tiles, tiles, env)
        unknown = resolve_work_profile("auto", capacity=detect_capacity())
        self.assertEqual(unknown.profile, "current")

    def test_trellis_staged_profile_caps_and_env(self) -> None:
        values = {
            "image": "/tmp/in.png", "pipeline": "512", "work_profile": "economy",
            "stream": False, "attn": "auto",
        }
        shape = self._trellis_step(
            "model3d.shape", values, ["shape"], {"fields": ["image", "pipeline", "stream", "attn"]}
        )
        command = shape[-1]
        self.assertEqual(command.argv[command.argv.index("trellis2_512")], "trellis2_512")
        self.assertIn("--no-stream", command.argv)
        self.assertEqual(command.env["TRELLIS_DECODE_TILES"], "force")
        self.assertEqual(command.env["TRELLIS_DECODE_TILE_VOXELS"], "500000")
        self.assertEqual(command.env["TRELLIS_BVH"], "cpu")
        self.assertEqual(command.env["ATTN_BACKEND"], "auto")

        texture = self._trellis_step(
            "model3d.texture",
            values | {"texture_size": "2048", "faces": 200000, "resolution": "1024"},
            ["texture-mesh"],
            {"fields": ["texture_size", "faces", "resolution", "bvh", "stream"]},
        )[0]
        argv = texture.argv
        self.assertEqual(argv[argv.index("--texture-size") + 1], "1024")
        self.assertEqual(argv[argv.index("--faces") + 1], "100000")
        self.assertIn("--no-stream", argv)
        self.assertEqual(texture.env["TRELLIS_BVH"], "cpu")

        emergency = self._trellis_step(
            "model3d.texture",
            {"image": "/tmp/in.png", "work_profile": "emergency", "resolution": "1024"},
            ["texture-mesh"],
            {"fields": ["resolution"]},
        )[0]
        self.assertIn("resolution=512", emergency.argv)

    def test_treegen_adapter_builds_stdin_spec(self) -> None:
        payload = os.path.join(self.runtimes, "treegen", "usr", "share", "treegen")
        touch_executable(os.path.join(self.runtimes, "treegen", "usr", "python", "bin", "python3"))
        touch(os.path.join(payload, "scripts", "generate.py"))
        touch(os.path.join(payload, "node", "host.mjs"))
        node = os.path.join(self.runtimes, "nodejs", "usr", "bin", "node")
        touch_executable(node)
        commands = self.run_adapter(
            "treegen",
            "vegetation.create",
            {
                "species": "English Oak",
                "seed": 42,
                "exports": ["glb", "lods"],
                "options": {"lod": {"profile": "game"}},
            },
        )
        self.assertEqual(len(commands), 1)
        command = commands[0]
        self.assertTrue(command.argv[1].endswith("generate.py"))
        self.assertIn("--node", command.argv)
        self.assertIn(node, command.argv)
        self.assertIn("--host", command.argv)
        self.assertTrue(command.argv[command.argv.index("--host") + 1].endswith("host.mjs"))
        self.assertIn("--job-dir", command.argv)
        self.assertNotIn("PYTHONPATH", command.env)
        payload = json.loads(command.stdin or "{}")
        self.assertEqual(payload["values"]["species"], "English Oak")
        self.assertEqual(payload["values"]["exports"], ["glb", "lods"])

    def test_treegen_adapter_builds_ground_spec_mode(self) -> None:
        payload = os.path.join(self.runtimes, "treegen", "usr", "share", "treegen")
        touch_executable(os.path.join(self.runtimes, "treegen", "usr", "python", "bin", "python3"))
        touch(os.path.join(payload, "scripts", "generate.py"))
        touch(os.path.join(payload, "node", "host.mjs"))
        node = os.path.join(self.runtimes, "nodejs", "usr", "bin", "node")
        touch_executable(node)
        commands = self.run_adapter(
            "treegen",
            "vegetation.ground",
            {"preset": "meadow", "seed": 734, "size": 4, "resolution": 256},
        )
        self.assertEqual(len(commands), 1)
        payload_data = json.loads(commands[0].stdin or "{}")
        self.assertEqual(payload_data["values"]["mode"], "ground")
        self.assertEqual(payload_data["values"]["preset"], "meadow")

    def test_character_adapter_builds_stdin_values(self) -> None:
        payload = os.path.join(self.runtimes, "character", "usr", "share", "character")
        touch_executable(os.path.join(self.runtimes, "character", "usr", "python", "bin", "python3"))
        touch(os.path.join(payload, "scripts", "generate.py"))
        models = os.path.join(self.state, "tools", "character", "models")
        touch(os.path.join(models, "gnm_body.npz"))
        touch(os.path.join(models, "gnm_head.npz"))
        commands = self.run_adapter(
            "character",
            "character.create",
            {
                "preset": "athletic",
                "seed": 7,
                "height": 1.82,
                "expression": "happy",
                "exports": ["glb", "obj"],
            },
        )
        self.assertEqual(len(commands), 1)
        command = commands[0]
        self.assertTrue(command.argv[1].endswith("generate.py"))
        self.assertIn("--job-dir", command.argv)
        self.assertEqual(command.env["CHARACTER_MODELS_DIR"], models)
        self.assertEqual(command.env["PYTHONPATH"], os.path.join(payload, "pylib"))
        values = json.loads(command.stdin or "{}")["values"]
        self.assertEqual(values["preset"], "athletic")
        self.assertEqual(values["height"], 1.82)
        self.assertEqual(values["exports"], ["glb", "obj"])

    def test_character_adapter_requires_runtime_and_weights(self) -> None:
        adapter = native_adapter_for("character")
        ctx = self.context("character.create", {"preset": "neutral"})
        with self.assertRaisesRegex(RuntimeError, "character runtime is not installed"):
            adapter.commands_for_step(ctx, {"tool": "character", "args": ["generate"]}, {}, [])
        payload = os.path.join(self.runtimes, "character", "usr", "share", "character")
        touch_executable(os.path.join(self.runtimes, "character", "usr", "python", "bin", "python3"))
        touch(os.path.join(payload, "scripts", "generate.py"))
        with self.assertRaisesRegex(RuntimeError, "character weights are not installed"):
            adapter.commands_for_step(ctx, {"tool": "character", "args": ["generate"]}, {}, [])

    def test_treegen_adapter_requires_nodejs_runtime(self) -> None:
        payload = os.path.join(self.runtimes, "treegen", "usr", "share", "treegen")
        touch_executable(os.path.join(self.runtimes, "treegen", "usr", "python", "bin", "python3"))
        touch(os.path.join(payload, "scripts", "generate.py"))
        touch(os.path.join(payload, "node", "host.mjs"))
        adapter = native_adapter_for("treegen")
        ctx = self.context("vegetation.create", {"species": "English Oak"})
        with self.assertRaisesRegex(RuntimeError, "nodejs runtime is not installed"):
            adapter.commands_for_step(ctx, {"tool": "treegen", "args": ["generate"]}, {}, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
