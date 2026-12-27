"""Unit tests for canonical bone mapping and SkinTokens canonicalization."""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "src" / "tools" / "mesh-tools" / "runtime" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import bone_mapping as bm  # noqa: E402

SKIN_SCRIPTS = ROOT / "src" / "tools" / "skin-tokens" / "runtime" / "scripts"
CANONICALIZER_PATH = SKIN_SCRIPTS / "canonicalize_glb.py"


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GNM_NAMES = [
    "hips", "spine_1", "spine_2", "spine_3", "neck", "head",
    "left_shoulder", "left_arm", "left_elbow", "left_hand",
    "left_hand_thumb_1", "left_hand_index_1",
    "left_leg", "left_knee", "left_foot", "left_toe_base",
    "right_shoulder", "right_arm", "right_elbow", "right_hand",
    "right_hand_thumb_1", "right_hand_index_1",
    "right_leg", "right_knee", "right_foot", "right_toe_base",
]
GNM_PARENTS = {
    "spine_1": "hips", "spine_2": "spine_1", "spine_3": "spine_2",
    "neck": "spine_3", "head": "neck",
    "left_shoulder": "spine_3", "left_arm": "left_shoulder",
    "left_elbow": "left_arm", "left_hand": "left_elbow",
    "left_hand_thumb_1": "left_hand", "left_hand_index_1": "left_hand",
    "left_leg": "hips", "left_knee": "left_leg", "left_foot": "left_knee",
    "left_toe_base": "left_foot",
    "right_shoulder": "spine_3", "right_arm": "right_shoulder",
    "right_elbow": "right_arm", "right_hand": "right_elbow",
    "right_hand_thumb_1": "right_hand", "right_hand_index_1": "right_hand",
    "right_leg": "hips", "right_knee": "right_leg", "right_foot": "right_knee",
    "right_toe_base": "right_foot",
}

ARDY_NAMES = [
    "Hips", "Spine1", "Spine2", "Chest", "Neck1", "Neck2", "Head",
    "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand",
    "LeftHandThumb1", "LeftHandIndex1",
    "LeftLeg", "LeftShin", "LeftFoot", "LeftToeBase",
    "RightShoulder", "RightArm", "RightForeArm", "RightHand",
    "RightLeg", "RightShin", "RightFoot", "RightToeBase",
]
ARDY_PARENTS = {
    "Spine1": "Hips", "Spine2": "Spine1", "Chest": "Spine2",
    "Neck1": "Chest", "Neck2": "Neck1", "Head": "Neck2",
    "LeftArm": "LeftShoulder", "LeftForeArm": "LeftArm", "LeftHand": "LeftForeArm",
    "LeftHandThumb1": "LeftHand", "LeftHandIndex1": "LeftHand",
    "LeftLeg": "Hips", "LeftShin": "LeftLeg", "LeftFoot": "LeftShin",
    "LeftToeBase": "LeftFoot",
    "RightArm": "RightShoulder", "RightForeArm": "RightArm", "RightHand": "RightForeArm",
    "RightLeg": "Hips", "RightShin": "RightLeg", "RightFoot": "RightShin",
    "RightToeBase": "RightFoot",
}

CATALOG_NAMES = [
    "root", "pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head",
    "clavicle_l", "upperarm_l", "lowerarm_l", "hand_l",
    "thumb_01_l", "index_01_l",
    "thigh_l", "calf_l", "foot_l", "ball_l",
    "clavicle_r", "upperarm_r", "lowerarm_r", "hand_r",
    "thigh_r", "calf_r", "foot_r", "ball_r",
]
CATALOG_PARENTS = {
    "pelvis": "root", "spine_01": "pelvis", "spine_02": "spine_01",
    "spine_03": "spine_02", "neck_01": "spine_03", "head": "neck_01",
    "clavicle_l": "spine_03", "upperarm_l": "clavicle_l",
    "lowerarm_l": "upperarm_l", "hand_l": "lowerarm_l",
    "thumb_01_l": "hand_l", "index_01_l": "hand_l",
    "thigh_l": "pelvis", "calf_l": "thigh_l", "foot_l": "calf_l", "ball_l": "foot_l",
    "clavicle_r": "spine_03", "upperarm_r": "clavicle_r",
    "lowerarm_r": "upperarm_r", "hand_r": "lowerarm_r",
    "thigh_r": "pelvis", "calf_r": "thigh_r", "foot_r": "calf_r", "ball_r": "foot_r",
}


