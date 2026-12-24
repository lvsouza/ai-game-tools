#!/usr/bin/env python3
"""ARDY inference wrapper used by the aigametools ARDY adapter.

Runs inside the ARDY runtime venv (usr/share/ardy/python) with the upstream
code at usr/share/ardy/src. It supports the legacy single-prompt mode and a
batch mode (`--batch`) that loads the checkpoint and text encoder once and
generates several named clips (editor drafts) in one job.
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import re
import sys
import time
from pathlib import Path

import numpy as np

NF4_REPO = "Aero-Ex/KIMODO-Meta3_llm2vec_NF4"

POSE_TYPES = ("fullbody", "left-hand", "right-hand", "left-foot", "right-foot")
POSE_JOINT_NAMES = {
    "left-hand": "LeftHand",
    "right-hand": "RightHand",
    "left-foot": "LeftFoot",
    "right-foot": "RightFoot",
}


def _quat_to_rotation(values) -> np.ndarray:
    x, y, z, w = (float(value) for value in values)
    return np.asarray(
        [
            [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)],
            [2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)],
            [2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)],
        ],
        dtype=np.float32,
    )


def _joint_index(skeleton, name: str):
    mapping = getattr(skeleton, "bone_index", None)
    if isinstance(mapping, dict):
        return mapping.get(name)
    if isinstance(mapping, (list, tuple)) and name in mapping:
        return mapping.index(name)
    for attr in ("joint_names", "names"):
        names = getattr(skeleton, attr, None)
        if isinstance(names, (list, tuple)) and name in names:
            return names.index(name)
    return None


def _apply_direct_targets(constraint_lst, entries: list[dict]) -> None:
    """Apply direct 3D target transforms to loaded ARDY constraint sets.

    ARDY constraint files encode end-effectors/full-body poses through their
    global joint positions and rotations. The editor stores absolute target
    positions plus rotation deltas relative to the captured pose, so the
    override is applied to those tensors before conditioning generation.
    """
    import torch

    for entry, constraint in zip(entries, constraint_lst):
        target = entry.get("_target") if isinstance(entry, dict) else None
        if not isinstance(target, dict):
            continue
        raw_pos = target.get("position")
        raw_rot = target.get("rotation")
        if not raw_pos and not raw_rot:
            continue
        positions = getattr(constraint, "global_joints_positions", None)
        rotations = getattr(constraint, "global_joints_rots", None)
        if positions is None or rotations is None:
            continue
        skeleton = getattr(constraint, "skeleton", None)
        root_idx = int(getattr(skeleton, "root_idx", 0))
        device = positions.device
        dtype = positions.dtype
        delta = torch.eye(3, device=device, dtype=dtype)
        if isinstance(raw_rot, (list, tuple)) and len(raw_rot) == 4:
            delta = torch.tensor(_quat_to_rotation(raw_rot), device=device, dtype=dtype)
        kind = str(entry.get("type") or "")
        if kind == "fullbody":
            base_root = positions[0, root_idx].clone()
            target_pos = base_root
            if isinstance(raw_pos, (list, tuple)) and len(raw_pos) == 3:
                target_pos = torch.tensor(raw_pos, device=device, dtype=dtype)
            offset = target_pos - base_root
            centered = positions - base_root.view(1, 1, 3)
            positions = (
                torch.einsum("ij,tkj->tki", delta, centered)
                + base_root.view(1, 1, 3)
                + offset.view(1, 1, 3)
            )
            rotations = torch.einsum("ij,tkjl->tkil", delta, rotations)
        else:
            joint_name = POSE_JOINT_NAMES.get(kind)
            joint_idx = _joint_index(skeleton, joint_name) if joint_name else None
            if joint_idx is None:
                continue
            positions = positions.clone()
            rotations = rotations.clone()
            if isinstance(raw_pos, (list, tuple)) and len(raw_pos) == 3:
                positions[0, joint_idx] = torch.tensor(
                    raw_pos, device=device, dtype=dtype
                )
            if isinstance(raw_rot, (list, tuple)) and len(raw_rot) == 4:
                rotations[0, joint_idx] = delta @ rotations[0, joint_idx]
        constraint.global_joints_positions = positions
        constraint.global_joints_rots = rotations
        if hasattr(constraint, "root_2d"):
            constraint.root_2d = positions[:, root_idx][:, [0, 2]]
        if hasattr(constraint, "root_y_pos"):
            constraint.root_y_pos = positions[:, root_idx, 1]
        if hasattr(constraint, "global_root_heading"):
            try:
                from ardy.constraints import compute_global_heading

                constraint.global_root_heading = compute_global_heading(
                    positions, constraint.skeleton
                )
            except Exception:
                pass


def mark(progress: float, text: str) -> None:
    print(f"[progress] {progress:.3f} {text}", flush=True)


def log(text: str) -> None:
    print(f"ardy: {text}", flush=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ARDY text-to-motion for aigametools")
    parser.add_argument("--prompt", default="", help="Text prompt describing the motion.")
    parser.add_argument("--model", default="soma", help="Checkpoint nickname (soma/core/g1) or folder name.")
    parser.add_argument("--duration", type=float, default=5.0, help="Duration in seconds.")
    parser.add_argument(
        "--max-prompt-seconds",
        type=float,
        default=10.0,
        help="Maximum duration of one prompt segment (default 10s, up to 60s).",
    )
    parser.add_argument("--diffusion-steps", type=int, default=None)
    parser.add_argument("--cfg-weight", type=float, default=2.0)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--history-frames", type=int, default=None)
    parser.add_argument("--constraints", default=None, help="Saved ARDY constraint list (JSON).")
    parser.add_argument("--timeline", default=None, help="Legacy timeline JSON from the web editor.")
    parser.add_argument("--batch", default=None, help="Batch manifest JSON with clips to generate.")
    parser.add_argument("--variation", default=None, help="Editor variation manifest JSON (multi-prompt animations).")
    parser.add_argument("--output-dir", default=None, help="Output directory for batch/variation mode.")
    parser.add_argument("--output", default=None, help="Output NPZ path (single mode).")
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
        text = main
    else:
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


def default_history_frames(fps: float, gen_horizon_len: int, num_frames_per_token: int) -> int:
    max_window_len = (int(10 * fps) // num_frames_per_token) * num_frames_per_token
    return ((max_window_len - gen_horizon_len) // num_frames_per_token) * num_frames_per_token


def _unwrap_pose_array(value, frames_axis: int = 0) -> np.ndarray:
    arr = np.asarray(value, dtype=np.float32)
    while arr.ndim > 4:
        arr = arr[0]
    if arr.ndim == 4 and arr.shape[0] == 1 and arr.shape[1] > 1:
        # Some motion-rep builds keep a leading batch axis of size 1.
        arr = arr[0]
    return arr


def pose_entry_from_clip(
    clip_path: str,
    source_frame: int,
    entry_type: str,
    target_frame: int,
    cache: dict[str, dict[str, np.ndarray]] | None = None,
) -> dict:
    import torch

    from ardy.geometry import matrix_to_axis_angle

    if cache is not None and clip_path in cache:
        data = cache[clip_path]
    else:
        with np.load(str(clip_path), allow_pickle=False) as loaded:
            data = {key: loaded[key] for key in loaded.files}
        if cache is not None:
            cache[clip_path] = data
    local_rot = _unwrap_pose_array(data["local_rot_mats"])
    if local_rot.ndim == 3:
        local_rot = local_rot[None, ...]
    root_positions = np.asarray(data["root_positions"], dtype=np.float32)
    while root_positions.ndim > 2:
        root_positions = root_positions[0]
    root_positions = root_positions.reshape(-1, 3)
    count = min(int(local_rot.shape[0]), int(root_positions.shape[0]))
    if count <= 0:
        raise SystemExit(f"ardy: pose source clip {clip_path} has no frames")
    index = max(0, min(int(source_frame), count - 1))
    axis_angle = matrix_to_axis_angle(torch.tensor(local_rot[index])).cpu().numpy()
    return {
        "type": entry_type,
        "frame_indices": [int(target_frame)],
        "local_joints_rot": [axis_angle.tolist()],
        "root_positions": [root_positions[index].tolist()],
        "root_2d": [[float(root_positions[index][0]), float(root_positions[index][2])]],
    }


def _interpolate_points(points: list[dict], fps: float, num_frames: int | None) -> tuple[list[int], np.ndarray, list[float] | None]:
    parsed = []
    for point in points:
        frame = int(round(float(point.get("time", 0.0)) * fps))
        x = float(point.get("x", 0.0))
        z = float(point.get("z", 0.0))
        heading = point.get("heading")
        parsed.append((frame, x, z, None if heading in (None, "") else float(heading)))
    parsed.sort(key=lambda item: item[0])
    if num_frames is not None:
        parsed = [item for item in parsed if 0 <= item[0] < num_frames]
    if not parsed:
        return [], np.zeros((0, 2)), []
    frames: list[int] = []
    xz: list[list[float]] = []
    headings: list[float] = []
    for index, (frame, x, z, heading) in enumerate(parsed):
        frames.append(frame)
        xz.append([x, z])
        if heading is not None:
            headings.append(heading)
        if index + 1 >= len(parsed):
            continue
        next_frame, next_x, next_z, next_heading = parsed[index + 1]
        step = 1 if next_frame >= frame else -1
        for middle in range(frame + step, next_frame, step):
            t = (middle - frame) / max(1, next_frame - frame)
            frames.append(middle)
            xz.append([x + (next_x - x) * t, z + (next_z - z) * t])
            if heading is not None and next_heading is not None:
                headings.append(heading + (next_heading - heading) * t)
    has_heading = bool(headings) and len(headings) == len(frames)
    return frames, np.asarray(xz, dtype=np.float32), headings if has_heading else None


def marker_entries(
    markers: list[dict],
    fps: float,
    num_frames: int | None = None,
    cache: dict[str, dict[str, np.ndarray]] | None = None,
) -> list[dict]:
    entries: list[dict] = []
    for marker in markers or []:
        if not isinstance(marker, dict):
            continue
        kind = str(marker.get("type") or "")
        frame = int(round(float(marker.get("time", 0.0)) * fps))
        if kind in POSE_TYPES and marker.get("clip"):
            if num_frames is not None and not (0 <= frame < num_frames):
                raise SystemExit(
                    f"ardy: constraint frame {frame} is beyond the motion ({num_frames} frames); "
                    "increase the prompt duration"
                )
            clip_frame = int(marker.get("frame", 0))
            entry = pose_entry_from_clip(
                str(marker["clip"]), clip_frame, kind, frame, cache
            )
            target = {}
            raw_position = marker.get("position")
            raw_rotation = marker.get("rotation")
            if (
                isinstance(raw_position, (list, tuple))
                and len(raw_position) == 3
            ):
                target["position"] = [float(value) for value in raw_position]
            if (
                isinstance(raw_rotation, (list, tuple))
                and len(raw_rotation) == 4
            ):
                target["rotation"] = [float(value) for value in raw_rotation]
            if target:
                entry["_target"] = target
            entries.append(entry)
            continue
        if kind == "root2d" or kind == "root2d_path":
            points = marker.get("points")
            dense = bool(marker.get("dense", kind == "root2d_path"))
            if isinstance(points, list) and points:
                frames, xz, headings = _interpolate_points(
                    points if dense else [
                        {
                            "time": point.get("time", 0.0),
                            "x": point.get("x", 0.0),
                            "z": point.get("z", 0.0),
                            "heading": point.get("heading"),
                        }
                        for point in points
                    ],
                    fps,
                    num_frames,
                )
                if not dense:
                    # sparse path: keep only the provided frames (not the interpolated ones)
                    sparse_frames: list[int] = []
                    sparse_xz: list[list[float]] = []
                    sparse_headings: list[float] = []
                    for point in sorted(points, key=lambda item: float(item.get("time", 0.0))):
                        pframe = int(round(float(point.get("time", 0.0)) * fps))
                        if num_frames is not None and not (0 <= pframe < num_frames):
                            continue
                        sparse_frames.append(pframe)
                        sparse_xz.append([float(point.get("x", 0.0)), float(point.get("z", 0.0))])
                        heading = point.get("heading")
                        if heading not in (None, ""):
                            sparse_headings.append(float(heading))
                    frames, xz, headings = sparse_frames, np.asarray(sparse_xz, dtype=np.float32), (
                        sparse_headings if len(sparse_headings) == len(sparse_frames) and sparse_frames else None
                    )
                if frames:
                    entry = {
                        "type": "root2d",
                        "frame_indices": frames,
                        "root_2d": xz.tolist(),
                    }
                    if headings:
                        entry["global_root_heading"] = [float(np.deg2rad(value)) for value in headings]
                    entries.append(entry)
                continue
            if num_frames is not None and not (0 <= frame < num_frames):
                raise SystemExit(
                    f"ardy: constraint frame {frame} is beyond the motion ({num_frames} frames); "
                    "increase the prompt duration"
                )
            entry = {
                "type": "root2d",
                "frame_indices": [frame],
                "root_2d": [[float(marker.get("x", 0.0)), float(marker.get("z", 0.0))]],
            }
            heading = marker.get("heading")
            if heading not in (None, ""):
                entry["global_root_heading"] = [float(np.deg2rad(float(heading)))]
            entries.append(entry)
    return entries


def build_constraint_entries(args: argparse.Namespace, fps: float) -> list[dict]:
    entries: list[dict] = []
    cache: dict[str, dict[str, np.ndarray]] = {}
    if args.constraints:
        saved = json.loads(Path(args.constraints).read_text(encoding="utf-8"))
        if isinstance(saved, list):
            entries.extend(saved)
        elif isinstance(saved, dict):
            entries.extend(marker_entries(saved.get("markers") or [], fps, cache=cache))
    if args.timeline and not args.batch:
        timeline = json.loads(Path(args.timeline).read_text(encoding="utf-8"))
        entries.extend(marker_entries(timeline.get("markers") or [], fps, cache=cache))
    return entries


def generate_arrays(
    args: argparse.Namespace,
    model,
    encoder,
    device: str,
    text_device: str,
    prompt: str,
    num_frames: int,
    fps: float,
    entries: list[dict],
    diffusion_steps: int,
    history_frames: int,
    resolved: str,
) -> dict[str, np.ndarray]:
    import torch

    from ardy.motion_rep.tools import length_to_mask

    constraint_lst = []
    if entries:
        from ardy.constraints import load_constraints_lst

        constraint_lst = load_constraints_lst(entries, model.skeleton)
        _apply_direct_targets(constraint_lst, entries)
        # Root2DConstraintSet.from_dict keeps global_root_heading on the CPU while
        # full-body/end-effector constraints create it on the model device; align
        # them to avoid mixed-device concatenation during condition building.
        for constraint in constraint_lst:
            heading = getattr(constraint, "global_root_heading", None)
            if heading is not None and hasattr(heading, "to"):
                constraint.global_root_heading = heading.to(device)
        max_frame = max(int(c.frame_indices.max()) for c in constraint_lst)
        if max_frame >= num_frames:
            raise SystemExit(
                f"ardy: constraint frame {max_frame} is beyond the motion ({num_frames} frames); "
                "increase the duration"
            )

    lengths = torch.tensor([num_frames], device=device)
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

    try:
        motion = generate()
    except torch.cuda.OutOfMemoryError:
        if str(text_device) == "cpu" or encoder is None:
            raise
        log("GPU OOM: moving the text encoder to the CPU and retrying")
        encoder.to("cpu")
        torch.cuda.empty_cache()
        motion = generate()

    output = model.motion_rep.inverse(motion, is_normalized=True)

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
    return arrays


def _load_constraints(entries: list[dict], model, device: str, num_frames: int):
    if not entries:
        return []
    from ardy.constraints import load_constraints_lst

    constraint_lst = load_constraints_lst(entries, model.skeleton)
    _apply_direct_targets(constraint_lst, entries)
    for constraint in constraint_lst:
        heading = getattr(constraint, "global_root_heading", None)
        if heading is not None and hasattr(heading, "to"):
            constraint.global_root_heading = heading.to(device)
        max_frame = int(constraint.frame_indices.max())
        if max_frame >= num_frames:
            raise SystemExit(
                f"ardy: constraint frame {max_frame} is beyond the motion ({num_frames} frames); "
                "increase the duration"
            )
    return constraint_lst


def _serialize_arrays(model, output: dict, text: str, fps: float) -> dict[str, np.ndarray]:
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
    arrays["text"] = np.asarray(text)
    arrays["joint_names"] = np.asarray(json.dumps(list(out_skeleton.bone_order_names)))
    arrays["parents"] = out_skeleton.joint_parents.detach().cpu().numpy()
    arrays["root_idx"] = np.asarray(int(out_skeleton.root_idx))
    neutral = getattr(out_skeleton, "neutral_joints", None)
    if neutral is not None:
        arrays["rest_joints"] = neutral.detach().cpu().numpy()
    return arrays


def _normalize_prompt_segments(prompts: list[dict], num_frames: int) -> list[dict]:
    raw: list[dict] = []
    for index, prompt in enumerate(prompts or []):
        if not isinstance(prompt, dict):
            continue
        text = str(prompt.get("text") or "").strip()
        if not text:
            continue
        start = max(0, min(num_frames, int(round(float(prompt.get("startFrame", 0))))))
        end = max(start, min(num_frames, int(round(float(prompt.get("endFrame", num_frames))))))
        if end <= start:
            continue
        raw.append({"text": text, "startFrame": start, "endFrame": end, "index": index})
    if not raw:
        raise SystemExit("ardy: animation needs at least one non-empty prompt")
    raw.sort(key=lambda item: (item["startFrame"], item["index"]))
    boundaries = {0, num_frames}
    for item in raw:
        boundaries.add(item["startFrame"])
        boundaries.add(item["endFrame"])
    points = sorted(boundaries)
    segments: list[dict] = []
    fallback_text = raw[0]["text"]
    for left, right in zip(points, points[1:]):
        if right <= left:
            continue
        active = [item for item in raw if item["startFrame"] <= left < item["endFrame"]]
        if active:
            chosen = active[-1]["text"]
        else:
            earlier = [item for item in raw if item["startFrame"] <= left]
            chosen = earlier[-1]["text"] if earlier else fallback_text
        fallback_text = chosen
        if segments and segments[-1]["text"] == chosen:
            segments[-1]["endFrame"] = right
        else:
            segments.append({"text": chosen, "startFrame": left, "endFrame": right})
    return segments


def _validate_animation_prompts(
    animations: list[dict], fps: float, max_seconds: float
) -> None:
    limit = max(1.0, min(60.0, float(max_seconds or 10.0)))
    for animation in animations:
        if not isinstance(animation, dict):
            continue
        name = str(animation.get("name") or animation.get("id") or "animation")
        anim_fps = float(animation.get("fps") or fps or 30.0)
        for prompt in animation.get("prompts") or []:
            if not isinstance(prompt, dict):
                continue
            start = float(prompt.get("startFrame", 0.0))
            end = float(prompt.get("endFrame", 0.0))
            seconds = max(0.0, (end - start) / max(1.0, anim_fps))
            if seconds > limit + 0.01:
                raise SystemExit(
                    f"ardy: animation {name!r} prompt {seconds:.2f}s exceeds the max prompt duration "
                    f"({limit:g}s); increase --max-prompt-seconds or shorten the prompt"
                )


def _generate_animation_arrays(
    args: argparse.Namespace,
    runtime: dict,
    animation: dict,
    fps: float,
    entries: list[dict] | None = None,
) -> tuple[dict[str, np.ndarray], int, str]:
    import torch

    model = runtime["model"]
    encoder = runtime["encoder"]
    device = runtime["device"]
    text_device = runtime["text_device"]
    resolved = runtime["resolved"]
    patch = int(runtime["patch"])
    diffusion_steps = int(runtime["diffusion_steps"])
    history_crop = int(runtime["history_frames"])
    horizon = int(model.gen_horizon_len)
    max_window = (int(10 * fps) // patch) * patch
    max_history = ((max_window - horizon) // patch) * patch
    history_crop = max(0, min(history_crop, max_history))

    num_frames = int(
        animation.get("frames")
        or max(
            [int(round(float(p.get("endFrame", 0)))) for p in (animation.get("prompts") or [])] or [0]
        )
    )
    if num_frames <= 0:
        raise SystemExit("ardy: animation has no frames")
    segments = _normalize_prompt_segments(animation.get("prompts") or [], num_frames)
    if entries is None:
        entries = marker_entries(
            animation.get("markers") or [], fps, num_frames=num_frames, cache={}
        )
    constraint_lst = _load_constraints(entries, model, device, num_frames)

    full_obs = None
    full_mask = None
    condition_length = num_frames + horizon
    if constraint_lst:
        lengths = torch.tensor([condition_length], device=device)
        full_obs, full_mask = model.motion_rep.create_conditions_from_constraints_batched(
            constraint_lst,
            lengths,
            to_normalize=True,
            device=device,
        )

    text_features: dict[str, tuple[torch.Tensor, torch.Tensor]] = {}
    for segment in segments:
        text = segment["text"]
        if text in text_features:
            continue
        with torch.no_grad():
            encoded = model.text_encoder([text])
        feat = encoded[0] if isinstance(encoded, (tuple, list)) else encoded
        feat = feat.to(device)
        pad_mask = torch.ones(feat.shape[0], feat.shape[1], device=device, dtype=torch.bool)
        text_features[text] = (feat, pad_mask)

    motion_tensor = None
    total = 0
    for segment in segments:
        remaining = segment["endFrame"] - segment["startFrame"]
        feat, pad_mask = text_features[segment["text"]]
        while remaining > 0:
            available = total
            hist_len = min(history_crop, available)
            hist_len = (hist_len // patch) * patch
            if hist_len <= 0:
                hist_len = 0
            hist_start = total - hist_len
            history = None
            if hist_len > 0 and motion_tensor is not None:
                history = motion_tensor[:, hist_start:total]
            num_frames_window = hist_len + horizon
            window_mask = None
            window_obs = None
            if full_obs is not None and full_mask is not None:
                end = min(condition_length, hist_start + num_frames_window)
                window_obs = torch.zeros(
                    (1, num_frames_window, full_obs.shape[-1]),
                    device=device,
                    dtype=full_obs.dtype,
                )
                window_mask = torch.zeros(
                    (1, num_frames_window, full_mask.shape[-1]),
                    device=device,
                    dtype=full_mask.dtype,
                )
                slice_len = max(0, end - hist_start)
                if slice_len > 0:
                    window_obs[:, :slice_len] = full_obs[:, hist_start:end]
                    window_mask[:, :slice_len] = full_mask[:, hist_start:end]
                if hist_len > 0:
                    window_mask[:, :hist_len] = False
                    window_obs[:, :hist_len] = 0.0

            def step():
                return model.autoregressive_step(
                    num_frames=num_frames_window,
                    num_denoising_steps=diffusion_steps,
                    motion_mask=window_mask,
                    observed_motion=window_obs,
                    cfg_weight=args.cfg_weight,
                    text_feat=feat,
                    text_pad_mask=pad_mask,
                    init_history_sequence=history,
                    init_global_translation=None,
                    init_first_heading_angle=None,
                )

            try:
                samples = step()
            except torch.cuda.OutOfMemoryError:
                if str(text_device) == "cpu" or encoder is None:
                    raise
                log("GPU OOM: moving the text encoder to the CPU and retrying")
                encoder.to("cpu")
                torch.cuda.empty_cache()
                samples = step()
            new_frames = samples[:, hist_len:hist_len + horizon]
            take = min(remaining, int(new_frames.shape[1]))
            if take <= 0:
                raise SystemExit("ardy: model generated no frames")
            new_frames = new_frames[:, :take]
            motion_tensor = new_frames if motion_tensor is None else torch.cat([motion_tensor, new_frames], dim=1)
            total += take
            remaining -= take

    if motion_tensor is None:
        raise SystemExit("ardy: animation produced no motion")
    output = model.motion_rep.inverse(motion_tensor, is_normalized=True)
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
    text_label = " -> ".join(dict.fromkeys(segment["text"] for segment in segments))
    return _serialize_arrays(model, output, text_label, fps), num_frames, text_label


def _prepare(args: argparse.Namespace):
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
    num_base_steps = int(model.diffusion.num_base_steps)
    diffusion_steps = num_base_steps
    if args.diffusion_steps is not None:
        diffusion_steps = args.diffusion_steps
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
    return {
        "device": device,
        "text_device": text_device,
        "model": model,
        "encoder": encoder,
        "resolved": resolved,
        "fps": fps,
        "patch": patch,
        "diffusion_steps": diffusion_steps,
        "history_frames": history_frames,
    }


def _seed_all(seed: int | None) -> None:
    if seed is None:
        return
    from ardy.tools import seed_everything

    seed_everything(int(seed))


def _safe_slug(text: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", str(text or "")).strip("-._")
    return cleaned[:64] or fallback


def run_variation(args: argparse.Namespace, runtime: dict) -> int:
    manifest_path = Path(args.variation).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    animations = [item for item in (manifest.get("animations") or []) if isinstance(item, dict)]
    requested = manifest.get("requested")
    wanted: list[str] = []
    if isinstance(requested, list) and requested:
        wanted = [str(item) for item in requested]
    elif isinstance(manifest.get("animationId"), str) and manifest.get("animationId"):
        wanted = [str(manifest["animationId"])]
    if not wanted:
        wanted = [str(item.get("id")) for item in animations if item.get("id")]
    by_id = {str(item.get("id")): item for item in animations if item.get("id")}
    max_seconds = float(
        manifest.get("maxPromptSeconds")
        or manifest.get("max_prompt_seconds")
        or args.max_prompt_seconds
        or 10.0
    )
    _validate_animation_prompts(animations, float(runtime["fps"]), max_seconds)
    output_dir = Path(args.output_dir or manifest_path.parent).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    fps = float(runtime["fps"])
    results: list[dict] = []
    for order, animation_id in enumerate(wanted):
        animation = by_id.get(animation_id)
        if not animation:
            raise SystemExit(f"ardy: requested animation {animation_id} is missing from the manifest")
        seed = animation.get("seed")
        if seed is None and args.seed is not None:
            seed = int(args.seed) + order
        _seed_all(int(seed) if seed is not None else None)
        base_progress = 0.15 + 0.75 * (order / max(1, len(wanted)))
        mark(base_progress, f"generating animation {order + 1}/{len(wanted)}: {animation.get('name') or animation_id}")
        arrays, frames, text_label = _generate_animation_arrays(args, runtime, animation, fps)
        filename = f"{order:02d}-{_safe_slug(animation_id, 'animation')}.npz"
        npz_path = (output_dir / filename).resolve()
        np.savez(str(npz_path), **arrays)
        results.append(
            {
                "id": animation_id,
                "index": order,
                "name": str(animation.get("name") or animation_id),
                "prompt": text_label,
                "duration": frames / fps,
                "frames": frames,
                "fps": fps,
                "seed": int(seed) if seed is not None else None,
                "in_place": bool(animation.get("inPlace") or animation.get("in_place")),
                "npz": str(npz_path),
            }
        )
        log(f"animation {animation_id} written to {npz_path} ({frames} frames)")
    result = {"version": 2, "fps": fps, "clips": results}
    result_path = output_dir / "manifest.json"
    result_path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    mark(1.0, "done")
    print(str(result_path))
    return 0


def run_batch(args: argparse.Namespace, runtime: dict) -> int:
    manifest_path = Path(args.batch).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    clips = manifest.get("clips") or []
    if not isinstance(clips, list) or not clips:
        raise SystemExit("ardy: batch manifest has no clips")
    output_dir = Path(args.output_dir or manifest_path.parent).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    fps = runtime["fps"]
    max_seconds = float(args.max_prompt_seconds or 10.0)
    results: list[dict] = []
    for index, clip in enumerate(clips):
        clip = clip if isinstance(clip, dict) else {}
        prompt = str(clip.get("prompt") or args.prompt or "").strip()
        if not prompt:
            raise SystemExit("ardy: a prompt is required for every batch clip")
        duration = float(clip.get("duration") or args.duration)
        if duration > max_seconds + 1e-6:
            raise SystemExit(
                f"ardy: batch clip {clip.get('name') or index + 1} duration {duration:g}s exceeds the max prompt duration ({max_seconds:g}s)"
            )
        num_frames = max(1, int(duration * fps))
        entries = marker_entries(
            clip.get("markers") or [],
            fps,
            num_frames=num_frames,
            cache={},
        )
        seed = clip.get("seed")
        if seed is None and args.seed is not None:
            seed = int(args.seed) + index
        _seed_all(int(seed) if seed is not None else None)
        base_progress = 0.2 + 0.7 * (index / max(1, len(clips)))
        mark(base_progress, f"generating clip {index + 1}/{len(clips)}: {clip.get('name') or clip.get('id')}")
        if duration > 10.0 + 1e-6:
            animation = {
                "frames": num_frames,
                "prompts": [{"text": prompt, "startFrame": 0, "endFrame": num_frames}],
                "markers": clip.get("markers") or [],
            }
            arrays, _, _ = _generate_animation_arrays(
                args, runtime, animation, fps, entries=entries
            )
        else:
            arrays = generate_arrays(
                args,
                runtime["model"],
                runtime["encoder"],
                runtime["device"],
                runtime["text_device"],
                prompt,
                num_frames,
                fps,
                entries,
                runtime["diffusion_steps"],
                runtime["history_frames"],
                runtime["resolved"],
            )
        clip_id = str(clip.get("id") or f"clip-{index + 1}")
        filename = f"{index:02d}-{_safe_slug(clip_id, 'clip')}.npz"
        npz_path = (output_dir / filename).resolve()
        np.savez(str(npz_path), **arrays)
        results.append(
            {
                "id": clip_id,
                "index": index,
                "name": str(clip.get("name") or clip_id),
                "prompt": prompt,
                "duration": num_frames / fps,
                "frames": num_frames,
                "fps": fps,
                "seed": int(seed) if seed is not None else None,
                "npz": str(npz_path),
            }
        )
        log(
            f"clip {index + 1}/{len(clips)} written to {npz_path} "
            f"({num_frames} frames)"
        )
    result = {"version": 1, "fps": fps, "clips": results}
    result_path = output_dir / "manifest.json"
    result_path.write_text(json.dumps(result, indent=1), encoding="utf-8")
    mark(1.0, "done")
    print(str(result_path))
    return 0


def run_single(args: argparse.Namespace, runtime: dict) -> int:
    if not args.output:
        raise SystemExit("ardy: --output is required unless --batch is used")
    fps = runtime["fps"]
    max_seconds = float(args.max_prompt_seconds or 10.0)
    if args.duration > max_seconds + 1e-6:
        raise SystemExit(
            f"ardy: --duration {args.duration:g}s exceeds --max-prompt-seconds {max_seconds:g}s"
        )
    num_frames = max(1, int(args.duration * fps))
    prompt = args.prompt.strip()
    if not prompt:
        raise SystemExit("ardy: a prompt is required to generate motion")
    entries = build_constraint_entries(args, fps)
    _seed_all(args.seed)
    mark(0.2, f"generating {num_frames} frames ({runtime['diffusion_steps']} steps)")
    if args.duration > 10.0 + 1e-6:
        animation = {
            "frames": num_frames,
            "prompts": [{"text": prompt, "startFrame": 0, "endFrame": num_frames}],
        }
        arrays, _, _ = _generate_animation_arrays(
            args, runtime, animation, fps, entries=entries
        )
    else:
        arrays = generate_arrays(
            args,
            runtime["model"],
            runtime["encoder"],
            runtime["device"],
            runtime["text_device"],
            prompt,
            num_frames,
            fps,
            entries,
            runtime["diffusion_steps"],
            runtime["history_frames"],
            runtime["resolved"],
        )
    mark(0.9, "writing motion")
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez(str(output), **arrays)
    mark(1.0, "done")
    log(f"motion written to {output}")
    return 0


def run(args: argparse.Namespace) -> int:
    started = time.time()
    runtime = _prepare(args)
    if args.variation:
        return run_variation(args, runtime)
    if args.batch:
        return run_batch(args, runtime)
    result = run_single(args, runtime)
    log(f"done in {time.time() - started:.1f}s")
    return result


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
