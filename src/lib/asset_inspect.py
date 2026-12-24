"""Content-based asset inspection for AIGameTools.

The helpers in this module inspect the actual bytes of an asset instead of
trusting file extensions, MIME types, job metadata or client-provided tags.
The returned capabilities drive backend validation before a job is created or
queued.
"""

from __future__ import annotations

import json
import os
import struct
from typing import Any


MEDIA_KINDS = ("image", "audio", "model", "json", "file")
CAPABILITIES = ("image", "audio", "model", "rigged", "animated", "json")

_MODEL_EXTS = {".glb", ".gltf", ".obj", ".ply", ".fbx"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".avif", ".tif", ".tiff"}
_AUDIO_EXTS = {".wav", ".wav32", ".mp3", ".flac", ".ogg", ".opus", ".aac", ".m4a"}
_GLB_JSON_CHUNK_LIMIT = 64 * 1024 * 1024
_JSON_FILE_LIMIT = 64 * 1024 * 1024
_TEXT_SCAN_LIMIT = 32 * 1024 * 1024
_TEXT_SCAN_LINES = 250_000
_FBX_BINARY_MAGIC = b"Kaydara FBX Binary  \x00\x1a\x00"
_FBX_MAX_NODES = 500_000


class AssetInspectError(Exception):
    """Raised internally when an asset cannot be parsed."""


def _result(
    *,
    kind: str,
    format_name: str,
    valid: bool,
    capabilities: list[str] | None = None,
    error: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    caps = [cap for cap in (capabilities or []) if cap in CAPABILITIES]
    return {
        "valid": bool(valid),
        "kind": kind,
        "format": format_name,
        "capabilities": caps,
        "error": error,
        "details": details or {},
    }


def _extension(name: str) -> str:
    return os.path.splitext(name)[1].lower()


def _read_head(path: str, size: int) -> bytes:
    with open(path, "rb") as handle:
        return handle.read(size)


def _image_format(head: bytes) -> str | None:
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"BM"):
        return "bmp"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"avif", b"avis", b"mif1", b"msf1"):
            return "avif"
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    return None


def _audio_format(head: bytes) -> str | None:
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"fLaC"):
        return "flac"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"ID3"):
        return "mp3"
    if len(head) >= 2 and head[0] == 0xFF:
        b1 = head[1]
        if b1 in (0xFB, 0xFA, 0xF3, 0xF2):
            return "mp3"
        if b1 in (0xF1, 0xF9):
            return "aac"
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"M4A ", b"M4B ", b"mp42", b"isom", b"iso2", b"mp41"):
            return "m4a"
    return None


def _inspect_image(path: str, ext: str, size: int) -> dict[str, Any]:
    if size <= 0:
        return _result(
            kind="image",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error="image file is empty",
        )
    try:
        head = _read_head(path, 64)
    except OSError as exc:
        return _result(
            kind="image",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error=f"could not read image: {exc}",
        )
    fmt = _image_format(head)
    if not fmt:
        return _result(
            kind="image",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error="invalid image signature",
        )
    return _result(
        kind="image",
        format_name=fmt,
        valid=True,
        capabilities=["image"],
        details={"size": size},
    )


def _inspect_audio(path: str, ext: str, size: int) -> dict[str, Any]:
    if size <= 0:
        return _result(
            kind="audio",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error="audio file is empty",
        )
    try:
        head = _read_head(path, 64)
    except OSError as exc:
        return _result(
            kind="audio",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error=f"could not read audio: {exc}",
        )
    fmt = _audio_format(head)
    if not fmt:
        return _result(
            kind="audio",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error="invalid audio signature",
        )
    return _result(
        kind="audio",
        format_name=fmt,
        valid=True,
        capabilities=["audio"],
        details={"size": size},
    )


