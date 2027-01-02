#!/usr/bin/env python3
"""Tests for the unified aigametools UI backend (mock mode, no real tools)."""

from __future__ import annotations

import glob
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import Any, cast
from unittest import mock

import server
import mock_tool


UI_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_TMP = os.path.abspath(os.path.join(UI_DIR, "..", "..", ".build-aigametools", "test-data"))
PNG_BYTES = mock_tool.png_bytes(8, 8)
GLB_BYTES = mock_tool.glb_bytes()
RIGGED_GLB_BYTES = mock_tool.glb_bytes(rigged=True)
ANIMATED_GLB_BYTES = mock_tool.glb_bytes(rigged=True, animated=True)


def _wav_bytes(seconds: float = 0.2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * int(8000 * seconds))
    return buffer.getvalue()


WAV_BYTES = _wav_bytes()


def _op_id(deps: Any, tool: str) -> str:
    for op in deps.operations.values():
        if op.get("tool") == tool:
            return str(op["id"])
    raise AssertionError(f"no operation for {tool}")


class UITestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.makedirs(BASE_TMP, exist_ok=True)
        cls.data_dir = tempfile.mkdtemp(prefix="ui-test-", dir=BASE_TMP)
        cls.workspace_dir = tempfile.mkdtemp(prefix="ui-workspace-", dir=BASE_TMP)
        cls.web_dir = tempfile.mkdtemp(prefix="ui-web-", dir=BASE_TMP)
        # Minimal compiled frontend so static-serving tests are deterministic.
        with open(os.path.join(cls.web_dir, "index.html"), "w", encoding="utf-8") as handle:
            handle.write("<!doctype html><html><body>aigametools workspace</body></html>")
        os.makedirs(os.path.join(cls.web_dir, "assets"), exist_ok=True)
        with open(os.path.join(cls.web_dir, "assets", "app.js"), "w", encoding="utf-8") as handle:
            handle.write("// app")
        cls.uploads_dir = os.path.join(cls.workspace_dir, ".aigametools", "uploads")
        cls.outputs_dir = os.path.join(cls.workspace_dir, ".aigametools", "outputs")
        cls.manager = server.JobManager(
            data_dir=cls.data_dir,
            ui_dir=UI_DIR,
            mock=True,
            workspace_dir=cls.workspace_dir,
        )
        cls.httpd = server.create_server("127.0.0.1", 0, cls.manager, UI_DIR, cls.web_dir)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"

    @classmethod
    def tearDownClass(cls) -> None:
        cls.manager.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.data_dir, ignore_errors=True)
        shutil.rmtree(cls.workspace_dir, ignore_errors=True)
        shutil.rmtree(cls.web_dir, ignore_errors=True)

    # ------------------------------------------------------------- helpers
    def request(
        self, method: str, path: str, payload=None, raw: bytes | None = None, headers=None
    ) -> tuple[int, bytes, dict[str, str]]:
        url = self.base + path
        data = raw
        hdrs = dict(headers or {})
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                body = resp.read()
                return resp.status, body, dict(resp.headers)
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read(), dict(exc.headers)

    def request_json(self, method: str, path: str, payload=None, raw=None, headers=None) -> tuple[int, Any]:
        status, body, _ = self.request(method, path, payload=payload, raw=raw, headers=headers)
        try:
            return status, json.loads(body.decode("utf-8"))
        except Exception:
            return status, body

    def submit(self, tool: str, values: dict, advanced: str = "") -> str:
        status, data = self.request_json(
            "POST", "/api/jobs", payload={"tool": tool, "values": values, "advanced": advanced}
        )
        self.assertEqual(status, 201, data)
        data = cast(dict[str, Any], data)
        return str(data["id"])

    def wait_status(self, job_id: str, statuses: set[str], timeout: float = 15.0) -> dict[str, Any]:
        deadline = time.time() + timeout
        last = {}
        while time.time() < deadline:
            status, data = self.request_json("GET", f"/api/jobs/{job_id}")
            self.assertEqual(status, 200, data)
            data = cast(dict[str, Any], data)
            last = data
            if data.get("status") in statuses:
                return data
            time.sleep(0.1)
        self.fail(f"job {job_id} did not reach {statuses}; last={last.get('status')}")

    # --------------------------------------------------------------- tests
    def test_vegetation_catalog_scopes_and_filters(self) -> None:
        records = [
            {"name": "English Oak", "kind": "tree", "variants": ["natural"], "tags": ["tree", "europe"]},
            {"name": "White Ash", "kind": "tree", "variants": ["old"], "tags": ["tree", "north-america"]},
            {"name": "Blue Fescue", "kind": "grass", "variants": ["natural"], "tags": ["grass"]},
            {"name": "Granite Boulder", "kind": "rock", "variants": ["natural"], "tags": ["rock", "boulder"]},
            {"name": "Fly Agaric", "kind": "fungus", "variants": ["natural"], "tags": ["fungus"]},
            {"name": "Fallen Oak Log", "kind": "debris", "variants": ["natural"], "tags": ["debris"]},
        ]

        def get(query: str = "") -> tuple[int, Any]:
            suffix = f"?{query}" if query else ""
            return self.request_json("GET", f"/api/vegetation/catalog{suffix}")

        with mock.patch.object(self.manager, "_vegetation_json", return_value=records):
            status, data = get()
            self.assertEqual(status, 200, data)
            self.assertEqual(data["scope"], "all")
            self.assertEqual(data["count"], 6)
            self.assertEqual(len(data["items"]), 6)
            self.assertEqual(data["kinds"], ["debris", "fungus", "grass", "rock", "tree"])

            status, plants = get("scope=plants")
            self.assertEqual(status, 200, plants)
            self.assertEqual(plants["count"], 3)
            self.assertEqual(plants["kinds"], ["grass", "tree"])
            self.assertEqual({item["kind"] for item in plants["items"]}, {"tree", "grass"})

            status, rocks = get("scope=rocks")
            self.assertEqual(status, 200, rocks)
            self.assertEqual(rocks["count"], 1)
            self.assertEqual(rocks["kinds"], ["rock"])
            self.assertEqual([item["name"] for item in rocks["items"]], ["Granite Boulder"])

            status, scenery = get("scope=scenery")
            self.assertEqual(status, 200, scenery)
            self.assertEqual(scenery["count"], 2)
            self.assertEqual(scenery["kinds"], ["debris", "fungus"])
            self.assertEqual(
                {item["kind"] for item in scenery["items"]}, {"fungus", "debris"}
            )

            status, filtered = get("scope=all&kind=rock")
            self.assertEqual(status, 200, filtered)
            self.assertEqual(filtered["count"], 1)
            self.assertEqual(filtered["kinds"], ["debris", "fungus", "grass", "rock", "tree"])

            status, paged = get("scope=plants&limit=1&offset=1")
            self.assertEqual(status, 200, paged)
            self.assertEqual(paged["count"], 3)
            self.assertEqual(len(paged["items"]), 1)

            status, bad = get("scope=unknown")
            self.assertEqual(status, 400, bad)

    def test_character_catalog_endpoint(self) -> None:
        status, data = self.request_json("GET", "/api/character/catalog")
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertEqual(data["kind"], "character-gnm")
        self.assertEqual(data["variants"]["body"]["identity_dim"], 352)
        self.assertEqual(len(data["presets"]), 8)
        self.assertEqual(data["presets"][0]["id"], "neutral")
        self.assertTrue(data["skin_tones"])
        self.assertTrue(data["eye_colors"])
        self.assertTrue(data["expressions"])

    def test_character_mock_job_artifacts(self) -> None:
        job_id = self.submit(
            "character.create",
            {"preset": "neutral", "seed": 42, "variant": "body", "exports": ["glb"]},
        )
        data = self.wait_status(job_id, {"done", "error"})
        self.assertEqual(data["status"], "done", data)
        names = {artifact["name"] for artifact in data.get("artifacts", [])}
        self.assertTrue(any(name.endswith(".glb") for name in names), names)

    def test_tools_pt_br_overlay_served(self) -> None:
        status, body, headers = self.request("GET", "/tools.pt-BR.json")
        self.assertEqual(status, 200)
        data = json.loads(body)
        self.assertIn("tools", data)
        self.assertEqual(data["categories"]["audio"]["label"], "Áudio")
        self.assertIn("json", headers.get("Content-Type", ""))

    def test_cli_meta(self) -> None:
        status, data = self.request_json("GET", "/api/cli/meta")
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertEqual(data["api_version"], 1)
        self.assertEqual(data["server_version"], server.APP_VERSION)
        self.assertEqual(data["outputs"], self.manager.outputs_dir)
        self.assertEqual(data["uploads"], self.manager.uploads_dir)

    def test_health_reports_app_version(self) -> None:
        status, data = self.request_json("GET", "/api/health")
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertEqual(data["version"], server.APP_VERSION)
        self.assertEqual(data["commit"], server.APP_COMMIT)
        self.assertEqual(data["tools_version"], self.manager.config.get("version"))
        version_file = Path(UI_DIR).parent.parent / "VERSION"
        self.assertEqual(server.APP_VERSION, version_file.read_text(encoding="utf-8").strip())

    def test_semver_comparison(self) -> None:
        self.assertEqual(server.compare_semver("1.0.0-alpha.10", "1.0.0-alpha.9"), 1)
        self.assertEqual(server.compare_semver("1.0.0-alpha.9", "1.0.0-alpha.10"), -1)
        self.assertEqual(server.compare_semver("v1.0.0-alpha.1", "1.0.0-alpha.1"), 0)
        self.assertEqual(server.compare_semver("1.0.0-alpha.1", "1.0.0-alpha"), 1)
        self.assertEqual(server.compare_semver("1.0.0", "1.0.0-alpha.99"), 1)
        self.assertEqual(server.compare_semver("1.0.0-alpha.1", "1.0.0-beta.1"), -1)
        self.assertEqual(server.compare_semver("1.0.1-alpha.0", "1.0.0"), 1)
        self.assertIsNone(server.compare_semver("dev", "1.0.0"))

    def test_update_check_selects_latest_prerelease_and_caches(self) -> None:
        class FakeResponse:
            def __init__(self, payload: Any) -> None:
                self.data = json.dumps(payload).encode("utf-8")

            def __enter__(self) -> "FakeResponse":
                return self

            def __exit__(self, *args: Any) -> bool:
                return False

            def read(self, limit: int = -1) -> bytes:
                return self.data if limit < 0 else self.data[:limit]

        cache_dir = tempfile.mkdtemp(prefix="ui-update-", dir=BASE_TMP)
        checker = server.UpdateChecker(
            cache_dir=cache_dir,
            current_version="1.0.0-alpha.0",
            repo="lvsouza/ai-game-tools",
        )
        releases = [
            {
                "tag_name": "v1.0.0-alpha.1",
                "name": "AIGameTools v1.0.0-alpha.1",
                "draft": False,
                "prerelease": True,
                "html_url": "https://github.com/lvsouza/ai-game-tools/releases/tag/v1.0.0-alpha.1",
                "published_at": "2026-12-24T12:00:00Z",
                "body": "### Features\n\n- Direct downloads",
                "assets": [
                    {
                        "name": "aigametools-1.0.0-alpha.1-linux-x86_64.appimage",
                        "browser_download_url": "https://github.com/lvsouza/ai-game-tools/releases/download/v1.0.0-alpha.1/aigametools-1.0.0-alpha.1-linux-x86_64.appimage",
                        "size": 123456,
                    },
                    {
                        "name": "aigametools-1.0.0-alpha.1-windows-x86_64.exe",
                        "browser_download_url": "https://github.com/lvsouza/ai-game-tools/releases/download/v1.0.0-alpha.1/aigametools-1.0.0-alpha.1-windows-x86_64.exe",
                        "size": 654321,
                    },
                    {"name": "missing-url"},
                ],
            },
            {
                "tag_name": "v1.0.0-alpha.9",
                "name": "Draft release",
                "draft": True,
                "prerelease": True,
                "html_url": "https://github.com/lvsouza/ai-game-tools/releases/tag/v1.0.0-alpha.9",
            },
            {
                "tag_name": "v0.9.0",
                "name": "Older release",
                "draft": False,
                "prerelease": False,
                "html_url": "https://github.com/lvsouza/ai-game-tools/releases/tag/v0.9.0",
            },
        ]
        previous_checker = self.manager.update_checker
        self.manager.update_checker = checker
        github_calls: list[str] = []
        real_urlopen = urllib.request.urlopen

        def fake_urlopen(target: Any, *args: Any, **kwargs: Any) -> Any:
            url = getattr(target, "full_url", str(target))
            if "api.github.com" in url:
                github_calls.append(url)
                return FakeResponse(releases)
            return real_urlopen(target, *args, **kwargs)

        try:
            with mock.patch.object(
                server.urllib.request,
                "urlopen",
                side_effect=fake_urlopen,
            ):
                status, first = self.request_json("GET", "/api/update")
                self.assertEqual(status, 200, first)
                self.assertEqual(first["source"], "github")
                self.assertTrue(first["update_available"])
                self.assertEqual(first["current"], "1.0.0-alpha.0")
                self.assertEqual(first["latest"], "1.0.0-alpha.1")
                self.assertEqual(first["latest_tag"], "v1.0.0-alpha.1")
                self.assertTrue(first["release_url"].endswith("/releases/tag/v1.0.0-alpha.1"))
                self.assertEqual(first["releases_url"], "https://github.com/lvsouza/ai-game-tools/releases")
                self.assertEqual(first["release_notes"], "### Features\n\n- Direct downloads")
                self.assertEqual(
                    [asset["name"] for asset in first["assets"]],
                    [
                        "aigametools-1.0.0-alpha.1-linux-x86_64.appimage",
                        "aigametools-1.0.0-alpha.1-windows-x86_64.exe",
                    ],
                )
                self.assertTrue(
                    first["assets"][0]["url"].endswith(
                        "/releases/download/v1.0.0-alpha.1/aigametools-1.0.0-alpha.1-linux-x86_64.appimage"
                    )
                )
                self.assertEqual(first["assets"][0]["size"], 123456)
                self.assertEqual(len(github_calls), 1)

                status, second = self.request_json("GET", "/api/update")
                self.assertEqual(status, 200, second)
                self.assertEqual(second["source"], "cache")
                self.assertTrue(second["update_available"])
                self.assertEqual(second["release_notes"], "### Features\n\n- Direct downloads")
                self.assertEqual(second["assets"], first["assets"])
                self.assertEqual(len(github_calls), 1)

            checker_current = server.UpdateChecker(
                cache_dir=cache_dir,
                current_version="1.0.0-alpha.1",
                repo="lvsouza/ai-game-tools",
            )
            self.assertFalse(checker_current.status()["update_available"])

            offline_dir = tempfile.mkdtemp(prefix="ui-update-offline-", dir=BASE_TMP)
            try:
                offline = server.UpdateChecker(
                    cache_dir=offline_dir,
                    current_version="1.0.0-alpha.0",
                    repo="lvsouza/ai-game-tools",
                )
                with mock.patch.object(
                    server.urllib.request, "urlopen", side_effect=OSError("offline")
                ):
                    result = offline.status()
                self.assertFalse(result["update_available"])
                self.assertIsNone(result["latest"])
                self.assertEqual(result["source"], "unavailable")
            finally:
                shutil.rmtree(offline_dir, ignore_errors=True)
        finally:
            self.manager.update_checker = previous_checker
            shutil.rmtree(cache_dir, ignore_errors=True)

    def test_system_metrics_parsers(self) -> None:
        self.assertEqual(
            server.parse_proc_stat("cpu  10 0 5 85 0 0 0 0 0 0\ncpu0 1 2 3 4\n"),
            (85, 100),
        )
        self.assertIsNone(server.parse_proc_stat("intr 1\n"))
        self.assertEqual(
            server.parse_meminfo("MemTotal:       1000 kB\nMemAvailable:    400 kB\n"),
            {"used": 600 * 1024, "total": 1000 * 1024, "percent": 60.0},
        )
        self.assertIsNone(server.parse_meminfo("MemTotal: 10 kB\n"))
        self.assertEqual(
            server.parse_cpuinfo("processor\t: 0\nmodel name\t: Intel(R) Core(TM) i7-14700\n"),
            "Intel(R) Core(TM) i7-14700",
        )
        self.assertIsNone(server.parse_cpuinfo("processor\t: 0\n"))

    def test_cpu_temperature_prefers_package_sensor(self) -> None:
        hwmons = ["/sys/class/hwmon/hwmon0", "/sys/class/hwmon/hwmon1"]
        files = {
            "/sys/class/hwmon/hwmon0/name": "nvme\n",
            "/sys/class/hwmon/hwmon0/temp1_input": "50000\n",
            "/sys/class/hwmon/hwmon0/temp1_label": "Composite\n",
            "/sys/class/hwmon/hwmon1/name": "coretemp\n",
            "/sys/class/hwmon/hwmon1/temp1_input": "70000\n",
            "/sys/class/hwmon/hwmon1/temp1_label": "Core 0\n",
            "/sys/class/hwmon/hwmon1/temp2_input": "82000\n",
            "/sys/class/hwmon/hwmon1/temp2_label": "Package id 0\n",
        }

        def fake_glob(pattern: str) -> list[str]:
            if pattern == "/sys/class/hwmon/hwmon*":
                return hwmons
            directory = os.path.dirname(pattern)
            return [
                path
                for path in files
                if os.path.dirname(path) == directory
                and os.path.basename(path).startswith("temp")
                and path.endswith("_input")
            ]

        with mock.patch("server.glob.glob", side_effect=fake_glob), mock.patch.object(
            server, "read_text", side_effect=lambda path: files.get(path, "")
        ):
            self.assertEqual(server.cpu_temperature(), 82.0)

    def test_cpu_usage_percent_uses_delta(self) -> None:
        saved = dict(server._CPU_SAMPLE)
        server._CPU_SAMPLE.update({"idle": 80, "total": 100})
        try:
            with mock.patch.object(
                server, "read_text", return_value="cpu 20 0 10 90 0 0 0 0 0 0\n"
            ):
                self.assertEqual(server.cpu_usage_percent(sample_interval=0), 50.0)
        finally:
            server._CPU_SAMPLE.clear()
            server._CPU_SAMPLE.update(saved)

    def test_amd_gpu_metrics_from_sysfs(self) -> None:
        device = "/sys/class/drm/card0/device"
        hwmon = f"{device}/hwmon/hwmon0"
        files = {
            f"{device}/vendor": "0x1002\n",
            f"{device}/gpu_busy_percent": "42\n",
            f"{device}/mem_info_vram_used": "1024\n",
            f"{device}/mem_info_vram_total": "2048\n",
            f"{hwmon}/temp1_input": "55000\n",
            f"{hwmon}/name": "amdgpu\n",
        }

        def fake_glob(pattern: str) -> list[str]:
            if pattern.endswith("/device"):
                return [device]
            if pattern.endswith("hwmon*"):
                return [hwmon]
            return []

        def fake_int(path: str) -> int | None:
            text = files.get(path, "").strip()
            return int(text) if text.isdigit() else None

        with mock.patch("server.glob.glob", side_effect=fake_glob), mock.patch.object(
            server, "read_text", side_effect=lambda path: files.get(path, "")
        ), mock.patch.object(server, "read_int", side_effect=fake_int):
            metrics = server.amd_gpu_metrics()
        self.assertIsNotNone(metrics)
        metrics = cast(dict[str, Any], metrics)
        self.assertEqual(metrics["vendor"], "amd")
        self.assertEqual(metrics["usage"], 42.0)
        self.assertEqual(metrics["vram_used"], 1024)
        self.assertEqual(metrics["vram_total"], 2048)
        self.assertEqual(metrics["temperature"], 55.0)

    def test_system_endpoint(self) -> None:
        payload = {
            "time": "2026-01-01T00:00:00Z",
            "cpu": {"usage": 12.5, "cores": 8},
            "ram": {"used": 100, "total": 200, "percent": 50.0},
            "gpu": {"available": False, "vendor": "none"},
        }
        with mock.patch.object(server, "system_metrics", return_value=payload):
            status, data = self.request_json("GET", "/api/system")
        self.assertEqual(status, 200, data)
        self.assertEqual(data, payload)

    def test_job_stream_ndjson(self) -> None:
        job = self.submit("audio.speak", {"text": "stream", "language": "pt"})
        status, body, headers = self.request("GET", f"/api/jobs/{job}/stream")
        self.assertEqual(status, 200, body)
        self.assertIn("ndjson", headers.get("Content-Type", ""))
        events = [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]
        types = [event["type"] for event in events]
        self.assertEqual(types[0], "snapshot", types)
        self.assertEqual(types[-1], "done", types)
        self.assertTrue(any(kind == "log" for kind in types), types)
        done = events[-1]
        self.assertEqual(done["status"], "done", done)
        self.assertTrue(done["artifacts"], done)
        self.assertEqual(done["progress"]["percent"], 100.0, done)

    def test_progress_parsers(self) -> None:
        tqdm = server.parse_line(" 12%|█▎        | 1/8 [00:02<00:17,  2.54s/it]")
        self.assertIsNotNone(tqdm)
        assert tqdm is not None
        self.assertAlmostEqual(tqdm.percent or 0, 12.5)
        self.assertEqual((tqdm.step, tqdm.steps), (1, 8))
        self.assertEqual(tqdm.rate, "2.54s/it")
        self.assertAlmostEqual(tqdm.eta or 0, 17.0)

        sdcpp = server.parse_line("\x1b[K  |====>     | 2/4 - 1.23s/it - ETA 00:03")
        self.assertIsNotNone(sdcpp)
        assert sdcpp is not None
        self.assertAlmostEqual(sdcpp.percent or 0, 50.0)
        self.assertEqual((sdcpp.step, sdcpp.steps), (2, 4))
        self.assertAlmostEqual(sdcpp.eta or 0, 3.0)

        marker = server.parse_line("[progress] 0.350 Sampling the shape")
        self.assertIsNotNone(marker)
        assert marker is not None
        self.assertAlmostEqual(marker.percent or 0, 35.0)
        self.assertEqual(marker.label, "Sampling the shape")

        self.assertIsNone(server.parse_line("plain log line"))
        self.assertIsNone(
            server.parse_line(
                "Loading checkpoint shards:  50%|█████     | 1/2 [00:00<00:00,  3.26it/s]"
            )
        )
        self.assertEqual(
            server.parse_phase(
                "audio.music",
                "2026-01-01 | INFO | acestep... - [service_generate] DiT diffusion via PyTorch (cpu)...",
            ),
            "Diffusion",
        )
        self.assertIsNone(server.parse_phase("audio.speak", "nothing here"))

    def test_progress_aggregation_across_phases(self) -> None:
        job: dict[str, Any] = {
            "tool": "model3d.shape",
            "phases": [
                {"label": "model3d.shape · background", "weight": 1.0},
                {"label": "model3d.shape · shape", "weight": 1.0},
            ],
            "command_index": 1,
            "started_ts": time.time() - 10,
            "phase_started": time.time() - 5,
            "progress": None,
        }
        self.manager._apply_progress(
            job, server.ProgressUpdate(percent=50.0, step=1, steps=2, eta=4.0)
        )
        progress = job["progress"]
        self.assertEqual(progress["percent"], 75.0)
        self.assertEqual(progress["phase_index"], 2)
        self.assertEqual(progress["phase_total"], 2)
        self.assertEqual(progress["eta_source"], "engine")
        self.assertGreaterEqual(progress["eta"], 4)

        # A phase label alone must not reset the percentage.
        self.manager._apply_progress(job, server.ProgressUpdate(label="Decoding audio"))
        self.assertEqual(job["progress"]["percent"], 75.0)
        self.assertEqual(job["progress"]["phase"], "Decoding audio")

    def test_job_progress_from_tqdm_stream(self) -> None:
        job_id = self.submit(
            "audio.effect",
            {"prompt": "rain", "mock_sleep": 0.05, "mock_progress": "tqdm"},
        )
        job = self.wait_status(job_id, {"done"})
        progress = job.get("progress") or {}
        self.assertEqual(progress.get("percent"), 100.0, progress)
        self.assertEqual(progress.get("steps"), 4, progress)
        self.assertEqual(progress.get("step"), 4, progress)
        flagged = [entry for entry in job["log"] if entry.get("progress")]
        self.assertGreaterEqual(len(flagged), 4, flagged)

    def test_job_progress_splits_carriage_returns(self) -> None:
        job_id = self.submit(
            "image.create",
            {"prompt": "progress", "mock_sleep": 0.05, "mock_progress": "sdcpp"},
        )
        job = self.wait_status(job_id, {"done"})
        flagged = [entry for entry in job["log"] if entry.get("progress")]
        texts = [entry["text"] for entry in flagged]
        self.assertGreaterEqual(len(texts), 4, texts)
        self.assertTrue(any("1/4" in text for text in texts), texts)
        self.assertTrue(any("4/4" in text for text in texts), texts)
        self.assertTrue(
            os.path.isfile(self.manager.progress_estimates_path),
            self.manager.progress_estimates_path,
        )

    def test_dependencies_status(self) -> None:
        status, data = self.request_json("GET", "/api/dependencies")
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertGreaterEqual(len(data["tools"]), 8)
        ids = {item["id"] for item in data["tools"]}
        self.assertIn("pipertts", ids)
        self.assertIn("trellis2model", ids)
        self.assertIn("animationcatalog", ids)
        localai = next(item for item in data["tools"] if item["id"] == "localai")
        self.assertIn("llama.cpp", localai["label"])
        self.assertEqual(localai["parts"]["runtime"]["status"], "missing")
        self.assertFalse(localai["parts"]["models"]["required"])
        self.assertEqual(localai["requires"], ["qwen3"])
        qwen3 = next(item for item in data["tools"] if item["id"] == "qwen3")
        self.assertEqual(qwen3["model"]["license"], "Apache-2.0")
        self.assertEqual(qwen3["parts"]["models"]["status"], "missing")
        pipertts = next(item for item in data["tools"] if item["id"] == "pipertts")
        self.assertEqual(pipertts["hardware"]["compute"], "cpu")
        trellis = next(item for item in data["tools"] if item["id"] == "trellis2model")
        self.assertEqual(trellis["hardware"]["compute"], "gpu")
        self.assertIn("rocm", trellis["hardware"]["backends"])
        self.assertEqual(trellis["hardware"]["min_vram_gb"], 6)
        self.assertIn("birefnet", trellis["requires"])
        self.assertNotIn("model3d.background", trellis["ui_tools"])
        birefnet = next(item for item in data["tools"] if item["id"] == "birefnet")
        self.assertEqual(birefnet["ui_tools"], ["model3d.background"])
        self.assertEqual(birefnet["model"]["license"], "BiRefNet: MIT")
        self.assertEqual(birefnet["hardware"]["min_vram_gb"], 4)
        self.assertIsNone(data.get("active"))

    def test_installer_staged_assets_are_strict_and_target_env(self) -> None:
        import importlib.util

        installer_path = os.path.abspath(os.path.join(UI_DIR, "..", "installer", "installer.py"))
        spec = importlib.util.spec_from_file_location("installer_unit_test", installer_path)
        self.assertIsNotNone(spec)
        module = importlib.util.module_from_spec(cast(Any, spec))
        cast(Any, spec).loader.exec_module(module)
        manifest_path = os.path.join(UI_DIR, "..", "installer", "dependencies.json")
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        tool_cfg = manifest["tools"]["localai"]

        base = tempfile.mkdtemp(prefix="installer-assets-test-", dir=BASE_TMP)
        try:
            assets = Path(base) / "installers"
            (assets / "localai").mkdir(parents=True)
            (assets / "localai" / "assetnamer").write_text("#!/bin/sh\n", encoding="utf-8")
            (assets / "localai" / "licenses").mkdir()
            (assets / "common").mkdir(parents=True)
            tool_assets, common = module.prepare_assets(
                "localai", tool_cfg, Path(base) / "data", assets, None
            )
            self.assertEqual(tool_assets, assets.resolve())
            self.assertEqual(common, (assets / "common").resolve())

            shutil.rmtree(assets / "localai")
            with self.assertRaises(RuntimeError) as caught:
                module.prepare_assets("localai", tool_cfg, Path(base) / "data", assets, None)
            self.assertIn("missing in", str(caught.exception))
            self.assertIn("localai/assetnamer", str(caught.exception))
            self.assertNotIn("/opt/src", str(caught.exception))
        finally:
            shutil.rmtree(base, ignore_errors=True)

        catalog_cfg = manifest["tools"]["animationcatalog"]["models"]
        with mock.patch.dict(
            os.environ, {"AIGAMETOOLS_ANIMATION_CATALOG_DIR": base}, clear=False
        ):
            target = module.resolve_part_target(Path("/data"), Path("/data/runtimes"), catalog_cfg)
            self.assertEqual(str(target), str(Path(base).resolve()))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AIGAMETOOLS_ANIMATION_CATALOG_DIR", None)
            target = module.resolve_part_target(Path("/data"), Path("/data/runtimes"), catalog_cfg)
            self.assertEqual(str(target), "/data/animation-catalog")

    def test_stage_installer_assets_covers_manifest(self) -> None:
        root = os.path.abspath(os.path.join(UI_DIR, "..", ".."))
        script = os.path.join(root, "build", "stage-installer-assets.py")
        manifest_path = os.path.join(root, "src", "installer", "dependencies.json")
        with open(manifest_path, encoding="utf-8") as handle:
            manifest = json.load(handle)
        dest = tempfile.mkdtemp(prefix="stage-installers-test-", dir=BASE_TMP)
        try:
            proc = subprocess.run(
                [sys.executable, script, dest], capture_output=True, text=True, check=False
            )
            self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
            for tool, cfg in manifest["tools"].items():
                for spec in cfg.get("assets") or []:
                    rel = str(spec.get("to") or "")
                    self.assertTrue(
                        os.path.exists(os.path.join(dest, rel)),
                        f"asset staged ausente: {tool}:{rel}",
                    )
            self.assertTrue(os.path.isfile(os.path.join(dest, "common", "constraints-common.txt")))
        finally:
            shutil.rmtree(dest, ignore_errors=True)

    def test_dev_seed_symlinks_and_removal_markers(self) -> None:
        import importlib.util

        root = os.path.abspath(os.path.join(UI_DIR, "..", ".."))
        installer_path = os.path.join(root, "src", "installer", "installer.py")
        seed_path = os.path.join(root, "build", "dev-seed.py")
        spec = importlib.util.spec_from_file_location("installer_seed_test", installer_path)
        self.assertIsNotNone(spec)
        installer = importlib.util.module_from_spec(cast(Any, spec))
        cast(Any, spec).loader.exec_module(installer)
        spec2 = importlib.util.spec_from_file_location("dev_seed_test", seed_path)
        self.assertIsNotNone(spec2)
        seed = importlib.util.module_from_spec(cast(Any, spec2))
        cast(Any, spec2).loader.exec_module(seed)

        manifest = {
            "tools": {
                "pipertts": {
                    "runtime": {
                        "target": "runtimes/pipertts",
                        "required": ["usr/bin/pipertts"],
                    },
                    "models": {
                        "target": "tools/pipertts",
                        "required": ["voices/a.onnx"],
                    },
                },
                "animationcatalog": {
                    "models": {
                        "target": "animation-catalog",
                        "required": ["catalog.json"],
                    }
                },
            }
        }
        base = tempfile.mkdtemp(prefix="dev-seed-test-", dir=BASE_TMP)
        try:
            data = Path(base) / "state"
            runtimes = data / "runtimes"
            staging = Path(base) / "staging"
            staging_catalog = Path(base) / "staging-animation-catalog"
            (staging / "pipertts" / "usr" / "bin").mkdir(parents=True)
            (staging / "pipertts" / "usr" / "bin" / "pipertts").write_text("bin", encoding="utf-8")
            (staging / "pipertts" / "usr" / "share" / "pipertts" / "voices").mkdir(parents=True)
            voice = staging / "pipertts" / "usr" / "share" / "pipertts" / "voices" / "a.onnx"
            voice.write_text("voice", encoding="utf-8")
            staging_catalog.mkdir(parents=True)
            catalog = staging_catalog / "catalog.json"
            catalog.write_text("{}", encoding="utf-8")

            # Empty placeholder dirs (like old Docker mount points) are replaced.
            (runtimes / "pipertts").mkdir(parents=True)
            (data / "tools" / "pipertts" / "voices").mkdir(parents=True)

            created = seed.seed_state(data, runtimes, staging, staging_catalog, manifest)
            self.assertIn("runtime:pipertts", created)
            self.assertIn("models:pipertts/voices", created)
            self.assertIn("models:animationcatalog", created)
            self.assertTrue((runtimes / "pipertts").is_symlink())
            self.assertTrue((data / "tools" / "pipertts" / "voices").is_symlink())
            self.assertTrue((data / "animation-catalog").is_symlink())
            self.assertEqual((runtimes / "pipertts").resolve(), (staging / "pipertts").resolve())

            cfg = manifest["tools"]["pipertts"]
            writer = installer.EventWriter(False)
            installer.remove(manifest, "pipertts", "models", data, runtimes, writer)
            self.assertFalse((data / "tools" / "pipertts").exists())
            self.assertTrue(voice.is_file(), "removing models must not delete the staging")
            self.assertTrue((data / ".removed" / "pipertts.models").is_file())
            seed.seed_state(data, runtimes, staging, staging_catalog, manifest)
            self.assertFalse((data / "tools" / "pipertts" / "voices").exists())

            installer.remove(manifest, "pipertts", "runtime", data, runtimes, writer)
            self.assertFalse((runtimes / "pipertts").exists())
            self.assertTrue((staging / "pipertts" / "usr" / "bin" / "pipertts").is_file())
            self.assertTrue((data / ".removed" / "pipertts.runtime").is_file())
            seed.seed_state(data, runtimes, staging, staging_catalog, manifest)
            self.assertFalse((runtimes / "pipertts").exists())

            installer.remove(manifest, "animationcatalog", "models", data, runtimes, writer)
            self.assertFalse((data / "animation-catalog").exists())
            self.assertTrue(catalog.is_file(), "removing the catalog must not delete the staging")
            seed.seed_state(data, runtimes, staging, staging_catalog, manifest)
            self.assertFalse((data / "animation-catalog").exists())

            # Virtual redownload: the real recipe writes the real directory and clears the marker.
            recipes = Path(base) / "recipes"
            recipes.mkdir()
            recipe = recipes / "fake-piper-runtime.sh"
            recipe.write_text(
                "#!/usr/bin/env bash\nset -euo pipefail\nmkdir -p \"$TARGET/usr/bin\"\n"
                "printf bin > \"$TARGET/usr/bin/pipertts\"\n",
                encoding="utf-8",
            )
            assets = Path(base) / "assets"
            common = Path(base) / "common"
            assets.mkdir()
            common.mkdir()
            runtime_cfg = cfg["runtime"]
            runtime_cfg = {**runtime_cfg, "recipe": "fake-piper-runtime.sh"}
            cfg_with_recipe = {**cfg, "runtime": runtime_cfg}
            manifest_with_recipe = {"tools": {"pipertts": cfg_with_recipe}}
            installer.install_part(
                "pipertts", cfg_with_recipe, "runtime", runtime_cfg,
                recipes, data, runtimes, assets, common, None,
                "gfx1102", "1", writer, None,
            )
            self.assertFalse((data / ".removed" / "pipertts.runtime").exists())
            self.assertFalse((runtimes / "pipertts").is_symlink())
            self.assertTrue((runtimes / "pipertts" / "usr" / "bin" / "pipertts").is_file())
            seed.seed_state(data, runtimes, staging, staging_catalog, manifest_with_recipe)
            self.assertFalse((runtimes / "pipertts").is_symlink())
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_runtime_ready_checks_required_dependencies(self) -> None:
        deps = self.manager.dependencies
        old = {
            "data_dir": deps.data_dir,
            "runtimes_dir": deps.runtimes_dir,
            "manifest": deps._manifest,
        }
        base = tempfile.mkdtemp(prefix="deps-birefnet-", dir=BASE_TMP)
        try:
            data = Path(base) / "data"
            runtimes = data / "runtimes"
            with open(deps.manifest_path, encoding="utf-8") as handle:
                manifest = json.load(handle)
            deps.data_dir = str(data)
            deps.runtimes_dir = str(runtimes)
            deps._manifest = manifest

            def touch(root: Path, rel: str) -> None:
                path = root / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x", encoding="utf-8")

            touch(data / "tools" / "qwen3", "models/Qwen3-4B-Q8_0.gguf")
            for rel in manifest["tools"]["trellis2model"]["runtime"]["required"]:
                touch(runtimes / "trellis2model", rel)
            for rel in manifest["tools"]["trellis2model"]["models"]["required"]:
                touch(data / "tools" / "trellis2model", rel.replace("*", "snapshot"))

            missing = deps.missing_dependencies("model3d.shape")
            self.assertIn("birefnet:runtime", missing)
            self.assertIn("birefnet:models", missing)
            self.assertFalse(deps.runtime_ready("model3d.shape"))
            self.assertIn("BiRefNet", deps.missing_runtime_error("model3d.shape"))

            for rel in manifest["tools"]["birefnet"]["runtime"]["required"]:
                touch(runtimes / "birefnet", rel)
            for rel in manifest["tools"]["birefnet"]["models"]["required"]:
                touch(data / "tools" / "birefnet", rel.replace("*", "snapshot"))

            self.assertTrue(deps.runtime_ready("model3d.shape"))
            self.assertTrue(deps.runtime_ready("model3d.background"))
            blockers = deps.removal_blockers("birefnet")
            self.assertIn("trellis2model", [item["id"] for item in blockers])
        finally:
            deps.data_dir = old["data_dir"]
            deps.runtimes_dir = old["runtimes_dir"]
            deps._manifest = old["manifest"]
            shutil.rmtree(base, ignore_errors=True)

    def test_dependencies_unknown(self) -> None:
        status, data = self.request_json("GET", "/api/dependencies/nao-existe")
        self.assertEqual(status, 404, data)

    def test_dependencies_appimage_embedded(self) -> None:
        deps = self.manager.dependencies
        old_mode = deps.mode
        old_embedded = deps.embedded
        deps.mode = "appimage"
        deps.embedded = True
        try:
            status, data = self.request_json("GET", "/api/dependencies")
        finally:
            deps.mode = old_mode
            deps.embedded = old_embedded
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertEqual(data["mode"], "appimage")
        self.assertFalse(data["installable"])
        self.assertTrue(all(item["status"] == "embedded" for item in data["tools"]))

    def test_dependencies_appimage_shell_is_installable(self) -> None:
        deps = self.manager.dependencies
        old_mode = deps.mode
        deps.mode = "appimage"
        try:
            status, data = self.request_json("GET", "/api/dependencies")
        finally:
            deps.mode = old_mode
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertEqual(data["mode"], "appimage")
        self.assertTrue(data["installable"])
        self.assertFalse(data["embedded"])
        self.assertEqual(data["queue"], [])

    def test_dependencies_token_required(self) -> None:
        status, data = self.request_json(
            "POST",
            "/api/dependencies/trellis2model/install",
            payload={"parts": ["models"]},
        )
        self.assertEqual(status, 400, data)
        self.assertIn("token", str(data.get("error", "")).lower())

    def test_dependencies_queue_pause_resume_cancel(self) -> None:
        deps = self.manager.dependencies
        old = {
            "manifest_path": deps.manifest_path,
            "manifest": deps._manifest,
            "recipes_dir": deps.recipes_dir,
            "assets_dir": deps.assets_dir,
            "data_dir": deps.data_dir,
            "runtimes_dir": deps.runtimes_dir,
            "log_dir": deps.log_dir,
            "cancel_file": deps.cancel_file,
            "state_path": deps.state_path,
        }
        base = tempfile.mkdtemp(prefix="deps-queue-", dir=BASE_TMP)
        try:
            data = Path(base) / "data"
            runtimes = data / "runtimes"
            recipes = Path(base) / "recipes"
            assets = Path(base) / "installers"
            recipes.mkdir(parents=True)
            (assets / "common").mkdir(parents=True)
            (recipes / "fake-runtime.sh").write_text(
                "#!/usr/bin/env bash\nset -euo pipefail\n"
                'mkdir -p "$TARGET/usr/bin"\n'
                'printf x > "$TARGET/usr/bin/faketool"\n'
                "sleep 30\n",
                encoding="utf-8",
            )
            manifest = {
                "tools": {
                    "faketool": {
                        "label": "Fake",
                        "runtime": {
                            "label": "Runtime fake",
                            "size": 10,
                            "recipe": "fake-runtime.sh",
                            "target": "runtimes/faketool",
                            "required": ["usr/bin/faketool"],
                        },
                        "models": None,
                        "assets": [],
                    }
                }
            }
            manifest_path = Path(base) / "dependencies.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            deps.manifest_path = str(manifest_path)
            deps._manifest = manifest
            deps.recipes_dir = str(recipes)
            deps.assets_dir = str(assets)
            deps.data_dir = str(data)
            deps.runtimes_dir = str(runtimes)
            deps.log_dir = os.path.join(base, "logs")
            deps.cancel_file = os.path.join(base, "setup", "cancel")
            deps.state_path = os.path.join(base, "setup", "state.json")
            os.makedirs(deps.log_dir, exist_ok=True)

            def wait_for(predicate, timeout: float = 20.0) -> bool:
                deadline = time.time() + timeout
                while time.time() < deadline:
                    if predicate():
                        return True
                    time.sleep(0.05)
                return False

            deps.start_install("faketool", "runtime", None)
            self.assertTrue(
                wait_for(
                    lambda: any(
                        op.get("status") == "running"
                        for op in deps.operations.values()
                    )
                )
            )
            deps.pause("faketool")
            self.assertTrue(
                deps.operations
                and all(
                    op.get("status") == "paused"
                    for op in deps.operations.values()
                )
            )
            deps.resume("faketool")
            self.assertTrue(
                all(
                    op.get("status") == "running"
                    for op in deps.operations.values()
                )
            )
            deps.cancel("faketool")
            self.assertTrue(wait_for(lambda: not deps.operations))
            self.assertEqual(deps.history[0]["status"], "canceled")
            self.assertFalse((runtimes / "faketool" / ".installed.json").exists())
        finally:
            try:
                deps.stop()
            except Exception:
                pass
            deps.manifest_path = old["manifest_path"]
            deps._manifest = old["manifest"]
            deps.recipes_dir = old["recipes_dir"]
            deps.assets_dir = old["assets_dir"]
            deps.data_dir = old["data_dir"]
            deps.runtimes_dir = old["runtimes_dir"]
            deps.log_dir = old["log_dir"]
            deps.cancel_file = old["cancel_file"]
            deps.state_path = old["state_path"]
            shutil.rmtree(base, ignore_errors=True)

    def test_dependencies_parallel_downloads(self) -> None:
        deps = self.manager.dependencies
        old = {
            "manifest_path": deps.manifest_path,
            "manifest": deps._manifest,
            "recipes_dir": deps.recipes_dir,
            "assets_dir": deps.assets_dir,
            "data_dir": deps.data_dir,
            "runtimes_dir": deps.runtimes_dir,
            "log_dir": deps.log_dir,
            "cancel_file": deps.cancel_file,
            "state_path": deps.state_path,
        }
        base = tempfile.mkdtemp(prefix="deps-parallel-", dir=BASE_TMP)
        try:
            data = Path(base) / "data"
            runtimes = data / "runtimes"
            recipes = Path(base) / "recipes"
            assets = Path(base) / "installers"
            recipes.mkdir(parents=True)
            (assets / "common").mkdir(parents=True)
            manifest_tools: dict[str, Any] = {}
            for name in ("toola", "toolb"):
                (recipes / f"fake-{name}.sh").write_text(
                    "#!/usr/bin/env bash\nset -euo pipefail\n"
                    'mkdir -p "$TARGET/usr/bin"\n'
                    f'printf x > "$TARGET/usr/bin/{name}"\n'
                    "sleep 30\n",
                    encoding="utf-8",
                )
                manifest_tools[name] = {
                    "label": name,
                    "runtime": {
                        "label": f"{name} runtime",
                        "size": 10,
                        "recipe": f"fake-{name}.sh",
                        "target": f"runtimes/{name}",
                        "required": [f"usr/bin/{name}"],
                    },
                    "models": None,
                    "assets": [],
                }
            manifest = {"tools": manifest_tools}
            manifest_path = Path(base) / "dependencies.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            deps.manifest_path = str(manifest_path)
            deps._manifest = manifest
            deps.recipes_dir = str(recipes)
            deps.assets_dir = str(assets)
            deps.data_dir = str(data)
            deps.runtimes_dir = str(runtimes)
            deps.log_dir = os.path.join(base, "logs")
            deps.cancel_file = os.path.join(base, "setup", "cancel")
            deps.state_path = os.path.join(base, "setup", "state.json")
            os.makedirs(deps.log_dir, exist_ok=True)

            def wait_for(predicate, timeout: float = 20.0) -> bool:
                deadline = time.time() + timeout
                while time.time() < deadline:
                    if predicate():
                        return True
                    time.sleep(0.05)
                return False

            deps.start_install("toola", "runtime", None)
            deps.start_install("toolb", "runtime", None)
            self.assertTrue(
                wait_for(
                    lambda: len(deps.operations) == 2
                    and len(deps.procs) == 2
                    and all(
                        op.get("status") == "running"
                        for op in deps.operations.values()
                    )
                )
            )
            self.assertTrue(all(proc.poll() is None for proc in deps.procs.values()))

            deps.pause("toola")
            self.assertEqual(deps.operations[_op_id(deps, "toola")]["status"], "paused")
            self.assertEqual(deps.operations[_op_id(deps, "toolb")]["status"], "running")

            deps.resume("toola")
            self.assertEqual(deps.operations[_op_id(deps, "toola")]["status"], "running")

            deps.cancel("toola")
            deps.cancel("toolb")
            self.assertTrue(wait_for(lambda: not deps.operations))
            statuses = {op["tool"]: op["status"] for op in deps.history[:2]}
            self.assertEqual(statuses, {"toola": "canceled", "toolb": "canceled"})
        finally:
            try:
                deps.stop()
            except Exception:
                pass
            deps.manifest_path = old["manifest_path"]
            deps._manifest = old["manifest"]
            deps.recipes_dir = old["recipes_dir"]
            deps.assets_dir = old["assets_dir"]
            deps.data_dir = old["data_dir"]
            deps.runtimes_dir = old["runtimes_dir"]
            deps.log_dir = old["log_dir"]
            deps.cancel_file = old["cancel_file"]
            deps.state_path = old["state_path"]
            shutil.rmtree(base, ignore_errors=True)

    def test_dependencies_remove_blocked_by_dependent(self) -> None:
        deps = self.manager.dependencies
        old = {
            "manifest_path": deps.manifest_path,
            "manifest": deps._manifest,
            "runtimes_dir": deps.runtimes_dir,
        }
        base = tempfile.mkdtemp(prefix="deps-remove-", dir=BASE_TMP)
        try:
            data = Path(base) / "data"
            runtimes = data / "runtimes"
            manifest = {
                "tools": {
                    "childtool": {
                        "label": "Child",
                        "runtime": {
                            "label": "Child runtime",
                            "size": 1,
                            "recipe": "fake-child.sh",
                            "target": "runtimes/childtool",
                            "required": ["usr/bin/childtool"],
                        },
                        "models": None,
                        "assets": [],
                    },
                    "parenttool": {
                        "label": "Parent",
                        "requires": ["childtool"],
                        "runtime": {
                            "label": "Parent runtime",
                            "size": 1,
                            "recipe": "fake-parent.sh",
                            "target": "runtimes/parenttool",
                            "required": ["usr/bin/parenttool"],
                        },
                        "models": None,
                        "assets": [],
                    },
                }
            }
            manifest_path = Path(base) / "dependencies.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            deps.manifest_path = str(manifest_path)
            deps._manifest = manifest
            deps.runtimes_dir = str(runtimes)
            target = runtimes / "childtool" / "usr" / "bin"
            target.mkdir(parents=True)
            (target / "childtool").write_text("x", encoding="utf-8")
            parent_target = runtimes / "parenttool" / "usr" / "bin"
            parent_target.mkdir(parents=True)
            (parent_target / "parenttool").write_text("x", encoding="utf-8")

            blockers = deps.removal_blockers("childtool")
            self.assertEqual([item["id"] for item in blockers], ["parenttool"])
            with self.assertRaises(ValueError) as ctx:
                deps.start_remove("childtool", "runtime")
            self.assertIn("Parent", str(ctx.exception))

            shutil.rmtree(runtimes / "parenttool")
            self.assertEqual(deps.removal_blockers("childtool"), [])
        finally:
            deps.manifest_path = old["manifest_path"]
            deps._manifest = old["manifest"]
            deps.runtimes_dir = old["runtimes_dir"]
            shutil.rmtree(base, ignore_errors=True)

    def test_dependencies_required_tools_install_first(self) -> None:
        deps = self.manager.dependencies
        old = {
            "manifest_path": deps.manifest_path,
            "manifest": deps._manifest,
            "recipes_dir": deps.recipes_dir,
            "assets_dir": deps.assets_dir,
            "data_dir": deps.data_dir,
            "runtimes_dir": deps.runtimes_dir,
            "log_dir": deps.log_dir,
            "cancel_file": deps.cancel_file,
            "state_path": deps.state_path,
        }
        base = tempfile.mkdtemp(prefix="deps-requires-", dir=BASE_TMP)
        try:
            data = Path(base) / "data"
            runtimes = data / "runtimes"
            recipes = Path(base) / "recipes"
            assets = Path(base) / "installers"
            recipes.mkdir(parents=True)
            (assets / "common").mkdir(parents=True)
            for name in ("childtool", "parenttool"):
                (recipes / f"fake-{name}.sh").write_text(
                    "#!/usr/bin/env bash\nset -euo pipefail\n"
                    f'mkdir -p "$TARGET/usr/bin"\n'
                    f'printf x > "$TARGET/usr/bin/{name}"\n'
                    f'printf {name} >> "$DATA/order.txt"\n',
                    encoding="utf-8",
                )
            manifest = {
                "tools": {
                    "childtool": {
                        "label": "Child",
                        "runtime": {
                            "label": "Child runtime",
                            "size": 1,
                            "recipe": "fake-childtool.sh",
                            "target": "runtimes/childtool",
                            "required": ["usr/bin/childtool"],
                        },
                        "models": None,
                        "assets": [],
                    },
                    "parenttool": {
                        "label": "Parent",
                        "requires": ["childtool"],
                        "runtime": {
                            "label": "Parent runtime",
                            "size": 1,
                            "recipe": "fake-parenttool.sh",
                            "target": "runtimes/parenttool",
                            "required": ["usr/bin/parenttool"],
                        },
                        "models": None,
                        "assets": [],
                    },
                }
            }
            manifest_path = Path(base) / "dependencies.json"
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            deps.manifest_path = str(manifest_path)
            deps._manifest = manifest
            deps.recipes_dir = str(recipes)
            deps.assets_dir = str(assets)
            deps.data_dir = str(data)
            deps.runtimes_dir = str(runtimes)
            deps.log_dir = os.path.join(base, "logs")
            deps.cancel_file = os.path.join(base, "setup", "cancel")
            deps.state_path = os.path.join(base, "setup", "state.json")
            os.makedirs(deps.log_dir, exist_ok=True)

            deps.start_install("parenttool", "runtime", None)
            deadline = time.time() + 30
            while time.time() < deadline:
                if (runtimes / "parenttool" / "usr" / "bin" / "parenttool").exists():
                    break
                time.sleep(0.05)
            order = (data / "order.txt").read_text(encoding="utf-8")
            self.assertEqual(order, "childtoolparenttool")
        finally:
            try:
                deps.stop()
            except Exception:
                pass
            deps.manifest_path = old["manifest_path"]
            deps._manifest = old["manifest"]
            deps.recipes_dir = old["recipes_dir"]
            deps.assets_dir = old["assets_dir"]
            deps.data_dir = old["data_dir"]
            deps.runtimes_dir = old["runtimes_dir"]
            deps.log_dir = old["log_dir"]
            deps.cancel_file = old["cancel_file"]
            deps.state_path = old["state_path"]
            shutil.rmtree(base, ignore_errors=True)

    def test_gpu_device_info_vendors(self) -> None:
        amd = server.gpu_device_info(kfd=True, dri=True, nvidia=False, arch="gfx1102")
        self.assertEqual(amd["vendor"], "amd")
        self.assertTrue(amd["gpu"])
        self.assertEqual(amd["arch"], "gfx1102")
        nvidia = server.gpu_device_info(kfd=False, dri=False, nvidia=True, arch="8.9")
        self.assertEqual(nvidia["vendor"], "nvidia")
        self.assertTrue(nvidia["gpu"])
        self.assertEqual(nvidia["arch"], "8.9")
        none = server.gpu_device_info(kfd=False, dri=False, nvidia=False, arch="")
        self.assertEqual(none["vendor"], "none")
        self.assertFalse(none["gpu"])

    def test_static_and_tools(self) -> None:
        status, body, headers = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"aigametools", body.lower())
        self.assertIn("text/html", headers.get("Content-Type", ""))
        status, data = self.request_json("GET", "/api/tools")
        self.assertEqual(status, 200)
        data = cast(dict[str, Any], data)
        self.assertIn("audio.speak", data["tools"])
        self.assertIn("image.create", data["tools"])
        self.assertEqual(data["workspace"], self.workspace_dir)
        self.assertEqual(data["uploads_dir"], self.uploads_dir)
        self.assertEqual(data["outputs_dir"], self.outputs_dir)

    def test_ui_state_defaults_and_updates(self) -> None:
        status, data = self.request_json("GET", "/api/ui-state")
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertTrue(data["sidebars"]["config"])
        self.assertTrue(data["sidebars"]["assets"])
        self.assertTrue(data["random_seed"]["model3d.shape"])
        self.assertTrue(data["viewer"]["auto_rotate"])
        self.assertFalse(data["viewer"]["wireframe"])
        self.assertFalse(data["viewer"]["skeleton"])
        self.assertTrue(data["naming"]["auto"])
        self.assertIsNone(data["language"])
        self.assertEqual(data["onboarding"], {"done": False, "version": 0})

        status, data = self.request_json(
            "POST",
            "/api/ui-state",
            payload={
                "sidebars": {"assets": False},
                "random_seed": {"model3d.shape": False},
                "viewer": {"auto_rotate": False, "wireframe": True, "skeleton": True},
                "language": "pt-BR",
                "onboarding": {"done": True, "version": 1},
            },
        )
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertFalse(data["sidebars"]["assets"])
        self.assertFalse(data["random_seed"]["model3d.shape"])
        self.assertFalse(data["viewer"]["auto_rotate"])
        self.assertTrue(data["viewer"]["wireframe"])
        self.assertTrue(data["viewer"]["skeleton"])
        self.assertEqual(data["language"], "pt-BR")
        self.assertEqual(data["onboarding"], {"done": True, "version": 1})

        status, data = self.request_json("GET", "/api/ui-state")
        data = cast(dict[str, Any], data)
        self.assertFalse(data["sidebars"]["assets"])
        self.assertFalse(data["random_seed"]["model3d.shape"])
        self.assertFalse(data["viewer"]["auto_rotate"])
        self.assertTrue(data["viewer"]["wireframe"])
        self.assertTrue(data["viewer"]["skeleton"])
        self.assertEqual(data["language"], "pt-BR")
        self.assertEqual(data["onboarding"], {"done": True, "version": 1})

        status, data = self.request_json("POST", "/api/ui-state", payload={"language": "xx"})
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertEqual(data["language"], "pt-BR")

        status, data = self.request_json(
            "POST",
            "/api/ui-state",
            payload={"onboarding": {"done": "yes", "version": -3}},
        )
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertEqual(data["onboarding"], {"done": True, "version": 1})

        status, data = self.request_json(
            "POST", "/api/ui-state", payload={"onboarding": {"done": False}}
        )
        data = cast(dict[str, Any], data)
        self.assertEqual(data["onboarding"], {"done": False, "version": 1})

    def test_accept_language_localizes_api_errors(self) -> None:
        status, data = self.request_json("GET", "/api/jobs/does-not-exist")
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "Job not found")

        status, data = self.request_json(
            "GET", "/api/jobs/does-not-exist", headers={"Accept-Language": "pt-BR"}
        )
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "job não encontrado")

        status, data = self.request_json(
            "GET", "/api/jobs/does-not-exist", headers={"Accept-Language": "fr-FR,fr;q=0.9"}
        )
        self.assertEqual(status, 404)
        self.assertEqual(data["error"], "Job not found")

    def test_favorites_ui_state(self) -> None:
        job = "favorite-test-job"
        status, data = self.request_json(
            "POST", "/api/ui-state", payload={"favorites": {job: True}}
        )
        self.assertEqual(status, 200, data)
        self.assertTrue(data["favorites"].get(job))

        status, state = self.request_json("GET", "/api/ui-state")
        self.assertEqual(status, 200, state)
        self.assertTrue(state["favorites"].get(job))

        status, data = self.request_json(
            "POST", "/api/ui-state", payload={"favorites": {job: False}}
        )
        self.assertEqual(status, 200, data)
        self.assertNotIn(job, data["favorites"])

    def test_delete_job_without_files_and_favorite_cleanup(self) -> None:
        job = self.submit("image.create", {"prompt": "keep files", "mock_sleep": 0.1})
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done)
        artifact_paths = [str(item["path"]) for item in done["artifacts"] if item.get("path")]
        self.assertTrue(artifact_paths, done)
        job_dir = str(done["job_dir"])
        self.assertTrue(all(os.path.isfile(path) for path in artifact_paths))

        status, data = self.request_json(
            "POST", "/api/ui-state", payload={"favorites": {job: True}}
        )
        self.assertEqual(status, 200, data)

        status, data = self.request_json("DELETE", f"/api/jobs/{job}?delete_files=0")
        self.assertEqual(status, 200, data)

        status, data = self.request_json("GET", f"/api/jobs/{job}")
        self.assertEqual(status, 404, data)
        self.assertTrue(all(os.path.isfile(path) for path in artifact_paths))
        self.assertFalse(os.path.exists(os.path.join(job_dir, "meta.json")))

        status, state = self.request_json("GET", "/api/ui-state")
        self.assertEqual(status, 200, state)
        self.assertNotIn(job, state["favorites"])

        status, listing = self.request_json("GET", "/api/jobs")
        self.assertEqual(status, 200, listing)
        self.assertNotIn(job, {item["id"] for item in listing["jobs"]})

    def test_delete_job_with_files(self) -> None:
        job = self.submit("image.create", {"prompt": "remove files", "mock_sleep": 0.1})
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done)
        artifact_paths = [str(item["path"]) for item in done["artifacts"] if item.get("path")]
        self.assertTrue(artifact_paths, done)
        job_dir = str(done["job_dir"])
        self.assertTrue(os.path.isdir(job_dir))

        status, data = self.request_json("DELETE", f"/api/jobs/{job}?delete_files=1")
        self.assertEqual(status, 200, data)
        status, data = self.request_json("GET", f"/api/jobs/{job}")
        self.assertEqual(status, 404, data)
        self.assertFalse(os.path.exists(job_dir))
        self.assertTrue(all(not os.path.exists(path) for path in artifact_paths))

        status, data = self.request_json("DELETE", f"/api/jobs/{job}?delete_files=1")
        self.assertEqual(status, 404, data)

    def test_delete_active_job_is_rejected(self) -> None:
        job = self.submit("audio.effect", {"prompt": "rain", "mock_sleep": 8.0})
        self.wait_status(job, {"running"})
        status, data = self.request_json("DELETE", f"/api/jobs/{job}?delete_files=1")
        self.assertEqual(status, 409, data)
        status, data = self.request_json("POST", f"/api/jobs/{job}/cancel", payload={})
        self.assertEqual(status, 200, data)
        self.wait_status(job, {"canceled", "error", "done"}, timeout=15)

    def test_preprocessed_flags_skip_background(self) -> None:
        create_tool = self.manager.tools["model3d.create"]
        image_field = next(field for field in create_tool["fields"] if field["name"] == "image")
        self.assertTrue(image_field.get("remove_bg"))

        shape_tool = self.manager.tools["model3d.shape"]
        built = self.manager._build_commands(
            shape_tool,
            {
                "image": "/tmp/input.png",
                "mode": "staged",
                "shape_preprocessed": True,
                "seed": 42,
                "steps": 12,
                "texture_size": "2048",
                "faces": 200000,
            },
            "",
            "/tmp/job",
        )
        commands, output, _exec_tools = built
        self.assertIn("--no-background", commands[0])
        self.assertEqual(commands[1][1:2], ["texture"])

        built = self.manager._build_commands(
            shape_tool,
            {
                "image": "/tmp/input.png",
                "mode": "integrated",
                "generate_preprocessed": True,
                "seed": 42,
                "steps": 12,
                "texture_size": "2048",
                "decimation": 200000,
            },
            "",
            "/tmp/job",
        )
        commands, output, _exec_tools = built
        self.assertIn("--preprocessed", commands[0])

        texture_tool = self.manager.tools["model3d.texture"]
        built = self.manager._build_commands(
            texture_tool,
            {
                "texture_mode": "mesh",
                "mesh": "/tmp/mesh.glb",
                "reference_image": "/tmp/ref.png",
                "reference_preprocessed": True,
                "seed": 42,
            },
            "",
            "/tmp/job",
        )
        commands, output, _exec_tools = built
        self.assertEqual(commands[0][1:2], ["texture-mesh"])

    def test_shape_integrated_builds_generate_command(self) -> None:
        tool = self.manager.tools["model3d.shape"]
        built = self.manager._build_commands(
            tool,
            {
                "image": "/tmp/input.png",
                "mode": "integrated",
                "pipeline": "512",
                "seed": 42,
                "steps": 12,
                "texture_size": "2048",
                "decimation": 200000,
            },
            "",
            "/tmp/job",
        )
        commands, output, _exec_tools = built
        self.assertEqual(commands[0][1:2], ["generate"])
        self.assertIn(output, commands[0])

    def test_static_assets_are_served(self) -> None:
        status, body, headers = self.request("GET", "/assets/app.js")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"// app")
        self.assertIn("javascript", headers.get("Content-Type", ""))
        status, body, _ = self.request("GET", "/missing.js")
        self.assertEqual(status, 404)

    def test_spa_deep_routes_serve_index(self) -> None:
        for route in (
            "/3d/model3d.shape",
            "/animation/rig.create",
            "/audio/audio.speak?jobid=old-job",
            "/image/image.create",
        ):
            status, body, headers = self.request("GET", route)
            self.assertEqual(status, 200, route)
            self.assertIn(b"aigametools", body.lower())
            self.assertIn("text/html", headers.get("Content-Type", ""))
        status, _, _ = self.request("GET", "/desconhecido/rota")
        self.assertIn(status, (403, 404))

    def test_workspace_types_cover_all_tools_with_unique_icons(self) -> None:
        cfg = self.manager.config
        types = cfg.get("types") or []
        self.assertEqual([item["id"] for item in types], ["audio", "image", "3d", "animation"])
        covered = [tool_id for item in types for tool_id in item.get("tools", [])]
        self.assertEqual(len(covered), len(set(covered)), covered)
        self.assertEqual(set(covered), set(cfg.get("tools", {}).keys()))
        icons = [cfg["tools"][tool_id].get("ui", {}).get("icon") for tool_id in covered]
        self.assertTrue(all(icons), icons)
        self.assertEqual(len(icons), len(set(icons)), icons)

    def test_static_serves_catalog_glb(self) -> None:
        catalog_dir = os.path.join(self.web_dir, "animation-catalog", "human", "animations")
        os.makedirs(catalog_dir, exist_ok=True)
        with open(os.path.join(catalog_dir, "walk.glb"), "wb") as handle:
            handle.write(b"glTF")
        status, body, headers = self.request(
            "GET", "/animation-catalog/human/animations/walk.glb"
        )
        self.assertEqual(status, 200, body)
        self.assertEqual(headers.get("Content-Type"), "model/gltf-binary")
        self.assertEqual(body, b"glTF")

    def test_animation_catalog_assets(self) -> None:
        catalog_path = os.path.join(
            UI_DIR, "web", "public", "animation-catalog", "catalog.json"
        )
        if not os.path.isfile(catalog_path):
            self.skipTest("animation catalog not vendored")
        with open(catalog_path, encoding="utf-8") as handle:
            catalog = json.load(handle)
        clips = catalog.get("clips", [])
        self.assertEqual(len(clips), 342)
        base = os.path.dirname(catalog_path)
        for clip in clips:
            glb = os.path.join(base, clip["file"])
            thumb = os.path.join(
                base, clip["thumbnail"].removeprefix("/animation-catalog/")
            )
            self.assertTrue(os.path.isfile(glb), clip["file"])
            self.assertTrue(os.path.isfile(thumb), clip["thumbnail"])

    def test_file_range_requests(self) -> None:
        job = self.submit(
            "audio.speak",
            {"text": "oi", "language": "pt", "mock_sleep": 0.1},
        )
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        url = done["artifacts"][0]["url"]

        status, body, headers = self.request("GET", url)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Accept-Ranges"), "bytes")
        full = body

        status, body, headers = self.request("GET", url, headers={"Range": "bytes=0-3"})
        self.assertEqual(status, 206)
        self.assertEqual(body, full[:4])
        self.assertEqual(headers.get("Content-Range"), f"bytes 0-3/{len(full)}")

        status, body, headers = self.request("GET", url, headers={"Range": "bytes=4-"})
        self.assertEqual(status, 206)
        self.assertEqual(body, full[4:])

        status, body, headers = self.request("GET", url, headers={"Range": "bytes=-4"})
        self.assertEqual(status, 206)
        self.assertEqual(body, full[-4:])

        status, _, headers = self.request("GET", url, headers={"Range": f"bytes={len(full)}-"})
        self.assertEqual(status, 416)
        self.assertEqual(headers.get("Content-Range"), f"bytes */{len(full)}")

        status, body, _ = self.request(
            "GET", f"/api/jobs/{done['id']}/inputs/..%2fmeta.json", headers={"Range": "bytes=0-1"}
        )
        self.assertIn(status, (400, 403, 404))

    def test_static_blocks_disallowed_files(self) -> None:
        with open(os.path.join(self.web_dir, "secret.py"), "w", encoding="utf-8") as handle:
            handle.write("# nope")
        status, _, _ = self.request("GET", "/secret.py")
        self.assertIn(status, (403, 404))

    def test_static_blocks_traversal(self) -> None:
        status, _, _ = self.request("GET", "/..%2f..%2fserver.py")
        self.assertIn(status, (400, 403, 404))

    def test_upload(self) -> None:
        status, data = self.request_json(
            "POST", "/api/upload", raw=b"hello world", headers={"X-Filename": "hello.txt"}
        )
        self.assertEqual(status, 200, data)
        data = cast(dict[str, Any], data)
        self.assertTrue(os.path.isfile(data["path"]))
        self.assertEqual(data["size"], 11)
        self.assertTrue(data["path"].startswith(self.uploads_dir))

    def test_upload_deduplicates_same_content(self) -> None:
        payload = b"dedupe-me"
        status, first = self.request_json(
            "POST", "/api/upload", raw=payload, headers={"X-Filename": "dedupe.png"}
        )
        self.assertEqual(status, 200, first)
        status, second = self.request_json(
            "POST", "/api/upload", raw=payload, headers={"X-Filename": "dedupe.png"}
        )
        self.assertEqual(status, 200, second)
        first = cast(dict[str, Any], first)
        second = cast(dict[str, Any], second)
        self.assertEqual(first["path"], second["path"])
        self.assertEqual(len(glob.glob(os.path.join(self.uploads_dir, "*-dedupe.png"))), 1)

    def test_attach_reuses_job_artifact_without_copy(self) -> None:
        job = self.submit("image.create", {"prompt": "attach", "mock_sleep": 0.05})
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        artifact = next(item for item in done["artifacts"] if item["type"] == "image")
        before = set(glob.glob(os.path.join(self.uploads_dir, "*")))
        status, attached = self.request_json(
            "POST",
            "/api/assets/attach",
            payload={"job_id": done["id"], "artifact": artifact["name"]},
        )
        self.assertEqual(status, 200, attached)
        attached = cast(dict[str, Any], attached)
        self.assertEqual(attached["path"], artifact["path"])
        self.assertEqual(set(glob.glob(os.path.join(self.uploads_dir, "*"))), before)

    def test_attach_reuses_job_input(self) -> None:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=PNG_BYTES, headers={"X-Filename": "base.png"}
        )
        self.assertEqual(status, 200, upload)
        upload = cast(dict[str, Any], upload)
        job = self.submit(
            "image.edit",
            {"ref_image": upload["path"], "prompt": "edit", "mock_sleep": 0.05},
        )
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        status, attached = self.request_json(
            "POST", "/api/assets/attach", payload={"job_id": done["id"], "field": "ref_image"}
        )
        self.assertEqual(status, 200, attached)
        self.assertEqual(cast(dict[str, Any], attached)["path"], upload["path"])

    def test_accepts_multiple_reference_files(self) -> None:
        uploads = []
        for name in ("ref1.png", "ref2.png", "ref3.png"):
            status, upload = self.request_json(
                "POST", "/api/upload", raw=PNG_BYTES, headers={"X-Filename": name}
            )
            self.assertEqual(status, 200, upload)
            uploads.append(cast(dict[str, Any], upload))
        job = self.submit(
            "image.edit",
            {
                "ref_image": uploads[0]["path"],
                "ref_images": [uploads[1]["path"], uploads[2]["path"]],
                "prompt": "compose",
                "mock_sleep": 0.05,
            },
        )
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        status, body, _ = self.request(
            "GET", f"/api/jobs/{done['id']}/inputs/ref_images?index=1"
        )
        self.assertEqual(status, 200)
        with open(uploads[2]["path"], "rb") as handle:
            self.assertEqual(body, handle.read())
        status, attached = self.request_json(
            "POST",
            "/api/assets/attach",
            payload={"job_id": done["id"], "field": "ref_images", "index": 1},
        )
        self.assertEqual(status, 200, attached)
        self.assertEqual(cast(dict[str, Any], attached)["path"], uploads[2]["path"])
        status, data = self.request_json(
            "POST",
            "/api/assets/attach",
            payload={"job_id": done["id"], "field": "ref_images", "index": 2},
        )
        self.assertEqual(status, 400, data)
        status, _, _ = self.request(
            "GET", f"/api/jobs/{done['id']}/inputs/ref_images?index=2"
        )
        self.assertEqual(status, 404)

    def test_job_accepts_output_artifact_as_input(self) -> None:
        source = self.submit("image.create", {"prompt": "source", "mock_sleep": 0.05})
        source = self.wait_status(source, {"done", "error", "canceled"})
        self.assertEqual(source["status"], "done", source.get("error"))
        artifact = next(item for item in source["artifacts"] if item["type"] == "image")
        job = self.submit(
            "image.edit",
            {"ref_image": artifact["path"], "prompt": "reuse", "mock_sleep": 0.05},
        )
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        status, body, _ = self.request("GET", f"/api/jobs/{done['id']}/inputs/ref_image")
        self.assertEqual(status, 200)
        with open(artifact["path"], "rb") as handle:
            self.assertEqual(body, handle.read())

    def test_attach_rejects_unknown_targets(self) -> None:
        for payload in (
            {"job_id": "nope", "artifact": "x.png"},
            {"job_id": "nope", "field": "image"},
        ):
            status, data = self.request_json("POST", "/api/assets/attach", payload=payload)
            self.assertEqual(status, 400, (payload, data))
        source = self.submit("image.create", {"prompt": "reject", "mock_sleep": 0.05})
        source = self.wait_status(source, {"done", "error", "canceled"})
        for payload in (
            {"job_id": source["id"], "field": "prompt"},
            {"job_id": source["id"], "artifact": "missing.png"},
            {"job_id": source["id"]},
        ):
            status, data = self.request_json("POST", "/api/assets/attach", payload=payload)
            self.assertEqual(status, 400, (payload, data))

    def test_job_rejects_input_outside_allowed_folders(self) -> None:
        folder = tempfile.mkdtemp(prefix="ui-outside-", dir=BASE_TMP)
        outside = os.path.join(folder, "segredo.png")
        with open(outside, "wb") as handle:
            handle.write(b"secret")
        try:
            status, data = self.request_json(
                "POST",
                "/api/jobs",
                payload={
                    "tool": "image.edit",
                    "values": {"ref_image": outside, "prompt": "x"},
                },
            )
            self.assertEqual(status, 400, data)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_queue_is_serialized_and_artifacts_work(self) -> None:
        first = self.submit("audio.speak", {"text": "hello", "language": "pt", "mock_sleep": 1.2})
        self.wait_status(first, {"running"})
        second = self.submit("image.create", {"prompt": "cat", "mock_sleep": 0.2})
        queued = self.wait_status(second, {"queued", "running"})
        self.assertEqual(queued["status"], "queued")
        self.assertGreaterEqual(queued["queue_position"], 2)

        done1 = self.wait_status(first, {"done", "error", "canceled"})
        done2 = self.wait_status(second, {"done", "error", "canceled"})
        self.assertEqual(done1["status"], "done", done1.get("error"))
        self.assertEqual(done2["status"], "done", done2.get("error"))
        self.assertTrue(any(a["name"].endswith(".wav") for a in done1["artifacts"]))
        self.assertTrue(any(a["name"].endswith(".png") for a in done2["artifacts"]))

        artifact = done1["artifacts"][0]
        self.assertEqual(done1["outputs_dir"], self.outputs_dir)
        self.assertTrue(os.path.isfile(os.path.join(self.outputs_dir, artifact["name"])))
        self.assertFalse(glob.glob(os.path.join(done1["job_dir"], "*.wav")))
        self.assertFalse(glob.glob(os.path.join(done2["job_dir"], "*.png")))
        status, body, _ = self.request("GET", artifact["url"])
        self.assertEqual(status, 200)
        self.assertGreater(len(body), 100)

    def test_variants_appear_before_job_finishes(self) -> None:
        job = self.submit(
            "image.create",
            {
                "prompt": "variants",
                "batch": 3,
                "mock_sleep": 0.05,
                "mock_variant_sleep": 1.2,
            },
        )
        partial = None
        deadline = time.time() + 20
        while time.time() < deadline:
            status, data = self.request_json("GET", f"/api/jobs/{job}")
            self.assertEqual(status, 200, data)
            data = cast(dict[str, Any], data)
            if data.get("status") == "running" and data.get("artifacts"):
                partial = data
                break
            if data.get("status") in ("done", "error", "canceled", "interrupted"):
                break
            time.sleep(0.1)
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        self.assertIsNotNone(partial, "no variant was visible while the job was running")
        partial = cast(dict[str, Any], partial)
        self.assertLess(len(partial["artifacts"]), len(done["artifacts"]))
        urls = [item["url"] for item in done["artifacts"] if item["type"] == "image"]
        self.assertEqual(len(urls), 3, done["artifacts"])
        self.assertEqual(len(set(urls)), 3)
        self.assertFalse(glob.glob(os.path.join(done["job_dir"], "output*.png")))

    def test_partial_publish_skips_internal_and_unstable_files(self) -> None:
        job_dir = tempfile.mkdtemp(prefix="ui-partial-", dir=BASE_TMP)
        env = {
            "AIGAMETOOLS_NAMER_BIN": "/nonexistent/assetnamer",
            "AIGAMETOOLS_NAMER_MODEL": "/nonexistent/model.gguf",
        }
        try:
            with mock.patch.dict(os.environ, env, clear=False):
                job: dict[str, Any] = {
                    "id": "partial-" + os.path.basename(job_dir),
                    "tool": "model3d.shape",
                    "job_dir": job_dir,
                    "output": os.path.join(job_dir, "output.glb"),
                    "values": {},
                    "artifacts": [],
                }
                tool_cfg = self.manager.tools["model3d.shape"]
                published: dict[str, dict[str, Any]] = {}
                used: set[str] = set()
                stable: dict[str, tuple[int, int]] = {}

                shape = os.path.join(job_dir, "shape", "mock")
                os.makedirs(shape)
                with open(os.path.join(shape, "mesh.glb"), "wb") as handle:
                    handle.write(b"mesh")
                with open(os.path.join(shape, "thumbnail.png"), "wb") as handle:
                    handle.write(b"thumb")
                live = os.path.join(job_dir, ".live")
                os.makedirs(live)
                with open(os.path.join(live, "preview.png"), "wb") as handle:
                    handle.write(PNG_BYTES)

                self.manager._publish_ready_artifacts(job, tool_cfg, published, used, stable)
                time.sleep(0.02)
                self.manager._publish_ready_artifacts(job, tool_cfg, published, used, stable)
                self.assertEqual(published, {})
                self.assertEqual(job["artifacts"], [])

                texture = os.path.join(job_dir, "texture", "mock")
                os.makedirs(texture)
                with open(os.path.join(texture, "model.glb"), "wb") as handle:
                    handle.write(b"glb")
                self.manager._publish_ready_artifacts(job, tool_cfg, published, used, stable)
                self.assertEqual(published, {})
                time.sleep(0.02)
                self.manager._publish_ready_artifacts(job, tool_cfg, published, used, stable)
                self.assertIn(os.path.join("texture", "mock", "model.glb"), published)
                self.assertFalse(any(".live" in rel for rel in published))
                self.assertEqual(len(job["artifacts"]), 1)
        finally:
            shutil.rmtree(job_dir, ignore_errors=True)

    def test_live_preview_endpoint_and_cleanup(self) -> None:
        job_id = self.submit("image.create", {"prompt": "live", "mock_sleep": 1.2})
        deadline = time.time() + 10
        snapshot: dict[str, Any] = {}
        while time.time() < deadline:
            status, data = self.request_json("GET", f"/api/jobs/{job_id}")
            self.assertEqual(status, 200, data)
            snapshot = cast(dict[str, Any], data)
            if snapshot.get("status") == "running" and snapshot.get("job_dir"):
                break
            time.sleep(0.02)
        self.assertEqual(snapshot.get("status"), "running")
        job_dir = str(snapshot["job_dir"])
        live_dir = os.path.join(job_dir, ".live")
        os.makedirs(live_dir, exist_ok=True)
        preview_path = os.path.join(live_dir, "preview.png")
        with open(preview_path, "wb") as handle:
            handle.write(PNG_BYTES)
        status, data = self.request_json("GET", f"/api/jobs/{job_id}")
        self.assertEqual(status, 200, data)
        preview = cast(dict[str, Any], data).get("preview")
        self.assertIsInstance(preview, dict)
        preview = cast(dict[str, Any], preview)
        self.assertTrue(str(preview["url"]).endswith(f"/api/jobs/{job_id}/preview"))
        self.assertTrue(preview.get("version"))

        status, body, headers = self.request("GET", str(preview["url"]))
        self.assertEqual(status, 200)
        self.assertEqual(body, PNG_BYTES)
        self.assertEqual(headers.get("Content-Type"), "image/png")
        self.assertEqual(headers.get("Cache-Control"), "no-store")

        with open(preview_path, "wb") as handle:
            handle.write(PNG_BYTES[:24])
        status, body, _ = self.request("GET", str(preview["url"]))
        self.assertEqual(status, 200)
        self.assertEqual(body, PNG_BYTES)

        done = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        self.assertIsNone(done.get("preview"))
        self.assertFalse(os.path.exists(live_dir))
        self.assertEqual(
            self.request("GET", f"/api/jobs/{job_id}/preview")[0],
            404,
        )

    def test_artifacts_work_from_another_workspace(self) -> None:
        job = self.submit("image.create", {"prompt": "cat", "mock_sleep": 0.1})
        job = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(job["status"], "done", job.get("error"))
        artifact = next(item for item in job["artifacts"] if item.get("primary"))

        other_workspace = tempfile.mkdtemp(prefix="ui-other-workspace-", dir=BASE_TMP)
        other_manager = server.JobManager(
            data_dir=self.data_dir,
            ui_dir=UI_DIR,
            mock=True,
            workspace_dir=other_workspace,
        )
        other_httpd = server.create_server("127.0.0.1", 0, other_manager, UI_DIR, self.web_dir)
        other_port = other_httpd.server_address[1]
        other_thread = threading.Thread(target=other_httpd.serve_forever, daemon=True)
        other_thread.start()
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{other_port}{artifact['url']}", timeout=10
            ) as response:
                body = response.read()
                self.assertEqual(response.status, 200)
                self.assertGreater(len(body), 100)
        finally:
            other_manager.stop()
            other_httpd.shutdown()
            other_httpd.server_close()
            shutil.rmtree(other_workspace, ignore_errors=True)

    def make_fake_namer(self, mode: str = "ok") -> tuple[str, str, str, str]:
        base = tempfile.mkdtemp(prefix="fake-namer-", dir=BASE_TMP)
        script = os.path.join(base, "fake-namer.py")
        count_path = os.path.join(base, "calls.jsonl")
        model = os.path.join(base, "model.gguf")
        with open(model, "wb") as handle:
            handle.write(b"gguf")
        source = """#!/usr/bin/env python3
import json, os, re, sys
prompt = sys.stdin.read()
count = os.environ.get("FAKE_NAMER_COUNT", "")
if count:
    with open(count, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"prompt": prompt}) + "\\n")
mode = os.environ.get("FAKE_NAMER_MODE", "ok")
if mode == "fail":
    sys.exit(3)
if mode == "invalid":
    print("not a valid name!")
    sys.exit(0)
if mode == "gibberish":
    print("acienciasesguesesguesssgegssesgsgegsgegj")
    sys.exit(0)
if mode == "fail_assets" and "Asset:" in prompt:
    sys.exit(4)
candidate_match = re.search(r"Suggested faithful title: (.+)", prompt)
candidate = candidate_match.group(1).strip() if candidate_match else ""
if candidate.startswith("("):
    candidate = ""
if "Asset:" in prompt:
    print(candidate or "Brown Cow")
    sys.exit(0)
if "Job title:" in prompt or "Job identifier:" in prompt:
    if candidate:
        print(candidate)
    elif "mesh.lod" in prompt:
        print("Mesh LOD")
    else:
        print("Green Dragon")
    sys.exit(0)
print(candidate or "Fallback Title")
"""
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(source)
        os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return script, model, count_path, base

    def upload_mesh(self, name: str = "model.glb") -> str:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=GLB_BYTES, headers={"X-Filename": name}
        )
        self.assertEqual(status, 200, upload)
        return str(cast(dict[str, Any], upload)["path"])

    def naming_env(self, script: str, model: str, count: str, mode: str = "ok") -> dict[str, str]:
        return {
            "AIGAMETOOLS_NAMER_BIN": script,
            "AIGAMETOOLS_NAMER_MODEL": model,
            "FAKE_NAMER_COUNT": count,
            "FAKE_NAMER_MODE": mode,
        }

    def make_fake_prompt_ai(self) -> tuple[str, str, str, str]:
        base = tempfile.mkdtemp(prefix="fake-prompt-ai-", dir=BASE_TMP)
        script = os.path.join(base, "fake-llama.py")
        calls = os.path.join(base, "calls.jsonl")
        model = os.path.join(base, "model.gguf")
        with open(model, "wb") as handle:
            handle.write(b"gguf")
        source = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
