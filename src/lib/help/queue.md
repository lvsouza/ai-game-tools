# Queue, jobs, script runs and history

The server has ONE generation worker and one FIFO queue (plus a file lock
`queue.lock` for cross-process serialization). Only one heavy task runs at a
time: no two models or GPU jobs execute in parallel.

Two execution lanes:

1. Heavy lane (FIFO worker):
   - real tool jobs created by the web UI, HTTP API or a Python script;
   - internal script steps (run.python / run.ffmpeg / run.blender).
   Every item is enqueued at the moment it is created and runs after all items
   that arrived earlier. A script can enqueue multiple jobs with wait=False;
   they keep arrival order.

2. Script orchestration lane:
   - ScriptManager runs at most one Python script run at a time;
   - the script process does not occupy the generation worker;
   - it can submit jobs/steps and wait for them without deadlocking;
   - it has CPU affinity/memory/time limits and no visible GPU; heavy work
     must be submitted as tool jobs or internal steps.

History/assets rules:
- A script run is NOT a job and is not in asset history; it lives in
  `/api/scripts` only.
- Real tool jobs created by a script are normal jobs, appear independently in
  history/assets/UI, and carry pipeline_id = run id.
- Internal steps are not jobs: they never appear in `/api/jobs`, `/api/assets`,
  asset history or UI job cards. They have internal endpoints under
  `/api/scripts/{run}/steps/{step}` for logs/status and are cancelled with the
  run.
- Job artifacts are registered in the job output/asset flow with content
  inspection and capabilities.
- Step outputs are returned to the Python SDK and stay in the run project; they
  are not automatically published into the asset history.
- Direct script outputs published with run.publish(...) or written under the
  project `outputs/` directory are run artifacts (downloadable via
  `aigametools py -o`), not job history entries.

Cancellation/timeout:
- Ctrl-C in `aigametools py` cancels the script run and its linked
  pending/running jobs and internal steps.
- A script timeout kills the process group and marks the run as error (124).
- Canceling a job uses /api/jobs/{id}/cancel; a running process receives
  SIGTERM and is killed after a grace period.
