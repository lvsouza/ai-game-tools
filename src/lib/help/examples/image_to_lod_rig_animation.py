"""End-to-end game asset pipeline with Python jobs, internal steps and bpy."""
import json
from pathlib import Path

import aigametools
from aigametools import run

# 1. Image -> textured 3D model
image = aigametools.image.create(
    prompt="a stylized young adventurer, full body, A-pose, game asset, studio lighting",
    width=512,
    height=512,
    steps=4,
    quiet=True,
)
model = aigametools.model3d.create(
    image=image.artifacts[0].path,
    pipeline="512",
    steps=8,
    decimation=50000,
    quiet=True,
)

# 2. Inspect -> accept or retry
report = json.loads(Path(aigametools.mesh.inspect(
    mesh=model.artifacts[0].path, quiet=True
).artifacts[0].path).read_text())
print("inspect:", report.get("stats", {}))

# 3. Cleanup + LODs
clean = aigametools.mesh.cleanup(mesh=model.artifacts[0].path, quiet=True)
lods = aigametools.mesh.lod(mesh=clean.artifacts[0].path, levels=2, quiet=True)

# 4. Rig + animation (ARDY) on the cleaned model
rig = aigametools.rig.create(input=clean.artifacts[0].path, quiet=True)
animated = aigametools.animation.ardy(
    target=rig.artifacts[0].path,
    prompt="A person walks forward in a relaxed, natural gait.",
    duration=3.0,
    quiet=True,
)

# 5. Blender/bpy internal step for a final validation report
(Path("bpy_stats.py")).write_text(
    "import bpy, json, sys\n"
    "from pathlib import Path\n"
    "src = sys.argv[sys.argv.index('--') + 1]\n"
    "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
    "bpy.ops.import_scene.gltf(filepath=src)\n"
    "report = {'objects': len(bpy.context.scene.objects)}\n"
    "Path('outputs/bpy_report.json').write_text(json.dumps(report))\n"
)
bpy = run.blender("bpy_stats.py", args=[animated.artifacts[0].path],
                  outputs=["outputs/bpy_report.json"], quiet=True)

print("lods:", [a.name for a in lods.artifacts])
print("animated:", animated.status, animated.artifacts[0].name)
print("bpy:", bpy.status, bpy.artifacts[0].path)