log = os.environ.get("FAKE_PROMPT_CALLS", "")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"args": args}) + "\\n")
text = ""
system = ""
for i, arg in enumerate(args):
    if arg == "-p" and i + 1 < len(args):
        text = args[i + 1]
    elif arg == "-sys" and i + 1 < len(args):
        system = args[i + 1]
if "Translate the user's text" in system:
    print("translated_" + text)
else:
    print("improved_prompt")
"""
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(source)
        os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return script, model, calls, base

    @staticmethod
    def make_fake_native_cli() -> tuple[str, str, str]:
        base = tempfile.mkdtemp(prefix="fake-native-cli-", dir=BASE_TMP)
        script = os.path.join(base, "fake-aigametools.py")
        calls = os.path.join(base, "native.jsonl")
        source = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if "--help" in args:
    if os.environ.get("FAKE_NATIVE_HELP_FAIL") == "1":
        sys.exit(2)
    print("usage: format-input --prompt TEXT --lyrics TEXT --json")
    sys.exit(0)
log = os.environ.get("FAKE_NATIVE_CALLS", "")
if log:
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"args": args}) + "\\n")
print(json.dumps({"ok": True, "caption": "native_caption", "lyrics": "native_lyrics"}))
"""
        with open(script, "w", encoding="utf-8") as handle:
            handle.write(source)
        os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return script, calls, base

    def prompt_env(self, script: str, model: str, calls: str) -> dict[str, str]:
        return {
            "AIGAMETOOLS_PROMPT_BIN": script,
            "AIGAMETOOLS_NAMER_MODEL": model,
            "FAKE_PROMPT_CALLS": calls,
        }

    def test_ai_naming_names_job_and_each_media_asset(self) -> None:
        script, model, count, base = self.make_fake_namer()
        mesh = self.upload_mesh("brown cow.glb")
        env = self.naming_env(script, model, count)
        try:
            with mock.patch.dict(os.environ, env, clear=False):
                job = self.submit("mesh.lod", {"mesh": mesh, "mock_sleep": 0.05})
                done = self.wait_status(job, {"done", "error", "canceled"})
            self.assertEqual(done["status"], "done", done.get("error"))
            self.assertEqual(done["title"], "Brown Cow")
            self.assertEqual(done["title_source"], "ai")

            by_name = {str(item["name"]): item for item in done["artifacts"]}
            self.assertIn("brown_cow.glb", by_name)
            self.assertIn("brown_cow_lod1.glb", by_name)
            self.assertIn("brown_cow_normal_map.png", by_name)
            self.assertEqual(by_name["brown_cow.glb"].get("title"), "Brown Cow")
            self.assertEqual(
                by_name["brown_cow_lod1.glb"].get("title"), "Brown Cow (LOD 1)"
            )
            self.assertEqual(
                by_name["brown_cow_normal_map.png"].get("title"), "Brown Cow (Normal Map)"
            )
            lods = next(item for item in done["artifacts"] if item["name"].endswith("lods.json"))
            self.assertIsNone(lods.get("title"))
            self.assertFalse(lods.get("title_source"))
            self.assertIn(f"mesh-lod-{done['id']}", lods["name"])

            calls = []
            with open(count, encoding="utf-8") as handle:
                calls = [json.loads(line) for line in handle if line.strip()]
            self.assertEqual(len(calls), 2, calls)  # job + base asset; siblings are deterministic
            job_calls = [
                item
                for item in calls
                if item["prompt"].rstrip().endswith("Job title:")
                and "Asset:" not in item["prompt"]
            ]
            self.assertEqual(len(job_calls), 1)
            self.assertIn("Generates LOD levels", job_calls[0]["prompt"])
            self.assertIn("Suggested faithful title: Brown Cow", job_calls[0]["prompt"])
            asset_calls = [item for item in calls if "Asset:" in item["prompt"]]
            self.assertEqual(len(asset_calls), 1)
            self.assertFalse(any("lods.json: " in item["prompt"] for item in asset_calls))
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_ai_naming_respects_toggle_and_falls_back_without_model(self) -> None:
        script, model, count, base = self.make_fake_namer()
        try:
            status, data = self.request_json(
                "POST", "/api/ui-state", payload={"naming": {"auto": False}}
            )
            self.assertEqual(status, 200, data)
            self.assertFalse(data["naming"]["auto"])
            status, state = self.request_json("GET", "/api/ui-state")
            self.assertEqual(status, 200, state)
            self.assertFalse(state["naming"]["auto"])
            with mock.patch.dict(os.environ, self.naming_env(script, model, count), clear=False):
                job = self.submit("image.create", {"prompt": "a red fox", "mock_sleep": 0.05})
                done = self.wait_status(job, {"done", "error", "canceled"})
            self.assertEqual(done["status"], "done", done.get("error"))
            self.assertEqual(done["title"], "a red fox")
            self.assertIsNone(done.get("title_source"))
            artifact = done["artifacts"][0]
            self.assertIsNone(artifact.get("title"))
            self.assertTrue(artifact["name"].startswith(f"image-create-{done['id']}"))
            self.assertFalse(os.path.exists(count))
        finally:
            self.request_json("POST", "/api/ui-state", payload={"naming": {"auto": True}})
            shutil.rmtree(base, ignore_errors=True)

        # sem runtime/modelo instalado: usa o compositor programático, sem erro
        env = {
            "AIGAMETOOLS_NAMER_BIN": "/nonexistent/assetnamer",
            "AIGAMETOOLS_NAMER_MODEL": "/nonexistent/model.gguf",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            job = self.submit("image.create", {"prompt": "a blue whale", "mock_sleep": 0.05})
            done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        self.assertEqual(done["title"], "Blue Whale")
        self.assertEqual(done["title_source"], "programmatic")
        self.assertEqual(done["artifacts"][0].get("title"), "Blue Whale")
        self.assertEqual(done["artifacts"][0].get("title_source"), "programmatic")
        self.assertEqual(done["artifacts"][0]["name"], "blue_whale.png")

    def test_ai_naming_partial_failure_keeps_asset_fallback(self) -> None:
        script, model, count, base = self.make_fake_namer("fail_assets")
        try:
            with mock.patch.dict(
                os.environ, self.naming_env(script, model, count, "fail_assets"), clear=False
            ):
                job = self.submit(
                    "image.create", {"prompt": "a green dragon", "mock_sleep": 0.05}
                )
                done = self.wait_status(job, {"done", "error", "canceled"})
            self.assertEqual(done["status"], "done", done.get("error"))
            self.assertEqual(done["title"], "Green Dragon")
            self.assertEqual(done["title_source"], "ai")
            artifact = done["artifacts"][0]
            self.assertEqual(artifact.get("title"), "Green Dragon")
            self.assertEqual(artifact.get("title_source"), "programmatic")
            self.assertEqual(artifact["name"], "green_dragon.png")
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_ai_naming_duplicate_asset_slugs_are_deduplicated(self) -> None:
        script, model, count, base = self.make_fake_namer("duplicate")
        mesh = self.upload_mesh("brown cow.glb")
        try:
            with mock.patch.dict(
                os.environ, self.naming_env(script, model, count, "duplicate"), clear=False
            ):
                job = self.submit("mesh.lod", {"mesh": mesh, "mock_sleep": 0.05})
                done = self.wait_status(job, {"done", "error", "canceled"})
            self.assertEqual(done["status"], "done", done.get("error"))
            titles = sorted(
                str(item["title"]) for item in done["artifacts"] if item.get("title")
            )
            self.assertEqual(
                titles,
                ["Brown Cow", "Brown Cow (LOD 1)", "Brown Cow (Normal Map)"],
            )
            names = sorted(str(item["name"]) for item in done["artifacts"])
            self.assertIn("brown_cow.glb", names)
            self.assertIn("brown_cow_lod1.glb", names)
            self.assertIn("brown_cow_normal_map.png", names)
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_naming_module_normalization_and_asset_classification(self) -> None:
        import importlib.util

        naming_path = os.path.abspath(os.path.join(UI_DIR, "..", "lib", "naming.py"))
        spec = importlib.util.spec_from_file_location("naming_unit_module", naming_path)
        self.assertIsNotNone(spec)
        module = importlib.util.module_from_spec(cast(Any, spec))
        cast(Any, spec).loader.exec_module(module)
        self.assertEqual(module.normalize_name("brown_cow [end of text]\n"), "brown_cow")
        self.assertEqual(module.normalize_name("thinking\n\n\n\nbrown_cow\n"), "brown_cow")
        self.assertEqual(module.normalize_name('"brown cow"'), "brown_cow")
        self.assertIsNone(module.normalize_name("too_many_words_here_again"))
        self.assertIsNone(module.normalize_name("123"))
        self.assertIsNone(module.normalize_name("a"))
        self.assertEqual(module.normalize_title("Golden_Trumpet_Tree"), "Golden Trumpet Tree")
        self.assertEqual(module.normalize_title('"Red Fox in Snow"'), "Red Fox in Snow")
        self.assertIsNone(
            module.normalize_title("acienciasesguesesguesssgegssesgsgegsgegj")
        )
        self.assertEqual(module.slugify("Golden Trumpet Tree"), "golden_trumpet_tree")
        self.assertEqual(module.slugify("Ipê Amarelo"), "ipe_amarelo")
        self.assertEqual(module.humanize_slug("golden_trumpet_tree"), "Golden Trumpet Tree")
        self.assertIsNone(
            module.validate_title(
                "acienciasesguesesguesssgegssesgsgegsgegj",
                "Golden Trumpet Tree",
                "Species: Golden Trumpet Tree",
            )
        )
        self.assertEqual(
            module.validate_title(
                "Golden Trumpet Sapling",
                "Golden Trumpet Tree",
                "Species: Golden Trumpet Tree",
            ),
            "Golden Trumpet Sapling",
        )
        self.assertTrue(module.nameable_asset("image.create", "output.png", "image"))
        self.assertTrue(module.nameable_asset("mesh.lod", "model_lod0.glb", "model"))
        self.assertFalse(module.nameable_asset("model3d.shape", "shape/x/thumbnail.png", "image"))
        self.assertFalse(module.nameable_asset("mesh.lod", "lods.json", "file"))
        self.assertFalse(module.nameable_asset("model3d.shape", "background/x/rgba.png", "image"))
        self.assertTrue(module.nameable_asset("model3d.background", "background/x/rgba.png", "image"))

    def test_naming_module_templates_and_inputs(self) -> None:
        import importlib.util

        naming_path = os.path.abspath(os.path.join(UI_DIR, "..", "lib", "naming.py"))
        spec = importlib.util.spec_from_file_location("naming_template_module", naming_path)
        self.assertIsNotNone(spec)
        module = importlib.util.module_from_spec(cast(Any, spec))
        cast(Any, spec).loader.exec_module(module)

        self.assertEqual(
            module.render_template("Tool: {tool_id} {unknown}", {"tool_id": "image.create"}),
            "Tool: image.create",
        )
        self.assertEqual(module.enforce_base("other", "cow", "lod1"), "cow_lod1")
        self.assertEqual(module.enforce_base("cow_lod2", "cow", "lod1"), "cow_lod2")
        self.assertEqual(module.enforce_base("cow", "cow", "normal"), "cow_normal")

        tool_cfg = {
            "fields": [
                {"name": "prompt", "type": "textarea", "label": "Prompt"},
                {"name": "negative", "type": "textarea", "label": "Negative"},
                {"name": "steps", "type": "integer", "label": "Steps"},
                {"name": "duration", "type": "number", "label": "Duration"},
                {"name": "style", "type": "select", "label": "Style"},
                {"name": "source_job", "type": "job", "label": "Source job"},
            ]
        }
        values = {
            "prompt": "a brass lantern",
            "negative": "blurry, extra limbs",
            "steps": 12,
            "duration": 8,
            "style": "pixel",
            "source_job": "job-123",
        }
        descriptions, params = module._collect_inputs(
            tool_cfg, values, {"job-123": "haunted_house (a haunted house at night)"}
        )
        self.assertIn("Prompt: a brass lantern", descriptions)
        self.assertFalse(any("blurry" in item for item in descriptions))
        self.assertIn("Source job: haunted_house (a haunted house at night)", descriptions)
        self.assertFalse(any("job-123" in item for item in descriptions + params))
        self.assertNotIn("Steps=12", params)
        self.assertIn("Duration=8", params)
        self.assertIn("Style=pixel", params)

        job_prompt = module.build_job_prompt(
            "image.create",
            {"label": "Image creation", "category": "image", "description": "Text to image."},
            {"prompt": "a brass lantern", "steps": 12},
            [],
        )
        self.assertIn("Tool: Image creation (image.create)", job_prompt)
        self.assertIn("Text to image.", job_prompt)
        self.assertIn("Job title:", job_prompt)
        self.assertIn("Suggested faithful title: (not available)", job_prompt)
        self.assertNotIn("Steps", job_prompt)
        self.assertIn("Red Fox Sleeping in a Snowy Forest", job_prompt)
        self.assertNotIn("snake_case identifiers", job_prompt)

        tool_cfg = {
            "label": "Trees",
            "category": "model3d",
            "naming": {"primary": ["species"], "modifiers": ["variant"]},
            "fields": [
                {"name": "species", "type": "text", "label": "Species or model"},
                {"name": "variant", "type": "text", "label": "Variant"},
            ],
        }
        self.assertEqual(
            module.compose_programmatic_title(
                "vegetation.create",
                tool_cfg,
                {"species": "Golden Trumpet Tree", "variant": "natural"},
            ),
            "Golden Trumpet Tree",
        )
        self.assertEqual(
            module.compose_programmatic_title(
                "vegetation.create",
                tool_cfg,
                {"species": "Golden Trumpet Tree", "variant": "sapling"},
            ),
            "Golden Trumpet Tree (Sapling)",
        )
        self.assertEqual(
            module.compose_programmatic_title(
                "vegetation.tree",
                {},
                {"species": "Golden Trumpet Tree", "variant": "natural"},
            ),
            "Golden Trumpet Tree",
        )
        self.assertEqual(
            module.compose_programmatic_title(
                "image.create",
                {"label": "Image creation", "category": "image"},
                {"prompt": "um gato laranja dormindo em uma almofada azul"},
            ),
            "Gato laranja dormindo em uma almofada azul",
        )
        self.assertEqual(
            module.compose_programmatic_title(
                "image.create",
                {"label": "Image creation", "category": "image"},
                {"prompt": "a red fox sleeping in a snowy forest at night"},
            ),
            "Red Fox Sleeping in a Snowy Forest",
        )
        self.assertEqual(
            module.derive_job_title(
                "vegetation.create",
                tool_cfg,
                {"species": "Golden Trumpet Tree"},
            ),
            "Golden Trumpet Tree",
        )

    def test_prompt_defaults_and_overrides(self) -> None:
        status, defaults = self.request_json("GET", "/api/prompts/defaults")
        self.assertEqual(status, 200, defaults)
        defaults = cast(dict[str, Any], defaults)
        self.assertIn("{tool_id}", defaults["naming"]["job"])
        self.assertIn("job_name", defaults["naming"]["variables"]["asset"])
        self.assertTrue(defaults["translate"])
        self.assertIn("default", defaults["improve"])
        self.assertIn("image.create:prompt", defaults["improve"])

        status, state = self.request_json(
            "POST",
            "/api/ui-state",
            payload={
                "prompts": {
                    "naming": {"job": "CUSTOM JOB {tool_id} | {tool_label}"},
                    "translate": "CUSTOM TRANSLATE",
                    "improve": {
                        "default": "CUSTOM GUIDE",
                        "audio.effect:prompt": "CUSTOM SFX",
                    },
                }
            },
        )
        self.assertEqual(status, 200, state)
        state = cast(dict[str, Any], state)
        self.assertEqual(
            state["prompts"]["naming"]["job"], "CUSTOM JOB {tool_id} | {tool_label}"
        )
        self.assertEqual(state["prompts"]["translate"], "CUSTOM TRANSLATE")
        self.assertEqual(state["prompts"]["improve"]["audio.effect:prompt"], "CUSTOM SFX")

        # invalid values are ignored: wrong type, oversized text, invalid key
        status, state = self.request_json(
            "POST",
            "/api/ui-state",
            payload={
                "prompts": {
                    "naming": {"job": 42},
                    "translate": "x" * 5000,
                    "improve": {"not a key": "nope"},
                }
            },
        )
        self.assertEqual(status, 200, state)
        state = cast(dict[str, Any], state)
        self.assertEqual(
            state["prompts"]["naming"]["job"], "CUSTOM JOB {tool_id} | {tool_label}"
        )
        self.assertEqual(state["prompts"]["translate"], "CUSTOM TRANSLATE")
        self.assertNotIn("not a key", state["prompts"]["improve"])

        # an empty string resets that entry to the built-in default
        status, state = self.request_json(
            "POST",
            "/api/ui-state",
            payload={"prompts": {"naming": {"job": ""}, "improve": {"default": ""}}},
        )
        self.assertEqual(status, 200, state)
        state = cast(dict[str, Any], state)
        self.assertEqual(state["prompts"]["naming"]["job"], "")
        self.assertNotIn("default", state["prompts"]["improve"])
        self.assertEqual(state["prompts"]["improve"]["audio.effect:prompt"], "CUSTOM SFX")
        self.request_json(
            "POST",
            "/api/ui-state",
            payload={"prompts": {"translate": "", "improve": {"audio.effect:prompt": ""}}},
        )

    def test_ai_naming_uses_custom_template(self) -> None:
        script, model, count, base = self.make_fake_namer()
        mesh = self.upload_mesh()
        try:
            self.request_json(
                "POST",
                "/api/ui-state",
                payload={
                    "prompts": {
                        "naming": {"job": "NAME THIS: {tool_id} / {tool_description}"}
                    }
                },
            )
            with mock.patch.dict(os.environ, self.naming_env(script, model, count), clear=False):
                job = self.submit("mesh.lod", {"mesh": mesh, "mock_sleep": 0.05})
                done = self.wait_status(job, {"done", "error", "canceled"})
            self.assertEqual(done["status"], "done", done.get("error"))
            with open(count, encoding="utf-8") as handle:
                calls = [json.loads(line) for line in handle if line.strip()]
            job_prompt = next(
                item["prompt"] for item in calls if "NAME THIS:" in item["prompt"]
            )
            self.assertEqual(
                job_prompt,
                "NAME THIS: mesh.lod / Generates LOD levels in GLB (with optional normal map) "
                "and a lods.json for use in the game.",
            )
        finally:
            self.request_json(
                "POST", "/api/ui-state", payload={"prompts": {"naming": {"job": ""}}}
            )
            shutil.rmtree(base, ignore_errors=True)

    def test_prompt_translate_and_improve_use_local_ai_and_translate_first(self) -> None:
        script, model, calls, base = self.make_fake_prompt_ai()
        try:
            with mock.patch.dict(os.environ, self.prompt_env(script, model, calls), clear=False):
                status, data = self.request_json(
                    "POST", "/api/prompts/translate", payload={"text": "um gato"}
                )
                self.assertEqual(status, 200, data)
                self.assertEqual(data["text"], "translated_um gato")
                status, data = self.request_json(
                    "POST",
                    "/api/prompts/improve",
                    payload={"text": "um cao", "tool_id": "audio.effect", "field": "prompt"},
                )
                self.assertEqual(status, 200, data)
                self.assertEqual(data["text"], "improved_prompt")
                self.assertEqual(data["provider"], "localai")
            with open(calls, encoding="utf-8") as handle:
                entries = [json.loads(line) for line in handle if line.strip()]
            self.assertEqual(len(entries), 3, entries)
            def system_of(entry):
                args = entry["args"]
                return args[args.index("-sys") + 1]
            def text_of(entry):
                args = entry["args"]
                return args[args.index("-p") + 1]
            self.assertIn("Translate the user's text", system_of(entries[0]))
            self.assertIn("Translate the user's text", system_of(entries[1]))
            self.assertIn("MOSS SoundEffect", system_of(entries[2]))
            self.assertEqual(text_of(entries[1]), "um cao")
            self.assertEqual(text_of(entries[2]), "translated_um cao")
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_prompt_improve_prefers_native_acestep_and_falls_back(self) -> None:
        script, model, calls, base = self.make_fake_prompt_ai()
        native, native_calls, native_base = self.make_fake_native_cli()
        try:
            env = self.prompt_env(script, model, calls)
            env["FAKE_NATIVE_CALLS"] = native_calls
            with mock.patch.object(
                self.manager.runtime, "installed", return_value=True
            ), mock.patch.object(
                self.manager.runtime, "binary", return_value=native
            ), mock.patch.object(
                self.manager.runtime, "env_for", side_effect=lambda _tool: os.environ.copy()
            ), mock.patch.dict(os.environ, env, clear=False):
                status, data = self.request_json(
                    "POST",
                    "/api/prompts/improve",
                    payload={"text": "uma musica", "tool_id": "audio.music", "field": "prompt"},
                )
            self.assertEqual(status, 200, data)
            self.assertEqual(data["text"], "native_caption")
            self.assertEqual(data["provider"], "native")
            with open(calls, encoding="utf-8") as handle:
                local_entries = [json.loads(line) for line in handle if line.strip()]
            self.assertEqual(len(local_entries), 1)
            with open(native_calls, encoding="utf-8") as handle:
                native_entries = [json.loads(line) for line in handle if line.strip()]
            self.assertEqual(len(native_entries), 1)
            native_args = native_entries[0]["args"]
            self.assertIn("format-input", native_args)
            self.assertIn("translated_uma musica", native_args)

            with mock.patch.dict(
                os.environ, {**env, "FAKE_NATIVE_HELP_FAIL": "1"}, clear=False
            ):
                status, data = self.request_json(
                    "POST",
                    "/api/prompts/improve",
                    payload={"text": "outra musica", "tool_id": "audio.music", "field": "prompt"},
                )
            self.assertEqual(status, 200, data)
            self.assertEqual(data["provider"], "localai")
            self.assertEqual(data["text"], "improved_prompt")
        finally:
            shutil.rmtree(base, ignore_errors=True)
            shutil.rmtree(native_base, ignore_errors=True)

    def test_prompt_endpoints_validation_and_missing_ai(self) -> None:
        status, data = self.request_json("POST", "/api/prompts/translate", payload={"text": "  "})
        self.assertEqual(status, 400, data)
        script, model, calls, base = self.make_fake_prompt_ai()
        try:
            with mock.patch.dict(os.environ, self.prompt_env(script, model, calls), clear=False):
                status, data = self.request_json(
                    "POST",
                    "/api/prompts/improve",
                    payload={"text": "oi", "tool_id": "audio.music", "field": "bpm"},
                )
                self.assertEqual(status, 400, data)
                status, data = self.request_json(
                    "POST",
                    "/api/prompts/improve",
                    payload={"text": "oi", "tool_id": "nao.existe", "field": "prompt"},
                )
                self.assertEqual(status, 400, data)
        finally:
            shutil.rmtree(base, ignore_errors=True)
        env = {
            "AIGAMETOOLS_PROMPT_BIN": "/nonexistent/llama-completion",
            "AIGAMETOOLS_NAMER_MODEL": "/nonexistent/model.gguf",
            "AIGAMETOOLS_PROMPT_MODEL": "/nonexistent/model.gguf",
            "AIGAMETOOLS_TOOLS_DIR": os.path.join(BASE_TMP, "missing-tools"),
            "AIGAMETOOLS_RUNTIMES_DIR": os.path.join(BASE_TMP, "missing-runtimes"),
        }
        with mock.patch.dict(os.environ, env, clear=False):
            status, data = self.request_json(
                "POST", "/api/prompts/translate", payload={"text": "oi"}
            )
        self.assertEqual(status, 503, data)

    def test_prompt_actions_use_custom_prompts(self) -> None:
        script, model, calls, base = self.make_fake_prompt_ai()
        try:
            self.request_json(
                "POST",
                "/api/ui-state",
                payload={
                    "prompts": {
                        "translate": "CUSTOM TRANSLATE",
                        "improve": {"audio.effect:prompt": "CUSTOM SFX GUIDE"},
                    }
                },
            )
            with mock.patch.dict(os.environ, self.prompt_env(script, model, calls), clear=False):
                status, data = self.request_json(
                    "POST", "/api/prompts/translate", payload={"text": "um gato"}
                )
                self.assertEqual(status, 200, data)
                status, data = self.request_json(
                    "POST",
                    "/api/prompts/improve",
                    payload={"text": "um miado", "tool_id": "audio.effect", "field": "prompt"},
                )
                self.assertEqual(status, 200, data)
                self.assertEqual(data["provider"], "localai")
            with open(calls, encoding="utf-8") as handle:
                entries = [json.loads(line) for line in handle if line.strip()]
            systems = [
                entry["args"][entry["args"].index("-sys") + 1] for entry in entries
            ]
            self.assertEqual(len(systems), 3, entries)
            self.assertIn("CUSTOM TRANSLATE", systems[0])
            self.assertIn("CUSTOM TRANSLATE", systems[1])
            self.assertIn("CUSTOM SFX GUIDE", systems[2])
        finally:
            self.request_json(
                "POST",
                "/api/ui-state",
                payload={
                    "prompts": {
                        "translate": "",
                        "improve": {"audio.effect:prompt": ""},
                    }
                },
            )
            shutil.rmtree(base, ignore_errors=True)

    def test_job_title_is_derived_from_prompt(self) -> None:
        job = self.submit(
            "image.create",
            {"prompt": "  um gato laranja dormindo em uma almofada azul  ", "mock_sleep": 0.1},
        )
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        self.assertEqual(done["title"], "Gato laranja dormindo em uma almofada azul")
        self.assertTrue(done["artifacts"][0].get("path"))

    def test_programmatic_naming_vegetation_and_gibberish_fallback(self) -> None:
        script, model, count, base = self.make_fake_namer("gibberish")
        try:
            with mock.patch.dict(
                os.environ, self.naming_env(script, model, count, "gibberish"), clear=False
            ):
                job = self.submit(
                    "vegetation.create",
                    {
                        "species": "Golden Trumpet Tree",
                        "variant": "natural",
                        "mock_sleep": 0.05,
                    },
                )
                done = self.wait_status(job, {"done", "error", "canceled"})
            self.assertEqual(done["status"], "done", done.get("error"))
            self.assertEqual(done["title"], "Golden Trumpet Tree")
            self.assertEqual(done["title_source"], "programmatic")
            by_name = {str(item["name"]): item for item in done["artifacts"]}
            self.assertIn("golden_trumpet_tree.glb", by_name)
            self.assertEqual(by_name["golden_trumpet_tree.glb"].get("title"), "Golden Trumpet Tree")
            self.assertEqual(
                by_name["golden_trumpet_tree.glb"].get("title_source"), "programmatic"
            )
            self.assertIn("golden_trumpet_tree_png.png", by_name)
            self.assertEqual(
                by_name["golden_trumpet_tree_png.png"].get("title"),
                "Golden Trumpet Tree (PNG)",
            )
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_music_reference_audio_command_and_playback(self) -> None:
        fields = {
            field["name"]: field
            for field in self.manager.tools["audio.music"]["fields"]
        }
        self.assertEqual(fields["reference_audio"].get("group"), "primary")

        audio_bytes = b"RIFF....WAVEfmt fake-audio-reference"
        status, upload = self.request_json(
            "POST", "/api/upload", raw=audio_bytes, headers={"X-Filename": "referencia.wav"}
        )
        self.assertEqual(status, 200, upload)
        upload = cast(dict[str, Any], upload)
        path = upload["path"]

        values = {
            "prompt": "rock com referencia",
            "duration": 10,
            "reference_audio": path,
        }
        built = self.manager._build_commands(
            self.manager.tools["audio.music"], values, "", "/tmp/job"
        )
        commands, output, _exec_tools = built
        self.assertIn("--reference-audio", commands[0])
        self.assertIn(path, commands[0])

        values["mock_sleep"] = 0.05
        job = self.submit("audio.music", values)
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        self.assertEqual(done["values"]["reference_audio"], path)

        status, body, headers = self.request(
            "GET", f"/api/jobs/{done['id']}/inputs/reference_audio"
        )
        self.assertEqual(status, 200)
        self.assertEqual(body, audio_bytes)
        self.assertEqual(headers.get("Content-Type"), "audio/x-wav")
        status, body, headers = self.request(
            "GET",
            f"/api/jobs/{done['id']}/inputs/reference_audio",
            headers={"Range": "bytes=0-3"},
        )
        self.assertEqual(status, 206)
        self.assertEqual(body, audio_bytes[:4])
        self.assertEqual(headers.get("Content-Range"), f"bytes 0-3/{len(audio_bytes)}")

    def test_ai_naming_imported_client_artifact(self) -> None:
        script, model, count, base = self.make_fake_namer()
        try:
            with mock.patch.dict(os.environ, self.naming_env(script, model, count), clear=False):
                status, data = self.request_json(
                    "POST",
                    "/api/artifacts?tool=animation.create",
                    raw=ANIMATED_GLB_BYTES,
                    headers={
                        "X-Filename": "crowd.glb",
                        "X-Meta": urllib.parse.quote(json.dumps({"catalog_key": "human/walk"})),
                    },
                )
            self.assertEqual(status, 201, data)
            data = cast(dict[str, Any], data)
            self.assertEqual(data["title"], "Human Walk")
            self.assertEqual(data["title_source"], "ai")
            artifact = data["artifacts"][0]
            self.assertEqual(artifact["name"], "human_walk.glb")
            self.assertEqual(artifact["title"], "Human Walk")
            with open(count, encoding="utf-8") as handle:
                self.assertEqual(len([line for line in handle if line.strip()]), 2)
        finally:
            shutil.rmtree(base, ignore_errors=True)

    def test_missing_reference_file_rejected(self) -> None:
        status, data = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "audio.music",
                "values": {
                    "prompt": "rock",
                    "reference_audio": os.path.join(self.uploads_dir, "nao-existe.wav"),
                },
            },
        )
        self.assertEqual(status, 400, data)
        self.assertIn("not found", str(data.get("error", "")).lower())

    def test_cli_reference_input_resolves_from_workspace(self) -> None:
        ref_path = os.path.join(self.workspace_dir, "cli-ref.wav")
        with open(ref_path, "wb") as handle:
            handle.write(b"RIFF-cli-ref")
        job_id = "test-cli-reference"
        job = {
            "id": job_id,
            "tool": "audio.music",
            "origin": "cli",
            "workspace": self.workspace_dir,
            "job_dir": self.workspace_dir,
            "values": {"reference_audio": "cli-ref.wav"},
            "artifacts": [],
            "log": [],
            "log_version": 0,
        }
        with self.manager.lock:
            self.manager.jobs[job_id] = job
        try:
            resolved = self.manager.input_file(job_id, "reference_audio")
            self.assertIsNotNone(resolved, resolved)
            path, mime = cast(tuple[str, str], resolved)
            self.assertEqual(path, os.path.abspath(ref_path))
            self.assertEqual(mime, "audio/x-wav")
        finally:
            with self.manager.lock:
                self.manager.jobs.pop(job_id, None)
            os.unlink(ref_path)

    def test_input_file_serves_upload_across_workspaces(self) -> None:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=PNG_BYTES, headers={"X-Filename": "base.png"}
        )
        self.assertEqual(status, 200, upload)
        upload = cast(dict[str, Any], upload)
        job = self.submit(
            "image.edit",
            {"ref_image": upload["path"], "prompt": "deixe mais claro", "mock_sleep": 0.1},
        )
        done = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(done["status"], "done", done.get("error"))
        status, body, _ = self.request("GET", f"/api/jobs/{done['id']}/inputs/ref_image")
        self.assertEqual(status, 200)
        self.assertEqual(body, PNG_BYTES)
        status, _, _ = self.request("GET", f"/api/jobs/{done['id']}/inputs/prompt")
        self.assertIn(status, (400, 403, 404))
        status, _, _ = self.request("GET", f"/api/jobs/{done['id']}/inputs/..%2fmeta.json")
        self.assertIn(status, (400, 403, 404))

        other_workspace = tempfile.mkdtemp(prefix="ui-other-workspace-", dir=BASE_TMP)
        other_manager = server.JobManager(
            data_dir=self.data_dir,
            ui_dir=UI_DIR,
            mock=True,
            workspace_dir=other_workspace,
        )
        other_httpd = server.create_server("127.0.0.1", 0, other_manager, UI_DIR, self.web_dir)
        other_port = other_httpd.server_address[1]
        other_thread = threading.Thread(target=other_httpd.serve_forever, daemon=True)
        other_thread.start()
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{other_port}/api/jobs/{done['id']}/inputs/ref_image",
                timeout=10,
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(response.read(), PNG_BYTES)
        finally:
            other_manager.stop()
            other_httpd.shutdown()
            other_httpd.server_close()
            shutil.rmtree(other_workspace, ignore_errors=True)

    def test_run_process_cwd_override(self) -> None:
        job: dict[str, Any] = {
            "job_dir": self.data_dir,
            "log": [],
            "log_version": 0,
            "log_start": 0,
        }
        rc, err = self.manager._run_process(
            job, ["/bin/pwd"], os.environ.copy(), cwd=self.workspace_dir
        )
        self.assertEqual(rc, 0, err)
        texts = [entry.get("text", "") for entry in job["log"]]
        self.assertTrue(any(self.workspace_dir in text for text in texts), texts)

    def test_cli_primary_with_arbitrary_name_is_published(self) -> None:
        ws = tempfile.mkdtemp(prefix="cli-ws-", dir=self.workspace_dir)
        job_dir = tempfile.mkdtemp(prefix="cli-job-", dir=self.data_dir)
        for name, payload in (("cleaned.glb", b"glb"), ("cleaned.report.json", b"{}")):
            with open(os.path.join(job_dir, name), "wb") as handle:
                handle.write(payload)
        job = {
            "id": "test-cli-primary",
            "tool": "mesh.cleanup",
            "origin": "cli",
            "workspace": ws,
            "job_dir": job_dir,
            "output": os.path.join(ws, "cleaned.glb"),
            "artifacts": [],
        }
        tool_cfg = self.manager.tools["mesh.cleanup"]
        artifacts, errors = self.manager._publish_artifacts(job, tool_cfg)
        self.assertEqual(errors, [])
        models = [artifact for artifact in artifacts if artifact["type"] == "model"]
        self.assertEqual(len(models), 1, artifacts)
        self.assertTrue(models[0]["primary"])

    def test_jobs_pagination(self) -> None:
        # creates 3 finished jobs (fast mock)
        ids = [
            self.submit("image.create", {"prompt": "cat", "mock_sleep": 0.1})
            for _ in range(3)
        ]
        for job_id in ids:
            self.wait_status(job_id, {"done", "error", "canceled"})

        status, full = self.request_json("GET", "/api/jobs")
        self.assertEqual(status, 200)
        self.assertGreaterEqual(full["total"], 3)
        self.assertGreaterEqual(len(full["jobs"]), 3)

        # history page (terminals only), 2 at a time
        status, page1 = self.request_json(
            "GET", "/api/jobs?limit=2&offset=0&terminal=1"
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(page1["jobs"]), 2)
        self.assertLessEqual(page1["total"], full["total"])
        self.assertTrue(all(
            j["status"] in ("done", "error", "canceled", "interrupted")
            for j in page1["jobs"]
        ))
        self.assertTrue(all(
            j["id"] != page1["jobs"][0]["id"] for j in page1["jobs"][1:]
        ))

        status, page2 = self.request_json(
            "GET", "/api/jobs?limit=2&offset=2&terminal=1"
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(page2["jobs"]), min(2, page2["total"] - 2))
        self.assertTrue(all(
            j["id"] not in {j["id"] for j in page1["jobs"]} for j in page2["jobs"]
        ))
        # offsets diferentes nunca repetem item
        self.assertNotEqual(page1["jobs"][0]["id"], page2["jobs"][0]["id"])

    def test_asset_jobs_pagination_filters_and_favorites(self) -> None:
        image_ids = [
            self.submit("image.create", {"prompt": f"asset {index}", "mock_sleep": 0.05})
            for index in range(3)
        ]
        for job_id in image_ids:
            self.wait_status(job_id, {"done", "error", "canceled"})

        status, page1 = self.request_json(
            "GET", "/api/assets?limit=2&offset=0&filter=image&favorites=0"
        )
        self.assertEqual(status, 200, page1)
        self.assertEqual(len(page1["jobs"]), 2)
        self.assertGreaterEqual(page1["total"], 3)
        self.assertTrue(
            all(
                any(a.get("type") == "image" and not a.get("internal") for a in job["artifacts"])
                for job in page1["jobs"]
            ),
            page1["jobs"],
        )
        status, page2 = self.request_json(
            "GET", "/api/assets?limit=2&offset=2&filter=image&favorites=0"
        )
        self.assertEqual(status, 200, page2)
        self.assertTrue(page2["jobs"])
        self.assertTrue(
            {job["id"] for job in page1["jobs"]}.isdisjoint(
                {job["id"] for job in page2["jobs"]}
            )
        )

        favorite = image_ids[-1]
        status, data = self.request_json(
            "POST", "/api/ui-state", payload={"favorites": {favorite: True}}
        )
        self.assertEqual(status, 200, data)
        status, state = self.request_json("GET", "/api/ui-state")
        self.assertEqual(status, 200, state)
        favorites = state.get("favorites") or {}
        status, fav_page = self.request_json(
            "GET", "/api/assets?limit=100&offset=0&filter=image&favorites=1"
        )
        self.assertEqual(status, 200, fav_page)
        self.assertIn(favorite, {job["id"] for job in fav_page["jobs"]})
        self.assertTrue(all(job_id in favorites for job_id in (j["id"] for j in fav_page["jobs"])))
        self.request_json("POST", "/api/ui-state", payload={"favorites": {favorite: False}})

        status, upload = self.request_json(
            "POST", "/api/upload", raw=GLB_BYTES, headers={"X-Filename": "asset.glb"}
        )
        self.assertEqual(status, 200, upload)
        cleanup = self.submit("mesh.cleanup", {"mesh": upload["path"], "mock_sleep": 0.05})
        self.wait_status(cleanup, {"done", "error", "canceled"})
        status, files_page = self.request_json(
            "GET", "/api/assets?limit=100&offset=0&filter=file&favorites=0"
        )
        self.assertEqual(status, 200, files_page)
        self.assertNotIn(cleanup, {job["id"] for job in files_page["jobs"]})
        status, model_page = self.request_json(
            "GET", "/api/assets?limit=100&offset=0&filter=model&favorites=0"
        )
        self.assertEqual(status, 200, model_page)
        self.assertIn(cleanup, {job["id"] for job in model_page["jobs"]})

        status, _ = self.request_json("GET", "/api/assets?filter=invalid")
        self.assertEqual(status, 400)

    def test_cancel_running_job(self) -> None:
        job = self.submit("audio.effect", {"prompt": "rain", "mock_sleep": 8.0})
        self.wait_status(job, {"running"})
        status, data = self.request_json("POST", f"/api/jobs/{job}/cancel", payload={})
        self.assertEqual(status, 200)
        canceled = self.wait_status(job, {"canceled", "error", "done"}, timeout=15)
        self.assertEqual(canceled["status"], "canceled")

    def test_failure_is_reported(self) -> None:
        job = self.submit("audio.speak", {"text": "please fail", "language": "pt", "mock_sleep": 0.1})
        job = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(job["status"], "error")
        log = "\n".join(item["text"] for item in job["log"])
        self.assertIn("falha solicitada", log)

    def test_required_field(self) -> None:
        status, data = self.request_json("POST", "/api/jobs", payload={"tool": "audio.speak", "values": {}})
        self.assertEqual(status, 400)
        data = cast(dict[str, Any], data)
        self.assertFalse(data["ok"])

    def test_unknown_tool(self) -> None:
        status, data = self.request_json("POST", "/api/jobs", payload={"tool": "nope", "values": {}})
        self.assertEqual(status, 400)

    def test_all_tools_build_commands(self) -> None:
        for tool_id, tool in self.manager.tools.items():
            if (tool.get("ui") or {}).get("client"):
                continue
            values: dict[str, Any] = {}
            for field in tool.get("fields", []):
                if field.get("type") == "checkbox":
                    values[field["name"]] = field.get("default") is True
                elif field.get("default") is not None:
                    values[field["name"]] = field["default"]
                if field.get("required"):
                    values[field["name"]] = "/tmp/input.bin" if field.get("type") == "file" else "x"
            built = self.manager._build_commands(tool, values, "--extra 1", "/tmp/job")
            commands, output, _exec_tools = built
            self.assertTrue(commands, tool_id)
            first = commands[0]
            exec_spec = tool.get("exec") or {}
            exec_args = [str(item) for item in (exec_spec.get("args") or [])]
            self.assertEqual(first[1 : 1 + len(exec_args)], exec_args, tool_id)
            if exec_spec.get("tool"):
                self.assertIn(exec_spec["tool"], first[0], tool_id)
            if (tool.get("output") or {}).get("none"):
                self.assertNotIn(output, commands[-1], tool_id)
            else:
                self.assertIn(output, commands[-1], tool_id)
            self.assertIn("--extra", commands[-1], tool_id)

    def test_mock_all_tools(self) -> None:
        def upload(name: str, payload: bytes) -> str:
            status, body = self.request_json(
                "POST", "/api/upload", raw=payload, headers={"X-Filename": name}
            )
            self.assertEqual(status, 200, body)
            return str(cast(dict[str, Any], body)["path"])

        image_path = upload("input.png", PNG_BYTES)
        model_path = upload("input.glb", GLB_BYTES)
        rigged_path = upload("rigged.glb", RIGGED_GLB_BYTES)
        audio_path = upload("input.wav", WAV_BYTES)
        cases = {
            "audio.speak": {"text": "hello", "language": "pt"},
            "audio.music": {"prompt": "rock", "duration": 10},
            "audio.effect": {"prompt": "rain"},
            "audio.editor": {
                "audio": audio_path,
                "trim_start": 0.05,
                "cuts": json.dumps([{"start": 0.1, "end": 0.12}]),
                "gain_db": -3,
                "format": "wav",
            },
            "image.create": {"prompt": "cat"},
            "image.edit": {"ref_image": image_path, "prompt": "edit"},
            "model3d.create": {"image": image_path},
            "model3d.shape": {"image": image_path, "mode": "staged"},
            "model3d.texture": {
                "texture_mode": "mesh",
                "mesh": model_path,
                "reference_image": image_path,
            },
            "model3d.background": {"image": image_path, "dtype": "fp32"},
            "mesh.cleanup": {"mesh": model_path},
            "mesh.lod": {"mesh": model_path},
            "animation.retarget": {"target": rigged_path, "catalog": "horse/walk"},
            "animation.ardy": {"target": rigged_path, "prompt": "A person waves."},
            "rig.create": {"input": model_path},
        }
        for tool, values in cases.items():
            values = dict(values)
            values["mock_sleep"] = 0.05
            job = self.submit(tool, values)
            job = self.wait_status(job, {"done", "error", "canceled"})
            self.assertEqual(job["status"], "done", f"{tool}: {job.get('error')} {job.get('log')}")
            self.assertTrue(job["artifacts"], tool)

    def test_mesh_tools_publish_lods_and_reports(self) -> None:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=GLB_BYTES, headers={"X-Filename": "input.glb"}
        )
        self.assertEqual(status, 200, upload)
        path = cast(dict[str, Any], upload)["path"]

        cleanup = self.submit("mesh.cleanup", {"mesh": path, "mock_sleep": 0.05})
        cleanup = self.wait_status(cleanup, {"done", "error", "canceled"})
        self.assertEqual(cleanup["status"], "done", cleanup.get("error"))
        primary = next(a for a in cleanup["artifacts"] if a["primary"])
        self.assertTrue(primary["name"].endswith(".glb"), primary)
        self.assertFalse(primary.get("internal"))
        report = next(a for a in cleanup["artifacts"] if a["name"].endswith(".report.json"))
        self.assertTrue(report.get("internal"), report)

        lod = self.submit("mesh.lod", {"mesh": path, "mock_sleep": 0.05})
        lod = self.wait_status(lod, {"done", "error", "canceled"})
        self.assertEqual(lod["status"], "done", lod.get("error"))
        primary = next(a for a in lod["artifacts"] if a["primary"])
        self.assertTrue(primary["name"].endswith(".glb"), primary)
        self.assertFalse(primary.get("internal"))
        names = [a["name"] for a in lod["artifacts"]]
        self.assertGreaterEqual(sum(1 for n in names if n.endswith(".glb")), 2, names)
        self.assertTrue(any(n.endswith("lods.json") for n in names), names)
        self.assertTrue(any(n.endswith("_normal_map.png") for n in names), names)
        lods_meta = next(a for a in lod["artifacts"] if a["name"].endswith("lods.json"))
        self.assertTrue(lods_meta.get("internal"), lods_meta)
        normal = next(a for a in lod["artifacts"] if a["name"].endswith("_normal_map.png"))
        self.assertFalse(normal.get("internal"), normal)

    def test_client_artifact_import_and_bone_presets(self) -> None:
        status, preset = self.request_json(
            "POST",
            "/api/presets/bonemap",
            payload={"name": "skin->mixamo", "map": {"bone_0": "mixamorig:Hips"}},
        )
        self.assertEqual(status, 201, preset)
        preset = cast(dict[str, Any], preset)
        self.assertEqual(preset["map"], {"bone_0": "mixamorig:Hips"})

        status, data = self.request_json("GET", "/api/presets/bonemap")
        self.assertEqual(status, 200, data)
        presets = cast(dict[str, Any], data)["presets"]
        self.assertEqual(len(presets), 1)
        self.assertEqual(presets[0]["name"], "skin->mixamo")

        status, body, _ = self.request(
            "POST",
            "/api/artifacts?tool=animation.create",
            raw=ANIMATED_GLB_BYTES,
            headers={"X-Filename": "animado.glb"},
        )
        self.assertEqual(status, 201, body)
        job = json.loads(body.decode("utf-8"))
        self.assertEqual(job["status"], "done")
        self.assertTrue(job["artifacts"])
        self.assertEqual(job["artifacts"][0]["type"], "model")
        self.assertTrue(job["artifacts"][0]["name"].endswith(".glb"))

        # client tool does not accept a CLI job
        status, body = self.request_json(
            "POST",
            "/api/jobs",
            payload={"tool": "animation.create", "values": {}, "advanced": ""},
        )
        self.assertEqual(status, 400)

        status, body, _ = self.request("DELETE", f"/api/presets/bonemap/{preset['id']}")
        self.assertEqual(status, 200, body)

    def test_rig_manual_cli_runtime_mapping(self) -> None:
        self.assertEqual(self.manager._fetch_tool_for("rig.manual"), "meshtools")
        self.assertEqual(self.manager._fetch_tool_for("animation.ardy"), "ardy")
        self.assertEqual(self.manager._fetch_tool_for("model3d.background"), "birefnet")
        self.assertEqual(self.manager._fetch_tool_for("model3d.shape"), "trellis2model")

    def test_rig_manual_artifact_import(self) -> None:
        status, body, _ = self.request(
            "POST",
            "/api/artifacts?tool=rig.manual",
            raw=RIGGED_GLB_BYTES,
            headers={"X-Filename": "personagem-rigged.glb", "X-Meta": "{}"},
        )
        self.assertEqual(status, 201, body)
        job = json.loads(body.decode("utf-8"))
        self.assertEqual(job["status"], "done")
        self.assertTrue(job["artifacts"])
        self.assertEqual(job["artifacts"][0]["type"], "model")
        self.assertIn("rigged", job["artifacts"][0]["capabilities"])

    def test_workspace_layout_and_gitignore(self) -> None:
        self.assertTrue(os.path.isdir(self.uploads_dir))
        self.assertTrue(os.path.isdir(self.outputs_dir))
        gitignore = os.path.join(self.workspace_dir, ".aigametools", ".gitignore")
        with open(gitignore, encoding="utf-8") as handle:
            self.assertEqual(handle.read().strip(), "*")

    def test_outputs_are_unique_and_stay_in_workspace(self) -> None:
        first = self.submit("image.create", {"prompt": "cat", "mock_sleep": 0.05})
        first = self.wait_status(first, {"done", "error", "canceled"})
        second = self.submit("image.create", {"prompt": "dog", "mock_sleep": 0.05})
        second = self.wait_status(second, {"done", "error", "canceled"})
        self.assertEqual(first["status"], "done", first.get("error"))
        self.assertEqual(second["status"], "done", second.get("error"))

        names_first = {a["name"] for a in first["artifacts"]}
        names_second = {a["name"] for a in second["artifacts"]}
        self.assertTrue(names_first)
        self.assertTrue(names_second)
        self.assertFalse(names_first & names_second)
        for name in names_first | names_second:
            self.assertTrue(os.path.isfile(os.path.join(self.outputs_dir, name)))

    def test_auxiliary_artifacts_keep_job_prefix(self) -> None:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=PNG_BYTES, headers={"X-Filename": "mesh.png"}
        )
        self.assertEqual(status, 200, upload)
        upload = cast(dict[str, Any], upload)
        job = self.submit("model3d.create", {"image": upload["path"], "mock_sleep": 0.05})
        job = self.wait_status(job, {"done", "error", "canceled"})
        self.assertEqual(job["status"], "done", job.get("error"))

        names = [a["name"] for a in job["artifacts"]]
        primary = next(a for a in job["artifacts"] if a.get("primary"))
        preview = next(a for a in job["artifacts"] if a.get("internal"))
        self.assertTrue(primary["name"].endswith(".glb"), primary)
        self.assertEqual(primary.get("title"), "Fast 3D")
        self.assertEqual(primary.get("title_source"), "programmatic")
        self.assertTrue(preview["name"].startswith("model3d-create-"), preview)
        self.assertTrue(preview["name"].endswith(".png"), preview)
        self.assertIsNone(preview.get("title"))

    def test_background_tool_publishes_only_cutout(self) -> None:
        job_dir = tempfile.mkdtemp(prefix="ui-bg-", dir=self.data_dir)
        os.makedirs(os.path.join(job_dir, "background", "mock"))
        with open(os.path.join(job_dir, "background", "mock", "rgba.png"), "wb") as handle:
            handle.write(b"png")
        with open(os.path.join(job_dir, "input.png"), "wb") as handle:
            handle.write(b"png")
        job = {
            "id": "bg-test",
            "tool": "model3d.background",
            "job_dir": job_dir,
            "output": None,
        }
        artifacts, errors = self.manager._publish_artifacts(
            job, self.manager.tools["model3d.background"]
        )
        self.assertEqual(errors, [])
        self.assertEqual(len(artifacts), 1, artifacts)
        self.assertEqual(artifacts[0]["type"], "image")
        self.assertEqual(artifacts[0]["role"], "cutout")
        self.assertNotIn("input", artifacts[0]["name"])

    def test_texture_stage_reuses_shape_job(self) -> None:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=PNG_BYTES, headers={"X-Filename": "shape-input.png"}
        )
        self.assertEqual(status, 200, upload)
        upload = cast(dict[str, Any], upload)
        shape_id = self.submit(
            "model3d.shape",
            {"image": upload["path"], "mode": "shape", "mock_sleep": 0.05},
        )
        shape_job = self.wait_status(shape_id, {"done", "error", "canceled"})
        self.assertEqual(shape_job["status"], "done", shape_job.get("error"))
        self.assertTrue(any(a["type"] == "model" for a in shape_job["artifacts"]))
        visible_shape = [a for a in shape_job["artifacts"] if not a.get("internal")]
        self.assertEqual(len(visible_shape), 1, shape_job["artifacts"])
        self.assertTrue(visible_shape[0]["primary"])
        self.assertTrue(
            all(
                a.get("internal")
                for a in shape_job["artifacts"]
                if a["name"].endswith(("-preview.glb", "-thumbnail.png", "-rgba.png"))
            ),
            shape_job["artifacts"],
        )

        texture_id = self.submit(
            "model3d.texture",
            {"texture_mode": "shape", "source_job": shape_id, "mock_sleep": 0.05},
        )
        texture_job = self.wait_status(texture_id, {"done", "error", "canceled"})
        self.assertEqual(texture_job["status"], "done", texture_job.get("error"))
        self.assertEqual(texture_job["parent_job_id"], shape_id)
        self.assertEqual(texture_job["pipeline_id"], shape_job["pipeline_id"])
        self.assertTrue(any(a["name"].endswith(".glb") for a in texture_job["artifacts"]))
        visible_texture = [a for a in texture_job["artifacts"] if not a.get("internal")]
        self.assertEqual(len(visible_texture), 1, texture_job["artifacts"])
        self.assertTrue(visible_texture[0]["primary"])
        self.assertTrue(
            all(
                a.get("internal")
                for a in texture_job["artifacts"]
                if a["name"].endswith(("-preview.glb", "-thumbnail.png", "-rgba.png"))
            ),
            texture_job["artifacts"],
        )
        self.assertTrue(
            os.path.isfile(os.path.join(texture_job["job_dir"], "shape", "mock", "mesh.glb"))
        )
        self.assertTrue(
            os.path.isfile(os.path.join(texture_job["job_dir"], "background", "mock", "rgba.png"))
        )

    def test_staged_shape_prefers_textured_model_as_primary(self) -> None:
        job_dir = tempfile.mkdtemp(prefix="ui-shape-", dir=self.data_dir)
        shape_dir = os.path.join(job_dir, "shape", "mock")
        texture_dir = os.path.join(job_dir, "texture", "mock")
        os.makedirs(shape_dir)
        os.makedirs(texture_dir)
        with open(os.path.join(shape_dir, "mesh.glb"), "wb") as handle:
            handle.write(b"raw-shape")
        with open(os.path.join(texture_dir, "model.glb"), "wb") as handle:
            handle.write(b"textured-model")

        job = {
            "id": "shape-test",
            "tool": "model3d.shape",
            "job_dir": job_dir,
            "output": None,
        }
        artifacts, errors = self.manager._publish_artifacts(
            job, self.manager.tools["model3d.shape"]
        )
        self.assertEqual(errors, [])
        primary = next(a for a in artifacts if a.get("primary"))
        with open(primary["path"], "rb") as handle:
            self.assertEqual(handle.read(), b"textured-model")
        self.assertFalse(primary.get("internal"))
        shape_mesh = next(a for a in artifacts if a["path"].endswith("-shape-mock-mesh.glb"))
        self.assertTrue(shape_mesh.get("internal"))
        self.assertEqual([a for a in artifacts if not a.get("internal")], [primary])

    def test_3d_preview_and_intermediate_artifacts_are_internal(self) -> None:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=PNG_BYTES, headers={"X-Filename": "input.png"}
        )
        self.assertEqual(status, 200, upload)
        path = cast(dict[str, Any], upload)["path"]
        status, mesh_upload = self.request_json(
            "POST", "/api/upload", raw=GLB_BYTES, headers={"X-Filename": "input.glb"}
        )
        self.assertEqual(status, 200, mesh_upload)
        mesh_path = cast(dict[str, Any], mesh_upload)["path"]

        create = self.submit(
            "model3d.create",
            {"image": path, "mock_sleep": 0.05},
        )
        create_job = self.wait_status(create, {"done", "error", "canceled"})
        self.assertEqual(create_job["status"], "done", create_job.get("error"))
        visible_create = [a for a in create_job["artifacts"] if not a.get("internal")]
        self.assertEqual(len(visible_create), 1, create_job["artifacts"])
        self.assertTrue(visible_create[0]["primary"])
        self.assertTrue(
            any(a["name"].endswith(".png") and a.get("internal") for a in create_job["artifacts"]),
            create_job["artifacts"],
        )

        texture = self.submit(
            "model3d.texture",
            {"texture_mode": "mesh", "mesh": mesh_path, "reference_image": path, "mock_sleep": 0.05},
        )
        texture_job = self.wait_status(texture, {"done", "error", "canceled"})
        self.assertEqual(texture_job["status"], "done", texture_job.get("error"))
        visible_texture = [a for a in texture_job["artifacts"] if not a.get("internal")]
        self.assertEqual(len(visible_texture), 1, texture_job["artifacts"])
        self.assertTrue(visible_texture[0]["primary"])

    def test_legacy_internal_artifacts_are_normalized(self) -> None:
        job_dir = tempfile.mkdtemp(prefix="ui-legacy-shape-", dir=self.data_dir)
        meta = {
            "id": "legacy-shape",
            "tool": "model3d.shape",
            "job_dir": job_dir,
            "status": "done",
            "artifacts": [
                {
                    "name": "model3d-shape-legacy-shape.glb",
                    "type": "model",
                    "primary": True,
                    "internal": False,
                },
                {
                    "name": "model3d-shape-legacy-shape-background-precut-rgba.png",
                    "type": "image",
                    "primary": False,
                },
                {
                    "name": "model3d-shape-legacy-shape-shape-trellis2-preview.glb",
                    "type": "model",
                    "primary": False,
                    "internal": False,
                },
                {
                    "name": "model3d-shape-legacy-shape-texture-trellis2-thumbnail.png",
                    "type": "image",
                    "primary": False,
                },
            ],
        }
        normalized = self.manager._normalize_meta(meta, os.path.join(job_dir, "meta.json"))
        self.assertIsNotNone(normalized)
        by_name = {a["name"]: a for a in normalized["artifacts"]}
        self.assertFalse(by_name["model3d-shape-legacy-shape.glb"]["internal"])
        for name in (
            "model3d-shape-legacy-shape-background-precut-rgba.png",
            "model3d-shape-legacy-shape-shape-trellis2-preview.glb",
            "model3d-shape-legacy-shape-texture-trellis2-thumbnail.png",
        ):
            self.assertTrue(by_name[name]["internal"], name)

        background = self.manager._normalize_meta(
            {
                "id": "legacy-bg",
                "tool": "model3d.background",
                "job_dir": job_dir,
                "status": "done",
                "artifacts": [
                    {
                        "name": "model3d-background-legacy-bg.png",
                        "type": "image",
                        "primary": True,
                    },
                    {
                        "name": "model3d-background-legacy-bg-input.png",
                        "type": "file",
                        "primary": False,
                    },
                ],
            },
            os.path.join(job_dir, "meta.json"),
        )
        self.assertIsNotNone(background)
        bg_by_name = {a["name"]: a for a in background["artifacts"]}
        self.assertFalse(bg_by_name["model3d-background-legacy-bg.png"]["internal"])
        self.assertTrue(bg_by_name["model3d-background-legacy-bg-input.png"]["internal"])

    def test_media_only_assets_ignore_metadata_and_files(self) -> None:
        job_dir = tempfile.mkdtemp(prefix="ui-assets-only-media-", dir=self.data_dir)
        with open(os.path.join(job_dir, "output.png"), "wb") as handle:
            handle.write(b"png")
        with open(os.path.join(job_dir, "metadata.json"), "w", encoding="utf-8") as handle:
            json.dump({"prompt": "x"}, handle)
        with open(os.path.join(job_dir, "notes.txt"), "w", encoding="utf-8") as handle:
            handle.write("nota")
        job: dict[str, Any] = {
            "id": "assets-only-media",
            "tool": "image.create",
            "job_dir": job_dir,
            "output": os.path.join(job_dir, "output.png"),
        }
        artifacts, errors = self.manager._publish_artifacts(
            job, self.manager.tools["image.create"]
        )
        self.assertEqual(errors, [])
        metadata = next(a for a in artifacts if a["name"].endswith(".json"))
        self.assertTrue(metadata.get("internal"), metadata)
        notes = next(a for a in artifacts if a["name"].endswith(".txt"))
        self.assertFalse(notes.get("internal"), notes)
        media = next(a for a in artifacts if a["name"].endswith(".png"))
        self.assertFalse(media.get("internal"), media)

        job["artifacts"] = artifacts
        visible = self.manager._visible_artifacts(job)
        self.assertEqual([a["name"] for a in visible], [media["name"]])
        all_assets = self.manager._artifacts_for_asset_filter(job, "")
        self.assertEqual([a["name"] for a in all_assets], [media["name"]])
        self.assertEqual(self.manager._artifacts_for_asset_filter(job, "file"), [])
        self.assertEqual(self.manager._artifacts_for_asset_filter(job, "image"), visible)

        legacy = self.manager._normalize_meta(
            {
                "id": "legacy-metadata-json",
                "tool": "image.create",
                "job_dir": job_dir,
                "status": "done",
                "artifacts": [
                    {
                        "name": "image.png",
                        "type": "image",
                        "primary": True,
                        "internal": False,
                    },
                    {
                        "name": "metadata.json",
                        "type": "file",
                        "primary": False,
                        "internal": False,
                    },
                ],
            },
            os.path.join(job_dir, "meta.json"),
        )
        assert legacy is not None
        legacy_by_name = {a["name"]: a for a in legacy["artifacts"]}
        self.assertTrue(legacy_by_name["metadata.json"]["internal"])
        self.assertFalse(legacy_by_name["image.png"]["internal"])
        self.assertEqual(
            [a["name"] for a in self.manager._visible_artifacts(legacy)],
            ["image.png"],
        )
        self.assertEqual(self.manager._artifacts_for_asset_filter(legacy, "file"), [])

    def test_invalid_workspace_is_rejected(self) -> None:
        data_dir = tempfile.mkdtemp(prefix="ui-invalid-", dir=BASE_TMP)
        try:
            with tempfile.NamedTemporaryFile(dir=BASE_TMP) as handle:
                with self.assertRaises(ValueError):
                    server.JobManager(
                        data_dir=data_dir,
                        ui_dir=UI_DIR,
                        mock=True,
                        workspace_dir=handle.name,
                    )
        finally:
            shutil.rmtree(data_dir, ignore_errors=True)

    def test_legacy_artifacts_without_path_are_loaded(self) -> None:
        data_dir = tempfile.mkdtemp(prefix="ui-legacy-", dir=BASE_TMP)
        job_dir = os.path.join(data_dir, "jobs", "legacy")
        os.makedirs(job_dir)
        artifact_path = os.path.join(job_dir, "output.wav")
        with open(artifact_path, "wb") as handle:
            handle.write(b"RIFF")
        meta = {
            "id": "legacy",
            "tool": "audio.speak",
            "label": "Falar (TTS)",
            "status": "done",
            "created": "2026-01-01T00:00:00Z",
            "job_dir": job_dir,
            "artifacts": [
                {
                    "name": "output.wav",
                    "type": "audio",
                    "size": 4,
                    "mime": "audio/wav",
                    "url": "/api/jobs/legacy/files/output.wav",
                }
            ],
        }
        with open(os.path.join(job_dir, "meta.json"), "w", encoding="utf-8") as handle:
            json.dump(meta, handle)
        manager = server.JobManager(
            data_dir=data_dir,
            ui_dir=UI_DIR,
            mock=True,
            workspace_dir=self.workspace_dir,
        )
        try:
            self.assertEqual(manager.artifact_path("legacy", "output.wav"), artifact_path)
        finally:
            manager.stop()
            shutil.rmtree(data_dir, ignore_errors=True)

    def test_file_field_rejects_external_path(self) -> None:
        status, data = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "image.edit",
                "values": {"ref_image": "/etc/passwd", "prompt": "x"},
                "advanced": "",
            },
        )
        self.assertEqual(status, 400)
        self.assertFalse(data["ok"])

    def test_ardy_editor_job_reuses_job_for_variations_and_export(self) -> None:
        def upload(name: str, data: bytes) -> str:
            status, body = self.request_json(
                "POST", "/api/upload", raw=data, headers={"X-Filename": name}
            )
            self.assertEqual(status, 200, body)
            return str(body["path"])

        target = upload("hero.glb", RIGGED_GLB_BYTES)
        manifest_one = upload(
            "variation-one.json",
            json.dumps(
                {
                    "version": 2,
                    "kind": "generate",
                    "animationId": "anim-1",
                    "requested": ["anim-1"],
                    "fps": 30,
                    "animations": [
                        {
                            "id": "anim-1",
                            "name": "Walk",
                            "fps": 30,
                            "frames": 60,
                            "prompts": [{"startFrame": 0, "endFrame": 60, "text": "A person walks."}],
                            "markers": [],
                        }
                    ],
                    "editorState": {
                        "version": 1,
                        "activeAnimationId": "anim-1",
                        "fps": 30,
                        "animations": [
                            {
                                "id": "anim-1",
                                "name": "Walk",
                                "prompts": [
                                    {
                                        "id": "prompt-1",
                                        "startFrame": 0,
                                        "endFrame": 60,
                                        "text": "A person walks.",
                                        "color": "#2f9e44",
                                    }
                                ],
                                "constraints": [],
                            }
                        ],
                    },
                }
            ).encode(),
        )
        jobs_before = len(self.request_json("GET", "/api/jobs")[1]["jobs"])
        status, created = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.ardy",
                "values": {
                    "target": target,
                    "variation": manifest_one,
                    "model": "soma",
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, created)
        job_id = created["id"]
        snapshot = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertEqual(snapshot["status"], "done", snapshot)
        self.assertEqual(len(snapshot["variations"]), 1)
        self.assertEqual(snapshot["variations"][0]["status"], "done")
        self.assertEqual(snapshot["variations"][0]["animation_id"], "anim-1")
        self.assertTrue(all(a.get("internal") for a in snapshot["artifacts"]), snapshot["artifacts"])
        self.assertTrue(any(a.get("variation") == 0 for a in snapshot["artifacts"]))
        status, editor = self.request_json("GET", f"/api/jobs/{job_id}/ardy-editor")
        self.assertEqual(status, 200, editor)
        self.assertEqual(editor["targetPath"], target)
        self.assertEqual(editor["editorState"]["animations"][0]["name"], "Walk")
        self.assertEqual(snapshot["ardy_editor"], True)
        saved_payload = {
            "editorState": {
                "version": 1,
                "activeAnimationId": "anim-1",
                "fps": 30,
                "animations": [
                    {
                        "id": "anim-1",
                        "name": "Walk edited",
                        "prompts": [
                            {
                                "id": "prompt-1",
                                "startFrame": 0,
                                "endFrame": 60,
                                "text": "Edited prompt",
                                "color": "#2f9e44",
                            }
                        ],
                        "constraints": [],
                        "clip": None,
                        "status": "dirty",
                        "dirty": True,
                    }
                ],
            },
            "settings": {"model": "core", "duration": 4},
            "targetPath": target,
            "targetMeta": {"path": target, "name": "hero.glb", "size": 4},
            "viewMode": "editor",
            "editorOpen": True,
            "updatedAt": 123456789,
        }
        status, saved = self.request_json(
            "PUT", f"/api/jobs/{job_id}/ardy-editor", payload=saved_payload
        )
        self.assertEqual(status, 200, saved)
        self.assertTrue(saved["ok"])
        status, editor = self.request_json("GET", f"/api/jobs/{job_id}/ardy-editor")
        self.assertEqual(status, 200, editor)
        self.assertEqual(editor["editorState"]["animations"][0]["name"], "Walk edited")
        self.assertEqual(editor["settings"].get("model"), "core")
        self.assertEqual(editor["viewMode"], "editor")
        self.assertEqual(editor["updatedAt"], 123456789)
        encoded_target = urllib.parse.quote(target)
        status, body, _ = self.request("GET", f"/api/workspace/file?path={encoded_target}")
        self.assertEqual(status, 200)
        self.assertTrue(body)
        status, _ = self.request_json(
            "GET", "/api/workspace/file?path=/etc/passwd"
        )
        self.assertIn(status, (400, 403, 404))

        manifest_two = upload(
            "variation-two.json",
            json.dumps(
                {
                    "version": 2,
                    "kind": "generate",
                    "animationId": "anim-2",
                    "requested": ["anim-2"],
                    "fps": 30,
                    "animations": [
                        {
                            "id": "anim-2",
                            "name": "Run",
                            "fps": 30,
                            "frames": 60,
                            "prompts": [{"startFrame": 0, "endFrame": 60, "text": "A person runs."}],
                            "markers": [],
                        }
                    ],
                }
            ).encode(),
        )
        status, appended = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/variations",
            payload={
                "values": {
                    "target": target,
                    "variation": manifest_two,
                    "model": "soma",
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, appended)
        self.assertEqual(appended["id"], job_id)
        snapshot = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertEqual(snapshot["status"], "done", snapshot)
        self.assertEqual(len(snapshot["variations"]), 2)
        self.assertEqual([v["status"] for v in snapshot["variations"]], ["done", "done"])
        self.assertEqual(snapshot["variations"][1]["animation_id"], "anim-2")
        self.assertTrue(any(a.get("variation") == 1 for a in snapshot["artifacts"]))
        artifacts_by_seq = {
            seq: [a for a in snapshot["artifacts"] if a.get("variation") == seq]
            for seq in (0, 1)
        }
        names = [a["name"] for items in artifacts_by_seq.values() for a in items]
        urls = [a["url"] for items in artifacts_by_seq.values() for a in items]
        paths = [a["path"] for items in artifacts_by_seq.values() for a in items]
        self.assertEqual(len(names), len(set(names)), names)
        self.assertEqual(len(urls), len(set(urls)), urls)
        self.assertEqual(len(paths), len(set(paths)), paths)
        reports = {
            seq: next(
                a for a in items if a["name"].endswith(".report.json")
            )
            for seq, items in artifacts_by_seq.items()
        }
        self.assertIn("-v0-", reports[0]["name"])
        self.assertIn("-v1-", reports[1]["name"])
        self.assertNotEqual(reports[0]["url"], reports[1]["url"])
        for seq, expected_id in ((0, "anim-1"), (1, "anim-2")):
            status, body, _ = self.request("GET", reports[seq]["url"])
            self.assertEqual(status, 200)
            report = json.loads(body.decode("utf-8"))
            self.assertEqual(report["clips"][0]["id"], expected_id)
        jobs_after = len(self.request_json("GET", "/api/jobs")[1]["jobs"])
        self.assertEqual(jobs_after, jobs_before + 1)

        export_manifest = upload(
            "export-variation.json",
            json.dumps(
                {
                    "version": 2,
                    "kind": "export",
                    "timeline": {"version": 2, "fps": 30, "clips": []},
                }
            ).encode(),
        )
        status, exported = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/variations",
            payload={
                "values": {"target": target, "variation": export_manifest, "mock_sleep": 0.02},
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, exported)
        snapshot = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertEqual(snapshot["status"], "done", snapshot)
        self.assertFalse(any(v.get("kind") == "export" for v in snapshot["variations"]))
        exported_artifacts = [
            a for a in snapshot["artifacts"]
            if a.get("variation") == 2 and not a.get("internal")
        ]
        self.assertTrue(exported_artifacts, snapshot["artifacts"])
        exported_paths = [item["path"] for item in exported_artifacts]
        status, editor = self.request_json("GET", f"/api/jobs/{job_id}/ardy-editor")
        self.assertEqual(status, 200, editor)
        snapshot = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertEqual(
            sorted(item["seq"] for item in snapshot["variations"]), [0, 1]
        )
        self.assertFalse(
            any(item.get("variation") == 2 for item in snapshot["artifacts"])
        )
        for path in exported_paths:
            self.assertFalse(os.path.exists(path), path)
        status, _ = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/export-artifact",
            raw=ANIMATED_GLB_BYTES,
            headers={"X-Filename": "hero-animations.glb"},
        )
        self.assertEqual(status, 404)

    def test_ardy_editor_delete_animation_removes_assets_and_keeps_job(self) -> None:
        def upload(name: str, data: bytes) -> str:
            status, body = self.request_json(
                "POST", "/api/upload", raw=data, headers={"X-Filename": name}
            )
            self.assertEqual(status, 200, body)
            return str(body["path"])

        def manifest(animation_id: str, name: str) -> str:
            return upload(
                f"variation-{animation_id}.json",
                json.dumps(
                    {
                        "version": 2,
                        "kind": "generate",
                        "animationId": animation_id,
                        "requested": [animation_id],
                        "fps": 30,
                        "animations": [
                            {
                                "id": animation_id,
                                "name": name,
                                "fps": 30,
                                "frames": 60,
                                "prompts": [
                                    {
                                        "startFrame": 0,
                                        "endFrame": 60,
                                        "text": "A person walks.",
                                    }
                                ],
                                "markers": [],
                            }
                        ],
                    }
                ).encode(),
            )

        def editor_payload(target: str) -> dict[str, Any]:
            return {
                "editorState": {
                    "version": 1,
                    "activeAnimationId": "anim-1",
                    "fps": 30,
                    "groundAlignment": {"enabled": True, "offsetY": 0.25},
                    "animations": [
                        {
                            "id": "anim-1",
                            "name": "Walk",
                            "inPlace": True,
                            "prompts": [],
                            "constraints": [
                                {
                                    "id": "constraint-1",
                                    "track": "left-hand",
                                    "kind": "keyframe",
                                    "startFrame": 12,
                                    "x": 0,
                                    "z": 0,
                                    "heading": 0,
                                    "position": [0.2, 1.1, 0.3],
                                    "rotation": [0, 0, 0, 1],
                                }
                            ],
                        },
                        {
                            "id": "anim-2",
                            "name": "Run",
                            "inPlace": False,
                            "prompts": [],
                            "constraints": [],
                        },
                    ],
                },
                "settings": {"model": "soma"},
                "targetPath": target,
                "targetMeta": {"path": target, "name": "hero.glb", "size": 4},
                "viewMode": "editor",
                "editorOpen": True,
                "updatedAt": 123456789,
            }

        target = upload("hero-delete.glb", RIGGED_GLB_BYTES)
        status, created = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.ardy",
                "values": {
                    "target": target,
                    "variation": manifest("anim-1", "Walk"),
                    "model": "soma",
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, created)
        job_id = created["id"]
        self.wait_status(job_id, {"done", "error", "canceled"})
        status, _ = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/variations",
            payload={
                "values": {
                    "target": target,
                    "variation": manifest("anim-2", "Run"),
                    "model": "soma",
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201)
        snapshot = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertEqual(len(snapshot["variations"]), 2)
        status, _ = self.request_json(
            "PUT",
            f"/api/jobs/{job_id}/ardy-editor",
            payload=editor_payload(target),
        )
        self.assertEqual(status, 200)
        status, editor = self.request_json("GET", f"/api/jobs/{job_id}/ardy-editor")
        self.assertEqual(status, 200, editor)
        self.assertEqual(editor["editorState"]["groundAlignment"]["offsetY"], 0.25)
        self.assertTrue(editor["editorState"]["animations"][0]["inPlace"])
        snapshot = self.wait_status(job_id, {"done", "error", "canceled"})
        first_artifacts = [
            item for item in snapshot["artifacts"] if item.get("variation") == 0
        ]
        self.assertTrue(first_artifacts)
        first_paths = [item["path"] for item in first_artifacts]

        status, deleted = self.request_json(
            "DELETE", f"/api/jobs/{job_id}/ardy-animations/anim-1"
        )
        self.assertEqual(status, 200, deleted)
        self.assertEqual(
            [item["animation_id"] for item in deleted["variations"]], ["anim-2"]
        )
        self.assertFalse(
            any(item.get("variation") == 0 for item in deleted["artifacts"])
        )
        self.assertFalse(
            any(item.get("variation") == "export-client" for item in deleted["artifacts"])
        )
        for path in first_paths:
            self.assertFalse(os.path.exists(path), path)
        status, editor = self.request_json("GET", f"/api/jobs/{job_id}/ardy-editor")
        self.assertEqual(status, 200, editor)
        self.assertEqual(
            [item["id"] for item in editor["editorState"]["animations"]], ["anim-2"]
        )
        status, job_still_there = self.request_json("GET", f"/api/jobs/{job_id}")
        self.assertEqual(status, 200, job_still_there)
        self.assertEqual(job_still_there["id"], job_id)

        status, deleted_last = self.request_json(
            "DELETE", f"/api/jobs/{job_id}/ardy-animations/anim-2"
        )
        self.assertEqual(status, 200, deleted_last)
        self.assertEqual(deleted_last["variations"], [])
        self.assertEqual(deleted_last["artifacts"], [])
        status, editor = self.request_json("GET", f"/api/jobs/{job_id}/ardy-editor")
        self.assertEqual(status, 200, editor)
        self.assertEqual(editor["editorState"]["animations"], [])

        status, appended = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/variations",
            payload={
                "values": {
                    "target": target,
                    "variation": manifest("anim-3", "Jump"),
                    "model": "soma",
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, appended)
        snapshot = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertEqual(snapshot["variations"][0]["animation_id"], "anim-3")

    def test_ardy_regeneration_discards_old_draft_and_syncs_metadata(self) -> None:
        def upload(name: str, data: bytes) -> str:
            status, body = self.request_json(
                "POST", "/api/upload", raw=data, headers={"X-Filename": name}
            )
            self.assertEqual(status, 200, body)
            return str(body["path"])

        def manifest(
            animation_id: str,
            name: str,
            prompt: str,
            *,
            in_place: bool = False,
            with_editor_state: bool = False,
        ) -> str:
            data = {
                "version": 2,
                "kind": "generate",
                "animationId": animation_id,
                "requested": [animation_id],
                "fps": 30,
                "animations": [
                    {
                        "id": animation_id,
                        "name": name,
                        "fps": 30,
                        "frames": 60,
                        "inPlace": in_place,
                        "prompts": [
                            {"startFrame": 0, "endFrame": 60, "text": prompt}
                        ],
                        "markers": [],
                    }
                ],
            }
            if with_editor_state:
                data["editorState"] = {
                    "version": 1,
                    "activeAnimationId": animation_id,
                    "fps": 30,
                    "animations": [
                        {
                            "id": animation_id,
                            "name": name,
                            "inPlace": in_place,
                            "prompts": [
                                {
                                    "id": f"prompt-{animation_id}",
                                    "startFrame": 0,
                                    "endFrame": 60,
                                    "text": prompt,
                                    "color": "#2f9e44",
                                }
                            ],
                            "constraints": [
                                {
                                    "id": f"constraint-{animation_id}",
                                    "track": "root2d",
                                    "kind": "keyframe",
                                    "startFrame": 5,
                                    "x": 0,
                                    "z": 0,
                                    "heading": 0,
                                }
                            ],
                        }
                    ],
                }
            return upload(f"{animation_id}-{name}.json", json.dumps(data).encode())

        target = upload("hero-regen.glb", RIGGED_GLB_BYTES)
        status, created = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.ardy",
                "values": {
                    "target": target,
                    "variation": manifest(
                        "anim-1",
                        "Walk",
                        "A person walks.",
                        in_place=True,
                        with_editor_state=True,
                    ),
                    "mock_sleep": 0.02,
                },
            },
        )
        self.assertEqual(status, 201, created)
        job_id = created["id"]
        first = self.wait_status(job_id, {"done", "error", "canceled"})
        first_paths = [
            item["path"]
            for item in first["artifacts"]
            if item.get("variation") == 0
        ]
        first_dirs = [
            item["dir"]
            for item in self.manager.jobs[job_id]["variations"]
            if item.get("seq") == 0
        ]
        self.assertTrue(first_paths)
        self.assertTrue(first_dirs and os.path.isdir(first_dirs[0]))

        status, _ = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/variations",
            payload={
                "values": {
                    "target": target,
                    "variation": manifest(
                        "anim-1",
                        "Walk",
                        "A person runs.",
                        in_place=True,
                        with_editor_state=True,
                    ),
                    "mock_sleep": 0.02,
                }
            },
        )
        self.assertEqual(status, 201)
        second = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertFalse(
            any(item.get("variation") == 0 for item in second["artifacts"])
        )
        for path in first_paths:
            self.assertFalse(os.path.exists(path), path)
        self.assertFalse(os.path.exists(first_dirs[0]), first_dirs[0])
        drafts_anim1 = [
            item
            for item in second["artifacts"]
            if item.get("internal")
            and item.get("type") == "model"
            and item.get("variation") == 1
        ]
        self.assertTrue(drafts_anim1)
        self.assertEqual(drafts_anim1[0]["animation_id"], "anim-1")

        status, _ = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/variations",
            payload={
                "values": {
                    "target": target,
                    "variation": manifest("anim-2", "Run", "A person runs."),
                    "mock_sleep": 0.02,
                }
            },
        )
        self.assertEqual(status, 201)
        self.wait_status(job_id, {"done", "error", "canceled"})

        saved_payload = {
            "editorState": {
                "version": 1,
                "activeAnimationId": "anim-1",
                "fps": 30,
                "animations": [
                    {
                        "id": "anim-1",
                        "name": "Walk Renamed",
                        "inPlace": False,
                        "prompts": [
                            {
                                "id": "prompt-dirty",
                                "startFrame": 0,
                                "endFrame": 30,
                                "text": "Dirty prompt not generated",
                                "color": "#2f9e44",
                            }
                        ],
                        "constraints": [],
                        "clip": {
                            "variationId": 1,
                            "jobId": job_id,
                            "artifactUrl": "",
                            "actionName": "clip",
                            "sourceDurationFrames": 60,
                            "fps": 30,
                            "trimInFrame": 0,
                            "trimOutFrame": 60,
                        },
                        "dirty": True,
                        "status": "dirty",
                    },
                    {
                        "id": "anim-2",
                        "name": "Run Renamed",
                        "inPlace": False,
                        "prompts": [],
                        "constraints": [],
                    },
                ],
                "groundAlignment": {"enabled": True, "offsetY": 0.1},
            },
            "settings": {},
            "targetPath": target,
            "targetMeta": {"path": target, "name": "hero-regen.glb", "size": 4},
            "viewMode": "preview",
            "editorOpen": True,
            "updatedAt": 999,
        }
        status, saved = self.request_json(
            "PUT", f"/api/jobs/{job_id}/ardy-editor", payload=saved_payload
        )
        self.assertEqual(status, 200, saved)
        status, editor = self.request_json("GET", f"/api/jobs/{job_id}/ardy-editor")
        self.assertEqual(status, 200, editor)
        anim1 = editor["editorState"]["animations"][0]
        self.assertEqual(anim1["generated"]["prompts"][0]["text"], "A person runs.")
        self.assertEqual(len(anim1["generated"]["constraints"]), 1)
        self.assertTrue(anim1["generated"]["inPlace"])
        status, job = self.request_json("GET", f"/api/jobs/{job_id}")
        drafts_by_anim = {
            item["animation_id"]: item
            for item in job["artifacts"]
            if item.get("internal") and item.get("type") == "model"
        }
        self.assertEqual(set(drafts_by_anim), {"anim-1", "anim-2"})
        self.assertEqual(drafts_by_anim["anim-1"]["animation_index"], 0)
        self.assertEqual(drafts_by_anim["anim-1"]["animation_name"], "Walk Renamed")
        self.assertEqual(drafts_by_anim["anim-1"]["title"], "Walk Renamed")
        self.assertEqual(drafts_by_anim["anim-2"]["animation_index"], 1)
        self.assertEqual(drafts_by_anim["anim-2"]["animation_name"], "Run Renamed")

    def test_ardy_editor_delete_rejects_running_animation(self) -> None:
        target = os.path.join(self.manager.uploads_dir, "hero-running.glb")
        os.makedirs(self.manager.uploads_dir, exist_ok=True)
        with open(target, "wb") as handle:
            handle.write(RIGGED_GLB_BYTES)
        manifest_path = os.path.join(self.manager.uploads_dir, "running-variation.json")
        with open(manifest_path, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "version": 2,
                    "kind": "generate",
                    "animationId": "anim-run",
                    "requested": ["anim-run"],
                    "fps": 30,
                    "animations": [
                        {
                            "id": "anim-run",
                            "name": "Run",
                            "fps": 30,
                            "frames": 30,
                            "prompts": [
                                {"startFrame": 0, "endFrame": 30, "text": "Run."}
                            ],
                            "markers": [],
                        }
                    ],
                },
                handle,
            )
        status, created = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.ardy",
                "values": {
                    "target": target,
                    "variation": manifest_path,
                    "model": "soma",
                    "mock_sleep": 1.5,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, created)
        job_id = created["id"]
        deadline = time.time() + 10
        while time.time() < deadline:
            status, snapshot = self.request_json("GET", f"/api/jobs/{job_id}")
            if snapshot.get("status") == "running":
                break
            time.sleep(0.05)
        status, error = self.request_json(
            "DELETE", f"/api/jobs/{job_id}/ardy-animations/anim-run"
        )
        self.assertEqual(status, 409, error)
        self.request_json(
            "POST", f"/api/jobs/{job_id}/cancel", payload={}
        )
        self.wait_status(job_id, {"canceled", "done", "error"})

    def test_ardy_runtime_asset_sync_updates_stale_scripts(self) -> None:
        runtime_root = os.path.join(self.manager.runtime.runtimes_dir, "ardy", "usr", "share", "ardy")
        scripts = os.path.join(runtime_root, "scripts")
        os.makedirs(scripts, exist_ok=True)
        target = os.path.join(scripts, "ardy_generate.py")
        with open(target, "w", encoding="utf-8") as handle:
            handle.write("old script")
        assets_root = tempfile.mkdtemp(prefix="ardy-assets-", dir=BASE_TMP)
        asset_scripts = os.path.join(assets_root, "ardy", "scripts")
        os.makedirs(asset_scripts, exist_ok=True)
        with open(os.path.join(asset_scripts, "ardy_generate.py"), "w", encoding="utf-8") as handle:
            handle.write("new script with --variation")
        old_assets = getattr(self.manager.dependencies, "assets_dir", "")
        try:
            self.manager.mock = False
            self.manager.dependencies.assets_dir = assets_root
            self.manager._sync_runtime_assets("animation.ardy")
            with open(target, encoding="utf-8") as handle:
                self.assertIn("--variation", handle.read())
        finally:
            self.manager.mock = True
            self.manager.dependencies.assets_dir = old_assets
            shutil.rmtree(assets_root, ignore_errors=True)
            shutil.rmtree(os.path.join(self.manager.runtime.runtimes_dir, "ardy"), ignore_errors=True)

    def test_ardy_append_job_accepts_cli_animation_fields(self) -> None:
        def upload(name: str, data: bytes) -> str:
            status, body = self.request_json(
                "POST", "/api/upload", raw=data, headers={"X-Filename": name}
            )
            self.assertEqual(status, 200, body)
            return str(body["path"])

        target = upload("hero-cli.glb", RIGGED_GLB_BYTES)
        manifest = upload(
            "variation-cli.json",
            json.dumps(
                {
                    "version": 2,
                    "kind": "generate",
                    "animationId": "anim-1",
                    "requested": ["anim-1"],
                    "fps": 30,
                    "animations": [
                        {
                            "id": "anim-1",
                            "name": "Idle",
                            "fps": 30,
                            "frames": 30,
                            "prompts": [{"startFrame": 0, "endFrame": 30, "text": "Idle."}],
                            "markers": [],
                        }
                    ],
                }
            ).encode(),
        )
        status, created = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.ardy",
                "values": {"target": target, "variation": manifest, "mock_sleep": 0.02},
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, created)
        job_id = created["id"]
        self.wait_status(job_id, {"done", "error", "canceled"})
        status, appended = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/variations",
            payload={
                "values": {
                    "target": target,
                    "animation": ["Walk=A person walks.|A person turns right."],
                    "duration": 2,
                    "model": "soma",
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, appended)
        snapshot = self.wait_status(job_id, {"done", "error", "canceled"})
        self.assertEqual(snapshot["status"], "done", snapshot)
        self.assertEqual(snapshot["variations"][1]["status"], "done")
        self.assertEqual(snapshot["variations"][1]["animation_id"], "anim-1")
        self.assertTrue(any(a.get("variation") == 1 for a in snapshot["artifacts"]))
        status, editor = self.request_json("GET", f"/api/jobs/{job_id}/ardy-editor")
        self.assertEqual(status, 200, editor)

    def test_ardy_draft_artifacts_are_internal_without_primary(self) -> None:
        job_dir = os.path.join(self.workspace_dir, "draft-job")
        os.makedirs(os.path.join(job_dir, "drafts"), exist_ok=True)
        os.makedirs(os.path.join(job_dir, "clips"), exist_ok=True)
        for rel in (
            os.path.join("drafts", "preview.glb"),
            os.path.join("drafts", "preview.report.json"),
            os.path.join("clips", "manifest.json"),
            os.path.join("clips", "00-clip.npz"),
        ):
            with open(os.path.join(job_dir, rel), "wb") as handle:
                handle.write(b"x")
        job = {
            "id": "draft-job",
            "tool": "animation.ardy",
            "job_dir": job_dir,
            "output": os.path.join(job_dir, "output.glb"),
        }
        planned = self.manager._plan_artifacts(job, self.manager.tools["animation.ardy"])
        self.assertTrue(planned, planned)
        self.assertFalse(any(item.get("primary") for item in planned), planned)
        self.assertTrue(all(item.get("internal") for item in planned), planned)

    def test_file_traversal_is_blocked(self) -> None:
        job = self.submit("audio.speak", {"text": "hi", "language": "pt", "mock_sleep": 0.1})
        job = self.wait_status(job, {"done", "error", "canceled"})
        encoded = urllib.parse.quote("../meta.json")
        status, _ = self.request_json("GET", f"/api/jobs/{job['id']}/files/{encoded}")
        self.assertIn(status, (400, 403, 404))


    def test_asset_inspection_reads_content(self) -> None:
        import asset_inspect

        static = asset_inspect.inspect_bytes(GLB_BYTES, "static.glb")
        self.assertTrue(static["valid"], static)
        self.assertEqual(static["capabilities"], ["model"])
        rigged = asset_inspect.inspect_bytes(RIGGED_GLB_BYTES, "rigged.glb")
        self.assertTrue(rigged["valid"], rigged)
        self.assertIn("rigged", rigged["capabilities"])
        animated = asset_inspect.inspect_bytes(ANIMATED_GLB_BYTES, "animated.glb")
        self.assertIn("animated", animated["capabilities"])
        self.assertIn("rigged", animated["capabilities"])

        invalid_png = asset_inspect.inspect_bytes(b"not a png", "fake.png")
        self.assertFalse(invalid_png["valid"])
        png = asset_inspect.inspect_bytes(PNG_BYTES, "ok.png")
        self.assertTrue(png["valid"], png)
        self.assertEqual(png["capabilities"], ["image"])

        obj = asset_inspect.inspect_bytes(
            b"o mesh\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n", "tri.obj"
        )
        self.assertTrue(obj["valid"], obj)
        self.assertEqual(obj["capabilities"], ["model"])
        self.assertFalse(asset_inspect.inspect_bytes(b"v 0 0 0\n", "bad.obj")["valid"])
        ply = asset_inspect.inspect_bytes(
            b"ply\nformat ascii 1.0\nelement vertex 3\nproperty float x\n"
            b"element face 1\nproperty list uchar int vertex_indices\nend_header\n",
            "tri.ply",
        )
        self.assertTrue(ply["valid"], ply)
        self.assertFalse(asset_inspect.inspect_bytes(b"{", "bad.json")["valid"])
        self.assertTrue(asset_inspect.inspect_bytes(b'{"ok": true}', "ok.json")["valid"])

        fbx = (
            b"; FBX 7.4.0 project file\nFBXHeaderExtension: { FBXHeaderVersion: 1003 }\n"
            b"Objects: {\n Geometry: \"Geometry::mesh\", \"Mesh\" {\n"
            b"  Vertices: *3 { a: 0,0,0,1,0,0,0,1,0 }\n PolygonVertexIndex: *3 { a: 0,1,-3 }\n }\n"
            b" Model: \"Model::hips\", \"LimbNode\" {}\n"
            b" Deformer: \"Deformer::skin\", \"Skin\" {}\n"
            b" AnimationStack: \"AnimStack::take\" {}\n"
            b" AnimationCurve: \"AnimCurve::\" {}\n}\n"
        )
        fbx_info = asset_inspect.inspect_bytes(fbx, "rigged.fbx")
        self.assertTrue(fbx_info["valid"], fbx_info)
        self.assertIn("rigged", fbx_info["capabilities"])
        self.assertIn("animated", fbx_info["capabilities"])

    def test_upload_validation_before_queue(self) -> None:
        def upload(name: str, data: bytes, query: str = "") -> tuple[int, dict[str, Any]]:
            status, body = self.request_json(
                "POST", f"/api/upload{query}", raw=data, headers={"X-Filename": name}
            )
            return status, cast(dict[str, Any], body)

        status, static_upload = upload("hero.glb", GLB_BYTES)
        self.assertEqual(status, 200, static_upload)
        self.assertEqual(static_upload["analysis"]["capabilities"], ["model"])
        status, rigged_upload = upload("hero-rigged.glb", RIGGED_GLB_BYTES)
        self.assertEqual(status, 200, rigged_upload)
        self.assertIn("rigged", rigged_upload["analysis"]["capabilities"])

        status, rejected_upload = upload(
            "hero.glb", GLB_BYTES, "?tool=animation.ardy&field=target"
        )
        self.assertEqual(status, 400, rejected_upload)
        self.assertIn("rigged", str(rejected_upload.get("error", "")))

        status, manifest_upload = upload(
            "variation.json",
            json.dumps(
                {
                    "version": 2,
                    "kind": "generate",
                    "animationId": "anim-1",
                    "requested": ["anim-1"],
                    "fps": 30,
                    "animations": [
                        {
                            "id": "anim-1",
                            "name": "Walk",
                            "fps": 30,
                            "frames": 60,
                            "prompts": [{"startFrame": 0, "endFrame": 60, "text": "A person walks."}],
                            "markers": [],
                        }
                    ],
                }
            ).encode(),
        )
        self.assertEqual(status, 200, manifest_upload)

        jobs_before = len(self.request_json("GET", "/api/jobs")[1]["jobs"])
        status, rejected = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.ardy",
                "values": {
                    "target": static_upload["path"],
                    "variation": manifest_upload["path"],
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 400, rejected)
        self.assertIn("rigged", str(rejected.get("error", "")))
        self.assertEqual(len(self.request_json("GET", "/api/jobs")[1]["jobs"]), jobs_before)

        status, created = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.ardy",
                "values": {
                    "target": rigged_upload["path"],
                    "variation": manifest_upload["path"],
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, created)
        job_id = created["id"]
        self.wait_status(job_id, {"done", "error", "canceled"})
        status, rejected_variation = self.request_json(
            "POST",
            f"/api/jobs/{job_id}/variations",
            payload={
                "values": {
                    "target": static_upload["path"],
                    "variation": manifest_upload["path"],
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 400, rejected_variation)
        self.assertIn("rigged", str(rejected_variation.get("error", "")))
        snapshot = self.request_json("GET", f"/api/jobs/{job_id}")[1]
        self.assertEqual(len(snapshot["variations"]), 1)

    def test_retarget_source_requires_animation_content(self) -> None:
        def upload(name: str, data: bytes) -> str:
            status, body = self.request_json(
                "POST", "/api/upload", raw=data, headers={"X-Filename": name}
            )
            self.assertEqual(status, 200, body)
            return str(cast(dict[str, Any], body)["path"])

        target = upload("target.glb", RIGGED_GLB_BYTES)
        static_source = upload("static-source.glb", GLB_BYTES)
        animated_source = upload("animated-source.glb", ANIMATED_GLB_BYTES)
        status, rejected = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.retarget",
                "values": {
                    "target": target,
                    "source": static_source,
                    "catalog": "horse/walk",
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 400, rejected)
        self.assertIn("animated", str(rejected.get("error", "")))
        status, created = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "animation.retarget",
                "values": {
                    "target": target,
                    "source": animated_source,
                    "catalog": "horse/walk",
                    "mock_sleep": 0.02,
                },
                "advanced": "",
            },
        )
        self.assertEqual(status, 201, created)
        self.wait_status(created["id"], {"done", "error", "canceled"})

    def test_attach_validates_content_against_target_and_artifacts_expose_capabilities(self) -> None:
        image_upload = self.request_json(
            "POST", "/api/upload", raw=PNG_BYTES, headers={"X-Filename": "shape.png"}
        )[1]
        source_id = self.submit(
            "model3d.create",
            {"image": image_upload["path"], "mock_sleep": 0.02},
        )
        source = self.wait_status(source_id, {"done", "error", "canceled"})
        self.assertEqual(source["status"], "done", source.get("error"))
        model = next(item for item in source["artifacts"] if item["type"] == "model")
        self.assertEqual(model.get("capabilities"), ["model"])

        status, rejected = self.request_json(
            "POST",
            "/api/assets/attach",
            payload={
                "job_id": source_id,
                "artifact": model["name"],
                "target_tool": "animation.ardy",
                "target_field": "target",
            },
        )
        self.assertEqual(status, 400, rejected)
        self.assertIn("rigged", str(rejected.get("error", "")))
        status, attached = self.request_json(
            "POST",
            "/api/assets/attach",
            payload={
                "job_id": source_id,
                "artifact": model["name"],
                "target_tool": "mesh.cleanup",
                "target_field": "mesh",
            },
        )
        self.assertEqual(status, 200, attached)
        self.assertEqual(attached["analysis"]["capabilities"], ["model"])

        rig_id = self.submit(
            "rig.create",
            {"input": model["path"], "mock_sleep": 0.02},
        )
        rig = self.wait_status(rig_id, {"done", "error", "canceled"})
        self.assertEqual(rig["status"], "done", rig.get("error"))
        rig_model = next(item for item in rig["artifacts"] if item["type"] == "model")
        self.assertIn("rigged", rig_model.get("capabilities", []))

    def test_invalid_media_content_rejected_even_with_valid_extension(self) -> None:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=b"not an image", headers={"X-Filename": "fake.png"}
        )
        self.assertEqual(status, 200, upload)
        status, rejected = self.request_json(
            "POST",
            "/api/jobs",
            payload={
                "tool": "image.edit",
                "values": {"ref_image": upload["path"], "prompt": "edit"},
                "advanced": "",
            },
        )
        self.assertEqual(status, 400, rejected)
        self.assertIn("Invalid file", str(rejected.get("error", "")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
