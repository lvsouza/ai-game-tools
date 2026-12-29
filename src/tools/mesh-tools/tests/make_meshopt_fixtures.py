#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Regenerate the EXT_meshopt_compression fixtures for the meshtools tests.

Run with a Python 3.12 environment that has the ``meshopt`` package installed
(the meshtools runtime venv at ``usr/python/bin/python3`` works):

    usr/python/bin/python3 make_meshopt_fixtures.py
"""
from __future__ import annotations

import base64
import json
import struct
from pathlib import Path

import meshopt
import numpy as np

OUT = Path(__file__).resolve().parent / "fixtures"
EXT = "EXT_meshopt_compression"


def align4(data: bytes, pad: bytes = b"\x00") -> bytes:
    return data + pad * ((4 - len(data) % 4) % 4)


def make_glb(doc: dict, binary: bytes) -> bytes:
    json_bytes = align4(json.dumps(doc, separators=(",", ":")).encode("utf-8"), b" ")
    bin_bytes = align4(binary)
    chunks = [struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes]
    if bin_bytes:
        chunks.append(struct.pack("<II", len(bin_bytes), 0x004E4942) + bin_bytes)
    body = b"".join(chunks)
    return b"glTF" + struct.pack("<II", 2, 12 + len(body)) + body


def encode_view(
    payload: bytes,
    *,
    mode: str = "ATTRIBUTES",
    stride: int,
    count: int,
    filter_name: str = "NONE",
) -> tuple[bytes, dict]:
    assert len(payload) == count * stride
    if mode == "ATTRIBUTES":
        source = np.frombuffer(payload, dtype=np.uint8).reshape(count, stride)
    else:
        source = np.frombuffer(payload, dtype=np.uint16 if stride == 2 else np.uint32)
    compressed = meshopt.encode_gltf_buffer(source, mode)
    expected = meshopt.decode_gltf_buffer(
        compressed, count, stride, mode, filter_name
    ).tobytes()
    config = {
        "byteLength": len(compressed),
        "byteStride": stride,
        "count": count,
        "mode": mode,
        "filter": filter_name,
    }
    return compressed, {"config": config, "decoded": expected}


def build_basic() -> tuple[bytes, dict]:
    grid = np.linspace(0, 1, 3, dtype=np.float32)
    gx, gz = np.meshgrid(grid, grid)
    positions = np.stack([gx.ravel(), np.zeros(9, dtype=np.float32), gz.ravel()], axis=1)
    normals = np.tile(np.array([0, 0, 1], dtype=np.float32), (9, 1))
    uvs = np.stack([gx.ravel(), gz.ravel()], axis=1)
    triangles = []
    for row in range(2):
        for col in range(2):
            a = row * 3 + col
            b = a + 1
            d = a + 3
            e = d + 1
            triangles.extend([a, b, d, b, e, d])
    indices = np.array(triangles, dtype=np.uint16)
    extras = uvs

    comp_pos, exp_pos = encode_view(positions.tobytes(), stride=12, count=9)
    comp_norm, exp_norm = encode_view(normals.tobytes(), stride=12, count=9)
    comp_idx, exp_idx = encode_view(
        indices.tobytes(), mode="TRIANGLES", stride=2, count=24
    )
    compressed = bytearray()
    view_configs = []
    for comp in (comp_pos, comp_norm, comp_idx):
        offset = len(compressed)
        compressed += comp
        compressed += b"\x00" * ((4 - len(compressed) % 4) % 4)
        view_configs.append((offset, len(comp)))
    extra_offset = len(compressed)
    compressed += extras.tobytes()
    compressed += b"\x00" * ((4 - len(compressed) % 4) % 4)
    binary = bytes(compressed)

    parent_lengths = [108, 108, 48]
    parents = [(12, "ATTRIBUTES", "NONE"), (12, "ATTRIBUTES", "NONE"), (2, "TRIANGLES", "NONE")]
    buffer_views: list[dict] = []
    expected_views: dict[str, dict] = {}
    for index, ((offset, length), parent_length, parent) in enumerate(
        zip(view_configs, parent_lengths, parents)
    ):
        stride, mode, filter_name = parent
        ext = dict(exp_pos["config"] if index == 0 else exp_norm["config"] if index == 1 else exp_idx["config"])
        ext.update({"buffer": 0, "byteOffset": offset})
        view = {"buffer": 1, "byteOffset": 0, "byteLength": parent_length}
        if mode == "ATTRIBUTES":
            view["byteStride"] = stride
        view["extensions"] = {EXT: ext}
        buffer_views.append(view)
        expected_views[str(index)] = {
            "decoded": base64.b64encode(
                (exp_pos if index == 0 else exp_norm if index == 1 else exp_idx)["decoded"]
            ).decode("ascii"),
            "mode": mode,
            "filter": filter_name,
            "count": ext["count"],
            "byteStride": stride,
        }
    buffer_views.append(
        {
            "buffer": 0,
            "byteOffset": extra_offset,
            "byteLength": len(extras.tobytes()),
        }
    )
    expected_views["3"] = {
        "decoded": base64.b64encode(extras.tobytes()).decode("ascii"),
        "mode": None,
        "filter": None,
        "count": 9,
        "byteStride": None,
    }
    doc = {
        "asset": {"version": "2.0"},
        "extensionsUsed": [EXT],
        "extensionsRequired": [EXT],
        "buffers": [
            {"byteLength": len(binary)},
            {
                "byteLength": 108 + 108 + 48,
                "extensions": {EXT: {"fallback": True}},
            },
        ],
        "bufferViews": buffer_views,
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 9,
                "type": "VEC3",
                "min": [0, 0, 0],
                "max": [1, 0, 1],
            },
            {"bufferView": 1, "componentType": 5126, "count": 9, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5123, "count": 24, "type": "SCALAR"},
            {"bufferView": 3, "componentType": 5126, "count": 9, "type": "VEC2"},
        ],
        "meshes": [
            {
                "primitives": [
                    {
                        "attributes": {
                            "POSITION": 0,
                            "NORMAL": 1,
                            "TEXCOORD_0": 3,
                        },
                        "indices": 2,
                    }
                ]
            }
        ],
        "nodes": [{"mesh": 0}],
        "scenes": [{"nodes": [0]}],
        "scene": 0,
    }
    return make_glb(doc, binary), expected_views


def build_filters() -> tuple[bytes, dict]:
    positions = np.array(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=np.float32
    )
    normals = np.array(
        [[0, 0, 1, 0], [0, 1, 0, 0], [1, 0, 0, 0], [0, 0, -1, 0]],
        dtype=np.float32,
    )
    quats = np.array(
        [[0, 0, 0, 1], [0.5, 0.5, 0.5, 0.5], [0.7071, 0, 0, 0.7071], [0, 0.7071, 0, 0.7071]],
        dtype=np.float32,
    )
    weights = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0], [7.0, 8.0]], dtype=np.float32)
    colors = np.array(
        [[1, 0, 0, 1], [0, 1, 0, 1], [0, 0, 1, 1], [1, 1, 1, 1]], dtype=np.float32
    )
    sequence = np.array([0, 1, 2, 3], dtype=np.uint32)
    triangles = np.array([0, 1, 2, 0, 1, 3], dtype=np.uint16)

    filtered = [
        ("NONE", meshopt.encode_gltf_buffer(positions, "ATTRIBUTES")),
        ("OCTAHEDRAL", meshopt.encode_gltf_buffer(meshopt.encode_filter_oct(normals, 8, 12), "ATTRIBUTES")),
        ("QUATERNION", meshopt.encode_gltf_buffer(meshopt.encode_filter_quat(quats, 8, 12), "ATTRIBUTES")),
        ("EXPONENTIAL", meshopt.encode_gltf_buffer(meshopt.encode_filter_exp(weights, 12, "SharedVector"), "ATTRIBUTES")),
        ("COLOR", meshopt.encode_gltf_buffer(meshopt.encode_filter_color(colors, 8, 12), "ATTRIBUTES")),
    ]
    targets = [
        ("ATTRIBUTES", 12, 4),
        ("ATTRIBUTES", 8, 4),
        ("ATTRIBUTES", 8, 4),
        ("ATTRIBUTES", 8, 4),
        ("ATTRIBUTES", 8, 4),
    ]
    specs = []
    for (filter_name, compressed), (mode, stride, count) in zip(filtered, targets):
        specs.append((filter_name, compressed, mode, stride, count))
    specs.append(("NONE", meshopt.encode_gltf_buffer(sequence, "INDICES"), "INDICES", 4, 4))
    specs.append(("NONE", meshopt.encode_gltf_buffer(triangles, "TRIANGLES"), "TRIANGLES", 2, 6))

    binary = bytearray()
    views = []
    expected = {}
    for index, (filter_name, compressed, mode, stride, count) in enumerate(specs):
        offset = len(binary)
        binary += compressed
        binary += b"\x00" * ((4 - len(binary) % 4) % 4)
        decoded = meshopt.decode_gltf_buffer(
            compressed, count, stride, mode, filter_name
        ).tobytes()
        assert len(decoded) == count * stride
        expected[str(index)] = {
            "decoded": base64.b64encode(decoded).decode("ascii"),
            "mode": mode,
            "filter": filter_name,
            "count": count,
            "byteStride": stride,
        }
        config = {
            "buffer": 0,
            "byteOffset": offset,
            "byteLength": len(compressed),
            "byteStride": stride,
            "count": count,
            "mode": mode,
        }
        if filter_name != "NONE":
            config["filter"] = filter_name
        view = {"buffer": 1, "byteOffset": 0, "byteLength": count * stride}
        if mode == "ATTRIBUTES":
            view["byteStride"] = stride
        view["extensions"] = {EXT: config}
        views.append(view)
    binary_bytes = bytes(binary)
    doc = {
        "asset": {"version": "2.0"},
        "extensionsUsed": [EXT],
        "extensionsRequired": [EXT],
        "buffers": [
            {"byteLength": len(binary_bytes)},
            {"byteLength": sum(count * stride for _, _, _, stride, count in specs)},
        ],
        "bufferViews": views,
    }
    return make_glb(doc, binary_bytes), expected


def build_external() -> tuple[bytes, bytes, dict]:
    positions = np.array(
        [[0, 0, 0], [1, 0, 0], [0, 1, 0]], dtype=np.float32
    )
    indices = np.array([0, 1, 2], dtype=np.uint16)
    comp_pos = meshopt.encode_gltf_buffer(positions, "ATTRIBUTES")
    comp_idx = meshopt.encode_gltf_buffer(indices, "TRIANGLES")
    binary = bytearray()
    offset_pos = 0
    binary += comp_pos
    binary += b"\x00" * ((4 - len(binary) % 4) % 4)
    offset_idx = len(binary)
    binary += comp_idx
    binary += b"\x00" * ((4 - len(binary) % 4) % 4)
    bin_bytes = bytes(binary)
    decoded_pos = meshopt.decode_gltf_buffer(comp_pos, 3, 12, "ATTRIBUTES", "NONE").tobytes()
    decoded_idx = meshopt.decode_gltf_buffer(comp_idx, 3, 2, "TRIANGLES", "NONE").tobytes()
    doc = {
        "asset": {"version": "2.0"},
        "extensionsUsed": [EXT],
        "extensionsRequired": [EXT],
        "buffers": [
            {"uri": "meshopt_external.bin", "byteLength": len(bin_bytes)},
            {"byteLength": 36 + 6},
        ],
        "bufferViews": [
            {
                "buffer": 1,
                "byteOffset": 0,
                "byteLength": 36,
                "byteStride": 12,
                "extensions": {
                    EXT: {
                        "buffer": 0,
                        "byteOffset": offset_pos,
                        "byteLength": len(comp_pos),
                        "byteStride": 12,
                        "count": 3,
                        "mode": "ATTRIBUTES",
                    }
                },
            },
            {
                "buffer": 1,
                "byteOffset": 36,
                "byteLength": 6,
                "extensions": {
                    EXT: {
                        "buffer": 0,
                        "byteOffset": offset_idx,
                        "byteLength": len(comp_idx),
                        "byteStride": 2,
                        "count": 3,
                        "mode": "TRIANGLES",
                    }
                },
            },
        ],
    }
    expected = {
        "0": {
            "decoded": base64.b64encode(decoded_pos).decode("ascii"),
            "mode": "ATTRIBUTES",
            "filter": "NONE",
            "count": 3,
            "byteStride": 12,
        },
        "1": {
            "decoded": base64.b64encode(decoded_idx).decode("ascii"),
            "mode": "TRIANGLES",
            "filter": "NONE",
            "count": 3,
            "byteStride": 2,
        },
    }
    json_bytes = json.dumps(doc, indent=1).encode("utf-8") + b"\n"
    return json_bytes, bin_bytes, expected


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    expected = {}
    basic_bytes, basic_expected = build_basic()
    (OUT / "meshopt_basic.glb").write_bytes(basic_bytes)
    expected["meshopt_basic.glb"] = basic_expected
    filters_bytes, filters_expected = build_filters()
    (OUT / "meshopt_filters.glb").write_bytes(filters_bytes)
    expected["meshopt_filters.glb"] = filters_expected
    gltf_json, gltf_bin, external_expected = build_external()
    (OUT / "meshopt_external.gltf").write_bytes(gltf_json)
    (OUT / "meshopt_external.bin").write_bytes(gltf_bin)
    expected["meshopt_external.gltf"] = external_expected
    (OUT / "expected.json").write_text(
        json.dumps(expected, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(f"wrote fixtures to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
