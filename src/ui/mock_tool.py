#!/usr/bin/env python3
"""Deterministic mock tool used by aigametools UI tests.

It reads MOCK_SPEC (JSON) and writes a small but valid artifact for the requested
tool into the job directory. It never touches the network or user files.
"""

from __future__ import annotations

import json
import math
import os
import struct
import sys
import time
import wave
import zlib


def log(text: str) -> None:
    print(text, flush=True)


def warn(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def write_wav(path: str, seconds: float = 1.0, freq: float = 440.0) -> None:
    rate = 24000
    frames = max(1, int(rate * seconds))
    with wave.open(path, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        data = bytearray()
        for i in range(frames):
            value = int(12000 * math.sin(2.0 * math.pi * freq * i / rate))
            data += struct.pack("<h", value)
        handle.writeframes(bytes(data))


def png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def png_bytes(width: int = 96, height: int = 96) -> bytes:
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            r = 40 + int(180 * x / max(1, width - 1))
            g = 60 + int(120 * y / max(1, height - 1))
            b = 190
            raw.extend((r, g, b))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    payload = b"\x89PNG\r\n\x1a\n"
    payload += png_chunk(b"IHDR", header)
    payload += png_chunk(b"IDAT", zlib.compress(bytes(raw), 6))
    payload += png_chunk(b"IEND", b"")
    return payload


def write_png(path: str, width: int = 96, height: int = 96) -> None:
    with open(path, "wb") as handle:
        handle.write(png_bytes(width, height))


def glb_bytes(*, rigged: bool = False, animated: bool = False) -> bytes:
    positions = struct.pack("<9f", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
    bin_bytes = positions
    doc: dict = {
        "asset": {"version": "2.0", "generator": "aigametools mock"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"name": "mock", "mesh": 0}],
        "meshes": [
            {
                "name": "mock",
                "primitives": [{"attributes": {"POSITION": 0}}],
            }
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 3,
                "type": "VEC3",
                "min": [0.0, 0.0, 0.0],
                "max": [1.0, 1.0, 0.0],
            }
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(positions), "target": 34962}
        ],
        "buffers": [{"byteLength": len(positions)}],
    }
    if rigged:
        doc["nodes"][0]["skin"] = 0
        doc["nodes"].extend(
            [
                {"name": "root", "children": [2], "translation": [0.0, 0.0, 0.0]},
                {"name": "joint", "translation": [0.0, 1.0, 0.0]},
            ]
        )
        doc["scenes"][0]["nodes"] = [0, 1]
        doc["skins"] = [{"joints": [1, 2]}]
    if animated:
        doc["animations"] = [
            {
                "name": "Mock",
                "channels": [{"sampler": 0, "target": {"node": 1 if rigged else 0, "path": "translation"}}],
                "samplers": [{"input": 1, "interpolation": "LINEAR", "output": 2}],
            }
        ]
        doc["accessors"].extend(
            [
                {
                    "bufferView": 0,
                    "componentType": 5126,
                    "count": 2,
                    "type": "SCALAR",
                    "min": [0.0],
                    "max": [1.0],
                },
                {
                    "bufferView": 0,
                    "componentType": 5126,
                    "count": 2,
                    "type": "VEC3",
                },
            ]
        )
    json_bytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    bin_bytes += b"\x00" * ((4 - len(bin_bytes) % 4) % 4)
    total = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    return (
        b"glTF"
        + struct.pack("<II", 2, total)
        + struct.pack("<I", len(json_bytes))
        + b"JSON"
        + json_bytes
        + struct.pack("<I", len(bin_bytes))
        + b"BIN\x00"
        + bin_bytes
    )


def write_glb(
    path: str, *, rigged: bool = False, animated: bool = False, model: bool = True
) -> None:
    payload = glb_bytes(rigged=rigged, animated=animated) if model else b""
    with open(path, "wb") as handle:
        handle.write(payload)


def variant_count(values: dict) -> int:
    """How many variants the mock should emit (mimics batch/count fields)."""
    raw = values.get("mock_variants") or values.get("batch") or values.get("count") or 1
    try:
        return max(1, int(raw))
    except (TypeError, ValueError):
        return 1


