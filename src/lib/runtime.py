"""Resolve a tool runtime (binary, models and environment) inside the container.

This is the Python replacement for the environment setup that used to live in
the bash dispatcher (`setup_env`/`ensure_gpu_env`). The server executes tool
engines directly; nothing here runs the old AppImage CLI.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys

TOOL_IDS = (
    "acestepmusic",
    "ardy",
    "birefnet",
    "fluximage",
    "mosssfx",
    "pipertts",
    "skintokensrig",
    "trellis2model",
    "meshtools",
    "treegen",
    "nodejs",
    "character",
)


def _is_dir(path: str) -> bool:
    return bool(path) and os.path.isdir(path)


def _prepend(env: dict[str, str], key: str, value: str, sep: str = os.pathsep) -> None:
    if not value:
        return
    current = env.get(key, "")
    parts = current.split(sep) if current else []
    if value in parts:
        return
    env[key] = value + sep + current if current else value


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
        """Installed tool prefix (runtimes dir, or the bundled tools dir)."""
        return self.root(tool)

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
    def shared_qwen_models(self) -> str:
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
        elif vendor == "amd" and arch:
            env["PYTORCH_ROCM_ARCH"] = arch
            env["AMDGPU_TARGETS"] = arch
            env["HCC_AMDGPU_TARGET"] = arch

    def env_for(self, tool: str) -> dict[str, str]:
        env = os.environ.copy()
        env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
        env.setdefault("PYTHONUNBUFFERED", "1")
        data = self.data_dir_for(tool)
        root = self.prefix(tool)
        payload = os.path.join(root, "usr", "share", tool)
        installed = self.installed(tool)

        env["AIGAMETOOLS_ROOT"] = self.bundle
        env["AIGAMETOOLS_HOME"] = self.home_dir
        env["AIGAMETOOLS_TOOLS_DIR"] = self.tools_dir
        env["AIGAMETOOLS_RUNTIMES_DIR"] = self.runtimes_dir
        env["AIGAMETOOLS_MODE"] = self.mode
        env["AIGAMETOOLS_EMBEDDED"] = "0"
        env["AIGAMETOOLS_DATA_DIR"] = self.data_dir
        if self.python:
            _prepend(env, "PATH", os.path.dirname(os.path.abspath(self.python)))

        key = tool.upper()
        env[f"{key}_ROOT"] = root
        env[f"{key}_DATA_DIR"] = data

        self._gpu_env(env)

        if tool == "pipertts":
            _prepend(env, "PYTHONPATH", os.path.join(root, "usr", "pylib"))
        elif tool == "mosssfx":
            self._activate_mosssfx(env, root, payload, data)
        elif tool == "acestepmusic":
            self._activate_acestepmusic(env, root, payload, data)
        elif tool == "skintokensrig":
            self._activate_skintokens(env, root, payload, data)
        elif tool == "trellis2model":
            self._activate_trellis2(env, root, payload, data)
        elif tool == "birefnet":
            self._activate_birefnet(env, root, payload, data)
        elif tool == "ardy":
            self._activate_ardy(env, root, payload, data)
        elif tool == "meshtools":
            self._blender_dirs(env, data)
            meshopt_python = os.path.join(root, "usr", "python", "bin", "python3")
            if os.access(meshopt_python, os.X_OK):
                env["MESHTOOLS_PYTHON"] = meshopt_python
        elif tool == "fluximage":
            shared = self.shared_qwen_models()
            if shared:
                env["FLUXIMAGE_SHARED_MODELS"] = shared
        elif tool == "character":
            _prepend(env, "PYTHONPATH", os.path.join(payload, "pylib"))
            env["CHARACTER_MODELS_DIR"] = os.path.join(data, "models")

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
            elif tool == "birefnet":
                env["BIREFNET_MODELS_DIR"] = os.path.join(data, "models")
            elif tool == "pipertts":
                env["PIPERTTS_VOICES_DIR"] = os.path.join(data, "voices")

        os.makedirs(data, exist_ok=True)
        return env

    def _activate_mosssfx(self, env: dict[str, str], root: str, payload: str, data: str) -> None:
        src = os.path.join(payload, "src")
        _prepend(env, "PYTHONPATH", src)
        env["MODEL_ID"] = os.path.join(data, "models", "MOSS-SoundEffect-v2.0")
        env["OUTPUT_DIR"] = os.path.join(data, "outputs")
        env["HF_HOME"] = os.path.join(data, "hf-cache")
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["HF_HUB_DISABLE_TELEMETRY"] = "1"
        env["TRITON_CACHE_DIR"] = os.path.join(data, "cache", "triton")
        env["TORCHDYNAMO_DISABLE"] = "1"
        if env.get("AIGAMETOOLS_GPU_VENDOR") == "amd":
            env["TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL"] = "1"
            env.setdefault("PYTORCH_HIP_ALLOC_CONF", "expandable_segments:True")
        env.setdefault("CPU_VAE", "1")
        env.setdefault("NORMALIZE", "1")
        env.setdefault("NORMALIZE_DBFS", "-1.0")
        env.setdefault("MAX_INFERENCE_SECONDS", "30")
        env.setdefault("MALLOC_ARENA_MAX", "2")
        env.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
        _prepend(env, "PATH", os.path.join(payload, "python", "bin"))
        for path in (
            env["TRITON_CACHE_DIR"],
            env["OUTPUT_DIR"],
            env["HF_HOME"],
            os.path.join(data, "cache"),
        ):
            os.makedirs(path, exist_ok=True)

    def _activate_acestepmusic(self, env: dict[str, str], root: str, payload: str, data: str) -> None:
        src = os.path.join(payload, "src")
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(
            [src, os.path.join(src, "shims")] + ([existing] if existing else [])
        )
        env["ACESTEPMUSIC_SRC"] = src
        env["ACESTEP_CHECKPOINTS_DIR"] = os.path.join(data, "models")
        env["HF_HOME"] = os.path.join(data, "cache", "hf")
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env.setdefault("ACESTEP_CONSTRAINED_DECODING", "false")
        env["ACESTEP_LM_BACKEND"] = "pt"
        env["ACESTEP_DEVICE"] = "cpu"
        env.setdefault("ACESTEP_SKIP_MODEL_CODE_SYNC", "1")
        env["ACESTEP_LM_DEVICE"] = "cpu"
        env["TOKENIZERS_PARALLELISM"] = "false"
        env["MALLOC_ARENA_MAX"] = "2"
        env["MALLOC_TRIM_THRESHOLD_"] = "131072"
        env["TRITON_CACHE_DIR"] = os.path.join(data, "cache", "triton")
        env["TORCHINDUCTOR_CACHE_DIR"] = os.path.join(data, "cache", "torchinductor")
        env["TMPDIR"] = os.path.join(data, "cache", "tmp")
        _prepend(env, "PATH", os.path.join(payload, "python", "bin"))
        for path in (
            env["HF_HOME"],
            env["TRITON_CACHE_DIR"],
            env["TORCHINDUCTOR_CACHE_DIR"],
            env["TMPDIR"],
            os.path.join(data, "outputs"),
        ):
            os.makedirs(path, exist_ok=True)

    def _activate_skintokens(self, env: dict[str, str], root: str, payload: str, data: str) -> None:
        src = os.path.join(payload, "src")
        _prepend(env, "PYTHONPATH", src)
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["HF_HOME"] = os.path.join(data, "cache", "hf")
        env["TRITON_CACHE_DIR"] = os.path.join(data, "cache", "triton")
        env["TORCHINDUCTOR_CACHE_DIR"] = os.path.join(data, "cache", "torchinductor")
        env["USE_FLASH3"] = "0"
        env["XFORMERS_IGNORE_FLASH_VERSION_CHECK"] = "1"
        env.setdefault("RIG_DEVICE", "auto")
        env.setdefault("RIG_AUTO_CPU_FALLBACK", "1")
        env["GRADIO_ANALYTICS_ENABLED"] = "False"
        _prepend(env, "PATH", os.path.join(payload, "python", "bin"))
        _prepend(env, "LD_LIBRARY_PATH", os.path.join(payload, "python", "lib"))
        if env.get("AIGAMETOOLS_GPU_VENDOR") == "amd":
            if not env.get("HSA_OVERRIDE_GFX_VERSION"):
                env.pop("HSA_OVERRIDE_GFX_VERSION", None)
            env.setdefault("PYTORCH_HIP_ALLOC_CONF", "expandable_segments:True")
        for path in (
            os.path.join(data, "outputs"),
            env["HF_HOME"],
            env["TRITON_CACHE_DIR"],
            env["TORCHINDUCTOR_CACHE_DIR"],
        ):
            os.makedirs(path, exist_ok=True)

    def _activate_trellis2(self, env: dict[str, str], root: str, payload: str, data: str) -> None:
        src = os.path.join(payload, "src")
        existing = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = os.pathsep.join(
            [src, os.path.join(src, "third_party", "TRELLIS.2"), os.path.join(src, "shims")]
            + ([existing] if existing else [])
        )
        env["HF_HOME"] = os.path.join(data, "hf-home")
        env["HF_HUB_CACHE"] = os.path.join(data, "models", "hf", "hub")
        env["HF_MODULES_CACHE"] = os.path.join(data, "hf-home", "modules")
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["TRITON_CACHE_DIR"] = os.path.join(data, "cache", "triton")
        env.setdefault("TRELLIS2MODEL_RUNS_DIR", os.path.join(data, "runs"))
        env["FORCE_CUDA"] = "1"
        if env.get("AIGAMETOOLS_GPU_VENDOR") == "amd":
            env["TORCH_BLAS_PREFER_HIPBLASLT"] = "0"
            env["TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL"] = "1"
            # Do not enable expandable_segments here: hipMemcpy2D (CuMesh)
            # fails with "invalid argument" on blocks from expandable segments.
            env.pop("PYTORCH_HIP_ALLOC_CONF", None)
        if env.get("AIGAMETOOLS_GPU_VENDOR") == "amd":
            env.setdefault("ATTN_BACKEND", "sdpa")
        else:
            env.setdefault("ATTN_BACKEND", "auto")
        env["SPARSE_CONV_BACKEND"] = "flex_gemm"
        env["MALLOC_ARENA_MAX"] = "2"
        _prepend(env, "PATH", os.path.join(payload, "python", "bin"))
        for path in (
            env["TRITON_CACHE_DIR"],
            env["TRELLIS2MODEL_RUNS_DIR"],
            env["HF_MODULES_CACHE"],
            os.path.join(data, "outputs"),
        ):
            os.makedirs(path, exist_ok=True)

    def _activate_birefnet(self, env: dict[str, str], root: str, payload: str, data: str) -> None:
        scripts = os.path.join(payload, "scripts")
        _prepend(env, "PYTHONPATH", scripts)
        env["BIREFNET_MODELS_DIR"] = os.path.join(data, "models")
        env["HF_HOME"] = os.path.join(data, "hf-home")
        env["HF_HUB_CACHE"] = os.path.join(data, "models", "hf", "hub")
        env["HF_MODULES_CACHE"] = os.path.join(data, "hf-home", "modules")
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["TRITON_CACHE_DIR"] = os.path.join(data, "cache", "triton")
        env["TORCHINDUCTOR_CACHE_DIR"] = os.path.join(data, "cache", "torchinductor")
        env["MALLOC_ARENA_MAX"] = "2"
        _prepend(env, "PATH", os.path.join(payload, "python", "bin"))
        _prepend(env, "LD_LIBRARY_PATH", os.path.join(payload, "python", "lib"))
        if env.get("AIGAMETOOLS_GPU_VENDOR") == "amd":
            env["TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL"] = "1"
            env.setdefault("PYTORCH_HIP_ALLOC_CONF", "expandable_segments:True")
        for path in (
            env["TRITON_CACHE_DIR"],
            env["TORCHINDUCTOR_CACHE_DIR"],
            env["HF_MODULES_CACHE"],
            os.path.join(data, "outputs"),
        ):
            os.makedirs(path, exist_ok=True)

    def _activate_ardy(self, env: dict[str, str], root: str, payload: str, data: str) -> None:
        src = os.path.join(payload, "src")
        _prepend(env, "PYTHONPATH", src)
        env["HF_HOME"] = os.path.join(data, "hf")
        env["HF_HUB_CACHE"] = os.path.join(data, "hf", "hub")
        env["HF_HUB_OFFLINE"] = "1"
        env["TRANSFORMERS_OFFLINE"] = "1"
        env["CHECKPOINTS_DIR"] = os.path.join(data, "checkpoints")
        env["TRITON_CACHE_DIR"] = os.path.join(data, "cache", "triton")
        env["TORCHINDUCTOR_CACHE_DIR"] = os.path.join(data, "cache", "torchinductor")
        env.setdefault("ARDY_PROFILE", "low-vram")
        _prepend(env, "PATH", os.path.join(payload, "python", "bin"))
        _prepend(env, "LD_LIBRARY_PATH", os.path.join(payload, "python", "lib"))
        if env.get("AIGAMETOOLS_GPU_VENDOR") == "amd":
            if not env.get("HSA_OVERRIDE_GFX_VERSION"):
                env.pop("HSA_OVERRIDE_GFX_VERSION", None)
            env.setdefault("PYTORCH_HIP_ALLOC_CONF", "expandable_segments:True")
        for path in (
            env["HF_HUB_CACHE"],
            env["CHECKPOINTS_DIR"],
            env["TRITON_CACHE_DIR"],
            env["TORCHINDUCTOR_CACHE_DIR"],
            os.path.join(data, "outputs"),
        ):
            os.makedirs(path, exist_ok=True)

    def _blender_dirs(self, env: dict[str, str], data: str) -> None:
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

    def env_for_tools(self, tools: list[str]) -> dict[str, str]:
        env = os.environ.copy()
        for tool in dict.fromkeys(tools):
            env.update(self.env_for(tool))
        return env
