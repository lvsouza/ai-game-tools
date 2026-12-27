"""Geometry classification and GLB/OBJ/PLY writers for GNM characters."""

from __future__ import annotations

import json
import math
import struct
from typing import Any

import numpy as np

LABEL_ORDER = (
    "skin",
    "mouth_sock",
    "sclera",
    "iris",
    "pupil",
    "cornea",
    "teeth",
    "gums",
    "tongue",
)

MATERIAL_KEYS = {
    "skin": "skin",
    "mouth_sock": "mouth_sock",
    "sclera": "sclera",
    "iris": "iris",
    "pupil": "pupil",
    "cornea": "cornea",
    "teeth": "teeth",
    "gums": "gums",
    "tongue": "tongue",
}

GROUP_TO_LABEL = {
    "mouth_sock": "mouth_sock",
    "scleras": "sclera",
    "irises": "iris",
    "pupils": "pupil",
    "eye_exteriors": "cornea",
    "teeth": "teeth",
    "gums": "gums",
    "tongue": "tongue",
}


def srgb_to_linear(value: float) -> float:
    if value <= 0.04045:
        return value / 12.92
    return ((value + 0.055) / 1.055) ** 2.4


def hex_rgba(color: str, alpha: float = 1.0) -> list[float]:
    text = str(color or "#808080").strip().lstrip("#")
    if len(text) == 3:
        text = "".join(char * 2 for char in text)
    if len(text) != 6:
        text = "808080"
    parts = [int(text[index:index + 2], 16) / 255.0 for index in (0, 2, 4)]
    return [srgb_to_linear(component) for component in parts] + [float(alpha)]


def _color_entries(items: Any) -> dict[str, str]:
    result: dict[str, str] = {}
    for item in items or []:
        if isinstance(item, dict) and item.get("id"):
            result[str(item["id"])] = str(item.get("color") or "#808080")
    return result


def material_palette(spec: dict[str, Any], presets: dict[str, Any]) -> list[dict[str, Any]]:
    skin_colors = _color_entries(presets.get("skin_tones"))
    eye_colors = _color_entries(presets.get("eye_colors"))
    fixed = presets.get("material_colors") or {}
    colors = {
        "skin": skin_colors.get(str(spec.get("skin_tone")), "#dda57e"),
        "mouth_sock": str(fixed.get("mouth_sock") or "#3a171c"),
        "sclera": str(fixed.get("sclera") or "#f2f0ec"),
        "iris": eye_colors.get(str(spec.get("eye_color")), "#4b2e1a"),
        "pupil": str(fixed.get("pupil") or "#050505"),
        "cornea": str(fixed.get("cornea") or "#e8f4ff"),
        "teeth": str(fixed.get("teeth") or "#f4f0e6"),
        "gums": str(fixed.get("gums") or "#b65c64"),
        "tongue": str(fixed.get("tongue") or "#b85c62"),
    }
    roughness = {
        "skin": 0.58,
        "mouth_sock": 0.75,
        "sclera": 0.28,
        "iris": 0.25,
        "pupil": 0.15,
        "cornea": 0.05,
        "teeth": 0.32,
        "gums": 0.5,
        "tongue": 0.42,
    }
    alpha = float(fixed.get("cornea_alpha") or 0.1)
    palette: list[dict[str, Any]] = []
    for label in LABEL_ORDER:
        values: dict[str, Any] = {
            "name": "GNM_" + label,
            "pbrMetallicRoughness": {
                "baseColorFactor": hex_rgba(colors[label], alpha if label == "cornea" else 1.0),
                "metallicFactor": 0.0,
                "roughnessFactor": roughness[label],
            },
            "doubleSided": False,
        }
        if label == "cornea":
            values["alphaMode"] = "BLEND"
        palette.append(values)
    return palette


def _group_mask(m: Any, name: str, count: int) -> np.ndarray:
    try:
        values = np.asarray(m.vertex_group(name), dtype=np.float32)
        return values.reshape(-1)[:count] > 0.5
    except Exception:
        return np.zeros(count, dtype=bool)


def _group_values(m: Any, name: str, count: int) -> np.ndarray:
    try:
        values = np.asarray(m.vertex_group(name), dtype=np.float32)
        return values.reshape(-1)[:count]
    except Exception:
        return np.zeros(count, dtype=np.float32)


def _component_index(m: Any, triangles: np.ndarray) -> np.ndarray:
    comp = np.full(len(triangles), "", dtype=object)
    for name in getattr(m, "mesh_component_names", []):
        try:
            indices = np.asarray(m.triangle_indices_for_group(str(name)))
        except Exception:
            continue
        comp[indices] = str(name)
    return comp


