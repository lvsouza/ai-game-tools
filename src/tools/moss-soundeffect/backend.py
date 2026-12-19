"""Shared backend for MOSS-SoundEffect v2.0 on ROCm (gfx1102).

Goal: fit in 8 GB of VRAM without losing quality.
- The DiT is loaded on CPU and converted to bf16 (the upstream code does not do
  this cast and would end up using ~5.7 GB just for fp32 weights).
- The text encoder (Qwen3, bf16) and the VAE (fp32, for quality) stay in RAM
  and only move to the GPU during the phase where they are used (diffsynth CPU offload).
- VRAM peak stays around ~3-4 GB, leaving headroom on the 8 GB RX 7600.
"""

import math
import os
import sys
import random
import re
import time
from datetime import datetime

import numpy as np
import torch

MODEL_ID = os.environ.get("MODEL_ID", "OpenMOSS-Team/MOSS-SoundEffect-v2.0")
DEVICE = os.environ.get("DEVICE", "cuda")
DTYPE = os.environ.get("DTYPE", "bfloat16")
MAX_INFERENCE_SECONDS = int(os.environ.get("MAX_INFERENCE_SECONDS", "30"))
OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "/data/outputs")
NORMALIZE = os.environ.get("NORMALIZE", "1") not in ("0", "false", "no")
NORMALIZE_DBFS = float(os.environ.get("NORMALIZE_DBFS", "-1.0"))
# On ROCm the GPU VAE decode (MIOpen) produces artifacts/NaN; CPU/float32 is stable.
CPU_VAE_ENV = os.environ.get("CPU_VAE", "")

_DTYPE_MAP = {
    "bfloat16": torch.bfloat16,
    "bf16": torch.bfloat16,
    "float16": torch.float16,
    "fp16": torch.float16,
    "float32": torch.float32,
    "fp32": torch.float32,
}

_pipeline_cache = {}


# --- Compatibility shims (seguros mesmo se a API existir) ---------------------
def _install_torch_shims():
    try:
        if not hasattr(torch._C._nn, "_parse_to"):
            def _parse_to(*args, **kwargs):
                device = kwargs.get("device")
                dtype = kwargs.get("dtype")
                non_blocking = kwargs.get("non_blocking", False)
                for arg in args:
                    if isinstance(arg, torch.device):
                        device = arg
                    elif isinstance(arg, torch.dtype):
                        dtype = arg
                    elif isinstance(arg, bool):
                        non_blocking = arg
                    elif isinstance(arg, str):
                        try:
                            device = torch.device(arg)
                        except Exception:
                            pass
                if isinstance(device, str):
                    device = torch.device(device)
                return device, dtype, non_blocking, None

            torch._C._nn._parse_to = _parse_to
    except Exception:
        pass

    if not hasattr(torch.compiler, "cudagraph_mark_step_begin"):
        try:
            torch.compiler.cudagraph_mark_step_begin = lambda: None
        except Exception:
            pass


_install_torch_shims()


def _resolve_dtype(name=None):
    key = (name or DTYPE).strip().lower()
    if key not in _DTYPE_MAP:
        raise ValueError(f"DTYPE invalido: {name!r}. Use um de {sorted(_DTYPE_MAP)}")
    return _DTYPE_MAP[key]


def _resolve_device(name=None):
    requested = (name or DEVICE).strip()
    if requested == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    device = torch.device(requested)
    if device.type == "cuda" and not torch.cuda.is_available():
        raise RuntimeError(
            "Device 'cuda' foi pedido, mas o PyTorch nao ve GPU ROCm. "
            "Rode 'python -c \"import torch; print(torch.cuda.is_available())\"' "
            "no container e verifique /dev/kfd, /dev/dri e HSA_OVERRIDE_GFX_VERSION."
        )
    return device


