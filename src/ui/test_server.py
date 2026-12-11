#!/usr/bin/env python3
"""Tests for the unified aigametools UI backend (mock mode, no real tools)."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, cast

import server


UI_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_TMP = os.path.abspath(os.path.join(UI_DIR, "..", "..", ".build-aigametools", "test-data"))


class UITestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.makedirs(BASE_TMP, exist_ok=True)
        cls.data_dir = tempfile.mkdtemp(prefix="ui-test-", dir=BASE_TMP)
        cls.web_dir = tempfile.mkdtemp(prefix="ui-web-", dir=BASE_TMP)
        # Minimal compiled frontend so static-serving tests are deterministic.
        with open(os.path.join(cls.web_dir, "index.html"), "w", encoding="utf-8") as handle:
            handle.write("<!doctype html><html><body>aigametools workspace</body></html>")
        os.makedirs(os.path.join(cls.web_dir, "assets"), exist_ok=True)
        with open(os.path.join(cls.web_dir, "assets", "app.js"), "w", encoding="utf-8") as handle:
            handle.write("// app")
        cls.manager = server.JobManager(
            data_dir=cls.data_dir, ui_dir=UI_DIR, cli_path="/nonexistent/aigametools", mock=True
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
        self.fail(f"job {job_id} não chegou a {statuses}; último={last.get('status')}")

    # --------------------------------------------------------------- tests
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

    def test_static_assets_are_served(self) -> None:
        status, body, headers = self.request("GET", "/assets/app.js")
        self.assertEqual(status, 200)
        self.assertEqual(body, b"// app")
        self.assertIn("javascript", headers.get("Content-Type", ""))
        status, body, _ = self.request("GET", "/missing.js")
        self.assertEqual(status, 404)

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
        self.assertTrue(data["path"].startswith(os.path.join(self.data_dir, "uploads")))

    def test_queue_is_serialized_and_artifacts_work(self) -> None:
        first = self.submit("audio.speak", {"text": "olá", "language": "pt", "mock_sleep": 1.2})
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
        status, body, _ = self.request("GET", artifact["url"])
        self.assertEqual(status, 200)
        self.assertGreater(len(body), 100)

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
            values: dict[str, Any] = {}
            for field in tool.get("fields", []):
                if field.get("required"):
                    values[field["name"]] = "/tmp/input.bin" if field.get("type") == "file" else "x"
            command, output = self.manager._build_command(tool, values, "--extra 1", "/tmp/job")
            self.assertEqual(command[1 : 1 + len(tool["command"])], tool["command"], tool_id)
            self.assertIn(output, command, tool_id)
            self.assertIn("--extra", command, tool_id)

    def test_mock_all_tools(self) -> None:
        status, upload = self.request_json(
            "POST", "/api/upload", raw=b"dummy", headers={"X-Filename": "input.glb"}
        )
        self.assertEqual(status, 200, upload)
        upload = cast(dict[str, Any], upload)
        path = upload["path"]
        cases = {
            "audio.speak": {"text": "olá", "language": "pt"},
            "audio.music": {"prompt": "rock", "duration": 10},
            "audio.effect": {"prompt": "rain"},
            "image.create": {"prompt": "cat"},
            "image.edit": {"ref_image": path, "prompt": "edit"},
            "model3d.create": {"image": path},
            "rig.create": {"input": path},
        }
        for tool, values in cases.items():
            values = dict(values)
            values["mock_sleep"] = 0.05
            job = self.submit(tool, values)
            job = self.wait_status(job, {"done", "error", "canceled"})
            self.assertEqual(job["status"], "done", f"{tool}: {job.get('error')} {job.get('log')}")
            self.assertTrue(job["artifacts"], tool)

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

    def test_file_traversal_is_blocked(self) -> None:
        job = self.submit("audio.speak", {"text": "hi", "language": "pt", "mock_sleep": 0.1})
        job = self.wait_status(job, {"done", "error", "canceled"})
        encoded = urllib.parse.quote("../meta.json")
        status, _ = self.request_json("GET", f"/api/jobs/{job['id']}/files/{encoded}")
        self.assertIn(status, (400, 403, 404))


if __name__ == "__main__":
    unittest.main(verbosity=2)
