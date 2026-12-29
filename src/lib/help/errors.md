# Errors, exit codes and troubleshooting

CLI exit codes:
  0    success
  1    general error / tool job failure
  124  script timed out
  130  canceled (Ctrl-C / cancel)
  N    Python script raised SystemExit(N) or exited N
  (job commands: 1 on failed job, 130 on canceled job)

CLI/SDK error types:
  ApiError            HTTP 4xx/5xx or validation error; message comes from server
  JobError            job or internal step ended with status error/interrupted
  JobCancelled        job/step was canceled
  NotSupportedError   browser-only tool (rig.manual, animation.create) called
  FileNotFoundError / Python exceptions appear in tracebacks in real time

Common problems:
- "container API not reachable": run `aigametools setup` / `aigametools info`.
- "runtime is not installed": `aigametools deps install <runtime>` (see
  `aigametools help runtimes` and `aigametools py --help tool <tool_id>`).
- "File ... is not compatible ...: missing model/rigged/animated": inspect
  `run.inspect(path)` or `aigametools help artifacts`; upload the matching asset.
- "Invalid image/audio artifact": run.publish with explicit type requires
  valid content; omit type for generic files or fix the file.
- "could not map ARDY/source bones to target rig": use a rigged model with a
  compatible humanoid skeleton; see `aigametools py --help tool animation.ardy`.
- "meshtools runtime is not installed" for run.blender: install `meshtools`.
- "meshtools Python runtime with meshopt is missing": reinstall the `meshtools`
  runtime so GLBs using `EXT_meshopt_compression` can be decompressed.
- pip install fails: check network; for offline use local wheels and --offline;
  --no-install requires a cached environment.
- Timeout: increase --timeout; canceled run has status canceled and exit 130.
- Step outputs missing: declared paths must be created by the step (relative
  to project root) before the process exits; parent dirs are created for you.
- History/assets: script runs and steps never appear there; only real tool
  jobs do (with pipeline_id = run id). See `aigametools help queue`.

Debugging tips:
- `aigametools py --help scripts`
- `aigametools py --help steps`
- `aigametools py --help examples`
- Print JSON reports with `run.inspect(...)` and validation loops.
- Use `--quiet` only to hide job logs; do not hide your own errors.
