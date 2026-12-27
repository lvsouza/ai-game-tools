# SPDX-License-Identifier: GPL-3.0-or-later
"""Canonical humanoid bone names, aliases and hierarchy-aware auto mapping.

Pure Python (no bpy) so Blender scripts and tests share the same behavior.
"""
from __future__ import annotations

import re
from typing import Iterable, Mapping

NOISE_TOKENS = {
    "bone", "bones", "jnt", "joint", "joints", "def", "deform", "org", "mch",
    "ctrl", "bn", "armature", "b", "j", "skin", "rig", "end", "tip", "leaf",
    "twist", "helper", "roll", "aux",
}
COMPOUND_TOKENS = {
    "upperarm": ["upper", "arm"],
    "lowerarm": ["lower", "arm"],
    "forearm": ["fore", "arm"],
    "upperleg": ["upper", "leg"],
    "lowerleg": ["lower", "leg"],
    "upleg": ["up", "leg"],
    "loleg": ["lo", "leg"],
    "upperchest": ["upper", "chest"],
    "lowerchest": ["lower", "chest"],
    "clavicle": ["shoulder"],
    "collar": ["shoulder"],
}
LEFT_TOKENS = {"left", "l", "lf", "lft"}
RIGHT_TOKENS = {"right", "r", "rt", "rgt"}
FINGER_TOKENS = {
    "thumb": "thumb",
    "index": "index",
    "middle": "middle",
    "ring": "ring",
    "pinky": "pinky",
    "little": "pinky",
}
FINGER_BASES = tuple(f"{side}_{digit}" for side in ("left", "right") for digit in FINGER_TOKENS.values())
IS_FINGER_SLOT = re.compile(r"^(left|right)_(thumb|index|middle|ring|pinky)(?:_(\d+))?$")


def tokenize(name: str) -> list[str]:
    segment = name.split("|")[-1].split(":")[-1]
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", segment)
    spaced = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", spaced)
    spaced = re.sub(r"([A-Za-z])(\d)", r"\1 \2", spaced)
    spaced = re.sub(r"(\d)([A-Za-z])", r"\1 \2", spaced).lower()
    raw = [token for token in re.split(r"[^a-z0-9]+", spaced) if token]
    tokens: list[str] = []
    for token in raw:
        compound = COMPOUND_TOKENS.get(token)
        if compound:
            tokens.extend(compound)
        elif token not in NOISE_TOKENS:
            tokens.append(token)
    return tokens


def is_leaf(name: str) -> bool:
    segment = name.split("|")[-1].split(":")[-1]
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", segment)
    tokens = [token.lower() for token in re.split(r"[^A-Za-z]+", spaced) if token]
    return bool(tokens) and tokens[-1] in {"leaf", "tip", "nub", "end"}


def is_helper(name: str) -> bool:
    lowered = name.lower()
    return any(token in lowered for token in ("twist", "helper", "_mch", "mch_"))


def side_of(tokens: Iterable[str]) -> str:
    values = set(tokens)
    if values & LEFT_TOKENS:
        return "left"
    if values & RIGHT_TOKENS:
        return "right"
    return ""


def slot_for_bone(name: str, parent_slot: str | None = None) -> str | None:
    tokens = tokenize(name)
    if not tokens:
        return None

    def has(*values: str) -> bool:
        return any(value in tokens for value in values)

    numbers = [int(token) for token in tokens if token.isdigit()]
    side = side_of(tokens)

    if has("hips", "hip", "pelvis"):
        return "hips"
    if has("head"):
        return "head"
    if has("neck"):
        return "neck"
    if has("spine"):
        index = numbers[0] if numbers else None
        if index == 3:
            return "spine3"
        if index == 2:
            return "spine2"
        if index == 1:
            return "spine1"
        return "spine"
    if has("chest"):
        return "spine3"

    if not side:
        return None

    if has("eye"):
        return f"{side}_eye"

    finger = next((FINGER_TOKENS[token] for token in tokens if token in FINGER_TOKENS), None)
    if finger:
        segment = numbers[0] if numbers else None
        return f"{side}_{finger}" + (f"_{segment}" if segment is not None else "")

    if has("shoulder"):
        return f"{side}_shoulder"
    if has("upper") and has("arm"):
        return f"{side}_upperarm"
    if has("fore", "lower", "lo") and has("arm"):
        return f"{side}_forearm"
    if has("elbow"):
        return f"{side}_forearm"
    if has("upper", "up") and has("leg"):
        return f"{side}_upleg"
    if has("thigh"):
        return f"{side}_upleg"
    if has("calf", "shin"):
        return f"{side}_leg"
    if has("knee"):
        return f"{side}_leg"
    if has("lower", "lo") and has("leg"):
        return f"{side}_leg"
    if has("foot", "ankle"):
        return f"{side}_foot"
    if has("toe", "ball"):
        return f"{side}_toe"
    if has("hand") and not has("finger"):
        return f"{side}_hand"
    if has("arm"):
        return f"{side}_upperarm"
    if has("leg"):
        if parent_slot == "hips":
            return f"{side}_upleg"
        if parent_slot in (f"{side}_upleg", f"{side}_leg"):
            return f"{side}_leg"
        return f"{side}_upleg"
    return None