def classify_triangles(m: Any, triangles: np.ndarray) -> np.ndarray:
    labels = np.full(len(triangles), "skin", dtype=object)
    vertex_count = int(m.num_vertices)
    comp = _component_index(m, triangles)
    available = set(getattr(m, "mesh_component_names", []))

    if "skin" in available:
        indices = np.where(comp == "skin")[0]
        if len(indices):
            mouth = _group_mask(m, "mouth_sock", vertex_count)[triangles[indices]].all(axis=1)
            labels[indices[mouth]] = "mouth_sock"

    for name in ("left_eye", "right_eye"):
        if name not in available:
            continue
        indices = np.where(comp == name)[0]
        if not len(indices):
            continue
        rules = (
            ("pupils", "pupil"),
            ("irises", "iris"),
            ("scleras", "sclera"),
            ("eye_exteriors", "cornea"),
        )
        masks = {group: _group_mask(m, group, vertex_count) for group, _ in rules}
        values = {group: _group_values(m, group, vertex_count) for group, _ in rules}
        local = triangles[indices]
        assigned = np.zeros(len(indices), dtype=object)
        remaining = np.ones(len(indices), dtype=bool)
        for group, label in rules:
            hit = masks[group][local].all(axis=1) & remaining
            assigned[hit] = label
            remaining &= ~hit
        for position in np.where(remaining)[0]:
            verts = local[position]
            best_group = max(rules, key=lambda rule: float(values[rule[0]][verts].sum()))[0]
            assigned[position] = {
                "pupils": "pupil",
                "irises": "iris",
                "scleras": "sclera",
                "eye_exteriors": "cornea",
            }[best_group]
        labels[indices] = assigned

    for name in ("upper_teeth_and_gums", "lower_teeth_and_gums"):
        if name not in available:
            continue
        indices = np.where(comp == name)[0]
        if not len(indices):
            continue
        local = triangles[indices]
        teeth_mask = _group_mask(m, "teeth", vertex_count)
        gums_mask = _group_mask(m, "gums", vertex_count)
        teeth_all = teeth_mask[local].all(axis=1)
        gums_all = gums_mask[local].all(axis=1)
        assigned = np.full(len(indices), "gums", dtype=object)
        assigned[teeth_all] = "teeth"
        remaining = ~(teeth_all | gums_all)
        if remaining.any():
            teeth_values = _group_values(m, "teeth", vertex_count)
            gums_values = _group_values(m, "gums", vertex_count)
            for position in np.where(remaining)[0]:
                verts = local[position]
                if float(teeth_values[verts].sum()) >= float(gums_values[verts].sum()):
                    assigned[position] = "teeth"
        labels[indices] = assigned

    if "tongue" in available:
        indices = np.where(comp == "tongue")[0]
        labels[indices] = "tongue"
    return labels