def _cast_floating(module, dtype):
    """Converte apenas params/buffers de ponto flutuante (preserva complex64 do RoPE)."""
    for param in module.parameters():
        if param.is_floating_point():
            param.data = param.data.to(dtype=dtype)
    for buf in module.buffers():
        if buf.is_floating_point():
            buf.data = buf.data.to(dtype=dtype)


def _use_cpu_vae(engine):
    """Keep the DAC VAE on CPU in float32.

    On ROCm the GPU VAE decode uses a generic MIOpen solver, is ~20x
    slower and produces artifacts/NaN. Decoding on CPU is stable and cheap
    (happens once per generation).
    """
    if getattr(engine, "_cpu_vae_configured", False):
        return
    vae = engine.vae.to(device="cpu", dtype=torch.float32)
    engine.vae = vae

    original_decode = vae.decode

    def decode_on_cpu(latents, *args, **kwargs):
        return original_decode(
            latents.to(device="cpu", dtype=torch.float32), *args, **kwargs
        )

    vae.decode = decode_on_cpu
    vae._cpu_decode_patched = True

    original_load = engine.load_models_to_device

    def load_models_without_vae(model_names=None):
        names = [n for n in (model_names or []) if n != "vae"]
        original_load(names)
        engine.vae.to(device="cpu", dtype=torch.float32)

    engine.load_models_to_device = load_models_without_vae
    engine._cpu_vae_configured = True
    print("[backend] VAE fixado em CPU/float32 (estabilidade ROCm)", file=sys.stderr, flush=True)


def load_pipeline(force_reload=False):
    dtype = _resolve_dtype()
    device = _resolve_device()
    key = (MODEL_ID, str(device), str(dtype))
    if not force_reload and key in _pipeline_cache:
        return _pipeline_cache[key]

    started = time.monotonic()
    print(f"[backend] Carregando {MODEL_ID} (device={device}, dtype={dtype}) ...", file=sys.stderr, flush=True)
    from moss_soundeffect_v2 import MossSoundEffectPipeline

    # Load everything on CPU so VRAM never overflows during startup.
    pipe = MossSoundEffectPipeline.from_pretrained(
        MODEL_ID,
        torch_dtype=dtype,
        device="cpu",
    )

    # The DiT is materialized in fp32 by upstream; convert it to the target dtype.
    _cast_floating(pipe.engine.dit, dtype)
    # Qwen3 already comes in bf16 (native dtype; do not raise to fp32).
    # The VAE stays in fp32 on purpose (decode quality).

    if device.type == "cuda":
        # Only the component in use goes to the GPU; the rest stays in RAM.
        pipe.engine.vram_management_enabled = True

    pipe.engine.device = device
    if hasattr(pipe.engine, "text_encoder") and pipe.engine.text_encoder is not None:
        pipe.engine.text_encoder.cpu()
    if hasattr(pipe.engine, "vae") and pipe.engine.vae is not None:
        pipe.engine.vae.cpu()
    pipe.engine.dit.cpu()

    # CPU_VAE: default ligado em GPU (ROCm). Pode ser desligado com CPU_VAE=0.
    cpu_vae_default = "1" if device.type == "cuda" else "0"
    use_cpu_vae = (CPU_VAE_ENV or cpu_vae_default) not in ("0", "false", "no")
    if use_cpu_vae:
        _use_cpu_vae(pipe.engine)

    try:
        torch.set_num_threads(max(1, os.cpu_count() or 1))
    except Exception:
        pass

    elapsed = time.monotonic() - started
    print(f"[backend] Pipeline pronto em {elapsed:.1f}s", file=sys.stderr, flush=True)
    _pipeline_cache[key] = pipe
    return pipe


def _slugify(text, max_len=48):
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return (slug[:max_len] or "audio").strip("-")


