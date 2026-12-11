#!/usr/bin/env python3
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

DEFAULT_PROMPT = (
    "A hedgehog wearing a tiny party hat surrounded by confetti, early digital "
    "camera style, slight noise, flash photography, candid moment, 2000s digicam "
    "aesthetic, festive birthday celebration atmosphere"
)


def build_prompt(args):
    return {
        "1": {"class_type": "UnetLoaderGGUF", "inputs": {"unet_name": args.diffusion}},
        "2": {"class_type": "CLIPLoaderGGUF", "inputs": {"clip_name": args.encoder, "type": "flux2"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": args.vae}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": args.prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": args.negative, "clip": ["2", 0]}},
        "6": {"class_type": "EmptyFlux2LatentImage", "inputs": {
            "width": args.width, "height": args.height, "batch_size": 1}},
        "7": {"class_type": "Flux2Scheduler", "inputs": {
            "steps": args.steps, "width": args.width, "height": args.height}},
        "8": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": args.sampler}},
        "9": {"class_type": "RandomNoise", "inputs": {"noise_seed": args.seed}},
        "10": {"class_type": "CFGGuider", "inputs": {
            "model": ["1", 0], "positive": ["4", 0], "negative": ["5", 0], "cfg": args.cfg}},
        "11": {"class_type": "SamplerCustomAdvanced", "inputs": {
            "noise": ["9", 0], "guider": ["10", 0], "sampler": ["8", 0],
            "sigmas": ["7", 0], "latent_image": ["6", 0]}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
        "13": {"class_type": "SaveImage", "inputs": {"images": ["12", 0], "filename_prefix": args.prefix}},
    }


def main():
    p = argparse.ArgumentParser(description="Gera uma imagem com FLUX.2 Klein 4B GGUF no ComfyUI (ROCm).")
    p.add_argument("--server", default="http://127.0.0.1:8188")
    p.add_argument("--prompt", default=DEFAULT_PROMPT)
    p.add_argument("--negative", default="")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--width", type=int, default=1024)
    p.add_argument("--height", type=int, default=1024)
    p.add_argument("--steps", type=int, default=4)
    p.add_argument("--cfg", type=float, default=1.0)
    p.add_argument("--sampler", default="euler")
    p.add_argument("--prefix", default="Flux2-Klein-GGUF")
    p.add_argument("--diffusion", default="flux-2-klein-4b-Q8_0.gguf")
    p.add_argument("--encoder", default="Qwen3-4B-Q8_0.gguf")
    p.add_argument("--vae", default="flux2-vae.safetensors")
    p.add_argument("--timeout", type=int, default=1800)
    args = p.parse_args()

    body = json.dumps({"prompt": build_prompt(args), "client_id": "flux2-cli"}).encode()
    req = urllib.request.Request(args.server + "/prompt", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            resp = json.load(r)
    except urllib.error.HTTPError as e:
        print("Erro HTTP", e.code)
        print(e.read().decode())
        return 1

    pid = resp["prompt_id"]
    print("prompt_id:", pid)
    if resp.get("node_errors"):
        print("node_errors:", resp["node_errors"])

    t0 = time.time()
    while time.time() - t0 < args.timeout:
        time.sleep(3)
        with urllib.request.urlopen(args.server + "/history/" + pid, timeout=30) as r:
            hist = json.load(r)
        if pid in hist:
            entry = hist[pid]
            status = entry.get("status", {})
            for m in status.get("messages", []):
                if m and m[0] == "execution_error":
                    print("ERRO:", json.dumps(m[1], indent=2)[:2000])
                    return 2
            for node in entry.get("outputs", {}).values():
                for img in node.get("images", []):
                    print(f"imagem: {args.server}/view?filename={img['filename']}"
                          f"&type={img.get('type', 'output')}")
            print(f"status: {status.get('status_str')} | {time.time()-t0:.1f}s")
            return 0
        print(f"... {time.time()-t0:.0f}s")
    print("timeout")
    return 3


if __name__ == "__main__":
    sys.exit(main())