def _inspect_json_file(path: str, size: int) -> dict[str, Any]:
    if size > _JSON_FILE_LIMIT:
        return _result(
            kind="json",
            format_name="json",
            valid=False,
            error="JSON file is too large",
        )
    try:
        with open(path, encoding="utf-8") as handle:
            json.load(handle)
    except Exception as exc:
        return _result(
            kind="json",
            format_name="json",
            valid=False,
            error=f"invalid JSON: {exc}",
        )
    return _result(
        kind="json",
        format_name="json",
        valid=True,
        capabilities=["json"],
        details={"size": size},
    )


def _inspect_gltf_document(doc: Any, *, format_name: str, size: int) -> dict[str, Any]:
    if not isinstance(doc, dict):
        return _result(
            kind="model",
            format_name=format_name,
            valid=False,
            error="glTF root is not an object",
        )
    asset = doc.get("asset")
    version = str(asset.get("version") or "") if isinstance(asset, dict) else ""
    if not version.startswith("2"):
        return _result(
            kind="model",
            format_name=format_name,
            valid=False,
            error="glTF asset.version must be 2.x",
        )

    meshes = doc.get("meshes")
    mesh_count = 0
    primitive_count = 0
    if isinstance(meshes, list):
        for mesh in meshes:
            if not isinstance(mesh, dict):
                continue
            primitives = mesh.get("primitives")
            if isinstance(primitives, list) and primitives:
                mesh_count += 1
                primitive_count += sum(1 for item in primitives if isinstance(item, dict))

    nodes = doc.get("nodes")
    node_count = len(nodes) if isinstance(nodes, list) else 0
    node_skins = 0
    if isinstance(nodes, list):
        for node in nodes:
            if isinstance(node, dict) and isinstance(node.get("skin"), int):
                node_skins += 1

    skins = doc.get("skins")
    skin_count = 0
    joint_count = 0
    max_joint_index = node_count - 1 if node_count else 0
    if isinstance(skins, list):
        for skin in skins:
            if not isinstance(skin, dict):
                continue
            joints = skin.get("joints")
            if not isinstance(joints, list) or not joints:
                continue
            valid_joints = [
                item
                for item in joints
                if isinstance(item, int) and not isinstance(item, bool) and 0 <= item <= max_joint_index
            ]
            if not valid_joints:
                continue
            skin_count += 1
            joint_count += len(valid_joints)

    animations = doc.get("animations")
    animation_count = 0
    channel_count = 0
    if isinstance(animations, list):
        for animation in animations:
            if not isinstance(animation, dict):
                continue
            channels = animation.get("channels")
            samplers = animation.get("samplers")
            if (
                isinstance(channels, list)
                and channels
                and isinstance(samplers, list)
                and samplers
            ):
                animation_count += 1
                channel_count += len(channels)

    if mesh_count == 0:
        return _result(
            kind="model",
            format_name=format_name,
            valid=False,
            error="model has no mesh geometry",
            details={
                "nodes": node_count,
                "skins": skin_count,
                "animations": animation_count,
                "size": size,
            },
        )

    rigged = skin_count > 0 and (node_skins > 0 or joint_count > 0)
    animated = animation_count > 0 and channel_count > 0
    capabilities = ["model"]
    if rigged:
        capabilities.append("rigged")
    if animated:
        capabilities.append("animated")
    return _result(
        kind="model",
        format_name=format_name,
        valid=True,
        capabilities=capabilities,
        details={
            "meshes": mesh_count,
            "primitives": primitive_count,
            "nodes": node_count,
            "skins": skin_count,
            "joints": joint_count,
            "animations": animation_count,
            "channels": channel_count,
            "size": size,
        },
    )


