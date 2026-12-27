import json
from pathlib import Path

import aigametools

aigametools.deps.ensure("character")

catalog = aigametools.character.catalog()
identity = aigametools.character.controls("identity", "body")
pose = aigametools.character.controls("pose", "body")
print("identity_dim", identity["identity_dim"], "joints", pose["joint_count"])
print("groups", sorted(identity["identity_groups"]))
print("deform_joints", len(pose["deformation_joints"]))
print("skin tones", [item["id"] for item in aigametools.character.options()["skin_tones"]])

first = aigametools.character.create(
    preset="slim",
    seed=19,
    height=1.78,
    build=0.6,
    face=0.9,
    expression="smile_wide",
    expression_strength=0.65,
    skin_tone="light",
    eye_color="green",
    identity={"face_000": 0.8, "hand_003": -0.35},
    pose={"right_arm": [0.0, 0.0, 0.3], "left_arm": [0.0, 0.0, -0.3]},
    exports=["glb", "obj"],
)
print("first", first.status, [(a.name, a.capabilities) for a in first.artifacts])

recipe = next(a for a in first.artifacts if a.name.endswith("recipe.json"))
recipe_data = json.loads(Path(recipe.path).read_text(encoding="utf-8"))
print("recipe", recipe_data["preset"], recipe_data["seed"], len(recipe_data["identity"]))

reused = aigametools.character.create(
    recipe_file=recipe.path,
    expression="neutral",
    exports=["glb"],
)
print("reused", reused.status, [(a.name, a.capabilities) for a in reused.artifacts])

batch = [
    aigametools.character.create(
        preset="expressive",
        seed=100 + index,
        height=1.65 + 0.03 * index,
        wait=False,
    )
    for index in range(3)
]
for job in batch:
    job.wait()
    aigametools.download(job, dest="characters/")
    print("variation", job.id, job.status, [a.name for a in job.artifacts])