def classify_bone_names(
    names: Iterable[str], parents: Mapping[str, str | None] | None = None
) -> dict[str, str | None]:
    names = [str(name) for name in names]
    parents = parents or {}
    children: dict[str | None, list[str]] = {}
    for name in names:
        parent = parents.get(name)
        children.setdefault(parent, []).append(name)

    slots: dict[str, str | None] = {}
    visiting: set[str] = set()

    def resolve(name: str) -> str | None:
        if name in slots:
            return slots[name]
        if name in visiting:
            return None
        visiting.add(name)
        parent = parents.get(name)
        parent_slot = resolve(parent) if parent in names else None
        slots[name] = slot_for_bone(name, parent_slot)
        visiting.discard(name)
        return slots[name]

    roots = children.get(None, [])
    for root in roots:
        resolve(root)
    for name in names:
        resolve(name)
    return slots


def depth_map(names: Iterable[str], parents: Mapping[str, str | None] | None = None) -> dict[str, int]:
    parents = parents or {}
    result: dict[str, int] = {}
    names_set = set(str(name) for name in names)
    for name in names_set:
        depth = 0
        seen = {name}
        parent = parents.get(name)
        while parent in names_set and parent not in seen:
            seen.add(parent)
            depth += 1
            parent = parents.get(parent)
        result[name] = depth
    return result


def _chain_key(slot: str) -> str | None:
    if slot.startswith("spine"):
        return "spine"
    if slot == "neck":
        return "neck"
    match = IS_FINGER_SLOT.match(slot)
    if match:
        return f"{match.group(1)}_{match.group(2)}"
    return None


def _pair_chains(
    source: list[tuple[str, str]],
    target: list[tuple[str, str]],
    *,
    sequential: bool = False,
) -> dict[str, str]:
    if not source or not target:
        return {}
    if sequential or len(source) == len(target):
        return {
            src[0]: dst[0]
            for src, dst in zip(source, target)
            if src[0] and dst[0]
        }
    result: dict[str, str] = {}
    used: set[str] = set()
    if len(target) == 1:
        result[source[0][0]] = target[0][0]
        return result
    for index, (src_name, _slot) in enumerate(source):
        if len(source) == 1:
            target_index = 0
        else:
            target_index = round(index * (len(target) - 1) / (len(source) - 1))
        target_index = max(0, min(len(target) - 1, target_index))
        candidate = target[target_index][0]
        if candidate in used:
            continue
        used.add(candidate)
        result[src_name] = candidate
    return result