def variant_gap(values: dict, default: float) -> float:
    raw = values.get("mock_variant_sleep")
    if raw is None:
        return max(0.0, default)
    try:
        return max(0.0, float(raw))
    except (TypeError, ValueError):
        return max(0.0, default)


def emit_progress(kind: str, values: dict) -> None:
    """Emit engine-like progress lines so the server parser can be tested."""
    if not kind:
        return
    steps = int(values.get("mock_progress_steps") or 4)
    steps = max(2, min(steps, 20))
    gap = variant_gap(values, 0.02)
    if kind == "tqdm":
        for index in range(1, steps + 1):
            percent = int(index * 100 / steps)
            remaining = steps - index
            warn(
                f"{percent:3d}%|{'#' * index:<{steps}}| {index}/{steps} "
                f"[00:0{index}<00:0{remaining}, 1.00s/it]"
            )
            time.sleep(gap)
    elif kind == "sdcpp":
        for index in range(1, steps + 1):
            remaining = steps - index
            sys.stdout.write(
                f"\r  |{'=' * index}>{' ' * (steps - index)}| {index}/{steps} "
                f"- 1.00s/it - ETA 00:0{remaining}"
            )
            sys.stdout.flush()
            time.sleep(gap)
        sys.stdout.write("\n")
        sys.stdout.flush()
    elif kind == "marker":
        for index in range(1, steps + 1):
            warn(f"[progress] {index / steps:.3f} mock stage {index}")
            time.sleep(gap)


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        warn("uso: mock_tool.py TOOL JOB_DIR")
        return 2
    tool = argv[1]
    job_dir = argv[2]
    os.makedirs(job_dir, exist_ok=True)
    try:
        spec = json.loads(os.environ.get("MOCK_SPEC") or "{}")
    except Exception:
        spec = {}
    values = spec.get("values") or {}

    delay = float(values.get("mock_sleep") or os.environ.get("MOCK_SLEEP") or "0.8")
    prompt = str(values.get("prompt") or values.get("text") or "")
    log(f"mock: {tool}")
    log(f"mock: job_dir={job_dir}")
    if prompt:
        log(f"mock: input={prompt[:120]}")
    time.sleep(max(0.0, delay))

    emit_progress(str(values.get("mock_progress") or ""), values)

    if "fail" in prompt.lower() or values.get("mock_fail"):
        warn("mock: falha solicitada pelo teste")
        return 3

    if tool.startswith("audio."):
        count = variant_count(values)
        gap = variant_gap(values, delay)
        for index in range(1, count + 1):
            name = "output.wav" if count == 1 else f"output_{index}.wav"
            target = os.path.join(job_dir, name)
            write_wav(target)
            log(f"mock: wrote {target}")
            if index < count:
                time.sleep(gap)
        return 0

    if tool.startswith("image."):
        count = variant_count(values)
        gap = variant_gap(values, delay)
        for index in range(1, count + 1):
            name = "output.png" if index == 1 else f"output_{index}.png"
            target = os.path.join(job_dir, name)
            write_png(target)
            log(f"mock: wrote {target}")
            if index < count:
                time.sleep(gap)
        return 0

    if tool == "model3d.shape":
        shape = os.path.join(job_dir, "shape", "mock")
        os.makedirs(shape, exist_ok=True)
        write_glb(os.path.join(shape, "mesh.glb"))
        write_glb(os.path.join(shape, "preview.glb"))
        write_png(os.path.join(shape, "thumbnail.png"), width=128, height=128)
        with open(os.path.join(shape, "meta.json"), "w", encoding="utf-8") as handle:
            json.dump({"stage": "shape", "model": "mock"}, handle)
        background = os.path.join(job_dir, "background", "mock")
        os.makedirs(background, exist_ok=True)
        write_png(os.path.join(background, "rgba.png"), width=128, height=128)
        with open(os.path.join(job_dir, "input.png"), "wb") as handle:
            handle.write(b"png")
        mode = str(values.get("mode") or "staged")
        if mode == "staged":
            texture = os.path.join(job_dir, "texture", "mock")
            os.makedirs(texture, exist_ok=True)
            write_glb(os.path.join(texture, "model.glb"))
            write_png(os.path.join(texture, "thumbnail.png"), width=128, height=128)
        elif mode == "integrated":
            write_glb(os.path.join(job_dir, "output.glb"))
            write_png(os.path.join(job_dir, "preview.png"), width=128, height=128)
        log("mock: wrote shape artifacts")
        return 0

    if tool == "model3d.background":
        background = os.path.join(job_dir, "background", "mock")
        os.makedirs(background, exist_ok=True)
        write_png(os.path.join(background, "rgba.png"), width=128, height=128)
        log("mock: wrote background artifact")
        return 0

    if tool == "model3d.texture":
        texture = os.path.join(job_dir, "texture", "mock")
        os.makedirs(texture, exist_ok=True)
        write_glb(os.path.join(texture, "model.glb"))
        write_png(os.path.join(texture, "thumbnail.png"), width=128, height=128)
        log("mock: wrote texture artifacts")
        return 0

    if tool in ("animation.retarget", "animation.create"):
        write_glb(os.path.join(job_dir, "animation.glb"), rigged=True, animated=True)
        with open(os.path.join(job_dir, "animation.report.json"), "w", encoding="utf-8") as handle:
            json.dump({"clips": [{"name": "mock"}]}, handle)
        log("mock: wrote animation artifact")
        return 0

    if tool == "animation.ardy":
        variation_path = values.get("variation")
        if isinstance(variation_path, str) and variation_path and os.path.isfile(variation_path):
            try:
                with open(variation_path, encoding="utf-8") as handle:
                    variation = json.load(handle)
            except Exception:
                variation = {}
            kind = str(variation.get("kind") or "generate") if isinstance(variation, dict) else "generate"
            if kind == "export":
                write_glb(os.path.join(job_dir, "output.glb"), rigged=True, animated=True)
                with open(os.path.join(job_dir, "output.report.json"), "w", encoding="utf-8") as handle:
                    json.dump({"clips": [{"name": "mock-export", "action": "mock-export"}], "mapping": {}}, handle)
                log("mock: wrote ardy export variation")
                return 0
            animations = [item for item in (variation.get("animations") or []) if isinstance(item, dict)]
            requested = variation.get("requested")
            wanted = [str(item) for item in requested] if isinstance(requested, list) and requested else [
                str(item.get("id")) for item in animations if item.get("id")
            ]
            by_id = {str(item.get("id")): item for item in animations if item.get("id")}
            clips_dir = os.path.join(job_dir, "clips")
            drafts_dir = os.path.join(job_dir, "drafts")
            os.makedirs(clips_dir, exist_ok=True)
            os.makedirs(drafts_dir, exist_ok=True)
            fps = float(variation.get("fps") or values.get("fps") or 30.0)
            report_clips = []
            animations_out = []
            manifest_clips = []
            mock_mapping = {
                "Hips": "joint",
                "LeftHand": "joint",
                "RightHand": "joint",
                "LeftFoot": "joint",
                "RightFoot": "joint",
            }
            for order, animation_id in enumerate(wanted):
                animation = by_id.get(animation_id) or {}
                name = str(animation.get("name") or animation_id or f"animation-{order + 1}")
                frames = max(
                    1,
                    int(animation.get("frames") or 150),
                )
                npz_path = os.path.join(clips_dir, f"{order:02d}-mock-{order}.npz")
                with open(npz_path, "wb") as handle:
                    handle.write(b"PK\x03\x04mock-npz")
                clip = {
                    "id": animation_id,
                    "index": order,
                    "name": name,
                    "action": name,
                    "gltf_animation": name,
                    "npz": npz_path,
                    "frames": frames,
                    "fps": fps,
                    "keys": frames,
                    "mapping": mock_mapping,
                }
                report_clips.append(clip)
                manifest_clips.append(
                    {"id": animation_id, "index": order, "name": name, "npz": npz_path, "frames": frames, "fps": fps}
                )
                animations_out.append(name)
            write_glb(os.path.join(drafts_dir, "preview.glb"), rigged=True, animated=True)
            report = {
                "fps": fps,
                "clips": report_clips,
                "mapping": mock_mapping,
                "glb": {"animations": animations_out},
                "output": os.path.join(drafts_dir, "preview.glb"),
            }
            with open(os.path.join(clips_dir, "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump({"fps": fps, "clips": manifest_clips}, handle)
            with open(os.path.join(drafts_dir, "preview.report.json"), "w", encoding="utf-8") as handle:
                json.dump(report, handle)
            log("mock: wrote ardy variation artifacts")
            return 0
        batch_path = values.get("batch")
        if isinstance(batch_path, str) and batch_path and os.path.isfile(batch_path):
            try:
                with open(batch_path, encoding="utf-8") as handle:
                    manifest = json.load(handle)
            except Exception:
                manifest = {}
            entries = manifest.get("clips") or []
            clips_dir = os.path.join(job_dir, "clips")
            drafts_dir = os.path.join(job_dir, "drafts")
            os.makedirs(clips_dir, exist_ok=True)
            os.makedirs(drafts_dir, exist_ok=True)
            report_clips = []
            animations = []
            fps = float(manifest.get("fps") or values.get("fps") or 30.0)
            for index, entry in enumerate(entries):
                name = str(entry.get("name") or f"clip-{index + 1}")
                clip_id = str(entry.get("id") or f"clip-{index + 1}")
                npz_path = os.path.join(clips_dir, f"mock-{index}.npz")
                with open(npz_path, "wb") as handle:
                    handle.write(b"PK\x03\x04mock-npz")
                frames = max(1, int(round(float(entry.get("duration") or 5.0) * fps)))
                report_clips.append(
                    {
                        "id": clip_id,
                        "index": index,
                        "name": name,
                        "action": name,
                        "gltf_animation": name,
                        "npz": npz_path,
                        "frames": frames,
                        "fps": fps,
                        "keys": frames,
                    }
                )
                animations.append(name)
            write_glb(os.path.join(drafts_dir, "preview.glb"), rigged=True, animated=True)
            report = {
                "fps": fps,
                "clips": report_clips,
                "glb": {"animations": animations},
                "output": os.path.join(drafts_dir, "preview.glb"),
            }
            with open(os.path.join(job_dir, "clips", "manifest.json"), "w", encoding="utf-8") as handle:
                json.dump({"fps": fps, "clips": report_clips}, handle)
            with open(os.path.join(drafts_dir, "preview.report.json"), "w", encoding="utf-8") as handle:
                json.dump(report, handle)
            log("mock: wrote ardy batch draft artifacts")
            return 0
        write_glb(os.path.join(job_dir, "output.glb"), rigged=True, animated=True)
        with open(os.path.join(job_dir, "motion.npz"), "wb") as handle:
            handle.write(b"PK\x03\x04mock-npz")
        with open(os.path.join(job_dir, "output.report.json"), "w", encoding="utf-8") as handle:
            json.dump({"clips": [{"name": "mock"}], "mapping": {}}, handle)
        log("mock: wrote ardy artifacts")
        return 0

    if tool.startswith("mesh."):
        if tool == "mesh.inspect":
            with open(os.path.join(job_dir, "inspect.json"), "w", encoding="utf-8") as handle:
                json.dump(
                    {
                        "input": "mock_input.glb",
                        "welded": True,
                        "stats": {
                            "vertices": 1024,
                            "faces": 2048,
                            "watertight": True,
                            "components": 1,
                            "non_manifold_edges": 0,
                        },
                    },
                    handle,
                    indent=1,
                )
            log("mock: wrote inspect report")
            return 0
        if tool == "mesh.cleanup":
            write_glb(os.path.join(job_dir, "model_clean.glb"))
            with open(os.path.join(job_dir, "model_clean.report.json"), "w", encoding="utf-8") as handle:
                json.dump({"watertight": True, "warnings": []}, handle)
            log("mock: wrote cleanup artifacts")
            return 0
        if tool == "mesh.lod":
            for index in range(2):
                write_glb(os.path.join(job_dir, f"model_lod{index}.glb"))
            write_png(os.path.join(job_dir, "model_lod1_normal.png"), width=64, height=64)
            with open(os.path.join(job_dir, "lods.json"), "w", encoding="utf-8") as handle:
                json.dump({"levels": [{"index": 0}, {"index": 1}]}, handle)
            log("mock: wrote lod artifacts")
            return 0
        if tool == "mesh.retopo":
            write_glb(os.path.join(job_dir, "model_retopo.glb"))
            with open(os.path.join(job_dir, "model_retopo.report.json"), "w", encoding="utf-8") as handle:
                json.dump({"quads": 1200, "triangles": 40}, handle)
            log("mock: wrote retopo artifacts")
            return 0
        if tool == "mesh.reattach":
            write_glb(os.path.join(job_dir, "model_reattach.glb"), rigged=True)
            write_png(os.path.join(job_dir, "model_basecolor.png"), width=64, height=64)
            with open(os.path.join(job_dir, "model_reattach.report.json"), "w", encoding="utf-8") as handle:
                json.dump({"transferred": True}, handle)
            log("mock: wrote reattach artifacts")
            return 0
        if tool == "mesh.postprocess":
            write_glb(os.path.join(job_dir, "model_post.glb"))
            with open(os.path.join(job_dir, "model_post.report.json"), "w", encoding="utf-8") as handle:
                json.dump({"repaired": True}, handle)
            log("mock: wrote postprocess artifacts")
            return 0
        warn(f"mock: ferramenta de malha desconhecida: {tool}")
        return 2

    if tool in ("vegetation.create", "vegetation.tree"):
        target = os.path.join(job_dir, "model.glb")
        write_glb(target)
        write_png(os.path.join(job_dir, "model-snapshot.png"), width=128, height=128)
        with open(os.path.join(job_dir, "recipe.json"), "w", encoding="utf-8") as handle:
            json.dump({"kind": "treegen-plant", "version": 1, "species": "English Oak"}, handle)
        with open(os.path.join(job_dir, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump({"species": "English Oak", "exports": [{"op": "glb", "file": "model.glb"}]}, handle)
        log(f"mock: wrote {target}")
        return 0

    if tool == "vegetation.ground":
        target = os.path.join(job_dir, "tile.glb")
        write_glb(target)
        for name in ("albedo", "normal", "orm", "height", "mask"):
            write_png(os.path.join(job_dir, name + ".png"), width=96, height=96)
        with open(os.path.join(job_dir, "ground.json"), "w", encoding="utf-8") as handle:
            json.dump({"preset": "meadow", "seed": 734, "size": 4}, handle)
        with open(os.path.join(job_dir, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump({"mode": "ground", "exports": [{"op": "glb", "file": "tile.glb"}]}, handle)
        log(f"mock: wrote {target}")
        return 0

    if tool == "character.create":
        target = os.path.join(job_dir, "model.glb")
        write_glb(target, rigged=True)
        with open(os.path.join(job_dir, "recipe.json"), "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "kind": "character-gnm",
                    "version": 1,
                    "preset": str(values.get("preset") or "neutral"),
                    "seed": int(values.get("seed") or 42),
                    "variant": str(values.get("variant") or "body"),
                    "exports": ["glb"],
                },
                handle,
                indent=1,
            )
        with open(os.path.join(job_dir, "summary.json"), "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "generator": "aigametools-character",
                    "variant": str(values.get("variant") or "body"),
                    "preset": str(values.get("preset") or "neutral"),
                    "seed": int(values.get("seed") or 42),
                    "rigged": True,
                    "joints": 88,
                    "triangles": 74000,
                    "files": ["model.glb", "recipe.json", "summary.json"],
                },
                handle,
                indent=1,
            )
        log(f"mock: wrote {target}")
        return 0

    if tool.startswith("model3d.") or tool.startswith("rig."):
        target = os.path.join(job_dir, "output.glb")
        write_glb(target, rigged=tool.startswith("rig."))
        preview = os.path.join(job_dir, "preview.png")
        write_png(preview, width=128, height=128)
        log(f"mock: wrote {target}")
        log(f"mock: wrote {preview}")
        return 0

    warn(f"mock: ferramenta desconhecida: {tool}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