def _inspect_glb(path: str, size: int) -> dict[str, Any]:
    try:
        with open(path, "rb") as handle:
            header = handle.read(12)
            if len(header) < 12 or header[:4] != b"glTF":
                return _result(
                    kind="model",
                    format_name="glb",
                    valid=False,
                    error="invalid GLB magic",
                )
            version, declared_length = struct.unpack_from("<II", header, 4)
            if version != 2:
                return _result(
                    kind="model",
                    format_name="glb",
                    valid=False,
                    error=f"unsupported GLB version: {version}",
                )
            if declared_length < 12 or declared_length > size:
                return _result(
                    kind="model",
                    format_name="glb",
                    valid=False,
                    error="invalid GLB length",
                )
            chunk_header = handle.read(8)
            if len(chunk_header) < 8:
                return _result(
                    kind="model",
                    format_name="glb",
                    valid=False,
                    error="missing GLB JSON chunk",
                )
            chunk_length, chunk_type = struct.unpack("<I4s", chunk_header)
            if chunk_type != b"JSON":
                return _result(
                    kind="model",
                    format_name="glb",
                    valid=False,
                    error="first GLB chunk is not JSON",
                )
            if chunk_length <= 0 or chunk_length > _GLB_JSON_CHUNK_LIMIT:
                return _result(
                    kind="model",
                    format_name="glb",
                    valid=False,
                    error="invalid GLB JSON chunk length",
                )
            raw = handle.read(chunk_length)
            if len(raw) < chunk_length:
                return _result(
                    kind="model",
                    format_name="glb",
                    valid=False,
                    error="truncated GLB JSON chunk",
                )
        doc = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        return _result(
            kind="model",
            format_name="glb",
            valid=False,
            error=f"could not parse GLB: {exc}",
        )
    return _inspect_gltf_document(doc, format_name="glb", size=size)


def _inspect_gltf(path: str, size: int) -> dict[str, Any]:
    if size > _JSON_FILE_LIMIT:
        return _result(
            kind="model",
            format_name="gltf",
            valid=False,
            error="glTF file is too large",
        )
    try:
        with open(path, encoding="utf-8") as handle:
            doc = json.load(handle)
    except Exception as exc:
        return _result(
            kind="model",
            format_name="gltf",
            valid=False,
            error=f"could not parse glTF: {exc}",
        )
    return _inspect_gltf_document(doc, format_name="gltf", size=size)


def _inspect_obj(path: str, size: int) -> dict[str, Any]:
    vertices = 0
    faces = 0
    read_bytes = 0
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            for index, raw in enumerate(handle):
                if index >= _TEXT_SCAN_LINES:
                    break
                read_bytes += len(raw)
                if read_bytes > _TEXT_SCAN_LIMIT:
                    break
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith("v "):
                    vertices += 1
                elif line.startswith("f "):
                    faces += 1
                if vertices > 0 and faces > 0:
                    break
    except OSError as exc:
        return _result(
            kind="model",
            format_name="obj",
            valid=False,
            error=f"could not read OBJ: {exc}",
        )
    if vertices <= 0 or faces <= 0:
        return _result(
            kind="model",
            format_name="obj",
            valid=False,
            error="OBJ has no mesh geometry",
            details={"vertices": vertices, "faces": faces, "size": size},
        )
    return _result(
        kind="model",
        format_name="obj",
        valid=True,
        capabilities=["model"],
        details={"vertices": vertices, "faces": faces, "size": size},
    )


def _inspect_ply(path: str, size: int) -> dict[str, Any]:
    vertices = 0
    faces = 0
    encoding = ""
    found_header = False
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            for index, raw in enumerate(handle):
                if index > 512:
                    break
                line = raw.strip()
                if index == 0 and line != "ply":
                    return _result(
                        kind="model",
                        format_name="ply",
                        valid=False,
                        error="invalid PLY header",
                    )
                if line.startswith("format "):
                    parts = line.split()
                    if len(parts) >= 2:
                        encoding = parts[1]
                elif line.startswith("element vertex "):
                    try:
                        vertices = int(line.split()[2])
                    except (ValueError, IndexError):
                        vertices = 0
                elif line.startswith("element face "):
                    try:
                        faces = int(line.split()[2])
                    except (ValueError, IndexError):
                        faces = 0
                elif line == "end_header":
                    found_header = True
                    break
    except OSError as exc:
        return _result(
            kind="model",
            format_name="ply",
            valid=False,
            error=f"could not read PLY: {exc}",
        )
    if not found_header or encoding not in ("ascii", "binary_little_endian", "binary_big_endian"):
        return _result(
            kind="model",
            format_name="ply",
            valid=False,
            error="invalid PLY header",
        )
    if vertices <= 0 or faces <= 0:
        return _result(
            kind="model",
            format_name="ply",
            valid=False,
            error="PLY has no mesh geometry",
            details={"vertices": vertices, "faces": faces, "size": size},
        )
    return _result(
        kind="model",
        format_name="ply",
        valid=True,
        capabilities=["model"],
        details={"vertices": vertices, "faces": faces, "size": size, "encoding": encoding},
    )