def auto_map(
    source_bones: Iterable[str],
    target_bones: Iterable[str],
    source_parents: Mapping[str, str | None] | None = None,
    target_parents: Mapping[str, str | None] | None = None,
) -> dict[str, str]:
    source_names = [str(name) for name in source_bones]
    target_names = [str(name) for name in target_bones]
    source_parents = source_parents or {}
    target_parents = target_parents or {}
    source_slots = classify_bone_names(source_names, source_parents)
    target_slots = classify_bone_names(target_names, target_parents)
    source_depth = depth_map(source_names, source_parents)
    target_depth = depth_map(target_names, target_parents)

    target_candidates: dict[str, list[str]] = {}
    for name in target_names:
        if is_helper(name):
            continue
        slot = target_slots.get(name)
        if slot:
            target_candidates.setdefault(slot, []).append(name)
    for values in target_candidates.values():
        values.sort(key=lambda item: (is_leaf(item), target_depth.get(item, 0), item))

    mapping: dict[str, str] = {}
    used_targets: set[str] = set()

    chains: dict[str, tuple[list[tuple[str, str]], list[tuple[str, str]]]] = {}
    for role in ("spine", "neck"):
        src = sorted(
            ((name, slot) for name, slot in source_slots.items() if slot and _chain_key(slot) == role and not is_leaf(name)),
            key=lambda item: (source_depth.get(item[0], 0), item[0]),
        )
        dst = sorted(
            ((name, slot) for name, slot in target_slots.items() if slot and _chain_key(slot) == role and not is_leaf(name) and not is_helper(name)),
            key=lambda item: (target_depth.get(item[0], 0), item[0]),
        )
        chains[role] = (src, dst)
    finger_roles = sorted(
        {
            key
            for slot in list(source_slots.values()) + list(target_slots.values())
            if slot and (key := _chain_key(slot)) and key not in ("spine", "neck")
        }
    )
    for role in finger_roles:
        src = sorted(
            ((name, slot) for name, slot in source_slots.items() if slot and _chain_key(slot) == role and not is_leaf(name)),
            key=lambda item: (source_depth.get(item[0], 0), item[0]),
        )
        dst = sorted(
            ((name, slot) for name, slot in target_slots.items() if slot and _chain_key(slot) == role and not is_leaf(name) and not is_helper(name)),
            key=lambda item: (target_depth.get(item[0], 0), item[0]),
        )
        chains[role] = (src, dst)

    for role, (src, dst) in chains.items():
        for source_name, target_name in _pair_chains(src, dst, sequential=role not in ("spine", "neck")).items():
            if target_name in used_targets:
                continue
            mapping[source_name] = target_name
            used_targets.add(target_name)

    for source_name in sorted(
        (name for name in source_names if not is_leaf(name) and not is_helper(name)),
        key=lambda item: (source_depth.get(item, 0), item),
    ):
        if source_name in mapping:
            continue
        slot = source_slots.get(source_name)
        if not slot:
            continue
        for candidate in target_candidates.get(slot, []):
            if candidate in used_targets:
                continue
            mapping[source_name] = candidate
            used_targets.add(candidate)
            break
    return mapping


def canonical_bone_name(name: str) -> str:
    """Convert a GNM joint name to the app's Mesh2Motion-style canonical name."""
    raw = str(name)
    if raw == "hips":
        return "pelvis"
    if raw in ("left_eye", "right_eye"):
        side = "l" if raw.startswith("left") else "r"
        return f"eye_{side}"
    spine = re.fullmatch(r"spine_([1-9]\d*)", raw)
    if spine:
        return f"spine_{int(spine.group(1)):02d}"
    if raw == "neck":
        return "neck_01"
    if raw == "head":
        return "head"
    twist = re.fullmatch(r"(left|right)_(arm|elbow|leg|knee)_twist_(\d+)", raw)
    if twist:
        side = "l" if twist.group(1) == "left" else "r"
        part = {
            "arm": "upperarm",
            "elbow": "lowerarm",
            "leg": "thigh",
            "knee": "calf",
        }[twist.group(2)]
        return f"{part}_twist_{int(twist.group(3)):02d}_{side}"
    finger = re.fullmatch(
        r"(left|right)_hand_(thumb|index|middle|ring|pinky)_(\d+)", raw
    )
    if finger:
        side = "l" if finger.group(1) == "left" else "r"
        return f"{finger.group(2)}_{int(finger.group(3)):02d}_{side}"
    simple = {
        "left_shoulder": "clavicle_l",
        "right_shoulder": "clavicle_r",
        "left_arm": "upperarm_l",
        "right_arm": "upperarm_r",
        "left_elbow": "lowerarm_l",
        "right_elbow": "lowerarm_r",
        "left_hand": "hand_l",
        "right_hand": "hand_r",
        "left_leg": "thigh_l",
        "right_leg": "thigh_r",
        "left_knee": "calf_l",
        "right_knee": "calf_r",
        "left_foot": "foot_l",
        "right_foot": "foot_r",
        "left_toe_base": "ball_l",
        "right_toe_base": "ball_r",
    }
    return simple.get(raw, raw)
