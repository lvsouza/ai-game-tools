#!/usr/bin/env python3
"""Unit tests for the GNM character recipe helpers (no runtime required)."""

from __future__ import annotations

import json
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SDK_CANDIDATES = (
    ROOT / "src" / "sdk",
    Path(os.environ.get("AIGAMETOOLS_SDK_DIR") or "/opt/aigametools/sdk"),
    Path("/opt/aigametools/sdk"),
)
SDK_DIR = next(
    (path for path in _SDK_CANDIDATES if (path / "aigametools" / "__init__.py").is_file()),
    _SDK_CANDIDATES[0],
)
if str(SDK_DIR) not in sys.path:
    sys.path.insert(0, str(SDK_DIR))
_LIB_CANDIDATES = (
    ROOT / "src" / "lib",
    Path(os.environ.get("AIGAMETOOLS_LIB_DIR") or "/opt/aigametools/lib"),
    Path("/opt/aigametools/lib"),
)
LIB_DIR = next((path for path in _LIB_CANDIDATES if (path / "tools.json").is_file()), _LIB_CANDIDATES[0])
_SCRIPT_CANDIDATES = (
    ROOT / "src" / "tools" / "character" / "runtime" / "scripts",
    Path(os.environ.get("AIGAMETOOLS_RUNTIMES_DIR") or "/data/state/runtimes")
    / "character"
    / "usr"
    / "share"
    / "character"
    / "scripts",
)
SCRIPTS = next((path for path in _SCRIPT_CANDIDATES if (path / "recipe.py").is_file()), _SCRIPT_CANDIDATES[0])
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import recipe  # noqa: E402


class CharacterRecipeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.catalog, self.presets = recipe.load_metadata()

    def test_defaults_and_preset(self) -> None:
        spec = recipe.build_spec({}, self.catalog, self.presets)
        self.assertEqual(spec["preset"], "neutral")
        self.assertEqual(spec["variant"], "body")
        self.assertEqual(spec["seed"], 42)
        self.assertEqual(spec["exports"], ["glb"])
        self.assertTrue(spec["rig"])
        self.assertTrue(spec["helper_joints"])
        self.assertEqual(spec["bone_naming"], "gnm")
        self.assertTrue(spec["materials"])

        slim = recipe.build_spec({"preset": "slim"}, self.catalog, self.presets)
        self.assertEqual(slim["preset"], "slim")
        self.assertAlmostEqual(slim["height"], 1.78)
        self.assertAlmostEqual(slim["build"], 0.55)
        self.assertEqual(slim["skin_tone"], "light")
        self.assertEqual(slim["eye_color"], "green")

    def test_inline_overrides_preset(self) -> None:
        spec = recipe.build_spec(
            {
                "preset": "athletic",
                "seed": 99,
                "height": 1.9,
                "build": 1.25,
                "expression": "happy",
                "expression_strength": 0.6,
                "skin_tone": "dark",
                "eye_color": "gray",
            },
            self.catalog,
            self.presets,
        )
        self.assertEqual(spec["seed"], 99)
        self.assertAlmostEqual(spec["height"], 1.9)
        self.assertAlmostEqual(spec["build"], 1.25)
        self.assertEqual(spec["expression"], "happy")
        self.assertAlmostEqual(spec["expression_strength"], 0.6)
        self.assertEqual(spec["skin_tone"], "dark")
        self.assertEqual(spec["eye_color"], "gray")

    def test_bone_naming_option(self) -> None:
        canonical = recipe.build_spec({"bone_naming": "canonical"}, self.catalog, self.presets)
        self.assertEqual(canonical["bone_naming"], "canonical")
        with self.assertRaisesRegex(ValueError, "Unknown bone_naming"):
            recipe.build_spec({"bone_naming": "mixamo"}, self.catalog, self.presets)
        self.assertEqual(recipe.canonical_bone_name("hips"), "pelvis")
        self.assertEqual(recipe.canonical_bone_name("left_elbow"), "lowerarm_l")
        self.assertEqual(recipe.canonical_bone_name("left_knee"), "calf_l")
        self.assertEqual(recipe.canonical_bone_name("left_toe_base"), "ball_l")

    def test_exports_parsing(self) -> None:
        self.assertEqual(recipe.parse_exports(None), ["glb"])
        self.assertEqual(recipe.parse_exports("glb,obj"), ["glb", "obj"])
        self.assertEqual(recipe.parse_exports('["glb","ply","glb"]'), ["glb", "ply"])
        self.assertEqual(recipe.parse_exports(["glb", "obj"]), ["glb", "obj"])
        with self.assertRaisesRegex(ValueError, "Unsupported export"):
            recipe.parse_exports(["glb", "usd"])

    def test_vector_pose_and_translation_overrides(self) -> None:
        spec = recipe.build_spec(
            {
                "identity": {"face_000": 0.5, "skel_head": -0.2},
                "expression_vector": {"lower_face_region_000": 1.5},
                "pose": {"right_arm": [0.1, 0.2, 0.3]},
                "translation": [0.1, -0.2, 0.3],
            },
            self.catalog,
            self.presets,
        )
        self.assertEqual(spec["identity"], {"face_000": 0.5, "skel_head": -0.2})
        self.assertEqual(spec["expression_vector"], {"lower_face_region_000": 1.5})
        self.assertEqual(spec["pose"], {"right_arm": [0.1, 0.2, 0.3]})
        self.assertEqual(spec["translation"], [0.1, -0.2, 0.3])

        full_identity = [0.0] * self.catalog["variants"]["body"]["identity_dim"]
        full_pose = [[0.0, 0.0, 0.0]] * self.catalog["variants"]["body"]["joints"]
        spec = recipe.build_spec(
            {
                "identity": json.dumps(full_identity),
                "pose": json.dumps(full_pose),
            },
            self.catalog,
            self.presets,
        )
        self.assertEqual(len(spec["identity"]), 352)
        self.assertEqual(len(spec["pose"]), 64)

    def test_head_variant_and_semantic_fields(self) -> None:
        spec = recipe.build_spec(
            {"variant": "head", "gender": "male", "ethnicity": "asian", "height": 1.7},
            self.catalog,
            self.presets,
        )
        self.assertEqual(spec["variant"], "head")
        self.assertEqual(spec["gender"], "male")
        self.assertEqual(spec["ethnicity"], "asian")

    def test_validation_errors(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unknown preset"):
            recipe.build_spec({"preset": "missing"}, self.catalog, self.presets)
        with self.assertRaisesRegex(ValueError, "Unknown expression"):
            recipe.build_spec({"expression": "missing"}, self.catalog, self.presets)
        with self.assertRaisesRegex(ValueError, "Unknown skin_tone"):
            recipe.build_spec({"skin_tone": "missing"}, self.catalog, self.presets)
        with self.assertRaisesRegex(ValueError, "must be between"):
            recipe.build_spec({"height": 5.0}, self.catalog, self.presets)
        with self.assertRaisesRegex(ValueError, "Unknown identity control"):
            recipe.build_spec({"identity": {"nope": 1.0}}, self.catalog, self.presets)
        with self.assertRaisesRegex(ValueError, "Unknown joint"):
            recipe.build_spec({"pose": {"nope": [0, 0, 0]}}, self.catalog, self.presets)
        with self.assertRaisesRegex(ValueError, "identity must have 352"):
            recipe.build_spec({"identity": [0.0, 1.0]}, self.catalog, self.presets)

    def test_ranges_match_tool_contract(self) -> None:
        with open(LIB_DIR / "tools.json", encoding="utf-8") as handle:
            fields = {
                field["name"]: field
                for field in json.load(handle)["tools"]["character.create"]["fields"]
            }
        expected = {
            "seed": (0, 2147483647),
            "height": (1.45, 2.1),
            "build": (0, 2),
            "face": (0, 2),
            "expression_strength": (0, 2),
        }
        for name, (low, high) in expected.items():
            self.assertEqual(fields[name]["min"], low, name)
            self.assertEqual(fields[name]["max"], high, name)
        for bad in (
            {"height": 1.44},
            {"height": 2.11},
            {"build": 2.1},
            {"face": -0.1},
            {"expression_strength": 2.1},
            {"seed": 2147483648},
        ):
            with self.subTest(values=bad):
                with self.assertRaisesRegex(ValueError, "must be between"):
                    recipe.build_spec(bad, self.catalog, self.presets)
        self.assertEqual(recipe.build_spec({"height": 1.45, "build": 2, "face": 0, "seed": 999999}, self.catalog, self.presets)["height"], 1.45)

    def test_sdk_sends_only_explicit_values_for_recipe_reuse(self) -> None:
        from aigametools import character as character_sdk

        self.assertEqual(
            character_sdk._resolve_values(recipe_file="recipe.json"),
            {"recipe_file": "recipe.json"},
        )
        self.assertEqual(
            character_sdk._resolve_values(recipe_file="recipe.json", expression="neutral"),
            {"expression": "neutral", "recipe_file": "recipe.json"},
        )
        self.assertEqual(character_sdk._resolve_values(), {})
        self.assertEqual(character_sdk._resolve_values(preset="slim"), {"preset": "slim"})
        self.assertEqual(character_sdk.DEFAULTS["height"], 1.7)
        self.assertEqual(character_sdk.DEFAULTS["bone_naming"], "gnm")
        self.assertEqual(
            character_sdk._resolve_values(bone_naming="canonical"),
            {"bone_naming": "canonical"},
        )
        self.assertEqual(
            character_sdk._resolve_values(materials=False, helper_joints=False, exports=["glb", "obj"]),
            {"materials": False, "helper_joints": False, "exports": ["glb", "obj"]},
        )

    def test_docs_examples_are_valid_python(self) -> None:
        with open(LIB_DIR / "tools.json", encoding="utf-8") as handle:
            docs = json.load(handle)["tools"]["character.create"]["docs"]
        self.assertTrue(docs["examples"])
        for example in docs["examples"]:
            self.assertNotIn("catalog['controls']", example["python"])
            compile(example["python"], example.get("title", "example"), "exec")
        for name in ("character_create.py", "character_workflow.py"):
            path = LIB_DIR / "help" / "examples" / name
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        offline = LIB_DIR / "help" / "character.md"
        self.assertTrue(offline.is_file())
        guide = ROOT / "docs" / "character-python.md"
        if guide.is_file():
            self.assertEqual(guide.read_text(encoding="utf-8"), offline.read_text(encoding="utf-8"))
        text = offline.read_text(encoding="utf-8")
        for marker in (
            "Parameter precedence",
            "aigametools.character.create",
            "`create(...)`",
            "Identity groups",
            "Errors and troubleshooting",
        ):
            self.assertIn(marker, text)

    def test_recipe_file_merge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "recipe.json")
            payload = {
                "kind": "character-gnm",
                "version": 1,
                "preset": "classic",
                "seed": 5,
                "height": 1.62,
                "identity": [0.0] * 352,
            }
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle)
            spec = recipe.build_spec(
                {"recipe_file": path, "expression": "smile_wide"},
                self.catalog,
                self.presets,
            )
        self.assertEqual(spec["seed"], 5)
        self.assertEqual(spec["height"], 1.62)
        self.assertEqual(spec["expression"], "smile_wide")
        self.assertEqual(len(spec["identity"]), 352)