def _fbx_ascii_inspect(text: str, size: int) -> dict[str, Any]:
    if "FBXHeaderExtension" not in text and not text.lstrip().startswith("; FBX"):
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error="invalid ASCII FBX header",
        )
    lower = text.lower()
    has_geometry = "geometry:" in lower and (
        "vertices:" in lower or "polygonvertexindex:" in lower
    )
    has_limb = "limbnode" in lower
    has_skin = ("deformer:" in lower and "skin" in lower) or "cluster" in lower
    has_curve = "animationcurve" in lower or "animationstack" in lower
    if not has_geometry and "geometry:" not in lower:
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error="FBX has no mesh geometry",
            details={"size": size},
        )
    capabilities = ["model"]
    rigged = has_geometry and has_limb and has_skin
    animated = has_geometry and has_curve
    if rigged:
        capabilities.append("rigged")
    if animated:
        capabilities.append("animated")
    return _result(
        kind="model",
        format_name="fbx",
        valid=True,
        capabilities=capabilities,
        details={
            "size": size,
            "encoding": "ascii",
            "rigged": rigged,
            "animated": animated,
        },
    )


def _fbx_read_property(handle: Any, prop_type: bytes) -> tuple[Any, int]:
    if prop_type == b"Y":
        return struct.unpack("<h", handle.read(2))[0], 2
    if prop_type == b"C":
        return bool(handle.read(1)[0]), 1
    if prop_type == b"I":
        return struct.unpack("<i", handle.read(4))[0], 4
    if prop_type == b"F":
        return struct.unpack("<f", handle.read(4))[0], 4
    if prop_type == b"D":
        return struct.unpack("<d", handle.read(8))[0], 8
    if prop_type == b"L":
        return struct.unpack("<q", handle.read(8))[0], 8
    if prop_type in (b"f", b"d", b"l", b"i", b"b"):
        array_length, encoding, compressed_length = struct.unpack("<III", handle.read(12))
        handle.seek(compressed_length, os.SEEK_CUR)
        return None, 12 + compressed_length
    if prop_type in (b"S", b"R"):
        length_raw = handle.read(4)
        if len(length_raw) < 4:
            raise AssetInspectError("truncated FBX string property")
        length = struct.unpack("<I", length_raw)[0]
        raw = handle.read(length)
        if len(raw) < length:
            raise AssetInspectError("truncated FBX string property")
        value = None
        if prop_type == b"S" and length <= 4096:
            try:
                value = raw.decode("utf-8")
            except Exception:
                value = None
        return value, 4 + length
    raise AssetInspectError(f"unknown FBX property type: {prop_type!r}")


