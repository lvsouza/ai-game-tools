#!/usr/bin/env python3
"""Apply the acestepmusic source patches to an ACE-Step checkout.

Usage: python patch_source.py /path/to/ACE-Step-1.5

Patches:
  1. llm_inference.py: honour ACESTEP_CONSTRAINED_DECODING (disabled by default on CPU).
  2. gpu_config.py: CPU-only builds (gpu_memory_gb <= 0) use the "unlimited"
     profile so the LM is available and durations up to 600s are allowed.
"""

from __future__ import annotations

import pathlib
import sys


def patch_constrained(src: pathlib.Path) -> None:
    p = src / "acestep" / "llm_inference.py"
    s = p.read_text()
    if "ACESTEP_CONSTRAINED_DECODING" in s:
        print("llm_inference.py: already patched")
        return
    anchor = (
        '    ) -> Optional[MetadataConstrainedLogitsProcessor]:\n'
        '        """Setup and configure constrained processor for generation"""\n'
    )
    inject = (
        anchor
        + '        if os.environ.get("ACESTEP_CONSTRAINED_DECODING", "").strip().lower() in ("0", "false", "no", "off"):\n'
        + '            use_constrained_decoding = False\n'
        + '            metadata_temperature = None\n'
        + '            codes_temperature = None\n'
    )
    if anchor not in s:
        raise SystemExit("PATCH FAILED: anchor not found in llm_inference.py")
    p.write_text(s.replace(anchor, inject, 1))
    print("llm_inference.py: constrained-decoding patch applied")


def patch_cpu_tier(src: pathlib.Path) -> None:
    p = src / "acestep" / "gpu_config.py"
    s = p.read_text()
    if "CPU-only: allow the LM" in s:
        print("gpu_config.py: already patched")
        return
    old = (
        "    tier = get_gpu_tier(gpu_memory_gb)\n"
        "    config = GPU_TIER_CONFIGS[tier]\n"
    )
    new = (
        "    tier = get_gpu_tier(gpu_memory_gb)\n"
        "    if gpu_memory_gb <= 0:\n"
        '        # CPU-only: allow the LM and up to 600s; the CLI generates one track at a time.\n'
        '        tier = "unlimited"\n'
        "    config = GPU_TIER_CONFIGS[tier]\n"
    )
    if old not in s:
        raise SystemExit("PATCH FAILED: anchor not found in gpu_config.py")
    p.write_text(s.replace(old, new, 1))
    print("gpu_config.py: CPU profile patch applied")


def patch_gpu_diagnostics(src: pathlib.Path) -> None:
    p = src / "acestep" / "gpu_config.py"
    s = p.read_text()
    if "CPU-only build: no GPU diagnostics" in s:
        print("gpu_config.py: GPU diagnostics already silenced")
        return
    anchor = "def _log_gpu_diagnostic_info(torch_module):\n"
    if anchor not in s:
        print("gpu_config.py: diagnostic anchor not found; skipping")
        return
    s = s.replace(
        anchor,
        anchor + "    return  # CPU-only build: no GPU diagnostics\n",
        1,
    )
    p.write_text(s)
    print("gpu_config.py: GPU diagnostics silenced")


def patch_model_code_sync(src: pathlib.Path) -> None:
    p = src / "acestep" / "model_downloader.py"
    s = p.read_text()
    if "ACESTEP_SKIP_MODEL_CODE_SYNC" in s:
        print("model_downloader.py: code sync already patched")
        return
    anchor = "def _sync_model_code_files(model_name: str, checkpoints_dir) -> List[str]:\n"
    inject = (
        anchor
        + "    import os\n"
        + '    if os.environ.get("ACESTEP_SKIP_MODEL_CODE_SYNC", "").strip().lower() in ("1", "true", "yes", "on"):\n'
        + '        logger.info("[Model Sync] skipped: embedded/read-only models")\n'
        + "        return []\n"
    )
    if anchor not in s:
        raise SystemExit("PATCH FAILED: anchor not found in model_downloader.py")
    p.write_text(s.replace(anchor, inject, 1))
    print("model_downloader.py: read-only model code sync patch applied")


