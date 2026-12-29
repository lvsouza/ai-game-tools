#!/usr/bin/env python3
"""Tests for meshtools EXT_meshopt_compression decompression helpers."""
from __future__ import annotations

import base64
import copy
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

UI_DIR = Path(__file__).resolve().parent
ROOT_DIR = UI_DIR.parents[1]
SCRIPTS_DIR = ROOT_DIR / "src" / "tools" / "mesh-tools" / "runtime" / "scripts"
FIXTURES_DIR = ROOT_DIR / "src" / "tools" / "mesh-tools" / "tests" / "fixtures"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import decompress_glb as dg  # noqa: E402

try:
    import meshopt  # noqa: F401

    HAS_MESHOPT = True
except ImportError:
    HAS_MESHOPT = False


def _compressed_doc(extension: str = "EXT_meshopt_compression", **overrides) -> tuple[dict, list]:
    config = {
        "buffer": 1,
        "byteOffset": 0,
        "byteLength": 4,
        "byteStride": 4,
        "count": 2,
        "mode": "ATTRIBUTES",
    }
    view = {
        "buffer": 0,
        "byteOffset": 0,
        "byteLength": 8,
        "byteStride": 4,
        "extensions": {extension: config},
    }
    config.update(overrides.pop("config", {}))
    view.update(overrides.pop("view", {}))
    doc = {
        "asset": {"version": "2.0"},
        "extensionsUsed": [extension, "KHR_materials_unlit"],
        "extensionsRequired": [extension],
        "buffers": [
            {
                "byteLength": 64,
                "extensions": {"EXT_meshopt_compression": {"fallback": True}},
            },
            {"byteLength": 4},
            {"byteLength": 8},
        ],
        "bufferViews": [
            view,
            {
                "buffer": 2,
                "byteOffset": 1,
                "byteLength": 4,
                "extensions": {"EXT_other": {"value": 1}},
            },
        ],
        "materials": [{"name": "KeepMe"}],
        "nodes": [{"name": "Root"}],
    }
    doc.update(overrides.pop("doc", {}))
    buffers = [None, b"COMP", b"0123456789"]
    return doc, buffers


class DecompressDocumentTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calls = []

    def fake_decode(self, data: bytes, count: int, size: int, mode: str, filter_name: str) -> bytes:
        self.calls.append((data, count, size, mode, filter_name))
        return bytes((len(data) + index) % 256 for index in range(count * size))

    def test_decompresses_and_preserves_json(self) -> None:
        doc, buffers = _compressed_doc()
        expected_view = {
            "buffer": 0,
            "byteOffset": 0,
            "byteLength": 8,
            "byteStride": 4,
        }
        new_doc, binary, count = dg.decompress_document(doc, buffers, self.fake_decode)
        self.assertEqual(count, 1)
        self.assertEqual(self.calls, [(b"COMP", 2, 4, "ATTRIBUTES", "NONE")])
        self.assertEqual(new_doc["materials"], [{"name": "KeepMe"}])
        self.assertEqual(new_doc["nodes"], [{"name": "Root"}])
        self.assertEqual(new_doc["extensionsUsed"], ["KHR_materials_unlit"])
        self.assertNotIn("extensionsRequired", new_doc)
        self.assertEqual(new_doc["buffers"], [{"byteLength": len(binary)}])
        self.assertEqual(len(new_doc["bufferViews"]), 2)
        first = new_doc["bufferViews"][0]
        for key, value in expected_view.items():
            self.assertEqual(first[key], value)
        self.assertNotIn("extensions", first)
        self.assertEqual(
            new_doc["bufferViews"][1]["extensions"], {"EXT_other": {"value": 1}}
        )
        self.assertEqual(new_doc["bufferViews"][1]["buffer"], 0)
        self.assertEqual(new_doc["bufferViews"][1]["byteOffset"], 8)
        self.assertEqual(new_doc["bufferViews"][1]["byteLength"], 4)
        self.assertEqual(binary[:8], bytes((4 + index) % 256 for index in range(8)))
        self.assertEqual(binary[8:12], b"1234")

    def test_khr_extension(self) -> None:
        doc, buffers = _compressed_doc(
            "KHR_meshopt_compression",
            config={"filter": "OCTAHEDRAL", "byteStride": 8, "count": 2},
            view={"byteLength": 16},
        )
        doc["bufferViews"][0]["byteStride"] = 8
        doc["buffers"][1]["byteLength"] = 4
        new_doc, binary, count = dg.decompress_document(doc, buffers, self.fake_decode)
        self.assertEqual(count, 1)
        self.assertEqual(
            self.calls, [(b"COMP", 2, 8, "ATTRIBUTES", "OCTAHEDRAL")]
        )
        self.assertNotIn("KHR_meshopt_compression", new_doc["extensionsUsed"])
        self.assertEqual(new_doc["extensionsUsed"], ["KHR_materials_unlit"])
        self.assertNotIn("extensionsRequired", new_doc)
        self.assertEqual(new_doc["bufferViews"][0]["byteLength"], 16)
        self.assertEqual(len(binary), 20)

    def test_only_compressed_views_are_decoded(self) -> None:
        doc = {
            "asset": {"version": "2.0"},
            "buffers": [{"byteLength": 8}],
            "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": 8}],
        }
        buffers = [b"abcdefgh"]
        new_doc, binary, count = dg.decompress_document(doc, buffers, self.fake_decode)
        self.assertEqual(count, 0)
        self.assertEqual(binary, b"abcdefgh")
        self.assertEqual(new_doc["bufferViews"][0]["buffer"], 0)

    def test_alignment_between_views(self) -> None:
        doc, buffers = _compressed_doc(
            config={"byteStride": 4, "count": 1},
            view={"byteLength": 4},
        )
        new_doc, binary, _ = dg.decompress_document(doc, buffers, self.fake_decode)
        offsets = [view["byteOffset"] for view in new_doc["bufferViews"]]
        self.assertTrue(all(offset % 4 == 0 for offset in offsets))
        self.assertEqual(offsets, [0, 4])
        self.assertEqual(len(binary), 8)

    def test_default_filter_and_validation_errors(self) -> None:
        cases = [
            ("invalid mode", {"config": {"mode": "NOPE"}}, "mode must be"),
            ("invalid filter", {"config": {"filter": "NOPE"}}, "filter must be"),
            ("stride mismatch", {"config": {"count": 3}}, "count"),
            ("attribute stride", {"config": {"byteStride": 3}, "view": {"byteLength": 6, "byteStride": 3}}, "ATTRIBUTES byteStride"),
            ("triangle count", {"config": {"mode": "TRIANGLES", "byteStride": 2, "count": 4}, "view": {"byteLength": 8, "byteStride": None}}, "TRIANGLES"),
            ("index stride", {"config": {"mode": "INDICES", "byteStride": 8, "count": 2}, "view": {"byteLength": 16, "byteStride": None}}, "index byteStride"),
            ("filter on indices", {"config": {"mode": "INDICES", "byteStride": 2, "count": 2, "filter": "OCTAHEDRAL"}, "view": {"byteLength": 4, "byteStride": None}}, "only valid in ATTRIBUTES"),
            ("quaternion stride", {"config": {"filter": "QUATERNION", "byteStride": 4, "count": 2}, "view": {"byteLength": 8}}, "QUATERNION"),
            ("parent stride", {"config": {"byteStride": 8, "count": 1}, "view": {"byteLength": 8, "byteStride": 4}}, "bufferView.byteStride"),
            ("compressed range", {"config": {"byteOffset": 2, "byteLength": 4}}, "exceeds buffer"),
            ("missing buffer", {"config": {"buffer": 9}}, "missing buffer"),
            ("missing buffer data", {"config": {"buffer": 0}}, "without data"),
            ("too large", {"config": {"count": 600_000_000, "byteStride": 4}, "view": {"byteLength": 2_400_000_000}}, "too large"),
        ]
        for label, kwargs, message in cases:
            with self.subTest(label=label):
                doc, buffers = _compressed_doc(**kwargs)
                with self.assertRaises(dg.MeshoptDecodeError) as ctx:
                    dg.decompress_document(doc, buffers, self.fake_decode)
                self.assertIn(message, str(ctx.exception))
        self.assertEqual(self.calls, [])

    def test_missing_non_compressed_buffer(self) -> None:
        doc, buffers = _compressed_doc(doc={"bufferViews": [
            {"buffer": 0, "byteLength": 4},
        ]})
        with self.assertRaises(dg.MeshoptDecodeError):
            dg.decompress_document(doc, buffers, self.fake_decode)

    def test_bad_decode_output_length(self) -> None:
        doc, buffers = _compressed_doc()

        def bad_decode(data, count, size, mode, filter_name):
            return b"short"

        with self.assertRaises(dg.MeshoptDecodeError) as ctx:
            dg.decompress_document(doc, buffers, bad_decode)
        self.assertIn("decoded", str(ctx.exception))

    def test_glb_roundtrip_and_gltf_data_uri(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            tmp_path = Path(tmp)
            doc = {
                "asset": {"version": "2.0"},
                "extensionsUsed": ["EXT_meshopt_compression"],
                "extensionsRequired": ["EXT_meshopt_compression"],
                "buffers": [
                    {"byteLength": 4, "uri": "data:application/octet-stream;base64," + base64.b64encode(b"ABCD").decode()}
                ],
                "bufferViews": [
                    {
                        "buffer": 0,
                        "byteLength": 8,
                        "byteStride": 4,
                        "extensions": {
                            "EXT_meshopt_compression": {
                                "buffer": 0,
                                "byteOffset": 0,
                                "byteLength": 4,
                                "byteStride": 4,
                                "count": 2,
                                "mode": "ATTRIBUTES",
                            }
                        },
                    }
                ],
                "extras": {"label": "ação"},
            }
            gltf = tmp_path / "input.gltf"
            gltf.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
            output = tmp_path / "output.glb"
            count = dg.decompress_file(gltf, output, self.fake_decode)
            self.assertEqual(count, 1)
            out_doc, binary = dg.read_glb(output)
            self.assertEqual(out_doc["extras"], {"label": "ação"})
            self.assertNotIn("extensionsUsed", out_doc)
            self.assertEqual(out_doc["buffers"], [{"byteLength": 8}])
            self.assertEqual(binary, bytes((4 + index) % 256 for index in range(8)))

    def test_write_glb_aligns_chunks(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            path = Path(tmp) / "out.glb"
            dg.write_glb(path, {"asset": {"version": "2.0"}}, b"123")
            doc, binary = dg.read_glb(path)
            self.assertEqual(doc, {"asset": {"version": "2.0"}})
            self.assertEqual(binary[:3], b"123")
            self.assertEqual(path.stat().st_size % 4, 0)


@unittest.skipUnless(HAS_MESHOPT, "meshopt package is only installed in the meshtools runtime")
class RealMeshoptFixtureTests(unittest.TestCase):
    def test_fixtures_decode_to_expected_bytes(self) -> None:
        expected = json.loads((FIXTURES_DIR / "expected.json").read_text(encoding="utf-8"))
        fixtures = [
            ("meshopt_basic.glb", "meshopt_basic.glb"),
            ("meshopt_filters.glb", "meshopt_filters.glb"),
            ("meshopt_external.gltf", "meshopt_external.gltf"),
        ]
        with tempfile.TemporaryDirectory(prefix="meshopt-real-") as tmp:
            for fixture_name, expected_key in fixtures:
                with self.subTest(fixture=fixture_name):
                    output = Path(tmp) / f"{expected_key}.glb"
                    count = dg.decompress_file(FIXTURES_DIR / fixture_name, output)
                    doc, binary = dg.read_glb(output)
                    views = expected[expected_key]
                    compressed_views = sum(
                        1 for expected_view in views.values() if expected_view["mode"] is not None
                    )
                    self.assertEqual(count, compressed_views)
                    self.assertNotIn("EXT_meshopt_compression", doc.get("extensionsUsed", []))
                    self.assertNotIn("EXT_meshopt_compression", doc.get("extensionsRequired", []))
                    self.assertEqual(len(doc["buffers"]), 1)
                    buffer_length = doc["buffers"][0]["byteLength"]
                    self.assertLessEqual(buffer_length, len(binary))
                    self.assertLess(len(binary) - buffer_length, 4)
                    self.assertEqual(len(doc["bufferViews"]), len(views))
                    for index, expected_view in views.items():
                        view = doc["bufferViews"][int(index)]
                        self.assertEqual(view["buffer"], 0)
                        self.assertEqual(view["byteOffset"] % 4, 0)
                        self.assertEqual(view["byteLength"], len(base64.b64decode(expected_view["decoded"])))
                        self.assertNotIn("extensions", view)
                        payload = binary[view["byteOffset"]:view["byteOffset"] + view["byteLength"]]
                        self.assertEqual(payload, base64.b64decode(expected_view["decoded"]))

    def test_basic_fixture_preserves_metadata(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-real-") as tmp:
            output = Path(tmp) / "basic.glb"
            dg.decompress_file(FIXTURES_DIR / "meshopt_basic.glb", output)
            original, _ = dg.read_glb(FIXTURES_DIR / "meshopt_basic.glb")
            doc, _ = dg.read_glb(output)
            for key in ("asset", "accessors", "meshes", "nodes", "scenes", "scene"):
                self.assertEqual(doc[key], original[key])

    def test_helper_cli(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-cli-") as tmp:
            output = Path(tmp) / "cli.glb"
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "decompress_glb.py"),
                    str(FIXTURES_DIR / "meshopt_basic.glb"),
                    str(output),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("decompressed 3 bufferView(s)", result.stdout)
            doc, _ = dg.read_glb(output)
            self.assertNotIn("extensionsRequired", doc)

    def test_helper_cli_reports_errors(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-cli-") as tmp:
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "decompress_glb.py"),
                    str(Path(tmp) / "missing.glb"),
                    str(Path(tmp) / "out.glb"),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("error:", result.stderr)


class CommonIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._saved_modules = {}
        for name in ("bmesh", "bpy", "mathutils"):
            cls._saved_modules[name] = sys.modules.get(name)
        bmesh = types.ModuleType("bmesh")
        bpy = types.ModuleType("bpy")
        mathutils = types.ModuleType("mathutils")
        setattr(mathutils, "Vector", object)
        sys.modules["bmesh"] = bmesh
        sys.modules["bpy"] = bpy
        sys.modules["mathutils"] = mathutils
        spec = importlib.util.spec_from_file_location(
            "meshtools_common_for_tests", SCRIPTS_DIR / "common.py"
        )
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cls.common = module

    @classmethod
    def tearDownClass(cls) -> None:
        for name, saved in cls._saved_modules.items():
            if saved is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = saved

    def test_uses_meshopt(self) -> None:
        self.assertTrue(self.common.uses_meshopt(FIXTURES_DIR / "meshopt_basic.glb"))
        self.assertTrue(self.common.uses_meshopt(FIXTURES_DIR / "meshopt_external.gltf"))
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            plain = Path(tmp) / "plain.glb"
            dg.write_glb(plain, {"asset": {"version": "2.0"}}, b"")
            self.assertFalse(self.common.uses_meshopt(plain))
            self.assertFalse(self.common.uses_meshopt(Path(tmp) / "missing.glb"))
            bad = Path(tmp) / "bad.glb"
            bad.write_bytes(b"not a glb")
            self.assertFalse(self.common.uses_meshopt(bad))
            gltf = Path(tmp) / "plain.gltf"
            gltf.write_text(json.dumps({"asset": {"version": "2.0"}}), encoding="utf-8")
            self.assertFalse(self.common.uses_meshopt(gltf))

    def test_importable_path_cleans_temporary(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            temp_file = Path(tmp) / "decompressed.glb"
            temp_file.write_bytes(b"data")
            with mock.patch.object(
                self.common, "decompress_meshopt", return_value=temp_file
            ) as decompress:
                with self.common.importable_path(FIXTURES_DIR / "meshopt_basic.glb") as path:
                    self.assertEqual(path, temp_file)
                    self.assertTrue(path.is_file())
                decompress.assert_called_once()
            self.assertFalse(temp_file.exists())

    def test_importable_path_passthrough(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            original = Path(tmp) / "plain.obj"
            original.write_text("o test\n", encoding="utf-8")
            with mock.patch.object(self.common, "decompress_meshopt") as decompress:
                with self.common.importable_path(original) as path:
                    self.assertEqual(path, original)
                decompress.assert_not_called()

    def test_importable_path_cleans_on_error(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            temp_file = Path(tmp) / "decompressed.glb"
            temp_file.write_bytes(b"data")
            with mock.patch.object(
                self.common, "decompress_meshopt", return_value=temp_file
            ):
                with self.assertRaises(RuntimeError):
                    with self.common.importable_path(FIXTURES_DIR / "meshopt_basic.glb"):
                        raise RuntimeError("boom")
            self.assertFalse(temp_file.exists())

    def test_import_scene_gltf_uses_decompressed_file(self) -> None:
        imported = []
        fake_gltf = lambda *, filepath: imported.append(filepath)
        self.common.bpy.ops = types.SimpleNamespace(
            import_scene=types.SimpleNamespace(gltf=fake_gltf)
        )
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            temp_file = Path(tmp) / "decompressed.glb"
            temp_file.write_bytes(b"data")
            with mock.patch.object(
                self.common, "decompress_meshopt", return_value=temp_file
            ):
                self.common.import_scene_gltf(FIXTURES_DIR / "meshopt_basic.glb")
            self.assertEqual(imported, [str(temp_file)])
            self.assertFalse(temp_file.exists())

    def test_meshopt_python_override_and_errors(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            executable = Path(tmp) / "python3"
            executable.write_text("#!/bin/sh\n", encoding="utf-8")
            executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
            with mock.patch.dict(os.environ, {"MESHTOOLS_PYTHON": str(executable)}):
                self.assertEqual(self.common._meshopt_python(), str(executable))
            with mock.patch.dict(
                os.environ,
                {"MESHTOOLS_PYTHON": str(Path(tmp) / "missing"), "MESHTOOLS_ROOT": tmp},
            ):
                with mock.patch.object(self.common.os.path, "isfile", return_value=False):
                    with self.assertRaises(self.common.MeshToolsError) as ctx:
                        self.common._meshopt_python()
                    self.assertIn("meshopt", str(ctx.exception))

    def test_decompress_meshopt_reports_helper_failure(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            fake_python = Path(tmp) / "python3"
            fake_python.write_text("#!/bin/sh\necho boom >&2\nexit 2\n", encoding="utf-8")
            fake_python.chmod(fake_python.stat().st_mode | stat.S_IXUSR)
            source = Path(tmp) / "input.glb"
            source.write_bytes((FIXTURES_DIR / "meshopt_basic.glb").read_bytes())
            with mock.patch.dict(os.environ, {"MESHTOOLS_PYTHON": str(fake_python)}):
                with self.assertRaises(self.common.MeshToolsError) as ctx:
                    self.common.decompress_meshopt(source)
                self.assertIn("boom", str(ctx.exception))
            leftovers = list(Path(tmp).glob("*.meshopt-*"))
            self.assertEqual(leftovers, [])

    @unittest.skipUnless(HAS_MESHOPT, "meshopt package is only installed in the meshtools runtime")
    def test_decompress_meshopt_with_real_helper(self) -> None:
        with tempfile.TemporaryDirectory(prefix="meshopt-test-") as tmp:
            source = Path(tmp) / "input.glb"
            source.write_bytes((FIXTURES_DIR / "meshopt_basic.glb").read_bytes())
            with mock.patch.dict(os.environ, {"MESHTOOLS_PYTHON": sys.executable}):
                output = self.common.decompress_meshopt(source)
            try:
                doc, _ = dg.read_glb(output)
                self.assertNotIn("extensionsRequired", doc)
            finally:
                output.unlink(missing_ok=True)


class ManifestTests(unittest.TestCase):
    def test_meshtools_manifest_includes_python_helper(self) -> None:
        manifest = json.loads(
            (ROOT_DIR / "src" / "installer" / "dependencies.json").read_text(encoding="utf-8")
        )
        cfg = manifest["tools"]["meshtools"]
        self.assertNotIn("nodejs", cfg.get("requires") or [])
        required = cfg["runtime"]["required"]
        self.assertIn("usr/python/bin/python3", required)
        self.assertIn("usr/share/meshtools/scripts/decompress_glb.py", required)


if __name__ == "__main__":
    unittest.main()
