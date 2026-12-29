# SPDX-License-Identifier: GPL-3.0-or-later
"""Decompress EXT_meshopt_compression/KHR_meshopt_compression GLBs for Blender.

This script runs with the Python 3.12 venv from the meshtools runtime:

    python3 decompress_glb.py INPUT.glb|INPUT.gltf OUTPUT.glb

Only the glTF container is rewritten; the codec comes from the ``meshopt``
package (meshoptimizer). Every other JSON field (materials, skins, animations,
morph targets, extensions) is preserved as-is.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import struct
import sys
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any, Callable

_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path[:] = [
    entry
    for entry in sys.path
    if Path(entry or ".").resolve() != _SCRIPT_DIR
]

MESHOPT_EXTENSIONS = ("EXT_meshopt_compression", "KHR_meshopt_compression")
MODES = ("ATTRIBUTES", "TRIANGLES", "INDICES")
FILTERS = ("NONE", "OCTAHEDRAL", "QUATERNION", "EXPONENTIAL", "COLOR")
GLB_MAGIC = b"glTF"
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942
MAX_VIEW_BYTES = 2 * 1024 * 1024 * 1024

DecodeFn = Callable[[bytes, int, int, str, str], bytes]


class MeshoptDecodeError(RuntimeError):
    pass


def _align4(value: int) -> int:
    return (value + 3) & ~3


def _as_int(value: Any, label: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise MeshoptDecodeError(f"{label} must be an integer >= {minimum}")
    return value


def read_glb(path: Path) -> tuple[dict[str, Any], bytes | None]:
    data = Path(path).read_bytes()
    if len(data) < 20 or data[:4] != GLB_MAGIC:
        raise MeshoptDecodeError("not a binary GLB file")
    version, total = struct.unpack_from("<II", data, 4)
    if version != 2:
        raise MeshoptDecodeError(f"unsupported GLB version: {version}")
    if total != len(data):
        raise MeshoptDecodeError(f"invalid GLB length: header={total} file={len(data)}")
    offset = 12
    doc: dict[str, Any] | None = None
    binary: bytes | None = None
    while offset + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        if offset + chunk_len > len(data):
            raise MeshoptDecodeError("truncated GLB chunk")
        chunk = data[offset:offset + chunk_len]
        offset += chunk_len
        if chunk_type == CHUNK_JSON:
            if doc is not None:
                raise MeshoptDecodeError("multiple GLB JSON chunks")
            try:
                parsed = json.loads(chunk.decode("utf-8").rstrip("\x00 "))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise MeshoptDecodeError(f"invalid GLB JSON chunk: {exc}") from exc
            if not isinstance(parsed, dict):
                raise MeshoptDecodeError("GLB JSON chunk is not an object")
            doc = parsed
        elif chunk_type == CHUNK_BIN and binary is None:
            binary = chunk
    if doc is None:
        raise MeshoptDecodeError("GLB has no JSON chunk")
    return doc, binary


def read_gltf(path: Path) -> dict[str, Any]:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MeshoptDecodeError(f"invalid glTF JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise MeshoptDecodeError("glTF document is not an object")
    return doc


def _decode_data_uri(uri: str) -> bytes:
    header, separator, payload = uri.partition(",")
    if not separator:
        raise MeshoptDecodeError("invalid data URI buffer")
    if ";base64" in header.lower():
        try:
            return base64.b64decode(payload, validate=True)
        except Exception as exc:
            raise MeshoptDecodeError(f"invalid base64 buffer data URI: {exc}") from exc
    return urllib.parse.unquote_to_bytes(payload)


def load_buffers(path: Path, doc: dict[str, Any], binary: bytes | None) -> list[bytes | None]:
    base_dir = Path(path).resolve().parent
    buffers: list[bytes | None] = []
    for index, buffer in enumerate(doc.get("buffers") or []):
        if not isinstance(buffer, dict):
            raise MeshoptDecodeError(f"buffers[{index}] is not an object")
        declared = buffer.get("byteLength")
        uri = buffer.get("uri")
        data: bytes | None
        if uri is None:
            data = binary if index == 0 and binary is not None else None
        elif not isinstance(uri, str):
            raise MeshoptDecodeError(f"buffers[{index}].uri is not a string")
        elif uri.startswith("data:"):
            data = _decode_data_uri(uri)
        else:
            target = (base_dir / urllib.parse.unquote(uri)).resolve()
            try:
                data = target.read_bytes()
            except OSError:
                data = None
        if data is not None and declared is not None:
            declared = _as_int(declared, f"buffers[{index}].byteLength", minimum=1)
            if len(data) < declared:
                raise MeshoptDecodeError(
                    f"buffers[{index}] is truncated: {len(data)} < {declared} bytes"
                )
            data = data[:declared]
        buffers.append(data)
    return buffers


def _buffer_slice(
    buffers: list[bytes | None],
    index: int,
    offset: int,
    length: int,
    label: str,
) -> bytes:
    if index < 0 or index >= len(buffers):
        raise MeshoptDecodeError(f"{label} references missing buffer {index}")
    source = buffers[index]
    if source is None:
        raise MeshoptDecodeError(f"{label} references buffer {index} without data")
    if offset < 0 or length < 0 or offset + length > len(source):
        raise MeshoptDecodeError(
            f"{label} range [{offset}, {offset + length}) exceeds buffer {index} ({len(source)} bytes)"
        )
    return source[offset:offset + length]


def _meshopt_extension(view: dict[str, Any], label: str) -> tuple[str, dict[str, Any]] | None:
    extensions = view.get("extensions")
    if not isinstance(extensions, dict):
        return None
    found = [(name, extensions[name]) for name in MESHOPT_EXTENSIONS if name in extensions]
    if not found:
        return None
    if len(found) > 1:
        raise MeshoptDecodeError(f"{label} uses multiple meshopt extensions")
    name, config = found[0]
    if not isinstance(config, dict):
        raise MeshoptDecodeError(f"{label}.{name} is not an object")
    return name, config


def _validate_layout(label: str, view: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    buffer_index = _as_int(config.get("buffer"), f"{label}.buffer")
    byte_offset = _as_int(config.get("byteOffset", 0), f"{label}.byteOffset")
    compressed_length = _as_int(config.get("byteLength"), f"{label}.byteLength", minimum=1)
    count = _as_int(config.get("count"), f"{label}.count", minimum=1)
    stride = _as_int(config.get("byteStride"), f"{label}.byteStride", minimum=1)
    mode = config.get("mode")
    if mode not in MODES:
        raise MeshoptDecodeError(f"{label}.mode must be one of {', '.join(MODES)}")
    filter_name = config.get("filter", "NONE")
    if filter_name not in FILTERS:
        raise MeshoptDecodeError(f"{label}.filter must be one of {', '.join(FILTERS)}")
    decoded_length = _as_int(view.get("byteLength"), f"{label} bufferView.byteLength", minimum=1)
    if count * stride != decoded_length:
        raise MeshoptDecodeError(
            f"{label}: count ({count}) * byteStride ({stride}) != bufferView.byteLength ({decoded_length})"
        )
    parent_stride = view.get("byteStride")
    if parent_stride is not None and parent_stride != stride:
        raise MeshoptDecodeError(
            f"{label}: bufferView.byteStride ({parent_stride}) != extension byteStride ({stride})"
        )
    if decoded_length > MAX_VIEW_BYTES:
        raise MeshoptDecodeError(f"{label}: decoded bufferView is too large ({decoded_length} bytes)")
    if mode == "ATTRIBUTES":
        if stride < 4 or stride > 256 or stride % 4:
            raise MeshoptDecodeError(f"{label}: ATTRIBUTES byteStride must be 4..256 and divisible by 4")
        if filter_name in ("OCTAHEDRAL", "COLOR") and stride not in (4, 8):
            raise MeshoptDecodeError(f"{label}: {filter_name} filter requires byteStride 4 or 8")
        if filter_name == "QUATERNION" and stride != 8:
            raise MeshoptDecodeError(f"{label}: QUATERNION filter requires byteStride 8")
        if filter_name == "EXPONENTIAL" and stride % 4:
            raise MeshoptDecodeError(f"{label}: EXPONENTIAL filter requires byteStride divisible by 4")
    else:
        if filter_name != "NONE":
            raise MeshoptDecodeError(f"{label}: filters are only valid in ATTRIBUTES mode")
        if stride not in (2, 4):
            raise MeshoptDecodeError(f"{label}: index byteStride must be 2 or 4")
        if mode == "TRIANGLES" and count % 3:
            raise MeshoptDecodeError(f"{label}: TRIANGLES count must be divisible by 3")
    return {
        "buffer": buffer_index,
        "byteOffset": byte_offset,
        "byteLength": compressed_length,
        "count": count,
        "byteStride": stride,
        "mode": mode,
        "filter": filter_name,
    }


def meshopt_views(doc: dict[str, Any]) -> list[int]:
    found: list[int] = []
    for index, view in enumerate(doc.get("bufferViews") or []):
        if isinstance(view, dict) and _meshopt_extension(view, f"bufferViews[{index}]"):
            found.append(index)
    return found


def _remove_meshopt_from_list(doc: dict[str, Any], key: str) -> None:
    items = doc.get(key)
    if not isinstance(items, list):
        return
    filtered = [item for item in items if item not in MESHOPT_EXTENSIONS]
    if filtered:
        doc[key] = filtered
    else:
        doc.pop(key, None)


def _default_decode(data: bytes, count: int, size: int, mode: str, filter_name: str) -> bytes:
    import meshopt

    rows = meshopt.decode_gltf_buffer(bytes(data), count, size, mode, filter_name)
    return rows.tobytes()


def decompress_document(
    doc: dict[str, Any],
    buffers: list[bytes | None],
    decode_fn: DecodeFn | None = None,
) -> tuple[dict[str, Any], bytes, int]:
    decode = decode_fn or _default_decode
    views = doc.get("bufferViews")
    if views is None:
        views = []
    if not isinstance(views, list):
        raise MeshoptDecodeError("bufferViews is not a list")
    output = bytearray()
    decoded_count = 0
    for index, view in enumerate(views):
        if not isinstance(view, dict):
            raise MeshoptDecodeError(f"bufferViews[{index}] is not an object")
        label = f"bufferViews[{index}]"
        compression = _meshopt_extension(view, label)
        if compression is not None:
            name, config = compression
            layout = _validate_layout(f"{label}.{name}", view, config)
            compressed = _buffer_slice(
                buffers,
                layout["buffer"],
                layout["byteOffset"],
                layout["byteLength"],
                f"{label}.{name}",
            )
            try:
                payload = decode(
                    compressed,
                    layout["count"],
                    layout["byteStride"],
                    layout["mode"],
                    layout["filter"],
                )
            except Exception as exc:
                raise MeshoptDecodeError(f"{label}: meshopt decode failed: {exc}") from exc
            if not isinstance(payload, (bytes, bytearray, memoryview)):
                payload = bytes(payload)
            payload = bytes(payload)
            expected = layout["count"] * layout["byteStride"]
            if len(payload) != expected:
                raise MeshoptDecodeError(
                    f"{label}: decoded {len(payload)} bytes, expected {expected}"
                )
            extensions = view.get("extensions")
            if isinstance(extensions, dict):
                for ext_name in MESHOPT_EXTENSIONS:
                    extensions.pop(ext_name, None)
                if not extensions:
                    view.pop("extensions", None)
            decoded_count += 1
            buffer_index = layout["buffer"]
            byte_offset = layout["byteOffset"]
            byte_length = layout["byteLength"]
        else:
            buffer_index = _as_int(view.get("buffer"), f"{label}.buffer")
            byte_offset = _as_int(view.get("byteOffset", 0), f"{label}.byteOffset")
            byte_length = _as_int(view.get("byteLength"), f"{label}.byteLength")
            payload = _buffer_slice(buffers, buffer_index, byte_offset, byte_length, label)
        start = _align4(len(output))
        if start > len(output):
            output.extend(b"\x00" * (start - len(output)))
        view["buffer"] = 0
        view["byteOffset"] = start
        view["byteLength"] = len(payload)
        output.extend(payload)

    binary = bytes(output)
    if binary:
        new_buffer: dict[str, Any] = {"byteLength": len(binary)}
        existing = doc.get("buffers")
        if isinstance(existing, list) and existing and isinstance(existing[0], dict):
            name = existing[0].get("name")
            if isinstance(name, str) and name:
                new_buffer["name"] = name
        doc["buffers"] = [new_buffer]
    else:
        doc.pop("buffers", None)
    if views:
        doc["bufferViews"] = views
    else:
        doc.pop("bufferViews", None)
    _remove_meshopt_from_list(doc, "extensionsUsed")
    _remove_meshopt_from_list(doc, "extensionsRequired")
    return doc, binary, decoded_count


def write_glb(path: Path, doc: dict[str, Any], binary: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    json_bytes = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_bytes += b" " * (_align4(len(json_bytes)) - len(json_bytes))
    bin_bytes = binary + b"\x00" * (_align4(len(binary)) - len(binary))
    chunks = [
        struct.pack("<II", len(json_bytes), CHUNK_JSON) + json_bytes,
    ]
    if bin_bytes:
        chunks.append(struct.pack("<II", len(bin_bytes), CHUNK_BIN) + bin_bytes)
    body = b"".join(chunks)
    total = 12 + len(body)
    glb = GLB_MAGIC + struct.pack("<II", 2, total) + body
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(glb)
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def decompress_file(input_path: Path, output_path: Path, decode_fn: DecodeFn | None = None) -> int:
    input_path = Path(input_path)
    output_path = Path(output_path)
    suffix = input_path.suffix.lower()
    if suffix == ".glb":
        doc, binary = read_glb(input_path)
    elif suffix == ".gltf":
        doc = read_gltf(input_path)
        binary = None
    else:
        raise MeshoptDecodeError(f"unsupported input format: {suffix or '(none)'}")
    buffers = load_buffers(input_path, doc, binary)
    new_doc, new_binary, count = decompress_document(doc, buffers, decode_fn)
    write_glb(output_path, new_doc, new_binary)
    return count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="decompress_glb", description=__doc__)
    parser.add_argument("input", help="input GLB or glTF")
    parser.add_argument("output", help="output GLB")
    args = parser.parse_args(argv)
    try:
        count = decompress_file(Path(args.input), Path(args.output))
    except MeshoptDecodeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"decompressed {count} bufferView(s) -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
