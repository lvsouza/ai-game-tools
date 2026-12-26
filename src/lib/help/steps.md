# Advanced script steps: run.python, run.ffmpeg, run.blender

Steps are internal tasks of a script run. They are NOT jobs: they never appear
in /api/jobs, /api/assets, history or UI job cards. They still enter the same
serialized FIFO worker queue as tool jobs, so ordering and the "one heavy task
at a time" rule apply to them too.

  from aigametools import run

  run.python(code="...", args=None, outputs=None, wait=True, quiet=None,
             timeout=None, title=None, raise_on_error=True)
  run.python(script="tool.py", args=["a"], outputs=["outputs/out.txt"])

  run.ffmpeg(input="in.wav", output="outputs/trimmed.wav",
             args=["-ss", "0", "-t", "2.5"], outputs=None)

  run.blender("adjust.py", args=["param"], outputs=["outputs/adjusted.glb"])

  run.inspect(path)       -> server content analysis (kind/format/capabilities)
  run.publish(path, type=None, name=None, title=None)
  run.list_jobs()         -> real tool jobs of this run (not steps)
  run.step(kind, payload) -> generic step (advanced)

Outputs:
- `outputs` paths are resolved inside the project. Parent directories are
  created automatically.
- After success, each declared output must exist; otherwise the step fails.
- Step artifacts are returned by the SDK (artifacts[].path/capabilities) and
  stay inside the run project. They are NOT copied to workspace outputs or
  the asset history automatically.
- To deliver results to the user/CLI, either write them under the project
  `outputs/` directory (auto-published at successful run end) or call
  `run.publish(path, ...)`.
- Publishing with explicit `type="image"|"audio"|"model"` validates content via
  the same inspection as job inputs and raises ApiError on mismatch.

bpy / Blender:
- The orchestration Python process is system Python 3.12 and cannot import bpy.
- `run.blender("script.py", ...)` runs Blender 4.5.9 from the installed
  `meshtools` runtime:
    blender --background --factory-startup --python-exit-code 1
            --python <script> -- <args...>
- The bpy script runs with cwd = project root; write outputs to declared paths.
- Python arguments are passed after `--`; read them with
  sys.argv[sys.argv.index("--") + 1:].
- If Blender is not installed:
    aigametools deps install meshtools
- Example bpy script:
    import bpy, sys, json
    from pathlib import Path
    src = sys.argv[sys.argv.index("--") + 1]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    Path("outputs/stats.json").write_text(json.dumps(
        {"objects": len(bpy.context.scene.objects)}))

See also:
  aigametools --py --help examples
  aigametools help artifacts
  aigametools help queue
