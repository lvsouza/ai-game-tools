"""Resolve a tool runtime (binary, models and environment) inside the container.

This is the Python replacement for the environment setup that used to live in
the bash dispatcher (`setup_env`/`ensure_gpu_env`). The server executes tool
engines directly; nothing here runs the old AppImage CLI.
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys

TOOL_IDS = (
    "acestepmusic",
    "fluximage",
    "mosssfx",
    "pipertts",
    "skintokensrig",
    "trellis2model",
    "meshtools",
)


def _is_dir(path: str) -> bool:
    return bool(path) and os.path.isdir(path)


def default_data_dir() -> str:
    return os.environ.get("AIGAMETOOLS_DATA_DIR") or os.path.join(
        os.path.expanduser("~"), ".local", "share", "aigametools"
    )


def gpu_vendor() -> str:
    if os.environ.get("AIGAMETOOLS_GPU_VENDOR"):
        return os.environ["AIGAMETOOLS_GPU_VENDOR"]
    if os.access("/dev/kfd", os.R_OK) and _is_dir("/dev/dri"):
        return "amd"
    if os.path.exists("/dev/nvidiactl") or os.path.exists("/dev/nvidia0"):
        return "nvidia"
    if shutil.which("nvidia-smi"):
        try:
            result = subprocess.run(
                ["nvidia-smi", "-L"], capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return "nvidia"
        except (OSError, subprocess.SubprocessError):
            pass
    return "none"


def gpu_arch_for(vendor: str) -> str:
    if os.environ.get("GPU_ARCH"):
        return os.environ["GPU_ARCH"]
    if vendor == "amd":
        return "gfx1102"
    if vendor == "nvidia":
        cap = ""
        if shutil.which("nvidia-smi"):
            try:
                result = subprocess.run(
                    ["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                if result.returncode == 0 and result.stdout.strip():
                    cap = result.stdout.splitlines()[0].strip()
            except (OSError, subprocess.SubprocessError):
                pass
        return cap or "8.9"
    return ""


class ToolRuntime:
    """Paths and environment of the per-tool runtimes installed on demand."""

    def __init__(
        self,
        *,
        data_dir: str | None = None,
        tools_dir: str | None = None,
        runtimes_dir: str | None = None,
        home_dir: str | None = None,
        bundle: str | None = None,
        python: str | None = None,
    ) -> None:
        self.data_dir = os.path.abspath(data_dir or default_data_dir())
        self.home_dir = os.path.abspath(
            home_dir or os.environ.get("AIGAMETOOLS_HOME") or "."
        )
        self.bundle = os.path.abspath(
            bundle or os.environ.get("AIGAMETOOLS_BUNDLE") or self.home_dir
        )
        self.tools_dir = os.path.abspath(
            tools_dir
            or os.environ.get("AIGAMETOOLS_TOOLS_DIR")
            or os.path.join(self.home_dir, "tools")
        )
        self.runtimes_dir = os.path.abspath(
            runtimes_dir
            or os.environ.get("AIGAMETOOLS_RUNTIMES_DIR")
            or os.path.join(self.data_dir, "runtimes")
        )
        self.python = python or os.environ.get("AIGAMETOOLS_UI_PYTHON") or sys.executable
        self.mode = os.environ.get("AIGAMETOOLS_MODE", "container")

    # ------------------------------------------------------------------ paths
    def installed(self, tool: str) -> bool:
        return _is_dir(os.path.join(self.runtimes_dir, tool))

    def root(self, tool: str) -> str:
        runtime = os.path.join(self.runtimes_dir, tool)
        if _is_dir(runtime):
            return runtime
        return os.path.join(self.tools_dir, tool)

    def data_dir_for(self, tool: str) -> str:
        return os.path.join(self.data_dir, "tools", tool)

    def prefix(self, tool: str) -> str:
        """Tool prefix, with the writable overlay the wrappers expect.

        Installed runtimes live under a read-only-ish prefix; the wrappers
        resolve companion binaries and payloads from their own root. The
        overlay (``<data>/tools/<tool>/app``) gives them a writable root with
        every binary and the share tree linked in.
        """
        root = self.root(tool)
        if not self.installed(tool) or tool == "pipertts":
            return root
        data = self.data_dir_for(tool)
        app = os.path.join(data, "app")
        os.makedirs(os.path.join(app, "usr", "bin"), exist_ok=True)
        os.makedirs(os.path.join(app, "usr", "share"), exist_ok=True)
        os.makedirs(os.path.join(data, "models"), exist_ok=True)
        for tool_bin in glob.glob(os.path.join(root, "usr", "bin", "*")):
            target = os.path.join(app, "usr", "bin", os.path.basename(tool_bin))
            if os.path.lexists(target):
                continue
            try:
                os.symlink(tool_bin, target)
            except OSError:
                pass
        share = os.path.join(root, "usr", "share", tool)
        share_target = os.path.join(app, "usr", "share", tool)
        if _is_dir(share) and not os.path.lexists(share_target):
            try:
                os.symlink(share, share_target)
            except OSError:
                pass
        return app

    def binary(self, tool: str) -> str:
        return os.path.join(self.prefix(tool), "usr", "bin", tool)

    def payload(self, tool: str) -> str:
        """Directory with the tool payload (scripts, schemas, docs)."""
        for candidate in (
            os.path.join(self.prefix(tool), "usr", "share", tool),
            os.path.join(self.root(tool), "usr", "share", tool),
            os.path.join(self.root(tool), "share", tool),
        ):
            if _is_dir(candidate):
                return candidate
        return os.path.join(self.prefix(tool), "usr", "share", tool)

    # -------------------------------------------------------------- environment
    def _shared_qwen_models(self) -> str:
        candidates = (
            os.path.join(self.data_dir, "tools", "qwen3", "models"),
            os.path.join(self.tools_dir, "qwen3", "usr", "share", "qwen3", "models"),
            os.path.join(self.tools_dir, "qwen3", "models"),
        )
        for candidate in candidates:
            if _is_dir(candidate):
                return candidate
        return ""

    def _gpu_env(self, env: dict[str, str]) -> None:
        vendor = gpu_vendor()
        env["AIGAMETOOLS_GPU_VENDOR"] = vendor
        if vendor == "none":
            return
        arch = gpu_arch_for(vendor)
        if arch:
            env["GPU_ARCH"] = arch
        if vendor == "nvidia":
            env.setdefault("TORCH_CUDA_ARCH_LIST", arch)
            env.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

    def env_for(self, tool: str) -> dict[str, str]:
        env = os.environ.copy()
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        env.setdefault("PYTHONUNBUFFERED", "1")
        data = self.data_dir_for(tool)
        root = self.prefix(tool)
        installed = self.installed(tool)

        env["AIGAMETOOLS_ROOT"] = self.bundle
        env["AIGAMETOOLS_HOME"] = self.home_dir
        env["AIGAMETOOLS_TOOLS_DIR"] = self.tools_dir
        env["AIGAMETOOLS_RUNTIMES_DIR"] = self.runtimes_dir
        env["AIGAMETOOLS_MODE"] = self.mode
        env["AIGAMETOOLS_EMBEDDED"] = "0"
        env["AIGAMETOOLS_DATA_DIR"] = self.data_dir
        if self.python:
            py_dir = os.path.dirname(os.path.abspath(self.python))
            path = env.get("PATH", "")
            if py_dir and py_dir not in path.split(os.pathsep):
                env["PATH"] = py_dir + os.pathsep + path if path else py_dir

        key = tool.upper()
        env[f"{key}_ROOT"] = root
        env[f"{key}_DATA_DIR"] = data

        if tool == "fluximage":
            shared = self._shared_qwen_models()
            if shared:
                env["FLUXIMAGE_SHARED_MODELS"] = shared

        if tool == "meshtools":
            blender_dirs = {
                "BLENDER_USER_CONFIG": os.path.join(data, "blender", "config"),
                "BLENDER_USER_SCRIPTS": os.path.join(data, "blender", "scripts"),
                "BLENDER_USER_DATAFILES": os.path.join(data, "blender", "datafiles"),
                "PYTHONPYCACHEPREFIX": os.path.join(data, "pycache"),
            }
            for name, path in blender_dirs.items():
                os.makedirs(path, exist_ok=True)
                env[name] = path
            tmp = env.get("TMPDIR") or os.path.join(data, "tmp")
            os.makedirs(tmp, exist_ok=True)
            env["TMPDIR"] = tmp

        if installed:
            os.makedirs(os.path.join(data, "models"), exist_ok=True)
            os.makedirs(os.path.join(data, "voices"), exist_ok=True)
            if tool == "acestepmusic":
                env["ACESTEPMUSIC_MODELS_DIR"] = os.path.join(data, "models")
            elif tool == "fluximage":
                env["FLUXIMAGE_MODELS_DIR"] = os.path.join(data, "models")
                env["FLUXIMAGE_BUNDLED_MODELS"] = os.path.join(data, "models")
            elif tool == "mosssfx":
                env["MOSSSFX_MODELS_DIR"] = os.path.join(data, "models")
            elif tool == "trellis2model":
                env["TRELLIS2MODEL_MODELS_DIR"] = os.path.join(data, "models")
            elif tool == "pipertts":
                env["PIPERTTS_VOICES_DIR"] = os.path.join(data, "voices")

        os.makedirs(data, exist_ok=True)
        self._gpu_env(env)
        return env

    def env_for_tools(self, tools: list[str]) -> dict[str, str]:
        env = os.environ.copy()
        for tool in dict.fromkeys(tools):
            env.update(self.env_for(tool))
        return env