def patch_no_generation_timeout(src: pathlib.Path) -> None:
    p = src / "acestep" / "core" / "generation" / "handler" / "generate_music_execute.py"
    s = p.read_text()
    if "ACESTEP_PATCH_NO_GENERATION_TIMEOUT" in s:
        print("generate_music_execute.py: timeout already removed")
        return
    replacements = [
        (
            "# Maximum wall-clock seconds to wait for service_generate before declaring a hang.\n"
            "# Generous default: most generations finish in 30-120s, but large batches on slow\n"
            "# GPUs can take several minutes.  Override via ACESTEP_GENERATION_TIMEOUT env var.\n"
            '_DEFAULT_GENERATION_TIMEOUT = int(os.environ.get("ACESTEP_GENERATION_TIMEOUT", "600"))\n',
            "# ACESTEP_PATCH_NO_GENERATION_TIMEOUT: generation may take as long as it needs.\n",
        ),
        (
            "        Wraps the synchronous CUDA call in a monitored thread so that a hung\n"
            "        diffusion loop becomes a recoverable ``TimeoutError`` instead of a\n"
            "        permanent UI freeze.\n",
            "        Runs the synchronous generation in a worker thread while the progress\n"
            "        estimator is active. No wall-clock timeout is enforced.\n",
        ),
        (
            "        # --- Timeout-wrapped service_generate ---\n"
            "        # Run the actual CUDA work in a child thread so we can join() with a\n"
            "        # deadline.  If it exceeds the timeout the calling thread unblocks and\n"
            "        # raises TimeoutError, which propagates to generate_music()'s\n"
            "        # try/except and becomes a clean error payload for the UI.\n",
            "        # --- service_generate (no wall-clock timeout) ---\n"
            "        # Run the actual work in a child thread to keep the existing progress\n"
            "        # estimator lifecycle; wait until it finishes.\n",
        ),
        (
            "            gen_thread.join(timeout=_DEFAULT_GENERATION_TIMEOUT)\n"
            "\n"
            "            if gen_thread.is_alive():\n"
            "                logger.error(\n"
            '                    f"[generate_music] service_generate exceeded {_DEFAULT_GENERATION_TIMEOUT}s "\n'
            '                    f"timeout (batch={actual_batch_size}, steps={inference_steps}, "\n'
            '                    f"duration={audio_duration}s).  The CUDA operation may still be "\n'
            '                    f"running in the background."\n'
            "                )\n"
            "                raise TimeoutError(\n"
            '                    f"Music generation timed out after {_DEFAULT_GENERATION_TIMEOUT} seconds.  "\n'
            '                    f"This usually means the GPU ran out of VRAM or the diffusion loop "\n'
            '                    f"stalled.  Try reducing batch size, duration, or inference steps."\n'
            "                )\n"
            '            if "exc" in _error:\n',
            "            gen_thread.join()\n"
            '            if "exc" in _error:\n',
        ),
    ]
    for old, new in replacements:
        if old not in s:
            raise SystemExit("PATCH FAILED: anchor not found in generate_music_execute.py")
        s = s.replace(old, new, 1)
    p.write_text(s)
    print("generate_music_execute.py: generation timeout removed")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_source.py SRC", file=sys.stderr)
        return 2
    src = pathlib.Path(sys.argv[1]).resolve()
    if not (src / "acestep").is_dir():
        print(f"error: not an ACE-Step checkout: {src}", file=sys.stderr)
        return 2
    patch_constrained(src)
    patch_cpu_tier(src)
    patch_gpu_diagnostics(src)
    patch_model_code_sync(src)
    patch_no_generation_timeout(src)
    return 0


if __name__ == "__main__":
    sys.exit(main())
