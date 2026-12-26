"""Run a bpy script inside Blender through an internal step."""
import json
from pathlib import Path

import aigametools
from aigametools import run

model = aigametools.mesh.cleanup(mesh="model.glb", quiet=True)
Path("adjust.py").write_text(
    "import bpy, json, sys\n"
    "from pathlib import Path\n"
    "src = sys.argv[sys.argv.index('--') + 1]\n"
    "bpy.ops.wm.read_factory_settings(use_empty=True)\n"
    "bpy.ops.import_scene.gltf(filepath=src)\n"
    "bpy.ops.export_scene.gltf(filepath='outputs/adjusted.glb')\n"
    "print('bpy export ok', flush=True)\n"
)
step = run.blender(
    "adjust.py",
    args=[model.artifacts[0].path],
    outputs=["outputs/adjusted.glb"],
    quiet=True,
)
report = run.inspect("outputs/adjusted.glb")
print("step:", step.status, step.artifacts[0].capabilities)
print("inspect:", json.dumps(report["analysis"], indent=2))
run.publish("outputs/adjusted.glb", type="model", title="Blender adjusted model")