def _inspect_fbx_binary(path: str, size: int) -> dict[str, Any]:
    node_names: set[str] = set()
    node_props: dict[str, list[str]] = {}
    visited = 0
    try:
        with open(path, "rb") as handle:
            magic = handle.read(len(_FBX_BINARY_MAGIC))
            if magic != _FBX_BINARY_MAGIC:
                return _result(
                    kind="model",
                    format_name="fbx",
                    valid=False,
                    error="invalid binary FBX header",
                )
            version_raw = handle.read(4)
            if len(version_raw) < 4:
                return _result(
                    kind="model",
                    format_name="fbx",
                    valid=False,
                    error="truncated binary FBX header",
                )
            version = struct.unpack("<I", version_raw)[0]
            wide = version >= 7500
            header_size = 13 if not wide else 25

            def read_nodes(end_offset: int | None, depth: int) -> None:
                nonlocal visited
                while True:
                    if end_offset is not None:
                        position = handle.tell()
                        if position >= end_offset:
                            return
                    raw_header = handle.read(header_size)
                    if len(raw_header) < header_size:
                        return
                    if wide:
                        end, num_props, prop_len = struct.unpack("<QQQ", raw_header[:24])
                        name_len = raw_header[24]
                    else:
                        end, num_props, prop_len = struct.unpack("<III", raw_header[:12])
                        name_len = raw_header[12]
                    if end == 0:
                        return
                    if name_len == 0 or name_len > 255:
                        raise AssetInspectError("invalid FBX node name length")
                    name_raw = handle.read(name_len)
                    if len(name_raw) < name_len:
                        raise AssetInspectError("truncated FBX node name")
                    name = name_raw.decode("utf-8", errors="replace").strip("\x00")
                    if not name:
                        raise AssetInspectError("empty FBX node name")
                    prop_start = handle.tell()
                    if end <= prop_start or end > size or end < prop_start + prop_len:
                        raise AssetInspectError("invalid FBX node offset")
                    strings: list[str] = []
                    prop_end = prop_start + prop_len
                    for _ in range(int(num_props)):
                        if handle.tell() >= prop_end:
                            break
                        type_raw = handle.read(1)
                        if len(type_raw) < 1:
                            raise AssetInspectError("truncated FBX property")
                        value, _length = _fbx_read_property(handle, type_raw)
                        if isinstance(value, str) and len(strings) < 8:
                            strings.append(value)
                    if handle.tell() != prop_end:
                        handle.seek(prop_end)
                    node_names.add(name)
                    if strings:
                        node_props.setdefault(name, []).extend(strings)
                    visited += 1
                    if visited > _FBX_MAX_NODES:
                        raise AssetInspectError("too many FBX nodes")
                    if handle.tell() < end:
                        if depth >= 128:
                            raise AssetInspectError("FBX node tree is too deep")
                        read_nodes(end, depth + 1)
                    if handle.tell() > end:
                        raise AssetInspectError("invalid FBX child offsets")
                    handle.seek(end)

            read_nodes(None, 0)
    except AssetInspectError as exc:
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error=str(exc),
            details={"size": size},
        )
    except Exception as exc:
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error=f"could not parse binary FBX: {exc}",
            details={"size": size},
        )

    has_vertices = "Vertices" in node_names or "PolygonVertexIndex" in node_names
    geometry_types = [prop for prop in node_props.get("Geometry", []) if prop]
    has_geometry = has_vertices or any(
        prop in ("Mesh", "Subdiv", "Patch") for prop in geometry_types
    )
    if not has_geometry:
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error="FBX has no mesh geometry",
            details={"size": size, "encoding": "binary"},
        )

    model_types = set(node_props.get("Model", []))
    has_limb = "LimbNode" in model_types or "LimbNode" in node_names
    deformer_types = set(node_props.get("Deformer", []))
    has_skin = (
        "Skin" in deformer_types
        or "Cluster" in node_names
        or "Cluster" in deformer_types
        or "Armature" in model_types
    )
    node_lower = {name.lower() for name in node_names}
    has_animation = bool(
        {"AnimationStack", "AnimationCurve", "AnimationLayer"} & node_names
    ) or "keytime" in node_lower or "keyvaluefloat" in node_lower

    capabilities = ["model"]
    rigged = bool(has_limb and has_skin)
    animated = bool(has_animation)
    if rigged:
        capabilities.append("rigged")
    if animated:
        capabilities.append("animated")
    return _result(
        kind="model",
        format_name="fbx",
        valid=True,
        capabilities=capabilities,
        details={
            "size": size,
            "encoding": "binary",
            "nodes": visited,
            "rigged": rigged,
            "animated": animated,
        },
    )


