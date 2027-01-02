#!/usr/bin/env python3
"""Background removal with BiRefNet (MIT), offline for the birefnet runtime.

Outputs the same artifact layout used by the image pipeline:
    <job>/background/<model>/rgba.png
    <job>/background/<model>/meta.json
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

REPO = "ZhengPeng7/BiRefNet"


def progress(fraction: float, text: str = "") -> None:
    print(f"[progress] {float(fraction):.3f} {text}", file=sys.stderr, flush=True)


def find_model_dir() -> str:
    explicit = os.environ.get("BIREFNET_MODEL_PATH", "").strip()
    if explicit and os.path.isdir(explicit):
        return explicit
    roots = [
        os.environ.get("BIREFNET_MODELS_DIR", "").strip(),
        os.environ.get("HF_HUB_CACHE", "").strip(),
    ]
    for root in roots:
        if not root:
            continue
        patterns = [
            os.path.join(root, "models--ZhengPeng7--BiRefNet", "snapshots", "*"),
            os.path.join(root, "hf", "hub", "models--ZhengPeng7--BiRefNet", "snapshots", "*"),
        ]
        for pattern in patterns:
            for candidate in sorted(glob.glob(pattern), reverse=True):
                if os.path.isfile(os.path.join(candidate, "config.json")):
                    return candidate
    raise RuntimeError(
        "BiRefNet weights not found (run `aigametools deps install birefnet --parts models`)"
    )


def has_alpha(image) -> bool:
    if image.mode != "RGBA":
        return False
    try:
        return image.getchannel("A").getextrema()[0] < 255
    except Exception:
        return False


def cutout(image, model, transform, device, dtype):
    from PIL import Image
    import torch

    original_size = image.size
    if has_alpha(image):
        alpha_image = image.convert("RGBA")
        scale = min(1.0, 1024.0 / max(alpha_image.size))
        if scale < 1.0:
            alpha_image = alpha_image.resize(
                (int(alpha_image.width * scale), int(alpha_image.height * scale)),
                Image.Resampling.LANCZOS,
            )
        return alpha_image

    scale = min(1.0, 1024.0 / max(image.size))
    resized = image.convert("RGB")
    if scale < 1.0:
        resized = resized.resize(
            (int(resized.width * scale), int(resized.height * scale)),
            Image.Resampling.LANCZOS,
        )
    target_size = resized.size
    inputs = transform(resized).unsqueeze(0).to(device=device, dtype=dtype)
    with torch.no_grad():
        predictions = model(inputs)[-1].sigmoid().float().cpu()
    pred = predictions[0].squeeze()
    mask_pil = transform_to_pil(pred)
    mask = mask_pil.resize(target_size)
    out = image.convert("RGBA")
    if scale < 1.0:
        out = resized.convert("RGBA")
    out.putalpha(mask)
    del predictions, pred, mask_pil, inputs
    if original_size != out.size:
        # Same behaviour as TRELLIS cutout: the cut-out keeps the <=1024 size.
        pass
    return out


def transform_to_pil(tensor):
    from torchvision import transforms

    return transforms.ToPILImage()(tensor.clamp(0, 1))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", required=True, help="input image path")
    parser.add_argument("--job", required=True, help="job output directory")
    parser.add_argument("--dtype", choices=["fp16", "fp32"], default="fp16")
    args = parser.parse_args()

    started = time.perf_counter()
    progress(0.05, "Loading BiRefNet")
    model_dir = find_model_dir()
    import torch
    from PIL import Image
    from torchvision import transforms
    from transformers import AutoModelForImageSegmentation

    use_gpu = torch.cuda.is_available()
    device = "cuda" if use_gpu else "cpu"
    dtype = torch.float16 if (args.dtype == "fp16" and use_gpu) else torch.float32
    model = AutoModelForImageSegmentation.from_pretrained(
        model_dir,
        trust_remote_code=True,
        torch_dtype=dtype,
        local_files_only=True,
    )
    model.to(device=device, dtype=dtype)
    model.eval()
    transform = transforms.Compose(
        [
            transforms.Resize((1024, 1024)),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ]
    )
    progress(0.35, "Removing background")
    with Image.open(args.image) as source:
        image = source.copy()
    rgba = cutout(image, model, transform, device, dtype)

    key = "birefnet_fp32" if args.dtype == "fp32" else "birefnet"
    folder = Path(args.job) / "background" / key
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "rgba.png"
    progress(0.85, "Saving cut-out")
    rgba.save(output)
    meta = {
        "stage": "background",
        "model": key,
        "label": "BiRefNet fp32 (full precision)" if args.dtype == "fp32" else "BiRefNet (fp16)",
        "params": {"dtype": args.dtype},
        "info": {
            "device": device,
            "torch_dtype": str(dtype),
            "seconds": round(time.perf_counter() - started, 2),
            "size": list(rgba.size),
        },
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    progress(1.0, "Done")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"background removal failed: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
