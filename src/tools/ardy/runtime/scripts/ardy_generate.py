#!/usr/bin/env python3
"""ARDY inference wrapper used by the aigametools ARDY adapter.

Runs inside the ARDY runtime venv (usr/share/ardy/python) with the upstream
code at usr/share/ardy/src. It mirrors scripts/generate.py from nv-tlabs/ardy
but adds memory-optimized loading for small cards (NF4 text encoder from the
Aero-Ex low-VRAM work, CPU/GPU placement, OOM fallbacks), a merged constraint
list built from the web timeline and a richer NPZ (joint names, hierarchy and
rest pose are kept so the Blender retarget step can rebuild the armature).
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

NF4_REPO = "Aero-Ex/KIMODO-Meta3_llm2vec_NF4"


def mark(progress: float, text: str) -> None:
    print(f"[progress] {progress:.3f} {text}", flush=True)


def log(text: str) -> None:
    print(f"ardy: {text}", flush=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ARDY text-to-motion for aigametools")
    parser.add_argument("--prompt", default="", help="Text prompt describing the motion.")
    parser.add_argument("--model", default="soma", help="Checkpoint nickname (soma/core/g1) or folder name.")
    parser.add_argument("--duration", type=float, default=5.0, help="Duration in seconds.")
    parser.add_argument("--diffusion-steps", type=int, default=None)
    parser.add_argument("--cfg-weight", type=float, default=2.0)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--history-frames", type=int, default=None)
    parser.add_argument("--constraints", default=None, help="Saved ARDY constraint list (JSON).")
    parser.add_argument("--timeline", default=None, help="Timeline JSON from the web editor.")
    parser.add_argument("--output", required=True, help="Output NPZ path.")
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    parser.add_argument("--text-encoder-device", choices=["auto", "cuda", "cpu"], default="auto")
    parser.add_argument("--text-encoder", choices=["auto", "nf4", "llama"], default="auto")
    parser.add_argument("--profile", choices=["low-vram", "all-gpu"], default="low-vram")
    parser.add_argument("--offload", action=argparse.BooleanOptionalAction, default=None)
    parser.add_argument("--auto-cpu-fallback", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--no-postprocess", action="store_true")
    parser.add_argument("--checkpoints-dir", default=None)
    return parser.parse_args(argv)


def nf4_snapshot() -> str | None:
    explicit = os.environ.get("ARDY_NF4_TEXT_ENCODER_DIR")
    if explicit and os.path.isdir(explicit):
        return explicit
    try:
        from huggingface_hub import snapshot_download

        return snapshot_download(NF4_REPO, local_files_only=True)
    except Exception:
        return None


def resolve_devices(args: argparse.Namespace) -> tuple[str, str]:
    import torch

    has_cuda = torch.cuda.is_available()
    main = "cpu" if args.device == "cpu" or not has_cuda else "cuda:0"
    uses_nf4 = args.text_encoder in ("auto", "nf4") and nf4_snapshot() is not None

    if args.text_encoder_device == "cpu":
        text = "cpu"
    elif args.text_encoder_device == "cuda":
        text = "cuda:0" if has_cuda else "cpu"
    elif args.offload:
        text = "cpu"
    elif uses_nf4:
        # NF4 (~5 GB) is designed to fit small cards next to the denoiser.
        text = main
    else:
        # bf16 LLM2Vec is ~16 GB: keep it on the CPU unless the whole model fits.
        text = "cpu" if args.profile == "low-vram" else main
    return main, text


def load_encoder(kind: str, device: str):
    from ardy.model.load_model import load_text_encoder as upstream

    if kind in ("auto", "nf4"):
        path = nf4_snapshot()
        if path:
            try:
                from ardy.model import LLM2VecEncoder

                log(f"text encoder: NF4 ({path}) on {device}")
                return LLM2VecEncoder(
                    base_model_name_or_path=path,
                    peft_model_name_or_path=None,
                    dtype="bfloat16",
                    llm_dim=4096,
                    device=device,
                )
            except Exception as error:  # noqa: BLE001
                log(f"NF4 text encoder failed ({type(error).__name__}: {error})")
                if kind == "nf4":
                    log("falling back to the LLM2Vec bf16 encoder")
        elif kind == "nf4":
            raise SystemExit("ardy: the NF4 text encoder is not installed (deps install ardy)")
    log(f"text encoder: LLM2Vec on {device}")
    return upstream(mode="local", device=device)


def timeline_markers(path: str | None) -> dict:
    if not path:
        return {}
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as error:  # noqa: BLE001
        raise SystemExit(f"ardy: invalid timeline JSON: {error}")
    return data if isinstance(data, dict) else {}


def _marker_entry(marker: dict, fps: float) -> dict | None:
    kind = marker.get("type")
    frame = int(round(float(marker.get("time", 0.0)) * fps))
    if kind == "root2d":
        entry = {
            "type": "root2d",
            "frame_indices": [frame],
            "root_2d": [[float(marker.get("x", 0.0)), float(marker.get("z", 0.0))]],
        }
        heading = marker.get("heading")
        if heading not in (None, ""):
            entry["global_root_heading"] = [float(np.deg2rad(float(heading)))]
        return entry
    if kind == "fullbody" and marker.get("clip"):
        return _fullbody_from_clip(marker, frame)
    return None


def build_constraint_entries(args: argparse.Namespace, fps: float) -> list[dict]:
    entries: list[dict] = []
    if args.constraints:
        saved = json.loads(Path(args.constraints).read_text(encoding="utf-8"))
        if isinstance(saved, list):
            entries.extend(saved)
        elif isinstance(saved, dict):
            for marker in saved.get("markers") or []:
                entry = _marker_entry(marker, fps)
                if entry is not None:
                    entries.append(entry)
    timeline = timeline_markers(args.timeline)
    for marker in timeline.get("markers") or []:
        entry = _marker_entry(marker, fps)
        if entry is not None:
            entries.append(entry)
    return entries


def _fullbody_from_clip(marker: dict, frame: int) -> dict:
    import torch

    from ardy.geometry import matrix_to_axis_angle

    data = np.load(str(marker["clip"]))
    local_rot = np.asarray(data["local_rot_mats"], dtype=np.float32)
    if local_rot.ndim == 4:
        local_rot = local_rot[0]
    root_positions = np.asarray(data["root_positions"], dtype=np.float32).reshape(-1, 3)
    index = max(0, min(int(marker.get("frame", 0)), int(local_rot.shape[0]) - 1))
    axis_angle = matrix_to_axis_angle(torch.tensor(local_rot[index])).cpu().numpy()
    return {
        "type": "fullbody",
        "frame_indices": [frame],
        "local_joints_rot": axis_angle.tolist(),
        "root_positions": root_positions[index].tolist(),
        "root_2d": [[float(root_positions[index][0]), float(root_positions[index][2])]],
    }


def default_history_frames(fps: float, gen_horizon_len: int, num_frames_per_token: int) -> int:
    max_window_len = (int(10 * fps) // num_frames_per_token) * num_frames_per_token
    return ((max_window_len - gen_horizon_len) // num_frames_per_token) * num_frames_per_token


def run(args: argparse.Namespace) -> int:
    started = time.time()

    import torch

    device, text_device = resolve_devices(args)
    log(f"device={device} text-encoder={text_device} profile={args.profile}")
    torch.set_grad_enabled(False)
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

    mark(0.02, "loading ARDY")
    from ardy.model import DEFAULT_MODEL, load_model
    from ardy.model.loading import get_env_var
    from ardy.model.registry import resolve_model_name

    checkpoints_dir = args.checkpoints_dir or get_env_var("CHECKPOINTS_DIR")
    model_name = args.model or DEFAULT_MODEL
    resolved = resolve_model_name(model_name, checkpoints_dir=checkpoints_dir)
    log(f"checkpoint={resolved}")

    encoder = load_encoder(args.text_encoder, text_device)
    model = load_model(
        resolved,
        device=device,
        text_encoder=encoder,
        checkpoints_dir=checkpoints_dir,
    )

    fps = float(model.motion_rep.fps)
    num_frames = max(1, int(args.duration * fps))
    prompt = args.prompt.strip()
    if not prompt:
        raise SystemExit("ardy: a prompt is required to generate motion")

    num_base_steps = int(model.diffusion.num_base_steps)
    diffusion_steps = args.diffusion_steps if args.diffusion_steps is not None else num_base_steps
    if not 1 <= diffusion_steps <= num_base_steps:
        raise SystemExit(
            f"ardy: --diffusion-steps must be between 1 and {num_base_steps}, got {diffusion_steps}"
        )

    patch = model.num_frames_per_token
    history_frames = args.history_frames
    if history_frames is None:
        history_frames = default_history_frames(fps, model.gen_horizon_len, patch)
    if history_frames < patch or history_frames % patch != 0:
        raise SystemExit(f"ardy: --history-frames must be a positive multiple of {patch}")

    entries = build_constraint_entries(args, fps)
    constraint_lst = []
    if entries:
        from ardy.constraints import load_constraints_lst

        constraint_lst = load_constraints_lst(entries, model.skeleton)
        max_frame = max(int(c.frame_indices.max()) for c in constraint_lst)
        if max_frame >= num_frames:
            raise SystemExit(
                f"ardy: constraint frame {max_frame} is beyond the motion ({num_frames} frames); "
                "increase the duration"
            )

    if args.seed is not None:
        from ardy.tools import seed_everything

        seed_everything(args.seed)

    mark(0.12, "encoding prompt")
    lengths = torch.tensor([num_frames], device=device)
    from ardy.motion_rep.tools import length_to_mask

    pad_mask = length_to_mask(lengths)
    first_heading = torch.zeros(1, device=device)

    observed_motion, motion_mask = None, None
    if constraint_lst:
        observed_motion, motion_mask = model.motion_rep.create_conditions_from_constraints_batched(
            constraint_lst,
            lengths,
            to_normalize=True,
            device=device,
        )

    def generate():
        return model(
            [prompt],
            num_frames,
            num_denoising_steps=diffusion_steps,
            pad_mask=pad_mask,
            first_heading_angle=first_heading,
            motion_mask=motion_mask,
            observed_motion=observed_motion,
            cfg_weight=args.cfg_weight,
            crop_history_length=history_frames,
        )

    mark(0.2, f"generating {num_frames} frames ({diffusion_steps} steps)")
    try:
        motion = generate()
    except torch.cuda.OutOfMemoryError:
        if str(text_device) == "cpu":
            raise
        log("GPU OOM: moving the text encoder to the CPU and retrying")
        encoder.to("cpu")
        torch.cuda.empty_cache()
        motion = generate()

    output = model.motion_rep.inverse(motion, is_normalized=True)

    mark(0.8, "post-processing")
    use_postprocess = "g1" not in resolved.lower() and not args.no_postprocess
    if use_postprocess:
        from ardy.postprocess import post_process_motion

        corrected = post_process_motion(
            output["local_rot_mats"],
            output["root_positions"],
            output["foot_contacts"],
            model.skeleton,
            constraint_lst=constraint_lst or None,
        )
        output.update(corrected)

    from ardy.skeleton import SOMASkeleton30

    out_skeleton = model.skeleton
    if isinstance(out_skeleton, SOMASkeleton30):
        output = out_skeleton.output_to_SOMASkeleton77(output)
        from ardy.skeleton import SOMASkeleton77

        out_skeleton = SOMASkeleton77()

    from ardy.tools import to_numpy

    output = to_numpy(output)
    arrays = {key: np.asarray(value) for key, value in output.items()}
    arrays["fps"] = np.asarray(fps)
    arrays["text"] = np.asarray(prompt)
    arrays["joint_names"] = np.asarray(json.dumps(list(out_skeleton.bone_order_names)))
    arrays["parents"] = out_skeleton.joint_parents.detach().cpu().numpy()
    arrays["root_idx"] = np.asarray(int(out_skeleton.root_idx))
    neutral = getattr(out_skeleton, "neutral_joints", None)
    if neutral is not None:
        arrays["rest_joints"] = neutral.detach().cpu().numpy()

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    np.savez(args.output, **arrays)
    mark(1.0, "done")
    log(f"motion written to {args.output} ({time.time() - started:.1f}s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return run(args)
    except Exception as error:  # noqa: BLE001
        import torch

        oom = isinstance(error, torch.cuda.OutOfMemoryError)
        if not oom or args.device == "cpu" or not args.auto_cpu_fallback:
            raise
        log("GPU OOM: retrying the whole generation on CPU (slow)")
        gc.collect()
        torch.cuda.empty_cache()
        args.device = "cpu"
        args.text_encoder_device = "cpu"
        return run(args)


if __name__ == "__main__":
    sys.exit(main())
