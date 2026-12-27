# Examples

Per-tool examples are generated from tools.json and shown by:
  aigametools help <group> <action>
  aigametools py --help tool <tool_id>

Full chained Python examples are available via:
  aigametools py --help examples              # list
  aigametools py --help examples <name>       # print one
  aigametools py --help examples all          # print all

Available example scripts:
  audio_trim.py                 speech -> ffmpeg trim -> publish
  image_to_lod_rig_animation.py image -> model3d -> inspect -> cleanup -> LOD
                                -> rig -> animation -> bpy -> manifest
  model_shape_texture.py        model3d.shape -> texture(source_job) -> cleanup
  validation_loop.py            generate -> inspect -> retry loop -> publish
  queue_fifo.py                 wait=False ordering + external jobs
  bpy_adjust.py                 run.blender bpy report step
  requirements_offline.py       requirements.txt / --with / --offline
  deps_assets_downloads.py      deps.ensure, assets history, host download
  errors_and_retry.py           error handling, timeout, retries
  character_create.py           GNM character create (body + head)
  character_workflow.py         controls discovery, recipe reuse, batch, downloads

Each script runs with:
  aigametools py <file> --project <dir> -o out/
