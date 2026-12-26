# Blender / bpy scripting through run.blender

The orchestration Python process cannot import bpy (Blender has its own Python
and runtime under meshtools). Run a bpy script as an internal step:

  from aigametools import run
  step = run.blender(
      "adjust.py",
      args=["outputs/input.glb", "param"],
      outputs=["outputs/adjusted.glb"],
      wait=True,
      quiet=False,
  )

The server executes:

  blender --background --factory-startup --python-exit-code 1 \
          --python <project>/adjust.py -- <args...>

Rules:
- Script path and outputs are relative to the project directory (or absolute
  inside it). Output parent directories are created automatically.
- Read arguments after `--`:
    import bpy, sys
    args = sys.argv[sys.argv.index("--") + 1:]
- Typical script:
    import bpy
    from pathlib import Path
    src = sys.argv[sys.argv.index("--") + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    # edit scene ...
    bpy.ops.export_scene.gltf(filepath="outputs/result.glb")
- Declared outputs are returned as step artifacts (path/capabilities) and are
  not automatically put in asset history. Use `run.publish(...)` or write into
  the project `outputs/` directory to deliver files.
- Blender is part of the `meshtools` runtime:
    aigametools deps install meshtools
  Install it first from Python if needed:
    aigametools.deps.ensure("meshtools")

See also: aigametools py --help steps, aigametools help steps,
aigametools py --help examples bpy_adjust
