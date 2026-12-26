"""Stdlib validation for PNGs and GLB-embedded PNG textures produced by the runtime."""

from __future__ import annotations

import json
import os
import struct
import sys
import zipfile
import zlib

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PngError(ValueError):
    pass


def validate_png_bytes(data: bytes, label: str = "png", *, allow_padding: bool = False) -> tuple[int, int]:
    if not data.startswith(PNG_SIGNATURE):
        raise PngError(f"{label}: invalid PNG signature")
    pos = len(PNG_SIGNATURE)
    width = height = 0
    saw_ihdr = saw_idat = saw_iend = False
    idat_parts: list[bytes] = []
    while pos < len(data):
        if pos + 8 > len(data):
            raise PngError(f"{label}: truncated PNG chunk header")
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        end = pos + 8 + length
        if end + 4 > len(data):
            raise PngError(f"{label}: truncated PNG chunk {ctype!r}")
        payload = data[pos + 8 : end]
        expected_crc = struct.unpack(">I", data[end : end + 4])[0]
        actual_crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
        if expected_crc != actual_crc:
            raise PngError(f"{label}: bad CRC in chunk {ctype!r}")
        if ctype == b"IHDR":
            if saw_ihdr or length != 13:
                raise PngError(f"{label}: invalid IHDR")
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(
                ">IIBBBBB", payload
            )
            if not width or not height or bit_depth != 8 or color_type != 6:
                raise PngError(f"{label}: unsupported PNG format")
            if comp != 0 or filt != 0 or interlace != 0:
                raise PngError(f"{label}: unsupported PNG encoding")
            saw_ihdr = True
        elif ctype == b"IDAT":
            saw_idat = True
            idat_parts.append(payload)
        elif ctype == b"IEND":
            if length != 0:
                raise PngError(f"{label}: invalid IEND")
            if pos + 12 != len(data):
                trailing = data[pos + 12 :]
                if not (allow_padding and len(trailing) < 4 and not any(trailing)):
                    raise PngError(f"{label}: trailing bytes after IEND")
            saw_iend = True
            break
        pos = end + 4
    if not (saw_ihdr and saw_idat and saw_iend):
        raise PngError(f"{label}: missing PNG chunk")
    try:
        raw = zlib.decompress(b"".join(idat_parts))
    except zlib.error as exc:
        raise PngError(f"{label}: invalid IDAT zlib stream: {exc}") from exc
    expected = height * (1 + width * 4)
    if len(raw) != expected:
        raise PngError(f"{label}: decoded size {len(raw)} != {expected}")
    if any(raw[y * (1 + width * 4)] != 0 for y in range(height)):
        raise PngError(f"{label}: unexpected PNG filter")
    return width, height


def glb_chunks(data: bytes) -> tuple[dict, bytes]:
    if len(data) < 12:
        raise ValueError("truncated GLB")
    magic, version, total = struct.unpack("<4sII", data[:12])
    if magic != b"glTF" or version != 2 or total != len(data):
        raise ValueError("invalid GLB header")
    doc = None
    bin_data = b""
    pos = 12
    while pos + 8 <= len(data):
        length, ctype = struct.unpack("<I4s", data[pos : pos + 8])
        payload = data[pos + 8 : pos + 8 + length]
        if len(payload) != length:
            raise ValueError("truncated GLB chunk")
        if ctype == b"JSON":
            doc = json.loads(payload.decode("utf-8"))
        elif ctype == b"BIN\x00":
            bin_data = payload
        pos += 8 + length + ((4 - length % 4) % 4)
    if doc is None:
        raise ValueError("GLB missing JSON chunk")
    return doc, bin_data


def validate_glb_images(path: str) -> int:
    with open(path, "rb") as handle:
        doc, bin_data = glb_chunks(handle.read())
    count = 0
    for index, image in enumerate(doc.get("images") or []):
        view_index = image.get("bufferView")
        if view_index is None:
            continue
        view = (doc.get("bufferViews") or [])[view_index]
        offset = int(view.get("byteOffset") or 0)
        length = int(view.get("byteLength") or 0)
        payload = bin_data[offset : offset + length]
        if len(payload) != length:
            raise PngError(f"{path}: image {index} bufferView out of range")
        if payload.startswith(PNG_SIGNATURE):
            validate_png_bytes(payload, f"{path}#image{index}", allow_padding=True)
            count += 1
    return count


def validate_smoke_dir(directory: str) -> dict[str, int]:
    counts = {"png": 0, "zip_png": 0, "glb_png": 0}
    for name in sorted(os.listdir(directory)):
        path = os.path.join(directory, name)
        if not os.path.isfile(path):
            continue
        lower = name.lower()
        if lower.endswith(".png"):
            validate_png_bytes(open(path, "rb").read(), name)
            counts["png"] += 1
        elif lower.endswith(".zip"):
            with zipfile.ZipFile(path) as archive:
                for entry in archive.namelist():
                    if entry.lower().endswith(".png"):
                        validate_png_bytes(archive.read(entry), f"{name}:{entry}")
                        counts["zip_png"] += 1
        elif lower.endswith(".glb"):
            counts["glb_png"] += validate_glb_images(path)
    if counts["png"] == 0:
        raise PngError(f"{directory}: smoke produced no PNG files")
    return counts


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: pngcheck.py <smoke-dir|file>", file=sys.stderr)
        return 2
    target = argv[1]
    try:
        if os.path.isdir(target):
            print(json.dumps(validate_smoke_dir(target)))
        elif target.lower().endswith(".glb"):
            print(json.dumps({"glb_png": validate_glb_images(target)}))
        else:
            with open(target, "rb") as handle:
                width, height = validate_png_bytes(handle.read(), os.path.basename(target))
            print(json.dumps({"width": width, "height": height}))
    except Exception as exc:
        print(f"pngcheck: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
