# Python SDK (`import aigametools`)

Available only inside a container script run. Modules mirror tools.json:

  import aigametools
  from aigametools import image, model3d, mesh, rig, audio, animation, run

  job = aigametools.image.create(prompt="a red fox", seed=7)
  print(job.status, job.artifacts[0].path, job.artifacts[0].capabilities)

Discover everything:
  aigametools.tool_names()          # all tool ids
  aigametools.TOOLS                 # tool contract dict
  aigametools.help()                # SDK help index
  aigametools.help("image.create")  # generated tool reference
  aigametools.help("character")     # complete Character/GNM Python guide
  aigametools.call_tool("mesh.inspect", mesh="model.glb")

SDK modules:
  aigametools.deps                  # status/install/ensure/remove/cancel/pause/resume
  aigametools.assets                # list/search/latest/get asset history
  aigametools.jobs                  # global list/get/cancel/delete jobs
  aigametools.download(source, ...) # request host download (see scripts/artifacts)
  aigametools.downloads             # list host download requests
  aigametools.docs                  # packages() / show("PIL.Image") inline docs
  aigametools.run                   # python/ffmpeg/blender steps, publish, inspect
  aigametools.character             # experimental GNM characters (catalog/presets/controls/create)
  aigametools.audio|image|model3d|mesh|rig|animation  # generated tool modules

File/job fields accept Asset/Artifact/Job objects directly:
  asset = aigametools.assets.latest(type="model")
  job = aigametools.mesh.lod(mesh=asset, levels=2)

Function calls:
- Every tool field is a keyword argument (or a positional argument if the
  tool declares it as positional in tools.json).
- Extra keyword options:
    wait=True|False     wait for completion (default True)
    quiet=True|False    suppress job/step log forwarding to stderr
    timeout=SECONDS     wait timeout
    advanced="FLAGS"    raw engine flags appended to the job command
    raise_on_error=True raise JobError when a job/step fails
    pipeline_id="..."   explicit grouping id (defaults to current run id)
- Relative file paths are resolved from the script's project directory and
  sent as absolute container paths; `Asset`/`Artifact`/`Job` objects are
  resolved to their server artifact path/job id directly. Server validation
  inspects file content and enforces accept/requires_capabilities before
  queueing.

Job and Artifact handles:
  job.id, job.tool, job.status, job.error, job.values
  job.wait(timeout=None, quiet=None, raise_on_error=True)
  job.cancel()
  job.refresh()
  job.artifacts -> [Artifact]
  artifact.name, type, capabilities, size, primary, role, path, url, raw
  artifact.read_bytes(), artifact.download(dest=None)
  job.download(dest=None)

If a job result JSON report is an artifact, read it locally:
  report = json.loads(Path(job.artifacts[0].path).read_text())

Errors:
  aigametools.ApiError        HTTP/validation error before/around a request
  aigametools.JobError        job or step finished with error
  aigametools.JobCancelled    job or step was canceled
  aigametools.NotSupportedError  browser-only tool called in Python

Browser-only tools (rig.manual, animation.create) are not available in the
container SDK. Use `aigametools py --help tool <id>` for each tool's
generated reference and examples.