def pack_uvs(m: Any, triangles: np.ndarray, atlas: dict[str, Any] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    columns = int((atlas or {}).get("columns") or 4)
    rows = int((atlas or {}).get("rows") or 2)
    raw = np.asarray(m.triangle_uvs_udim, dtype=np.float64)
    tiles = np.asarray(m.triangle_udim_tiles)
    offset = np.floor(raw[:, :, 0]).astype(np.int64)
    frac_u = raw[:, :, 0] - offset
    frac_v = raw[:, :, 1] - np.floor(raw[:, :, 1])
    frac_u = np.clip(frac_u, 0.0, 1.0)
    frac_v = np.clip(frac_v, 0.0, 1.0)
    tile_ids = np.unique(tiles)
    mapping: dict[str, Any] = {}
    packed = np.zeros_like(raw)
    for tile in tile_ids:
        tile_int = int(tile)
        index = tile_int - 1001
        if index < 0:
            index = int(offset[int(np.where(tiles == tile)[0][0]), 0])
        column = index % columns
        row = index // columns
        if row >= rows:
            column = index % columns
            row = (index // columns) % rows
        mask = tiles == tile
        packed[mask, :, 0] = (column + frac_u[mask]) / columns
        packed[mask, :, 1] = (row + frac_v[mask]) / rows
        mapping[str(tile_int)] = {"index": index, "column": column, "row": row}
    meta = {
        "columns": columns,
        "rows": rows,
        "tiles": mapping,
        "description": "UDIM tiles packed into a single 0..1 atlas (TEXCOORD_0)",
    }
    return packed, meta


def compute_normals(positions: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    positions = np.asarray(positions, dtype=np.float64)
    faces = positions[triangles]
    face_normals = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    normals = np.zeros_like(positions)
    for corner in range(3):
        np.add.at(normals, triangles[:, corner], face_normals)
    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = normals / np.maximum(lengths, 1e-12)
    return normals.astype(np.float32)


def top4_weights(weights: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    values = np.asarray(weights, dtype=np.float32)
    joint_count = values.shape[0]
    if joint_count <= 4:
        joints = np.zeros((values.shape[1], 4), dtype=np.uint16)
        out = np.zeros((values.shape[1], 4), dtype=np.float32)
        joints[:, :joint_count] = np.arange(joint_count, dtype=np.uint16)
        out[:, :joint_count] = values.T
    else:
        order = np.argpartition(values, -4, axis=0)[-4:]
        joints = order.astype(np.uint16).T
        out = np.take_along_axis(values, order, axis=0).T.astype(np.float32)
    totals = out.sum(axis=1, keepdims=True)
    totals[totals == 0.0] = 1.0
    out /= totals
    return joints, out


class _GlbBuilder:
    def __init__(self) -> None:
        self.buffer = bytearray()
        self.buffer_views: list[dict[str, Any]] = []
        self.accessors: list[dict[str, Any]] = []
        self.materials: list[dict[str, Any]] = []

    def _pad(self) -> None:
        while len(self.buffer) % 4:
            self.buffer.append(0)

    def add_accessor(
        self,
        array: np.ndarray,
        *,
        component_type: int,
        type_name: str,
        target: int | None = None,
        minmax: bool = False,
        normalized: bool = False,
    ) -> int:
        self._pad()
        data = np.ascontiguousarray(array)
        if component_type == 5126:
            data = data.astype(np.float32, copy=False)
        elif component_type == 5125:
            data = data.astype(np.uint32, copy=False)
        elif component_type == 5123:
            data = data.astype(np.uint16, copy=False)
        elif component_type == 5121:
            data = data.astype(np.uint8, copy=False)
        raw = data.tobytes()
        offset = len(self.buffer)
        self.buffer.extend(raw)
        view: dict[str, Any] = {
            "buffer": 0,
            "byteOffset": offset,
            "byteLength": len(raw),
        }
        if target is not None:
            view["target"] = target
        view_index = len(self.buffer_views)
        self.buffer_views.append(view)
        widths = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
        width = widths.get(type_name, 1)
        accessor: dict[str, Any] = {
            "bufferView": view_index,
            "componentType": component_type,
            "count": int(data.size // width),
            "type": type_name,
        }
        if normalized:
            accessor["normalized"] = True
        if minmax:
            shaped = data.reshape(-1, 3).astype(np.float64)
            accessor["min"] = [float(value) for value in shaped.min(axis=0)]
            accessor["max"] = [float(value) for value in shaped.max(axis=0)]
        index = len(self.accessors)
        self.accessors.append(accessor)
        return index


def _primitive_data(
    source_indices: np.ndarray,
    triangles: np.ndarray,
    positions: np.ndarray,
    normals: np.ndarray,
    uvs: np.ndarray,
    skeleton: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not len(source_indices):
        return None
    corner_vertices = triangles[source_indices].reshape(-1)
    corner_uvs = uvs[source_indices].reshape(-1, 2)
    lookup: dict[tuple[int, int, int], int] = {}
    vertex_map: list[int] = []
    vertex_corners: list[int] = []
    corner_map = np.zeros(len(corner_vertices), dtype=np.int64)
    for corner in range(len(corner_vertices)):
        source = int(corner_vertices[corner])
        u = int(round(float(corner_uvs[corner, 0]) * 1_000_000))
        v = int(round(float(corner_uvs[corner, 1]) * 1_000_000))
        key = (source, u, v)
        found = lookup.get(key)
        if found is None:
            found = len(vertex_map)
            lookup[key] = found
            vertex_map.append(source)
            vertex_corners.append(corner)
        corner_map[corner] = found
    source_map = np.asarray(vertex_map, dtype=np.int64)
    expanded_uvs = corner_uvs[np.asarray(vertex_corners, dtype=np.int64)]
    indices = corner_map.reshape(-1, 3).astype(np.uint32)
    result = {
        "positions": positions[source_map].astype(np.float32),
        "normals": normals[source_map].astype(np.float32),
        "uvs": expanded_uvs.astype(np.float32),
        "indices": indices,
    }
    if skeleton is not None:
        joints, weights = top4_weights(skeleton["weights"][:, source_map])
        result["joints"] = joints.astype(np.uint16)
        result["weights"] = weights.astype(np.float32)
    return result


def _matrix_column_major(matrix: np.ndarray) -> list[float]:
    return [float(value) for value in np.asarray(matrix, dtype=np.float64).T.reshape(-1)]


def export_glb(
    *,
    triangles: np.ndarray,
    bind_positions: np.ndarray,
    labels: np.ndarray,
    uvs: np.ndarray,
    palette: list[dict[str, Any]],
    skeleton: dict[str, Any] | None,
    use_materials: bool,
    name: str = "Character",
) -> bytes:
    normals = compute_normals(bind_positions, triangles)
    builder = _GlbBuilder()
    material_lookup: dict[str, int] = {}
    if use_materials:
        for material in palette:
            material_lookup[str(material["name"]).replace("GNM_", "", 1)] = len(builder.materials)
            builder.materials.append(material)
    else:
        builder.materials.append(
            {
                "name": "GNM_default",
                "pbrMetallicRoughness": {
                    "baseColorFactor": [0.8, 0.8, 0.8, 1.0],
                    "metallicFactor": 0.0,
                    "roughnessFactor": 0.6,
                },
            }
        )
        material_lookup["skin"] = 0

    primitives: list[dict[str, Any]] = []
    used_labels = ["skin"] if not use_materials else [label for label in LABEL_ORDER if (labels == label).any()]
    for label in used_labels:
        indices = np.where(np.ones(len(triangles), dtype=bool) if not use_materials else (labels == label))[0]
        data = _primitive_data(indices, triangles, bind_positions, normals, uvs, skeleton)
        if data is None:
            continue
        attributes: dict[str, int] = {}
        attributes["POSITION"] = builder.add_accessor(
            data["positions"], component_type=5126, type_name="VEC3", target=34962, minmax=True
        )
        attributes["NORMAL"] = builder.add_accessor(
            data["normals"], component_type=5126, type_name="VEC3", target=34962
        )
        attributes["TEXCOORD_0"] = builder.add_accessor(
            data["uvs"], component_type=5126, type_name="VEC2", target=34962
        )
        if skeleton is not None:
            attributes["JOINTS_0"] = builder.add_accessor(
                data["joints"], component_type=5123, type_name="VEC4", target=34962
            )
            attributes["WEIGHTS_0"] = builder.add_accessor(
                data["weights"], component_type=5126, type_name="VEC4", target=34962
            )
        indicator = builder.add_accessor(
            data["indices"].reshape(-1), component_type=5125, type_name="SCALAR", target=34963
        )
        material_name = "skin" if not use_materials else label
        primitives.append(
            {
                "attributes": attributes,
                "indices": indicator,
                "material": material_lookup.get(material_name, 0),
                "mode": 4,
            }
        )

    nodes: list[dict[str, Any]] = []
    skin_payload: dict[str, Any] | None = None
    scene_nodes: list[int] = []
    mesh_node_index = 0
    if skeleton is not None:
        joint_names = list(skeleton["joint_names"])
        parents = [int(value) for value in skeleton["parents"]]
        local = np.asarray(skeleton["local_matrices"], dtype=np.float64)
        ibm = np.asarray(skeleton["inverse_bind_matrices"], dtype=np.float64)
        children: list[list[int]] = [[] for _ in range(len(joint_names))]
        roots: list[int] = []
        for index, parent in enumerate(parents):
            if parent < 0 or parent >= len(joint_names):
                roots.append(index)
            else:
                children[parent].append(index)
        for index, joint_name in enumerate(joint_names):
            node: dict[str, Any] = {
                "name": joint_name,
                "matrix": _matrix_column_major(local[index]),
            }
            if children[index]:
                node["children"] = children[index]
            nodes.append(node)
        ibm_accessor = builder.add_accessor(
            ibm.transpose(0, 2, 1).reshape(-1, 16), component_type=5126, type_name="MAT4"
        )
        mesh_node_index = len(nodes)
        nodes.append({"name": name, "mesh": 0, "skin": 0})
        scene_nodes.extend(roots)
        scene_nodes.append(mesh_node_index)
        skin_payload = {
            "joints": list(range(len(joint_names))),
            "skeleton": roots[0] if roots else 0,
            "inverseBindMatrices": ibm_accessor,
        }
    else:
        nodes.append({"name": name, "mesh": 0})
        scene_nodes.append(0)

    document: dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "AIGameTools GNM Character"},
        "scene": 0,
        "scenes": [{"nodes": scene_nodes}],
        "nodes": nodes,
        "meshes": [{"name": name, "primitives": primitives}],
        "materials": builder.materials,
        "accessors": builder.accessors,
        "bufferViews": builder.buffer_views,
        "buffers": [{"byteLength": len(builder.buffer)}],
    }
    if skin_payload is not None:
        document["skins"] = [skin_payload]
    builder._pad()
    document["buffers"][0]["byteLength"] = len(builder.buffer)
    json_bytes = json.dumps(document, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    while len(json_bytes) % 4:
        json_bytes += b" "
    total = 12 + 8 + len(json_bytes) + 8 + len(builder.buffer)
    output = bytearray()
    output.extend(struct.pack("<III", 0x46546C67, 2, total))
    output.extend(struct.pack("<II", len(json_bytes), 0x4E4F534A))
    output.extend(json_bytes)
    output.extend(struct.pack("<II", len(builder.buffer), 0x004E4942))
    output.extend(builder.buffer)
    return bytes(output)


def _expanded_static(
    triangles: np.ndarray,
    positions: np.ndarray,
    uvs: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    corner_vertices = triangles.reshape(-1)
    corner_uvs = uvs.reshape(-1, 2)
    lookup: dict[tuple[int, int, int], int] = {}
    vertex_map: list[int] = []
    corner_map: list[int] = []
    for corner in range(len(corner_vertices)):
        source = int(corner_vertices[corner])
        u = int(round(float(corner_uvs[corner, 0]) * 1_000_000))
        v = int(round(float(corner_uvs[corner, 1]) * 1_000_000))
        key = (source, u, v)
        found = lookup.get(key)
        if found is None:
            found = len(vertex_map)
            lookup[key] = found
            vertex_map.append(source)
        corner_map.append(found)
    source_map = np.asarray(vertex_map, dtype=np.int64)
    faces = np.asarray(corner_map, dtype=np.int64).reshape(-1, 3)
    return (
        np.asarray(positions, dtype=np.float64)[source_map],
        corner_uvs[np.asarray(corner_map, dtype=np.int64)],
        faces,
        source_map,
    )


def write_obj(
    path: str,
    *,
    triangles: np.ndarray,
    positions: np.ndarray,
    uvs: np.ndarray,
    labels: np.ndarray,
) -> None:
    normals = compute_normals(positions, triangles)
    expanded_positions, expanded_uvs, faces, source_map = _expanded_static(triangles, positions, uvs)
    expanded_normals = normals[source_map]
    label_list = [str(item) for item in labels]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("# AIGameTools GNM character\n")
        handle.write("o Character\n")
        groups: dict[str, list[int]] = {}
        for face_index, face in enumerate(faces):
            groups.setdefault(label_list[face_index], []).append(face_index)
        for index in range(len(expanded_positions)):
            x, y, z = expanded_positions[index]
            handle.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
        for index in range(len(expanded_uvs)):
            u, v = expanded_uvs[index]
            handle.write(f"vt {u:.6f} {v:.6f}\n")
        for index in range(len(expanded_normals)):
            x, y, z = expanded_normals[index]
            handle.write(f"vn {x:.6f} {y:.6f} {z:.6f}\n")
        for label in LABEL_ORDER:
            face_indices = groups.get(label)
            if not face_indices:
                continue
            handle.write(f"g {label}\n")
            for face_index in face_indices:
                a, b, c = (int(value) + 1 for value in faces[face_index])
                handle.write(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}\n")


def write_ply(
    path: str,
    *,
    triangles: np.ndarray,
    positions: np.ndarray,
    uvs: np.ndarray,
) -> None:
    expanded_positions, _, faces, _ = _expanded_static(triangles, positions, uvs)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("ply\nformat ascii 1.0\ncomment AIGameTools GNM character\n")
        handle.write(f"element vertex {len(expanded_positions)}\n")
        handle.write("property float x\nproperty float y\nproperty float z\n")
        handle.write(f"element face {len(faces)}\n")
        handle.write("property list uchar int vertex_indices\nend_header\n")
        for x, y, z in expanded_positions:
            handle.write(f"{x:.6f} {y:.6f} {z:.6f}\n")
        for face in faces:
            handle.write(f"3 {int(face[0])} {int(face[1])} {int(face[2])}\n")


def write_json(path: str, data: Any) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=1)
        handle.write("\n")


def rounded_array(values: Any, digits: int = 6) -> list[Any]:
    array = np.asarray(values, dtype=np.float64)
    return np.round(array, digits).tolist()
