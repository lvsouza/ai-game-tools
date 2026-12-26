#!/usr/bin/env python3
"""Unit tests for the headless TreeGen runtime helpers (no Node required)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "src" / "tools" / "treegen" / "runtime" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import recipe  # noqa: E402


class RecipeBuildTests(unittest.TestCase):
    def test_inline_recipe_exports_and_options(self) -> None:
        spec = recipe.build_spec(
            {
                "species": "English Oak",
                "seed": 42,
                "height": 12,
                "variant": "old",
                "growth": {"age": 80},
                "exports": ["glb", "lods"],
                "options": {"lod": {"profile": "game", "count": 3}},
            }
        )
        self.assertEqual(spec["recipe"]["species"], "English Oak")
        self.assertEqual(spec["recipe"]["growth"], {"age": 80})
        self.assertEqual(spec["exports"], ["glb", "lods"])
        self.assertEqual(spec["options"]["lod"]["profile"], "game")

    def test_recipe_file_merges_inline_and_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "recipe.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "kind": "treegen-plant",
                        "version": 1,
                        "species": "Silver Birch",
                        "seed": 7,
                        "leaf": "#112233",
                        "lod": {"profile": "mobile", "count": 2},
                    },
                    handle,
                )
            spec = recipe.build_spec(
                {
                    "recipe_file": path,
                    "recipe": {"leaf": "#445566"},
                    "seed": 99,
                    "exports": "glb,engine",
                }
            )
        self.assertEqual(spec["recipe"]["species"], "Silver Birch")
        self.assertEqual(spec["recipe"]["leaf"], "#445566")
        self.assertEqual(spec["recipe"]["seed"], 99)
        self.assertEqual(spec["exports"], ["glb", "engine"])
        self.assertEqual(spec["options"]["lod"], {"profile": "mobile", "count": 2})

    def test_exports_json_string_and_default(self) -> None:
        self.assertEqual(recipe.build_spec({"species": "English Oak"})["exports"], ["glb"])
        spec = recipe.build_spec({"species": "English Oak", "exports": '["maps","rig"]'})
        self.assertEqual(spec["exports"], ["maps", "rig"])

    def test_options_and_section_merge(self) -> None:
        spec = recipe.build_spec(
            {
                "species": "English Oak",
                "options": {"lod": {"profile": "game"}},
                "lod": {"count": 4},
                "wind": {"strength": 0.4},
                "collision": "branches",
            }
        )
        self.assertEqual(spec["recipe"], {"species": "English Oak"})
        self.assertEqual(spec["options"]["lod"], {"profile": "game", "count": 4})
        self.assertEqual(spec["options"]["wind"], {"strength": 0.4})
        self.assertEqual(spec["options"]["collision"], "branches")

    def test_render_options_pass_through(self) -> None:
        spec = recipe.build_spec(
            {
                "species": "Blue Fescue",
                "exports": ["atlas", "sprites", "snapshot", "lods"],
                "options": {
                    "atlas": {"grid": 3, "tile": 32},
                    "sprites": {"target": "godot"},
                    "snapshot": {"width": 64, "height": 64},
                    "lod": {"system": "depth", "grid": 3},
                },
            }
        )
        self.assertEqual(spec["exports"], ["atlas", "sprites", "snapshot", "lods"])
        self.assertEqual(spec["options"]["atlas"], {"grid": 3, "tile": 32})
        self.assertEqual(spec["options"]["sprites"], {"target": "godot"})
        self.assertEqual(spec["options"]["snapshot"], {"width": 64, "height": 64})
        self.assertEqual(spec["options"]["lod"]["system"], "depth")

    def test_ground_spec_mode(self) -> None:
        spec = recipe.build_spec(
            {
                "mode": "ground",
                "preset": "meadow",
                "seed": 734,
                "size": 4,
                "resolution": "256",
                "exports": ["glb", "maps", "ground_json"],
            }
        )
        self.assertEqual(spec["mode"], "ground")
        self.assertEqual(spec["ground"]["preset"], "meadow")
        self.assertEqual(spec["ground"]["seed"], 734)
        self.assertEqual(spec["options"]["resolution"], 256)
        self.assertEqual(spec["exports"], ["glb", "maps", "ground_json"])
        self.assertNotIn("resolution", spec["ground"])

    def test_inline_project_and_kind_are_normalized(self) -> None:
        spec = recipe.build_spec(
            {
                "kind": "rock",
                "species": "Granite Boulder",
                "recipe": {
                    "kind": "treegen-plant",
                    "version": 1,
                    "width": 1.4,
                    "lod": {"profile": "game", "count": 2},
                },
            }
        )
        self.assertNotIn("kind", spec["recipe"])
        self.assertNotIn("version", spec["recipe"])
        self.assertNotIn("lod", spec["recipe"])
        self.assertEqual(spec["recipe"]["width"], 1.4)
        self.assertEqual(spec["options"]["lod"], {"profile": "game", "count": 2})

    def test_requires_species(self) -> None:
        with self.assertRaises(ValueError):
            recipe.build_spec({"seed": 1})
        with self.assertRaises(ValueError):
            recipe.build_spec({"species": "English Oak", "recipe": "[1,2]"})
        with self.assertRaises(ValueError):
            recipe.build_spec({"species": "English Oak", "recipe_file": "/missing.json"})


class VegetationEditorTests(unittest.TestCase):
    def test_branch_sketch_and_paint_roundtrip(self) -> None:
        sdk = ROOT / "src" / "sdk"
        if str(sdk) not in sys.path:
            sys.path.insert(0, str(sdk))
        from aigametools.vegetation_editors import BranchSketch, PaintSet

        sketch = BranchSketch()
        sketch.trunk([(0, 0, 0), (0, 0.28, 0.03), (0, 0.55, -0.04)], taper=0.08)
        branch_id = sketch.branch(
            parent=0,
            t=0.42,
            points=[(0.06, 0.02, 0), (0.24, 0.12, 0.05)],
            width=0.55,
            shoots=2,
        )
        self.assertEqual(branch_id, 1)
        recipe_data = sketch.to_recipe()
        self.assertIn("branchSketch", recipe_data)
        self.assertEqual(len(recipe_data["branchSketch"]["branches"]), 1)
        sketch.remove(1)
        self.assertEqual(sketch.branches, [])

        paint = PaintSet()
        layer = paint.texture("bark", "Moss", fill="#6d7a52", opacity=0.35)
        layer.brush([(120, 220), (420, 310)], "#91ad52", radius=32, alpha=0.75)
        data = paint.to_recipe()["paint"]
        self.assertEqual(data["version"], 1)
        self.assertEqual(data["layers"], [])
        self.assertEqual(len(data["textures"]), 1)
        restored = PaintSet(data)
        self.assertEqual(len(restored.textures), 1)
        self.assertEqual(restored.textures[0].name, "Moss")
        self.assertEqual(restored.textures[0].target, "bark")


class PngValidationTests(unittest.TestCase):
    def _valid_png(self) -> bytes:
        import struct
        import zlib

        def chunk(kind: bytes, payload: bytes) -> bytes:
            return (
                struct.pack(">I", len(payload))
                + kind
                + payload
                + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
            )

        raw = b"\x00\xff\x00\x00\xff\x00\xff\xff\xff"
        ihdr = struct.pack(">IIBBBBB", 2, 1, 8, 6, 0, 0, 0)
        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw))
            + chunk(b"IEND", b"")
        )

    def test_valid_png_and_corrupt_chunk(self) -> None:
        import pngcheck

        data = self._valid_png()
        self.assertEqual(pngcheck.validate_png_bytes(data, "ok"), (2, 1))
        # Old encoder bug: 4 extra bytes after each chunk.
        corrupt = data[:8] + data[8:25] + b"\x00\x00\x00\x00" + data[25:]
        with self.assertRaises(pngcheck.PngError):
            pngcheck.validate_png_bytes(corrupt, "corrupt")
        with self.assertRaises(pngcheck.PngError):
            pngcheck.validate_png_bytes(data + b"junk", "trailing")


if __name__ == "__main__":
    unittest.main()