class CharacterRuntimeSmokeTest(unittest.TestCase):
    def _runtime(self) -> tuple[str, str, str] | None:
        runtimes = os.environ.get("AIGAMETOOLS_RUNTIMES_DIR") or "/data/state/runtimes"
        python = os.path.join(runtimes, "character", "usr", "python", "bin", "python3")
        script = os.path.join(
            runtimes, "character", "usr", "share", "character", "scripts", "generate.py"
        )
        tools = os.environ.get("AIGAMETOOLS_TOOLS_DIR") or "/data/state/tools"
        models = os.path.join(tools, "character", "models")
        if not (
            os.access(python, os.X_OK)
            and os.path.isfile(script)
            and os.path.isfile(os.path.join(models, "gnm_body.npz"))
        ):
            return None
        return python, script, models

    def test_smoke_generation_if_runtime_installed(self) -> None:
        found = self._runtime()
        if found is None:
            self.skipTest("character runtime is not installed")
        python, script, models = found
        with tempfile.TemporaryDirectory() as tmp:
            values = {
                "preset": "neutral",
                "seed": 42,
                "variant": "body",
                "height": 1.7,
                "build": 1.0,
                "face": 1.0,
                "expression": "neutral",
                "skin_tone": "medium",
                "eye_color": "brown",
                "materials": True,
                "rig": True,
                "helper_joints": True,
                "exports": ["glb"],
            }
            completed = subprocess.run(
                [python, script, "--job-dir", tmp, "--models-dir", models],
                input=json.dumps({"values": values}),
                text=True,
                capture_output=True,
                timeout=180,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            glb_path = os.path.join(tmp, "model.glb")
            self.assertTrue(os.path.isfile(glb_path))
            with open(glb_path, "rb") as handle:
                data = handle.read()
            magic, version, length = struct.unpack_from("<III", data, 0)
            self.assertEqual(magic, 0x46546C67)
            self.assertEqual(version, 2)
            self.assertEqual(length, len(data))
            json_length = struct.unpack_from("<I", data, 12)[0]
            document = json.loads(data[20:20 + json_length])
            self.assertEqual(document["skins"][0]["joints"], list(range(88)))
            self.assertGreaterEqual(len(document["meshes"][0]["primitives"]), 8)
            with open(os.path.join(tmp, "summary.json"), encoding="utf-8") as handle:
                summary = json.load(handle)
            self.assertTrue(summary["rigged"])
            self.assertEqual(summary["triangles"], 74000)
            self.assertAlmostEqual(summary["measured_height_m"], 1.7, places=2)
            self.assertEqual(summary.get("warnings"), [])

            head_dir = os.path.join(tmp, "head")
            head_values = {
                "variant": "head",
                "seed": 11,
                "height": 1.8,
                "build": 1.5,
                "face": 1.5,
                "gender": "female",
                "ethnicity": "asian",
                "expression": "smile_wide",
                "exports": ["glb"],
            }
            head = subprocess.run(
                [python, script, "--job-dir", head_dir, "--models-dir", models],
                input=json.dumps({"values": head_values}),
                text=True,
                capture_output=True,
                timeout=180,
            )
            self.assertEqual(head.returncode, 0, head.stderr)
            with open(os.path.join(head_dir, "summary.json"), encoding="utf-8") as handle:
                head_summary = json.load(handle)
            self.assertEqual(head_summary["joints"], 4)
            self.assertEqual(head_summary["triangles"], 35324)
            for field in ("height", "build", "face"):
                self.assertIn(f"{field} is ignored by the head variant", head_summary["warnings"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
