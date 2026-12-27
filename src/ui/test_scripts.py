#!/usr/bin/env python3
"""Tests for Python-in-container script execution, SDK and custom steps."""

from __future__ import annotations

import base64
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
import urllib.request
import wave
import zipfile
from pathlib import Path
from typing import Any

import mock_tool
import server

UI_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(UI_DIR, "..", ".."))
LIB_DIR = os.path.abspath(os.path.join(UI_DIR, "..", "lib"))
SDK_DIR = os.path.abspath(os.path.join(UI_DIR, "..", "sdk"))
for path in (LIB_DIR, SDK_DIR):
    if path not in sys.path:
        sys.path.insert(0, path)

TOOLS = json.load(open(os.path.join(LIB_DIR, "tools.json"), encoding="utf-8"))["tools"]


def _wav_bytes(seconds: float = 0.2) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(8000)
        handle.writeframes(b"\x00\x00" * int(8000 * seconds))
    return buffer.getvalue()


def _pack_entries(entries: dict[str, bytes]) -> bytes:
    out = bytearray()
    for rel in sorted(entries):
        path = rel.encode("utf-8")
        data = entries[rel]
        out += len(path).to_bytes(4, "big")
        out += path
        out += len(data).to_bytes(8, "big")
        out += data
    return bytes(out)


def _wheel_bytes() -> bytes:
    import io
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("demo_pkg/__init__.py", 'VALUE = "wheel-ok"\n')
        archive.writestr(
            "demo_pkg-0.1.dist-info/METADATA",
            "Metadata-Version: 2.1\nName: demo-pkg\nVersion: 0.1\n",
        )
        archive.writestr(
            "demo_pkg-0.1.dist-info/WHEEL",
            "Wheel-Version: 1.0\nGenerator: test\nRoot-Is-Purelib: true\nTag: py3-none-any\n",
        )
        archive.writestr(
            "demo_pkg-0.1.dist-info/RECORD",
            "demo_pkg/__init__.py,,\ndemo_pkg-0.1.dist-info/METADATA,,\n"
            "demo_pkg-0.1.dist-info/WHEEL,,\ndemo_pkg-0.1.dist-info/RECORD,,\n",
        )
    return buffer.getvalue()


class ScriptRunnerTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.mkdtemp(prefix="scripts-test-")
        cls.data_dir = os.path.join(cls.tmp, "data")
        cls.workspace = os.path.join(cls.tmp, "workspace")
        os.makedirs(cls.data_dir)
        os.makedirs(cls.workspace)
        cls.web_dir = os.path.join(cls.tmp, "web")
        os.makedirs(cls.web_dir)
        with open(os.path.join(cls.web_dir, "index.html"), "w", encoding="utf-8") as handle:
            handle.write("<html></html>")
        cls.manager = server.JobManager(
            data_dir=cls.data_dir,
            ui_dir=UI_DIR,
            mock=True,
            workspace_dir=cls.workspace,
        )
        cls.httpd = server.create_server("127.0.0.1", 0, cls.manager, UI_DIR, cls.web_dir)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.files = {
            "input.png": mock_tool.png_bytes(16, 16),
            "rigged.glb": mock_tool.glb_bytes(rigged=True),
            "animated.glb": mock_tool.glb_bytes(rigged=True, animated=True),
            "mesh.glb": mock_tool.glb_bytes(),
            "input.wav": _wav_bytes(),
        }

    @classmethod
    def tearDownClass(cls) -> None:
        cls.manager.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def request(self, method: str, path: str, body: Any = None, raw: bytes | None = None, headers: dict[str, str] | None = None) -> Any:
        url = self.base + path
        request_headers = dict(headers or {})
        data = raw
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=request_headers, method=method)
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read().decode("utf-8")
            return json.loads(text) if text.strip() else None

    def create_run(self, script: str, *, files: dict[str, bytes] | None = None, meta: dict[str, Any] | None = None) -> str:
        entries = dict(self.files)
        entries["pipeline.py"] = script.encode("utf-8")
        if files:
            entries.update(files)
        meta_full: dict[str, Any] = {
            "script": "pipeline.py",
            "args": [],
            "quiet": False,
            "cpu": 1,
            "timeout": 60,
        }
        if meta:
            meta_full.update(meta)
        meta_bytes = json.dumps(meta_full).encode("utf-8")
        envelope = len(meta_bytes).to_bytes(4, "big") + meta_bytes + _pack_entries(entries)
        result = self.request(
            "POST",
            "/api/scripts",
            raw=envelope,
            headers={"Content-Type": "application/x-aigametools-project"},
        )
        return str(result["id"])

    def stream_run(self, run_id: str, timeout: float = 60.0) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        chunks: list[tuple[float, str, bytes]] = []
        done: dict[str, Any] | None = None
        with urllib.request.urlopen(self.base + f"/api/scripts/{run_id}/stream?since=0", timeout=timeout) as response:
            while time.monotonic() < deadline:
                raw = response.readline()
                if not raw:
                    break
                event = json.loads(raw.decode("utf-8"))
                if event.get("type") == "chunk":
                    chunks.append((time.monotonic(), str(event.get("stream")), base64.b64decode(event.get("data") or "")))
                elif event.get("type") == "done":
                    done = event
                    break
        self.assertIsNotNone(done, "stream ended without a done event")
        snapshot = self.request("GET", f"/api/scripts/{run_id}")
        return {"chunks": chunks, "done": done, "snapshot": snapshot}

    def run_script(self, script: str, *, files: dict[str, bytes] | None = None, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        run_id = self.create_run(script, files=files, meta=meta)
        result = self.stream_run(run_id)
        result["run_id"] = run_id
        return result

    @staticmethod
    def stdout(result: dict[str, Any]) -> str:
        return b"".join(data for _, stream, data in result["chunks"] if stream == "stdout").decode("utf-8", errors="replace")

    @staticmethod
    def stderr(result: dict[str, Any]) -> str:
        return b"".join(data for _, stream, data in result["chunks"] if stream == "stderr").decode("utf-8", errors="replace")

    # ------------------------------------------------------------ streaming
    def test_realtime_stream_stdout_stderr_and_exit_code(self) -> None:
        script = (
            "import sys, time\n"
            "sys.stdout.write('first-line\\r'); sys.stdout.flush()\n"
            "sys.stderr.write('err-line\\n'); sys.stderr.flush()\n"
            "time.sleep(1.0)\n"
            "sys.stdout.write('second-line\\n'); sys.stdout.flush()\n"
        )
        run_id = self.create_run(script)
        start = time.monotonic()
        result = self.stream_run(run_id)
        chunks = [(at - start, stream, data) for at, stream, data in result["chunks"]]
        first_stdout = next((at for at, stream, data in chunks if stream == "stdout" and data == b"first-line\r"), None)
        self.assertIsNotNone(first_stdout, chunks)
        self.assertLess(first_stdout, 0.8, "stdout was not streamed in real time")
        self.assertEqual(self.stdout(result), "first-line\rsecond-line\n")
        self.assertIn("err-line\n", self.stderr(result))
        self.assertEqual(result["done"]["status"], "done")
        self.assertEqual(result["done"]["exit_code"], 0)

    def test_exit_code_and_traceback(self) -> None:
        result = self.run_script("import sys\nprint('before error', flush=True)\nraise RuntimeError('boom')\n")
        self.assertEqual(result["done"]["status"], "error")
        self.assertEqual(result["done"]["exit_code"], 1)
        self.assertIn("before error", self.stdout(result))
        self.assertIn("RuntimeError: boom", self.stderr(result))

    def test_script_exit_code_is_propagated(self) -> None:
        result = self.run_script("raise SystemExit(7)\n")
        self.assertEqual(result["done"]["status"], "error")
        self.assertEqual(result["done"]["exit_code"], 7)

    def test_cancel_running_script(self) -> None:
        run_id = self.create_run("import time\nprint('started', flush=True)\ntime.sleep(30)\n")
        time.sleep(0.4)
        self.request("POST", f"/api/scripts/{run_id}/cancel", {})
        result = self.stream_run(run_id, timeout=15)
        self.assertEqual(result["done"]["status"], "canceled")
        self.assertEqual(result["done"]["exit_code"], 130)
        self.assertIn("started", self.stdout(result))

    def test_timeout_kills_script(self) -> None:
        result = self.run_script(
            "import time\nprint('slow', flush=True)\ntime.sleep(10)\n",
            meta={"timeout": 0.5},
        )
        self.assertEqual(result["done"]["status"], "error")
        self.assertEqual(result["done"]["exit_code"], 124)
        self.assertIn("timed out", self.stderr(result))

    # ------------------------------------------------------------ all tools
    def test_all_tools_via_python_sdk(self) -> None:
        samples: dict[str, tuple[str, dict[str, Any]]] = {
            "audio.speak": ("aigametools.audio.speak(text='hello', mock_sleep=0.01)", {}),
            "audio.music": ("aigametools.audio.music(prompt='rock', mock_sleep=0.01)", {}),
            "audio.effect": ("aigametools.audio.effect(prompt='boom', mock_sleep=0.01)", {}),
            "audio.editor": ("aigametools.audio.editor(audio='input.wav', mock_sleep=0.01)", {}),
            "image.create": ("aigametools.image.create(prompt='fox', mock_sleep=0.01)", {}),
            "image.edit": ("aigametools.image.edit(ref_image='input.png', prompt='edit', mock_sleep=0.01)", {}),
            "model3d.create": ("aigametools.model3d.create(image='input.png', mock_sleep=0.01)", {}),
            "model3d.shape": ("aigametools.model3d.shape(image='input.png', mock_sleep=0.01)", {}),
            "model3d.background": ("aigametools.model3d.background(image='input.png', mock_sleep=0.01)", {}),
            "mesh.cleanup": ("aigametools.mesh.cleanup(mesh='mesh.glb', mock_sleep=0.01)", {}),
            "mesh.retopo": ("aigametools.mesh.retopo(mesh='mesh.glb', mock_sleep=0.01)", {}),
            "mesh.inspect": ("aigametools.mesh.inspect(mesh='mesh.glb', mock_sleep=0.01)", {}),
            "mesh.reattach": ("aigametools.mesh.reattach(source='mesh.glb', target='mesh.glb', mock_sleep=0.01)", {}),
            "mesh.postprocess": ("aigametools.mesh.postprocess(mesh='mesh.glb', mock_sleep=0.01)", {}),
            "mesh.lod": ("aigametools.mesh.lod(mesh='mesh.glb', mock_sleep=0.01)", {}),
            "rig.create": ("aigametools.rig.create(input='mesh.glb', mock_sleep=0.01)", {}),
            "animation.retarget": (
                "aigametools.animation.retarget(target='rigged.glb', source='animated.glb', mock_sleep=0.01)",
                {},
            ),
            "animation.ardy": (
                "aigametools.animation.ardy(target='rigged.glb', prompt='wave', mock_sleep=0.01)",
                {},
            ),
            "rig.manual": (
                "aigametools.rig.manual(model='mesh.glb', preset='human', mock_sleep=0.01)",
                {},
            ),
            "animation.create": (
                "aigametools.animation.create(target='rigged.glb', animation_source='animated.glb', mock_sleep=0.01)",
                {},
            ),
            "vegetation.create": (
                "aigametools.vegetation.create(species='English Oak', seed=42, mock_sleep=0.01)",
                {},
            ),
            "vegetation.ground": (
                "aigametools.vegetation.ground(preset='meadow', seed=734, mock_sleep=0.01)",
                {},
            ),
            "character.create": (
                "aigametools.character.create(preset='neutral', seed=42, mock_sleep=0.01)",
                {},
            ),
        }
        client_tools: dict[str, str] = {}
        for tool_id in TOOLS:
            with self.subTest(tool=tool_id):
                if tool_id in client_tools:
                    script = (
                        "import aigametools\n"
                        "try:\n"
                        f"    {client_tools[tool_id]}\n"
                        "except aigametools.NotSupportedError as exc:\n"
                        "    print('client-side:', 'browser' in str(exc))\n"
                        "else:\n"
                        "    raise AssertionError('expected NotSupportedError')\n"
                    )
                    result = self.run_script(script)
                    self.assertEqual(result["done"]["status"], "done", self.stderr(result))
                    self.assertIn("client-side: True", self.stdout(result))
                    continue
                if tool_id == "model3d.texture":
                    expression = (
                        "shape = aigametools.model3d.shape(image='input.png', mock_sleep=0.01)\n"
                        "job = aigametools.model3d.texture(source_job=shape.id, mock_sleep=0.01)\n"
                    )
                else:
                    self.assertIn(tool_id, samples, f"missing sample for {tool_id}")
                    expression = f"job = {samples[tool_id][0]}\n"
                script = (
                    "import aigametools\n"
                    f"{expression}"
                    "print('RESULT', job.tool, job.status, len(job.artifacts))\n"
                    "assert job.status == 'done', job.error\n"
                    "assert len(job.artifacts) > 0, 'expected artifacts'\n"
                )
                result = self.run_script(script)
                self.assertEqual(result["done"]["status"], "done", f"{tool_id}: {self.stderr(result)}")
                self.assertIn(f"RESULT {tool_id} done", self.stdout(result))
                jobs = result["snapshot"].get("jobs") or []
                self.assertTrue(any(job.get("tool") == tool_id and job.get("status") == "done" for job in jobs), jobs)

    # ------------------------------------------------------------ advanced
    def test_all_tools_advanced_async_call_and_advanced_flags(self) -> None:
        samples: dict[str, str] = {
            "audio.speak": "aigametools.audio.speak(text='advanced')",
            "audio.music": "aigametools.audio.music(prompt='advanced')",
            "audio.effect": "aigametools.audio.effect(prompt='advanced')",
            "image.create": "aigametools.image.create(prompt='advanced', mock_variants=2)",
            "image.edit": "aigametools.image.edit(ref_image='input.png', prompt='advanced')",
            "model3d.create": "aigametools.model3d.create(image='input.png')",
            "model3d.shape": "aigametools.model3d.shape(image='input.png')",
            "model3d.background": "aigametools.model3d.background(image='input.png')",
            "mesh.cleanup": "aigametools.mesh.cleanup(mesh='mesh.glb')",
            "mesh.retopo": "aigametools.mesh.retopo(mesh='mesh.glb')",
            "mesh.inspect": "aigametools.mesh.inspect(mesh='mesh.glb')",
            "mesh.reattach": "aigametools.mesh.reattach(source='mesh.glb', target='mesh.glb')",
            "mesh.postprocess": "aigametools.mesh.postprocess(mesh='mesh.glb')",
            "mesh.lod": "aigametools.mesh.lod(mesh='mesh.glb')",
            "rig.create": "aigametools.rig.create(input='mesh.glb')",
            "animation.retarget": "aigametools.animation.retarget(target='rigged.glb', source='animated.glb')",
            "animation.ardy": "aigametools.animation.ardy(target='rigged.glb', prompt='advanced')",
            "rig.manual": "aigametools.rig.manual(model='mesh.glb', preset='human')",
            "animation.create": "aigametools.animation.create(target='rigged.glb', animation_source='animated.glb', catalog='human/walk')",
        }
        for tool_id, call in samples.items():
            with self.subTest(tool=tool_id):
                expression = call[:-1] + ", wait=False, advanced='--extra-flag 1', mock_sleep=0.01)"
                script = (
                    "import aigametools\n"
                    f"job = {expression}\n"
                    "print('QUEUED', job.tool, job.status, flush=True)\n"
                    "finished = job.wait(quiet=True)\n"
                    "print('ADVANCED', finished.tool, finished.status, len(finished.artifacts), flush=True)\n"
                    "assert finished.status == 'done', finished.error\n"
                    "assert len(finished.artifacts) > 0\n"
                )
                result = self.run_script(script)
                self.assertEqual(result["done"]["status"], "done", f"{tool_id}: {self.stderr(result)}")
                self.assertIn(f"ADVANCED {tool_id} done", self.stdout(result))
        texture_script = (
            "import aigametools\n"
            "shape = aigametools.model3d.shape(image='input.png', wait=False, mock_sleep=0.01).wait(quiet=True)\n"
            "job = aigametools.model3d.texture(source_job=shape.id, wait=False, advanced='--extra 1', mock_sleep=0.01)\n"
            "finished = job.wait(quiet=True)\n"
            "print('ADVANCED model3d.texture', finished.status, len(finished.artifacts), flush=True)\n"
            "assert finished.status == 'done' and finished.artifacts\n"
        )
        result = self.run_script(texture_script)
        self.assertEqual(result["done"]["status"], "done", self.stderr(result))
        self.assertIn("ADVANCED model3d.texture done", self.stdout(result))

    def test_python_deps_assets_history_and_download_requests(self) -> None:
        script = r'''
import urllib.request
import aigametools

status = aigametools.deps.status()
assert "tools" in status and status["tools"]
assert isinstance(aigametools.deps.missing("pipertts"), list)
try:
    aigametools.deps.install("not-a-real-dependency", wait=False)
except aigametools.ApiError as exc:
    print("DEPS_ERROR", "unknown" in str(exc).lower() or "not" in str(exc).lower(), flush=True)
else:
    raise AssertionError("expected dependency error")

job = aigametools.image.create(prompt="history needle", seed=7, mock_sleep=0.01, quiet=True)
asset = next(a for a in aigametools.assets.list(limit=50) if a.job_id == job.id)
assert asset.type == "image" and "image" in asset.capabilities
assert asset.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
info = asset.inspect()
assert info.get("valid") is True and info.get("kind") == "image"
edited = aigametools.image.edit(ref_image=asset, prompt="history needle edit", mock_sleep=0.01, quiet=True)
assert edited.status == "done"
req = aigametools.download(job, dest="history/barrel.png")
assert req["dest"] == "history/barrel.png" and req["size"] > 0
req2 = aigametools.download(asset, dest="nested/dir/")
assert req2["dest"] == "nested/dir/" + asset.name
try:
    aigametools.download(asset, dest="../escape.png")
except aigametools.ApiError:
    print("DEST_SAFE", flush=True)
else:
    raise AssertionError("expected traversal rejection")
assert len(aigametools.downloads.list()) == 2
print("ASSETS_OK", asset.name, len(aigametools.jobs.list(limit=5)), flush=True)
'''
        result = self.run_script(script)
        self.assertEqual(result["done"]["status"], "done", self.stderr(result))
        out = self.stdout(result)
        self.assertIn("DEPS_ERROR True", out)
        self.assertIn("DEST_SAFE", out)
        self.assertIn("ASSETS_OK", out)
        snapshot = result["snapshot"]
        downloads = snapshot.get("downloads") or []
        self.assertEqual(len(downloads), 2)
        first = next(item for item in downloads if item["dest"] == "history/barrel.png")
        with urllib.request.urlopen(self.base + first["url"], timeout=10) as response:
            self.assertTrue(response.read().startswith(b"\x89PNG"))

    def test_cli_py_end_to_end_if_binary_available(self) -> None:
        cli = os.environ.get("AIGAMETOOLS_CLI_BIN")
        if not cli:
            for candidate in (
                os.path.join(ROOT_DIR, "src", "cli", "target", "debug", "aigametools"),
                os.path.join(ROOT_DIR, "src", "cli", "target", "release", "aigametools"),
            ):
                if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                    cli = candidate
                    break
        if not cli:
            self.skipTest("CLI binary not built")
        project = os.path.join(self.tmp, "cli-project")
        out_dir = os.path.join(self.tmp, "cli-out")
        os.makedirs(project, exist_ok=True)
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(project, "input.png"), "wb") as handle:
            handle.write(mock_tool.png_bytes(16, 16))
        with open(os.path.join(project, "pipeline.py"), "w", encoding="utf-8") as handle:
            handle.write(
                "import sys, aigametools\n"
                "from pathlib import Path\n"
                "print('CLIARGS', sys.argv[1:], flush=True)\n"
                "job = aigametools.image.create(prompt='cli', mock_sleep=0.01)\n"
                "print('CLIJOB', job.status, flush=True)\n"
                "aigametools.download(job, dest='downloaded/result.png')\n"
                "Path('outputs/cli.txt').write_text('from cli', encoding='utf-8')\n"
            )
        env = os.environ.copy()
        env["AIGAMETOOLS_API_URL"] = self.base
        completed = subprocess.run(
            [cli, "py", os.path.join(project, "pipeline.py"), "-o", out_dir + os.sep, "--", "arg1", "--flag"],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("CLIARGS ['arg1', '--flag']", completed.stdout)
        self.assertIn("CLIJOB done", completed.stdout)
        self.assertTrue(os.path.isfile(os.path.join(out_dir, "cli.txt")))
        self.assertTrue(os.path.isfile(os.path.join(out_dir, "downloaded", "result.png")))
        # Default output root is the cwd where the command runs; --py remains an alias.
        default_cwd = os.path.join(self.tmp, "cli-cwd")
        os.makedirs(default_cwd, exist_ok=True)
        alias = subprocess.run(
            [cli, "--py", "import aigametools; j = aigametools.audio.speak(text='alias', mock_sleep=0.01); aigametools.download(j, dest='alias/voice.wav')", "--project", project],
            cwd=default_cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(alias.returncode, 0, alias.stderr)
        self.assertTrue(os.path.isfile(os.path.join(default_cwd, "alias", "voice.wav")))
        no_dl = subprocess.run(
            [cli, "py", "import aigametools; j = aigametools.audio.speak(text='nodl', mock_sleep=0.01); aigametools.download(j, dest='nodl.wav')", "--project", project, "--no-download"],
            cwd=default_cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(no_dl.returncode, 0, no_dl.stderr)
        self.assertFalse(os.path.exists(os.path.join(default_cwd, "nodl.wav")))
        # inline code
        inline = subprocess.run(
            [cli, "--py", "print('INLINE', 2 + 2)", "--project", project],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(inline.returncode, 0, inline.stderr)
        self.assertIn("INLINE 4", inline.stdout)
        # exit code propagation
        failing = subprocess.run(
            [cli, "--py", "import sys; print('FAILING', flush=True); sys.exit(5)", "--project", project],
            env=env,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(failing.returncode, 5)
        self.assertIn("FAILING", failing.stdout)

    def test_advanced_pipeline_steps_ffmpeg_publish_and_artifacts(self) -> None:
        script = r'''
import json
from pathlib import Path
import aigametools
from aigametools import run

speech = aigametools.audio.speak(text="pipeline", mock_sleep=0.01)
print("SPEECH", speech.status, len(speech.artifacts), flush=True)
trimmed = run.ffmpeg(
    input=speech.artifacts[0].path,
    output="outputs/trimmed.wav",
    args=["-ss", "0", "-t", "0.2"],
    quiet=True,
)
print("TRIMMED", trimmed.status, trimmed.artifacts[0].capabilities, flush=True)
published = run.publish("outputs/trimmed.wav", type="audio", title="Trimmed audio")
info = run.inspect("outputs/trimmed.wav")
Path("outputs/note.txt").write_text("direct output", encoding="utf-8")
print("PUBLISHED", published["type"], published["name"], info["analysis"]["kind"], flush=True)
'''
        result = self.run_script(script)
        self.assertEqual(result["done"]["status"], "done", self.stderr(result))
        out = self.stdout(result)
        self.assertIn("SPEECH done", out)
        self.assertIn("TRIMMED done ['audio']", out)
        self.assertIn("PUBLISHED audio", out)
        artifacts = result["snapshot"]["artifacts"]
        names = {artifact["name"] for artifact in artifacts}
        self.assertIn("trimmed.wav", names)
        self.assertIn("note.txt", names)
        trimmed = next(a for a in artifacts if a["name"] == "trimmed.wav")
        self.assertEqual(trimmed["type"], "audio")
        self.assertIn("audio", trimmed["capabilities"])
        jobs = result["snapshot"]["jobs"]
        tools = {job["tool"] for job in jobs}
        self.assertIn("audio.speak", tools)
        self.assertFalse(any(tool.startswith("script.") for tool in tools), tools)
        self.assertTrue(all(job["pipeline_id"] == result["run_id"] for job in jobs))
        assets = self.request("GET", "/api/assets?limit=100")
        asset_tools = {job["tool"] for job in assets.get("jobs", []) if job["pipeline_id"] == result["run_id"]}
        self.assertNotIn("script.ffmpeg", asset_tools)

    def test_steps_are_internal_and_keep_fifo_with_jobs(self) -> None:
        script = r'''
import aigametools
from aigametools import run

first = aigametools.image.create(prompt="fifo image", wait=False, mock_sleep=1.05)
second = aigametools.audio.speak(text="fifo audio", wait=False, mock_sleep=1.05)
step = run.python(
    "from pathlib import Path\n"
    "Path('step_output.txt').write_text('internal', encoding='utf-8')\n"
    "print('STEP_LOG', flush=True)\n",
    outputs=["step_output.txt"],
    wait=False,
    quiet=False,
)
first.wait(quiet=True)
second.wait(quiet=True)
step.wait()
print("IDS", first.id, second.id, step.id, flush=True)
print("STEP_ART", step.artifacts[0].name, step.artifacts[0].path, flush=True)
'''
        result = self.run_script(script)
        self.assertEqual(result["done"]["status"], "done", self.stderr(result))
        self.assertIn("STEP_LOG", self.stderr(result))
        out = self.stdout(result)
        ids_line = next(line for line in out.splitlines() if line.startswith("IDS "))
        _, first_id, second_id, step_id = ids_line.split()
        snapshot = result["snapshot"]
        tools = {job["tool"] for job in snapshot.get("jobs", [])}
        self.assertEqual(tools, {"image.create", "audio.speak"})
        self.assertNotIn("script.python", tools)
        # The internal step is not in /api/jobs or /api/assets.
        all_jobs = self.request("GET", "/api/jobs?limit=100")
        self.assertFalse(any(str(job.get("tool", "")).startswith("script.") for job in all_jobs.get("jobs", [])))
        assets = self.request("GET", "/api/assets?limit=100")
        self.assertFalse(any(str(job.get("tool", "")).startswith("script.") for job in assets.get("jobs", [])))
        # Step output did not leak into run artifacts / asset history.
        artifact_names = {a["name"] for a in snapshot.get("artifacts", [])}
        self.assertNotIn("step_output.txt", artifact_names)
        # The internal step endpoint still exposes its snapshot and artifacts.
        step_snapshot = self.request("GET", f"/api/scripts/{result['run_id']}/steps/{step_id}")
        self.assertEqual(step_snapshot["status"], "done")
        self.assertEqual(step_snapshot["kind"], "step")
        self.assertEqual(step_snapshot["artifacts"][0]["name"], "step_output.txt")
        self.assertIn("STEP_LOG", self.stderr(result))
        # FIFO: first job -> second job -> internal step, in arrival order.
        first_job = self.request("GET", f"/api/jobs/{first_id}")
        second_job = self.request("GET", f"/api/jobs/{second_id}")
        self.assertLessEqual(str(first_job["finished"]), str(second_job["started"]))
        self.assertLessEqual(str(second_job["finished"]), str(step_snapshot["started"]))

    def test_bpy_blender_step_uses_meshtools_blender(self) -> None:
        # Create a fake meshtools runtime whose "blender" executes the bpy script.
        runtime_root = self.manager.runtime.runtimes_dir
        payload = os.path.join(runtime_root, "meshtools", "usr", "share", "meshtools")
        blender = os.path.join(payload, "blender", "blender")
        os.makedirs(os.path.dirname(blender), exist_ok=True)
        with open(blender, "w", encoding="utf-8") as handle:
            handle.write(
                "#!/bin/sh\n"
                "py=''\n"
                "prev=''\n"
                "for arg in \"$@\"; do\n"
                "  if [ \"$prev\" = '--python' ]; then py=\"$arg\"; fi\n"
                "  prev=\"$arg\"\n"
                "done\n"
                "[ -n \"$py\" ] || exit 2\n"
                "exec \"$AIGAMETOOLS_TEST_PYTHON\" \"$py\" \"$@\"\n"
            )
        os.chmod(blender, 0o755)
        previous_python = os.environ.get("AIGAMETOOLS_TEST_PYTHON")
        os.environ["AIGAMETOOLS_TEST_PYTHON"] = sys.executable
        try:
            script = r'''
import base64
import os
from pathlib import Path
from aigametools import run

Path("adjust.py").write_text(
    "import base64, os, sys\n"
    "from pathlib import Path\n"
    "payload = base64.b64decode(os.environ['BPY_PAYLOAD'])\n"
    "Path('outputs/adjusted.glb').write_bytes(payload)\n"
    "print('BPY_RAN', '--background' in sys.argv, flush=True)\n",
    encoding="utf-8",
)
job = run.blender("adjust.py", outputs=["outputs/adjusted.glb"], quiet=True)
print("BLENDER", job.status, job.artifacts[0].name, flush=True)
'''
            # Env vars are inherited from the server process, so expose the payload
            # through a project file instead (more faithful to the container).
            glb_b64 = base64.b64encode(mock_tool.glb_bytes()).decode("ascii")
            script = script.replace("os.environ['BPY_PAYLOAD']", "open('payload.b64').read()")
            script = script.replace(
                "Path(\"adjust.py\").write_text(",
                "Path('payload.b64').write_text('" + glb_b64 + "')\nPath(\"adjust.py\").write_text(",
            )
            result = self.run_script(script)
            self.assertEqual(result["done"]["status"], "done", self.stderr(result))
            self.assertIn("BLENDER done", self.stdout(result))
            artifacts = result["snapshot"]["artifacts"]
            adjusted = next(a for a in artifacts if "adjusted.glb" in a["name"])
            self.assertEqual(adjusted["type"], "model")
            self.assertIn("model", adjusted["capabilities"])
        finally:
            if previous_python is None:
                os.environ.pop("AIGAMETOOLS_TEST_PYTHON", None)
            else:
                os.environ["AIGAMETOOLS_TEST_PYTHON"] = previous_python
            shutil.rmtree(os.path.join(runtime_root, "meshtools"), ignore_errors=True)

    def test_validation_loop_with_mesh_inspect_and_lod(self) -> None:
        script = r'''
import json
from pathlib import Path
import aigametools

attempts = 0
accepted = None
for seed in [1, 2, 3]:
    attempts += 1
    model = aigametools.model3d.create(image="input.png", seed=seed, mock_sleep=0.01)
    inspected = aigametools.mesh.inspect(mesh=model.artifacts[0].path, mock_sleep=0.01)
    report = json.loads(Path(inspected.artifacts[0].path).read_text(encoding="utf-8"))
    print("ATTEMPT", attempts, report["stats"]["watertight"], flush=True)
    if report["stats"]["watertight"]:
        accepted = model
        break
assert accepted is not None
clean = aigametools.mesh.cleanup(mesh=accepted.artifacts[0].path, mock_sleep=0.01)
lods = aigametools.mesh.lod(mesh=clean.artifacts[0].path, mock_sleep=0.01)
print("CHAINS", len(accepted.artifacts), len(clean.artifacts), len(lods.artifacts), flush=True)
'''
        result = self.run_script(script)
        self.assertEqual(result["done"]["status"], "done", self.stderr(result))
        self.assertIn("ATTEMPT 1 True", self.stdout(result))
        self.assertIn("CHAINS", self.stdout(result))
        jobs = result["snapshot"]["jobs"]
        tools = [job["tool"] for job in jobs]
        self.assertEqual(tools.count("model3d.create"), 1)
        self.assertIn("mesh.inspect", tools)
        self.assertIn("mesh.cleanup", tools)
        self.assertIn("mesh.lod", tools)
        self.assertTrue(all(job["status"] == "done" for job in jobs))

    def test_requirements_venv_from_local_wheel_and_cache(self) -> None:
        wheel = _wheel_bytes()
        script = (
            "import demo_pkg\n"
            "print('WHEEL', demo_pkg.VALUE, flush=True)\n"
        )
        files = {
            "requirements.txt": b"./demo_pkg-0.1-py3-none-any.whl\n",
            "demo_pkg-0.1-py3-none-any.whl": wheel,
        }
        result = self.run_script(script, files=files, meta={"offline": True})
        self.assertEqual(result["done"]["status"], "done", self.stderr(result))
        self.assertIn("WHEEL wheel-ok", self.stdout(result))
        # Second run must reuse the cached environment without reinstalling.
        result2 = self.run_script(script, files=files, meta={"offline": True, "no_install": True})
        self.assertEqual(result2["done"]["status"], "done", self.stderr(result2))
        self.assertNotIn("creating script environment", self.stderr(result2))

    def test_missing_requirement_streams_setup_error(self) -> None:
        result = self.run_script(
            "print('should not run')\n",
            files={"requirements.txt": b"package-that-does-not-exist-xyz==1.0\n"},
            meta={"offline": True, "timeout": 30},
        )
        self.assertEqual(result["done"]["status"], "error")
        self.assertIn("failed to install project requirements", self.stderr(result))

    def test_validation_rejects_incompatible_file_and_invalid_publish(self) -> None:
        script = r'''
import aigametools
from aigametools import run
try:
    aigametools.image.edit(ref_image="mesh.glb", prompt="x", mock_sleep=0.01)
except aigametools.ApiError as exc:
    print("REJECTED", "compatible" in str(exc).lower() or "invalid" in str(exc).lower(), flush=True)
else:
    raise AssertionError("expected validation error")
from pathlib import Path
Path("outputs/bad.png").write_text("not a png", encoding="utf-8")
try:
    run.publish("outputs/bad.png", type="image")
except aigametools.ApiError as exc:
    print("BADPUBLISH", "invalid image" in str(exc).lower(), flush=True)
else:
    raise AssertionError("expected publish error")
'''
        result = self.run_script(script)
        self.assertEqual(result["done"]["status"], "done", self.stderr(result))
        self.assertIn("REJECTED True", self.stdout(result))
        self.assertIn("BADPUBLISH True", self.stdout(result))

    def test_sdk_help_and_generated_docstrings(self) -> None:
        script = (
            "import aigametools\n"
            "assert '--prompt' in aigametools.image.create.__doc__\n"
            "text = aigametools.help('image.create')\n"
            "assert 'Examples:' in text and 'RUNTIME' not in text\n"
            "assert 'FIFO' in aigametools.help('queue')\n"
            "assert 'audio.speak' in aigametools.help('examples/audio_trim')\n"
            "assert 'aigametools.audio' in aigametools.help()\n"
            "assert 'libraries' in aigametools.help('libraries').lower()\n"
            "assert 'bpy' in aigametools.help('bpy').lower()\n"
            "assert 'ffmpeg' in aigametools.help('ffmpeg').lower()\n"
            "assert 'install' in aigametools.help('deps').lower()\n"
            "character_help = aigametools.help('character')\n"
            "assert 'Parameter precedence' in character_help and 'aigametools.character.create' in character_help\n"
            "assert 'aigametools.character.create' in aigametools.help('character.create')\n"
            "assert 'character' in aigametools.help()\n"
            "assert 'character' in aigametools.help('sdk').lower()\n"
            "assert 'Returns:' in aigametools.character.create.__doc__\n"
            "assert 'identity' in aigametools.character.create.__doc__.lower()\n"
            "assert any(p['name'].lower() == 'pillow' or p['name'].lower() == 'numpy' for p in aigametools.docs.packages()) or aigametools.docs.packages()\n"
            "assert 'json' in aigametools.docs.show('json').lower()\n"
            "assert 'browser' not in aigametools.rig.manual.__doc__.lower()\n"
            "assert 'browser' not in aigametools.animation.create.__doc__.lower()\n"
            "print('SDK_DOCS_OK', flush=True)\n"
        )
        result = self.run_script(script)
        self.assertEqual(result["done"]["status"], "done", self.stderr(result))
        self.assertIn("SDK_DOCS_OK", self.stdout(result))

    def test_run_listing_grouping_and_delete(self) -> None:
        result = self.run_script(
            "import aigametools\n"
            "job = aigametools.image.create(prompt='x', mock_sleep=0.01)\n"
            "print(job.id, flush=True)\n"
        )
        run_id = result["run_id"]
        listing = self.request("GET", "/api/scripts")
        self.assertTrue(any(item["id"] == run_id for item in listing["scripts"]))
        snapshot = self.request("GET", f"/api/scripts/{run_id}")
        self.assertEqual(snapshot["pipeline_id"], run_id)
        self.assertTrue(all(job["pipeline_id"] == run_id for job in snapshot["jobs"]))
        jobs = self.request("GET", "/api/jobs")
        self.assertTrue(any(job["pipeline_id"] == run_id for job in jobs["jobs"]))
        self.request("DELETE", f"/api/scripts/{run_id}")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.request("GET", f"/api/scripts/{run_id}")
        self.assertEqual(caught.exception.code, 404)


if __name__ == "__main__":
    unittest.main()