class BoneMappingTests(unittest.TestCase):
    def test_gnm_aliases_are_resolved(self) -> None:
        self.assertEqual(bm.slot_for_bone("left_elbow"), "left_forearm")
        self.assertEqual(bm.slot_for_bone("left_knee"), "left_leg")
        self.assertEqual(bm.slot_for_bone("left_leg", "hips"), "left_upleg")
        self.assertEqual(bm.slot_for_bone("LeftLeg", "Hips"), "left_upleg")
        self.assertEqual(bm.slot_for_bone("LeftShin", "LeftLeg"), "left_leg")
        self.assertEqual(bm.slot_for_bone("left_hand_thumb_1"), "left_thumb_1")
        self.assertEqual(bm.slot_for_bone("Chest"), "spine3")
        self.assertEqual(bm.slot_for_bone("mixamorig:LeftForeArm"), "left_forearm")
        self.assertEqual(bm.slot_for_bone("J_Bip_L_LowerArm"), "left_forearm")

    def test_ardy_to_gnm_mapping_is_complete_and_unique(self) -> None:
        mapping = bm.auto_map(ARDY_NAMES, GNM_NAMES, ARDY_PARENTS, GNM_PARENTS)
        expected = {
            "Hips": "hips",
            "Spine1": "spine_1",
            "Spine2": "spine_2",
            "Chest": "spine_3",
            "Neck1": "neck",
            "Head": "head",
            "LeftShoulder": "left_shoulder",
            "LeftArm": "left_arm",
            "LeftForeArm": "left_elbow",
            "LeftHand": "left_hand",
            "LeftLeg": "left_leg",
            "LeftShin": "left_knee",
            "LeftFoot": "left_foot",
            "LeftToeBase": "left_toe_base",
            "RightArm": "right_arm",
            "RightForeArm": "right_elbow",
            "RightLeg": "right_leg",
            "RightShin": "right_knee",
            "RightFoot": "right_foot",
            "RightToeBase": "right_toe_base",
        }
        for source, target in expected.items():
            self.assertEqual(mapping.get(source), target, source)
        self.assertEqual(mapping.get("LeftHandThumb1"), "left_hand_thumb_1")
        self.assertEqual(mapping.get("LeftHandIndex1"), "left_hand_index_1")
        self.assertEqual(mapping.get("RightToeBase"), "right_toe_base")
        self.assertNotIn("Neck2", mapping)
        self.assertEqual(len(set(mapping.values())), len(mapping))

    def test_catalog_to_gnm_mapping_is_complete_and_unique(self) -> None:
        mapping = bm.auto_map(CATALOG_NAMES, GNM_NAMES, CATALOG_PARENTS, GNM_PARENTS)
        self.assertEqual(mapping.get("pelvis"), "hips")
        self.assertEqual(mapping.get("spine_03"), "spine_3")
        self.assertEqual(mapping.get("thigh_l"), "left_leg")
        self.assertEqual(mapping.get("calf_l"), "left_knee")
        self.assertEqual(mapping.get("ball_l"), "left_toe_base")
        self.assertEqual(mapping.get("upperarm_l"), "left_arm")
        self.assertEqual(mapping.get("lowerarm_l"), "left_elbow")
        self.assertEqual(len(set(mapping.values())), len(mapping))

    def test_gnm_to_canonical_mapping(self) -> None:
        names = {name: bm.canonical_bone_name(name) for name in GNM_NAMES}
        self.assertEqual(names["hips"], "pelvis")
        self.assertEqual(names["spine_1"], "spine_01")
        self.assertEqual(names["left_elbow"], "lowerarm_l")
        self.assertEqual(names["left_knee"], "calf_l")
        self.assertEqual(names["left_toe_base"], "ball_l")
        self.assertEqual(names["left_hand_thumb_1"], "thumb_01_l")

    def test_skin_tokens_canonicalizer_labels_bones(self) -> None:
        module = _load_module(CANONICALIZER_PATH, "canonicalize_glb_test")
        doc = _synthetic_humanoid_doc()
        roles, info = module.label_skeleton(doc)
        self.assertEqual(info["status"], "ok", info)
        names = {doc["nodes"][bone_id]["name"]: role for bone_id, role in roles.items()}
        self.assertEqual(names["bone_0"], "pelvis")
        self.assertEqual(names["bone_1"], "spine_01")
        self.assertEqual(names["bone_5"], "head")
        self.assertEqual(names["bone_7"], "upperarm_l")
        self.assertEqual(names["bone_8"], "lowerarm_l")
        self.assertEqual(names["bone_9"], "hand_l")
        self.assertEqual(names["bone_44"], "thigh_l")
        self.assertEqual(names["bone_45"], "calf_l")
        self.assertEqual(names["bone_46"], "foot_l")
        self.assertEqual(names["bone_47"], "ball_l")
        self.assertEqual(len(info["missing"]), 0)
        canonical = dict(doc)
        canonical["nodes"] = [dict(node) for node in doc["nodes"]]
        for index, node in enumerate(canonical["nodes"]):
            if index in roles:
                node["name"] = roles[index]
        roles2, info2 = module.label_skeleton(canonical)
        self.assertEqual(info2["status"], "already-named")
        self.assertEqual(roles2, {})