def _inspect_fbx(path: str, size: int) -> dict[str, Any]:
    try:
        head = _read_head(path, len(_FBX_BINARY_MAGIC))
    except OSError as exc:
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error=f"could not read FBX: {exc}",
        )
    if head == _FBX_BINARY_MAGIC:
        return _inspect_fbx_binary(path, size)
    if size > _TEXT_SCAN_LIMIT:
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error="ASCII FBX file is too large to inspect",
        )
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            text = handle.read(_TEXT_SCAN_LIMIT + 1)
    except OSError as exc:
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error=f"could not read FBX: {exc}",
        )
    if not text:
        return _result(
            kind="model",
            format_name="fbx",
            valid=False,
            error="empty FBX file",
        )
    return _fbx_ascii_inspect(text, size)


def _detect_kind_by_content(path: str, ext: str, size: int) -> str | None:
    if size <= 0:
        return None
    try:
        head = _read_head(path, 64)
    except OSError:
        return None
    if head.startswith(b"glTF"):
        return "model"
    if _image_format(head):
        return "image"
    if _audio_format(head):
        return "audio"
    if head == _FBX_BINARY_MAGIC:
        return "model"
    if ext in _MODEL_EXTS:
        return "model"
    if ext in _IMAGE_EXTS:
        return "image"
    if ext in _AUDIO_EXTS:
        return "audio"
    if ext in (".json", ".gltf"):
        return "json" if ext == ".json" else "model"
    return None


def inspect_asset(path: str, name: str | None = None) -> dict[str, Any]:
    """Inspect a file on disk and return its real media capabilities.

    The result always has ``valid``, ``kind``, ``format``, ``capabilities``,
    ``error`` and ``details``. Unknown files return kind ``file`` with no
    capabilities. Parsing failures return ``valid: False`` and never raise.
    """
    path = os.path.abspath(path)
    filename = name or os.path.basename(path)
    ext = _extension(filename)
    try:
        stat = os.stat(path)
    except OSError as exc:
        return _result(
            kind="file",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error=f"could not stat file: {exc}",
        )
    if not os.path.isfile(path):
        return _result(
            kind="file",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error="path is not a file",
        )
    size = int(stat.st_size)
    if size <= 0:
        kind = _detect_kind_by_content(path, ext, size) or (
            "model" if ext in _MODEL_EXTS else "file"
        )
        return _result(
            kind=kind,
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error="file is empty",
        )

    detected_kind = _detect_kind_by_content(path, ext, size)
    if ext == ".glb" or (detected_kind == "model" and _read_head(path, 4) == b"glTF"):
        return _inspect_glb(path, size)
    if ext == ".gltf":
        return _inspect_gltf(path, size)
    if ext == ".obj":
        return _inspect_obj(path, size)
    if ext == ".ply":
        return _inspect_ply(path, size)
    if ext == ".fbx":
        return _inspect_fbx(path, size)
    if detected_kind == "image":
        return _inspect_image(path, ext, size)
    if detected_kind == "audio":
        return _inspect_audio(path, ext, size)
    if ext == ".json":
        return _inspect_json_file(path, size)
    if detected_kind == "model":
        return _result(
            kind="model",
            format_name=ext.lstrip(".") or "unknown",
            valid=False,
            error="unsupported model format",
        )
    return _result(
        kind="file",
        format_name=ext.lstrip(".") or "unknown",
        valid=True,
        capabilities=[],
        details={"size": size},
    )


def missing_capabilities(analysis: dict[str, Any], required: list[str]) -> list[str]:
    have = set(str(item) for item in (analysis.get("capabilities") or []))
    return [str(item) for item in required if str(item) not in have]


def inspect_bytes(data: bytes, name: str) -> dict[str, Any]:
    """Convenience helper for tests/tools that already hold file bytes."""
    import tempfile

    directory = tempfile.mkdtemp(prefix="aigametools-inspect-")
    path = os.path.join(directory, os.path.basename(name) or "upload.bin")
    try:
        with open(path, "wb") as handle:
            handle.write(data)
        return inspect_asset(path, name)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
        try:
            os.rmdir(directory)
        except OSError:
            pass
