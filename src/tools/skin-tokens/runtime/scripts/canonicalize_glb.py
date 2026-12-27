#!/usr/bin/env python3
"""Rename generic SkinTokens humanoid skeletons to the canonical rig names.

Works on a GLB without Blender: joint nodes are renamed in place and the
original names are preserved in node extras. Non-humanoid or already named
skeletons are left untouched.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import struct
from pathlib import Path
from typing import Any

JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942
GENERIC_NAME = re.compile(r"^(?:bone|joint|jnt)_\d+$", re.IGNORECASE)


def _quat_mul(a: tuple[float, float, float, float], b: tuple[float, float, float, float]):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _quat_rotate(q: tuple[float, float, float, float], v: tuple[float, float, float]):
    x, y, z, w = q
    vx, vy, vz = v
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return (
        vx + w * tx + (y * tz - z * ty),
        vy + w * ty + (z * tx - x * tz),
        vz + w * tz + (x * ty - y * tx),
    )


def _mat_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [
        [sum(a[r][k] * b[k][c] for k in range(4)) for c in range(4)]
        for r in range(4)
    ]


def _world_transforms(doc: dict[str, Any]) -> tuple[dict[int, tuple[float, float, float]], dict[int, list[int]]]:
    nodes = doc.get("nodes") or []
    parent: dict[int, int] = {}
    for index, node in enumerate(nodes):
        for child in node.get("children") or []:
            parent[int(child)] = index
    world_pos: dict[int, tuple[float, float, float]] = {}
    world_rot: dict[int, tuple[float, float, float, float]] = {}

    def visit(index: int, pq: tuple[float, float, float, float], pp: tuple[float, float, float]):
        node = nodes[index]
        t = node.get("translation") or [0.0, 0.0, 0.0]
        r = node.get("rotation") or [0.0, 0.0, 0.0, 1.0]
        q = (float(r[0]), float(r[1]), float(r[2]), float(r[3]))
        wq = _quat_mul(pq, q)
        local = _quat_rotate(pq, (float(t[0]), float(t[1]), float(t[2])))
        wp = (pp[0] + local[0], pp[1] + local[1], pp[2] + local[2])
        world_pos[index] = wp
        world_rot[index] = wq
        for child in node.get("children") or []:
            visit(int(child), wq, wp)

    roots = [index for index in range(len(nodes)) if index not in parent]
    for root in roots:
        visit(root, (0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.0))
    return world_pos, []


def _children_map(doc: dict[str, Any], joints: set[int]) -> tuple[dict[int, list[int]], dict[int, int | None], list[int]]:
    nodes = doc.get("nodes") or []
    parent_all: dict[int, int] = {}
    for index, node in enumerate(nodes):
        for child in node.get("children") or []:
            parent_all[int(child)] = index
    children: dict[int, list[int]] = {index: [] for index in joints}
    parents: dict[int, int | None] = {}
    roots: list[int] = []
    for index in joints:
        parent = parent_all.get(index)
        while parent is not None and parent not in joints:
            parent = parent_all.get(parent)
        parents[index] = parent
        if parent is None:
            roots.append(index)
        else:
            children.setdefault(parent, []).append(index)
    return children, parents, roots


def _dist(a, b) -> float:
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def _normalize(v):
    length = math.sqrt(sum(x * x for x in v))
    if length < 1e-9:
        return (0.0, 0.0, 0.0)
    return tuple(x / length for x in v)


def _height(ids: list[int], world: dict[int, tuple[float, float, float]]) -> float:
    ys = [world[i][1] for i in ids]
    return max(ys) - min(ys) if ys else 0.0


def _follow_single(children: dict[int, list[int]], start: int, is_finger: bool = False) -> list[int]:
    chain = [start]
    current = start
    guard: set[int] = set()
    while current not in guard:
        guard.add(current)
        kids = [kid for kid in children.get(current, [])]
        if is_finger:
            if len(kids) != 1:
                break
            current = kids[0]
            chain.append(current)
        else:
            if len(kids) != 1:
                break
            current = kids[0]
            chain.append(current)
    return chain


def label_skeleton(doc: dict[str, Any], skin_index: int = 0) -> tuple[dict[int, str], dict[str, Any]]:
    skins = doc.get("skins") or []
    if not skins:
        return {}, {"status": "no-skin"}
    skin = skins[skin_index]
    joint_ids = [int(item) for item in skin.get("joints") or []]
    joint_set = set(joint_ids)
    nodes = doc["nodes"]
    names = {index: str(nodes[index].get("name") or "") for index in joint_ids}
    generic = sum(1 for index in joint_ids if GENERIC_NAME.match(names[index]))
    if generic < max(1, len(joint_ids) // 4):
        return {}, {"status": "already-named", "generic": generic, "joints": len(joint_ids)}

    world, _ = _world_transforms(doc)
    children, parents, roots = _children_map(doc, joint_set)
    if not roots:
        return {}, {"status": "no-root"}
    root = roots[0]
    hips = root
    guard: set[int] = set()
    while hips not in guard:
        guard.add(hips)
        kids = children.get(hips, [])
        if len(kids) != 1:
            break
        hips = kids[0]
    height = _height(joint_ids, world)
    if height < 1e-5:
        return {}, {"status": "degenerate"}

    roles: dict[int, str] = {}
    if hips != root:
        roles[root] = "root"
    roles[hips] = "pelvis"

    up_chain = [hips]
    current = hips
    visited = {hips}
    while True:
        candidates = []
        for child in children.get(current, []):
            if child in visited:
                continue
            dy = world[child][1] - world[current][1]
            dx = abs(world[child][0] - world[current][0])
            candidates.append((dy * 2.0 - dx, dy, child))
        candidates = [item for item in candidates if item[1] > height * 0.008]
        if not candidates:
            break
        candidates.sort(key=lambda item: item[0], reverse=True)
        next_id = candidates[0][2]
        if next_id in visited:
            break
        up_chain.append(next_id)
        visited.add(next_id)
        current = next_id

    if len(up_chain) < 3:
        return {}, {"status": "no-torso", "chain": [names[i] for i in up_chain]}
    head = up_chain[-1]
    neck = up_chain[-2]
    spine_chain = up_chain[1:-2]
    roles[head] = "head"
    roles[neck] = "neck_01"
    for index, bone_id in enumerate(spine_chain, start=1):
        roles[bone_id] = f"spine_{index:02d}"

    hips_pos = world[hips]
    arm_chains: dict[str, list[int]] = {}
    for side, sign in (("l", 1.0), ("r", -1.0)):
        best_start = None
        best_score = -1e9
        for torso_id in up_chain[:-1]:
            if torso_id == hips:
                continue
            for child in children.get(torso_id, []):
                if child in visited:
                    continue
                dx = world[child][0] - hips_pos[0]
                if dx * sign <= height * 0.03:
                    continue
                dy = world[child][1] - hips_pos[1]
                if dy < height * 0.15:
                    continue
                score = abs(dx) + max(0.0, dy)
                if score > best_score:
                    best_score = score
                    best_start = child
        if best_start is None:
            continue
        chain = _follow_single(children, best_start)
        if len(chain) < 2:
            continue
        end = world[chain[-1]]
        start = world[chain[0]]
        if abs(end[0] - start[0]) + math.hypot(end[1] - start[1], end[2] - start[2]) < height * 0.08:
            continue
        if chain[-1] in roles or any(item in roles for item in chain):
            filtered = [item for item in chain if item not in roles]
            if not filtered:
                continue
        arm_chains[side] = chain
        if len(chain) >= 4:
            roles[chain[0]] = f"clavicle_{side}"
            roles[chain[1]] = f"upperarm_{side}"
            roles[chain[-2]] = f"lowerarm_{side}"
            roles[chain[-1]] = f"hand_{side}"
        elif len(chain) == 3:
            roles[chain[0]] = f"upperarm_{side}"
            roles[chain[1]] = f"lowerarm_{side}"
            roles[chain[2]] = f"hand_{side}"
        else:
            roles[chain[0]] = f"upperarm_{side}"
            roles[chain[1]] = f"hand_{side}"
        hand = chain[-1]
        finger_starts = [kid for kid in children.get(hand, []) if kid not in roles]
        fingers: list[tuple[float, list[int]]] = []
        for kid in finger_starts:
            finger_chain = _follow_single(children, kid, is_finger=True)
            if len(finger_chain) < 1:
                continue
            root_rel = tuple(world[kid][k] - world[hand][k] for k in range(3))
            fingers.append((math.sqrt(sum(x * x for x in root_rel)), finger_chain))
        if fingers:
            fingers.sort(key=lambda item: item[0])
            thumb = fingers[0][1]
            rest = fingers[1:]
            rest.sort(key=lambda item: world[item[1][0]][2], reverse=True)
            ordered = [thumb] + [item[1] for item in rest]
            digits = ["thumb", "index", "middle", "ring", "pinky"]
            for digit_index, finger_chain in enumerate(ordered[: len(digits)]):
                digit = digits[digit_index]
                for segment_index, bone_id in enumerate(finger_chain, start=1):
                    roles[bone_id] = f"{digit}_{segment_index:02d}_{side}"

    leg_chains: dict[str, list[int]] = {}
    for side, sign in (("l", 1.0), ("r", -1.0)):
        start_candidates = []
        for child in children.get(hips, []):
            if child in roles:
                continue
            dx = world[child][0] - hips_pos[0]
            dy = world[child][1] - hips_pos[1]
            if dx * sign <= height * 0.01 or dy >= 0:
                continue
            start_candidates.append((dy, child))
        if not start_candidates:
            continue
        start_candidates.sort(key=lambda item: item[0])
        chain = _follow_single(children, start_candidates[0][1])
        if len(chain) < 2:
            continue
        leg_chains[side] = chain
        if len(chain) >= 4:
            roles[chain[0]] = f"thigh_{side}"
            roles[chain[1]] = f"calf_{side}"
            roles[chain[-2]] = f"foot_{side}"
            roles[chain[-1]] = f"ball_{side}"
        elif len(chain) == 3:
            roles[chain[0]] = f"thigh_{side}"
            roles[chain[1]] = f"calf_{side}"
            roles[chain[2]] = f"foot_{side}"
        else:
            roles[chain[0]] = f"thigh_{side}"
            roles[chain[1]] = f"foot_{side}"

    required = [
        "pelvis", "head",
        "upperarm_l", "upperarm_r", "forearm_l", "forearm_r", "hand_l", "hand_r",
        "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r",
    ]
    role_names = set(roles.values())
    normalized_required = [
        "pelvis", "head",
        "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
        "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r",
    ]
    missing = [item for item in normalized_required if item not in role_names]
    info = {
        "status": "ok" if not missing else "low-confidence",
        "joints": len(joint_ids),
        "generic": generic,
        "mapped": len(roles),
        "missing": missing,
        "roles": {names[bone_id]: role for bone_id, role in roles.items()},
    }
    if missing:
        return {}, info
    return roles, info


def _read_glb(path: Path) -> tuple[dict[str, Any], list[tuple[int, bytes]]]:
    data = path.read_bytes()
    if data[:4] != b"glTF":
        raise ValueError("not a GLB file")
    version, length = struct.unpack_from("<II", data, 4)
    if version != 2:
        raise ValueError(f"unsupported glTF version {version}")
    chunks: list[tuple[int, bytes]] = []
    offset = 12
    doc: dict[str, Any] | None = None
    while offset + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        chunk_data = data[offset + 8 : offset + 8 + chunk_len]
        chunks.append((chunk_type, chunk_data))
        if chunk_type == JSON_CHUNK and doc is None:
            doc = json.loads(chunk_data.decode("utf-8"))
        offset += 8 + chunk_len
    if doc is None:
        raise ValueError("missing JSON chunk")
    return doc, chunks


def _write_glb(path: Path, doc: dict[str, Any], chunks: list[tuple[int, bytes]]) -> None:
    payload = json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    while len(payload) % 4:
        payload += b" "
    out = bytearray()
    body = bytearray()
    wrote_json = False
    for chunk_type, chunk_data in chunks:
        if chunk_type == JSON_CHUNK and not wrote_json:
            chunk_data = bytes(payload)
            wrote_json = True
        else:
            while len(chunk_data) % 4:
                chunk_data += b"\x00" if chunk_type == BIN_CHUNK else b" "
        body.extend(struct.pack("<II", len(chunk_data), chunk_type))
        body.extend(chunk_data)
    out.extend(struct.pack("<III", 0x46546C67, 2, 12 + len(body)))
    out.extend(body)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(out))


def canonicalize_glb(input_path: str | Path, output_path: str | Path | None = None, force: bool = False) -> dict[str, Any]:
    source = Path(input_path)
    target = Path(output_path) if output_path else source
    doc, chunks = _read_glb(source)
    skins = doc.get("skins") or []
    if not skins:
        return {"status": "no-skin", "input": str(source), "output": str(target)}
    skin_index = 0
    roles, info = label_skeleton(doc, skin_index)
    info = dict(info)
    if info.get("status") != "ok" and not force:
        info.update({"input": str(source), "output": str(target), "renamed": 0})
        print(f"skintokens canonicalize: skipped ({info.get('status')})")
        if source != target:
            target.write_bytes(source.read_bytes())
        return info
    joint_ids = [int(item) for item in skins[skin_index].get("joints") or []]
    nodes = doc.get("nodes") or []
    renamed = 0
    mapping: dict[str, str] = {}
    used_names: set[str] = set()
    for bone_id, role in roles.items():
        if bone_id not in joint_ids:
            continue
        old_name = str(nodes[bone_id].get("name") or "")
        new_name = role
        if new_name in used_names:
            continue
        extras = nodes[bone_id].get("extras")
        if not isinstance(extras, dict):
            extras = {}
        extras["original_name"] = old_name
        extras["canonical_role"] = role
        nodes[bone_id]["extras"] = extras
        if old_name != new_name:
            nodes[bone_id]["name"] = new_name
            renamed += 1
            mapping[old_name] = new_name
        used_names.add(new_name)
    if renamed or source != target:
        _write_glb(target, doc, chunks)
    info.update({
        "input": str(source),
        "output": str(target),
        "renamed": renamed,
        "name_map": mapping,
    })
    print(f"skintokens canonicalize: renamed={renamed} mapped={len(roles)} -> {target}")
    return info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Canonicalize SkinTokens humanoid bone names in a GLB.")
    parser.add_argument("input")
    parser.add_argument("-o", "--output")
    parser.add_argument("--report")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    info = canonicalize_glb(args.input, args.output, force=args.force)
    if args.report:
        Path(args.report).write_text(json.dumps(info, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(info, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