def _synthetic_humanoid_doc() -> dict:
    nodes: list[dict] = []

    def add(name: str, parent: int | None, translation: list[float]) -> int:
        index = len(nodes)
        node = {"name": name, "translation": translation}
        nodes.append(node)
        if parent is not None:
            nodes[parent].setdefault("children", []).append(index)
        return index

    hips = add("bone_0", None, [0, 0.9, 0])
    spine1 = add("bone_1", hips, [0, 0.1, 0])
    spine2 = add("bone_2", spine1, [0, 0.12, 0])
    spine3 = add("bone_3", spine2, [0, 0.1, 0])
    neck = add("bone_4", spine3, [0, 0.12, 0])
    head = add("bone_5", neck, [0, 0.1, 0])

    def add_arm(side: str, sign: float) -> list[int]:
        shoulder = add(f"bone_{side}_shoulder", spine3, [sign * 0.05, 0.05, 0])
        upper = add(f"bone_{side}_upper", shoulder, [sign * 0.12, 0, 0])
        lower = add(f"bone_{side}_lower", upper, [sign * 0.12, -0.08, 0])
        hand = add(f"bone_{side}_hand", lower, [sign * 0.08, -0.06, 0])
        for finger_index in range(5):
            root = add(
                f"bone_{side}_f{finger_index}_0",
                hand,
                [sign * 0.05, -0.03, 0.03 - finger_index * 0.015],
            )
            mid = add(f"bone_{side}_f{finger_index}_1", root, [sign * 0.015, 0, 0])
            add(f"bone_{side}_f{finger_index}_2", mid, [sign * 0.012, 0, 0])
        return [shoulder, upper, lower, hand]

    add_arm("l", 1.0)
    add_arm("r", -1.0)

    def add_leg(side: str, sign: float) -> list[int]:
        thigh = add(f"bone_{side}_thigh", hips, [sign * 0.09, -0.05, 0])
        calf = add(f"bone_{side}_calf", thigh, [0, -0.4, 0])
        foot = add(f"bone_{side}_foot", calf, [0, -0.4, 0])
        ball = add(f"bone_{side}_ball", foot, [0, -0.06, 0.1])
        return [thigh, calf, foot, ball]

    add_leg("l", 1.0)
    add_leg("r", -1.0)
    joint_ids = list(range(len(nodes)))
    for index, node in enumerate(nodes):
        node["name"] = f"bone_{index}"
    return {
        "asset": {"version": "2.0"},
        "nodes": nodes,
        "skins": [{"joints": joint_ids}],
    }


if __name__ == "__main__":
    unittest.main()