def runtime_info():
    info = {
        "model_id": MODEL_ID,
        "device": str(_resolve_device()),
        "dtype": str(_resolve_dtype()),
        "max_inference_seconds": MAX_INFERENCE_SECONDS,
        "output_dir": OUTPUT_DIR,
    }
    if torch.cuda.is_available():
        try:
            info["gpu_name"] = torch.cuda.get_device_name(0)
            info["hip"] = getattr(torch.version, "hip", None)
        except Exception:
            pass
    return info


@torch.no_grad()
def generate(
    prompt,
    seconds=10.0,
    steps=100,
    cfg_scale=4.0,
    sigma_shift=5.0,
    seed=None,
    negative_prompt="",
    max_inference_seconds=None,
    output_path=None,
):
    if not (prompt or "").strip():
        raise ValueError("Digite um prompt descrevendo o som que voce quer gerar.")

    seconds = round(float(seconds), 1)
    if seconds <= 0:
        raise ValueError("A duracao precisa ser maior que zero.")
    if seconds > MAX_INFERENCE_SECONDS:
        raise ValueError(
            f"A duracao ({seconds:.1f}s) excede MAX_INFERENCE_SECONDS={MAX_INFERENCE_SECONDS}."
        )

    configured_full = int(max_inference_seconds or MAX_INFERENCE_SECONDS)
    full_seconds = max(configured_full, int(math.ceil(seconds)))

    if seed is None or int(seed) < 0:
        seed = random.randint(0, 2**31 - 1)
    seed = int(seed)

    pipe = load_pipeline()

    if torch.cuda.is_available():
        try:
            torch.cuda.reset_peak_memory_stats()
        except Exception:
            pass

    started = time.monotonic()
    audio = pipe(
        prompt=prompt.strip(),
        seconds=seconds,
        num_inference_steps=int(steps),
        cfg_scale=float(cfg_scale),
        sigma_shift=float(sigma_shift),
        seed=seed,
        negative_prompt=(negative_prompt or "").strip(),
        max_inference_seconds=full_seconds,
    )
    elapsed = time.monotonic() - started

    sample_rate = int(pipe.sample_rate)
    wav = audio.detach().float().cpu()
    if wav.ndim == 3:
        wav = wav[0]
    if wav.ndim == 2 and wav.shape[0] == 1:
        wav = wav.squeeze(0)
    elif wav.ndim == 2:
        wav = wav.transpose(0, 1).contiguous()
    wav_np = np.asarray(wav.numpy(), dtype=np.float32)

    if not np.isfinite(wav_np).all():
        raise RuntimeError(
            "A geracao produziu NaN/Inf. Tente novamente com outro seed ou "
            "verifique o dtype (use bfloat16; float16 pode estourar no ROCm)."
        )

    original_peak = float(np.max(np.abs(wav_np))) if wav_np.size else 0.0
    gain_db = 0.0
    if NORMALIZE and original_peak > 0:
        target = 10 ** (NORMALIZE_DBFS / 20.0)
        gain = target / original_peak
        wav_np = np.clip(wav_np * gain, -1.0, 1.0)
        gain_db = 20.0 * math.log10(gain)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    if output_path is None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        output_path = os.path.join(OUTPUT_DIR, f"{stamp}_{_slugify(prompt)}_seed{seed}.wav")
    output_path = os.path.abspath(output_path)
    os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)

    import soundfile as sf

    sf.write(output_path, wav_np, sample_rate)

    vram_peak_gb = None
    if torch.cuda.is_available():
        try:
            vram_peak_gb = torch.cuda.max_memory_allocated() / (1024 ** 3)
        except Exception:
            pass

    return {
        "path": output_path,
        "sample_rate": sample_rate,
        "seconds": seconds,
        "compute_seconds": full_seconds,
        "elapsed": elapsed,
        "seed": seed,
        "device": str(_resolve_device()),
        "dtype": str(_resolve_dtype()),
        "vram_peak_gb": vram_peak_gb,
        "peak_before_norm": original_peak,
        "norm_gain_db": gain_db,
    }


def warmup():
    return load_pipeline()
