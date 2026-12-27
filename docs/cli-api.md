# Container HTTP API

HTTP contract between the container server (`src/ui/server.py`) and its
clients: the Rust CLI (administration, `py` script runner, jobs/downloads), the
web UI and Python SDK scripts. Asset generation happens through the job API
from the web UI or Python scripts; the CLI no longer has generation commands.

- Base URL: `http://127.0.0.1:7860` (port from `~/.aigametools/.env`,
  overridable with `AIGAMETOOLS_API_URL`).
- No authentication: the service is bound to loopback only.
- JSON bodies and responses, except uploads/downloads and the job stream.
- Errors are `{"ok": false, "error": "message"}` with a 4xx/5xx status.

## Version

### `GET /api/cli/meta`

```json
{
  "api_version": 1,
  "server_version": "1.0.0-alpha.0",
  "server_commit": "4c9094f12345",
  "mode": "container",
  "tools_version": "1.0.0",
  "workspace": "/data/workspace",
  "outputs": "/data/workspace/.aigametools/outputs",
  "uploads": "/data/workspace/.aigametools/uploads",
  "data_dir": "/data/state"
}
```

`server_version` is the AIGameTools release version embedded in the container
image (from `VERSION` / `AIGAMETOOLS_VERSION`), `server_commit` is the build
revision and `tools_version` is the `tools.json` contract version.

The client refuses to run when `api_version` is newer than it understands and
asks the user to run `aigametools update`.

## Health and contract

### `GET /api/health`

Container information: application `version`, `commit`, `tools_version`, mode,
workspace, uploads/outputs, data and runtimes directories, disk usage, GPU
device (`gpu`, `vendor`, `arch`, `kfd`, `dri`, `nvidia`) and a dependency
summary. The CLI compares its own version with the container `version` and
warns when they differ.

### `GET /api/update`

Checks GitHub for a release newer than the running application version. The
server queries the GitHub Releases API at most once every 24 hours (including
pre-releases, since the alpha channel uses them), caches the result in
`<data_dir>/cache/update-check.json`, and silently falls back to the last
cached value when offline.

```json
{
  "current": "1.0.0-alpha.0",
  "latest": "1.0.0-alpha.1",
  "latest_tag": "v1.0.0-alpha.1",
  "update_available": true,
  "release_name": "AIGameTools v1.0.0-alpha.1",
  "release_url": "https://github.com/lvsouza/ai-game-tools/releases/tag/v1.0.0-alpha.1",
  "releases_url": "https://github.com/lvsouza/ai-game-tools/releases",
  "repo_url": "https://github.com/lvsouza/ai-game-tools",
  "published_at": "2026-12-24T12:00:00Z",
  "prerelease": true,
  "checked_at": 1790000000,
  "source": "github"
}
```

`source` is `github`, `cache`, `unavailable` or `disabled`
(`AIGAMETOOLS_DISABLE_UPDATE_CHECK=1`). `AIGAMETOOLS_UPDATE_REPO` overrides the
GitHub repository (`owner/name`) checked by the server.

### `GET /api/tools`

The whole `tools.json` contract (`version`, `categories`, `types`, `tools`).
Each tool declares `fields` (name, type, `arg`, positional, required), `output`,
`artifacts` and `exec` (engine used by the server).

## Files

### `POST /api/upload`

Raw body with `X-Filename: <percent-encoded name>`.

Optional query parameters `?tool=<tool_id>&field=<field_name>` validate the
uploaded content against the target field before returning.

```json
{
  "path": "/data/workspace/.aigametools/uploads/<sha>-name.ext",
  "name": "name.ext",
  "size": 123,
  "analysis": {
    "valid": true,
    "kind": "model",
    "format": "glb",
    "capabilities": ["model", "rigged"],
    "error": null,
    "details": {}
  }
}
```

Content is deduplicated by hash. The returned `path` is what a `file` field of a
job expects. `analysis` is derived from the actual file content (GLB/glTF
meshes/skins/animations, FBX structure, OBJ/PLY, image/audio signatures and
JSON parsing), not from the filename or client metadata. For example, an
unrigged GLB returns `["model"]` and a rigged one adds `"rigged"`.

### `POST /api/assets/attach`

Reuses a file from a job without copying: `{job_id, artifact}` or
`{job_id, field}`. Optional `target_tool` and `target_field` validate the file
against the destination field. The response includes `path`, `name`, `size`
and `analysis` (same shape as `/api/upload`). Incompatible content returns
`400` before anything is attached.

### `GET /api/jobs/{id}/files/{name}`

Downloads a published artifact. `?download=1` adds an attachment header.

### `GET /api/jobs/{id}/inputs/{field}`

Returns the input file used by a job (for `file` fields).

## Jobs

### `POST /api/jobs`

```json
{"tool": "image.create", "values": {"prompt": "a fox"}, "advanced": "--hires"}
```

`values` follows the tool fields in `tools.json`. `advanced` is a string of
extra engine flags appended to the last command. Returns the job snapshot
(status `queued`).

Before creating the job or putting it in the queue, the server inspects every
input file and validates it against the field's `accept` and
`requires_capabilities` (e.g. `animation.ardy.target` requires `model` +
`rigged`; animation sources require `model` + `animated`). The same validation
runs in `POST /api/jobs/{id}/variations`. Failures return `400` with a clear
message and create no job, `meta.json` or queue entry. Fields of type `job`
also require a compatible visible asset in the referenced job. Published
artifacts expose their inspected `capabilities` array.

### `GET /api/jobs`

`?limit=N&offset=N&terminal=1` - paginated summaries, newest first
(`{"jobs": [...], "total": N}`).

### `GET /api/jobs/{id}?since=N`

Job snapshot: `id`, `tool`, `title`, `status`, `queue_position`, `error`,
`artifacts`, `log` (entries with `n >= since`), `log_version`, `output`.

Statuses: `queued`, `running`, `done`, `error`, `canceled`, `interrupted`.

`progress` (when the engine reports it) is an object with `percent` (0-100,
`null` while indeterminate), `indeterminate`, `phase`, `phase_index`,
`phase_total`, `step`/`steps`, `rate`, `eta` (seconds; `eta_source` is
`engine` when the tool provided it, `estimate` otherwise) and `updated`.
Log entries produced by progress bars carry `"progress": true` so clients can
hide them from the log panel while keeping them in `stdout.log`/`stderr.log`.

### `GET /api/jobs/{id}/stream?since=N`

Newline-delimited JSON stream that ends when the job reaches a terminal state:

```
{"type":"snapshot","id":"...","tool":"image.create","title":"...","status":"queued","queue_position":1}
{"type":"log","n":0,"stream":"stdout","text":"loading model"}
{"type":"done","id":"...","status":"done","returncode":0,"error":null,"artifacts":[...]}
```

Clients print `log` lines, and on `done` can download the artifacts
(`aigametools jobs download`, `aigametools py -o`, or the SDK).

### `POST /api/jobs/{id}/cancel`

Requests cancellation (running jobs are terminated; queued jobs are canceled).

### `POST /api/jobs/{id}/variations`

Appends a variation to an existing ARDY editor job (the same FIFO job queue).

### `DELETE /api/jobs/{id}/ardy-animations/{animationId}`

Removes one ARDY editor animation together with its variations, clips, reports
and published artifacts. Any legacy combined export artifacts are also removed.
Returns `409` while the animation variation is queued or running. The editor
job and target model are kept, so a new empty tab can immediately continue in
the same job.

### `DELETE /api/jobs/{id}?delete_files=1`

Removes the job record. With `delete_files=1` (default) it also deletes the job
directory and artifacts inside the container workspace/outputs - never files the
user downloaded outside the container.

## Scripts (Python in the container)

`aigametools py <script.py|code>` (alias `--py`) uploads a project archive, runs it inside
the container with the `aigametools` Python SDK and streams raw output back in
real time. Script runs are outside the generation worker (one run at a time);
jobs and custom steps created by a script still use the serialized queue.

Complete user/agent documentation is available offline from the CLI:
  aigametools help overview|runtimes|queue|scripts|sdk|steps|artifacts|env|errors|examples
  aigametools py --help
  aigametools py --help tool <tool_id>
  aigametools py --help examples [name]
This HTTP contract is the low-level reference; the help topics are generated
from the same `tools.json`, `dependencies.json` and help files.

### `POST /api/scripts`

Body is `application/x-aigametools-project`: a 4-byte big-endian metadata
length, UTF-8 JSON metadata and a project archive (repeated entries of
`u32 path length + path + u64 data length + data`). Metadata fields:
`script` (relative path), `args`, `with` (extra pip packages),
`requirements` (relative path), `offline`, `no_install`, `quiet`, `timeout`,
`memory_mb`, `cpu`. Returns the run snapshot (`status: queued`).

### `GET /api/scripts` / `GET /api/scripts/{id}`

List and run snapshot. The snapshot includes `status`, `exit_code`, `error`,
`pipeline_id` (the run id), `artifacts` and `jobs` (only the real tool jobs
created by the script; internal steps are not jobs and are not listed here).

### `GET /api/scripts/{id}/stream?since=N`

NDJSON stream with raw base64 chunks and a terminal `done` event:

```
{"type":"chunk","n":0,"stream":"stdout","data":"aGVsbG8K"}
{"type":"chunk","n":1,"stream":"stderr","data":"ZXJyCg=="}
{"type":"done","id":"...","status":"done","exit_code":0,"error":null,"artifacts":[...]}
```

The `n` sequence numbers allow reconnects with `?since=N`; chunks preserve
partial lines, `\r`, ANSI sequences and arbitrary bytes.

### `POST /api/scripts/{id}/cancel` / `DELETE /api/scripts/{id}`

Cancels the script process group and linked pending jobs/steps, or removes a
terminal run (`?delete_files=1` by default).

### `POST /api/scripts/{id}/steps`

Creates an **internal step task** in the same serialized FIFO lane as jobs
(`queue.lock`), so steps and jobs execute in arrival order and only one heavy
task runs at a time. Steps are not jobs and never appear in `/api/jobs`,
`/api/assets` or the history. Kinds:

- `python`: `{code}` or `{script}` + `args` + `outputs`;
- `ffmpeg`: `{args}` + `outputs`;
- `blender`: `{script}` (bpy script) + `args` + `outputs`, executed with the
  Blender installed in the `meshtools` runtime.

Follow an internal step through `GET /api/scripts/{id}/steps/{step_id}` and
`GET /api/scripts/{id}/steps/{step_id}/stream` (same `snapshot`/`log`/`done`
events as jobs); cancel it with `POST /api/scripts/{id}/steps/{step_id}/cancel`.
Declared outputs stay in the script project and are returned as step artifacts
with inspected `capabilities`; they are not auto-published into `outputs/` or
the asset history. Only real tool jobs created by the script are registered in
the job history with `pipeline_id = run id`.

### `POST /api/scripts/{id}/downloads`

Registers a host download request for the run: `{source, dest?, name?}`.
`source` identifies a job artifact (`{job_id, artifact?}`), run artifact
(`{run_id, artifact?}`) or project file (`{path}`). `dest` is a safe relative
path under the host output root (CLI `py` cwd by default, or `-o/--output DIR`).
Returns `{id, dest, name, size, url}`; the run snapshot and terminal stream
event include the list in `downloads`.

`GET /api/scripts/{id}/downloads` lists requests; 
`GET /api/scripts/{id}/downloads/{download_id}/file` streams the file.

### `POST /api/scripts/{id}/artifacts`

Publishes a file produced directly by the script inside the run project:
`{path, name?, type?, title?}`. The server copies it to `outputs/`, inspects the
content, and records it as a run artifact (`/api/scripts/{id}/files/{name}`).
Files under `outputs/` in the project are also auto-published on success.

### `GET /api/assets`

Supports `limit`, `offset`, `filter`/`type` (image/audio/model/file),
`favorites`, `tool`, `capability`, `q`/`search`, `pipeline_id`,
`has_artifacts=1` and `all_artifacts=1`. Returns job summaries with artifacts;
`all_artifacts=1` includes non-internal `file` artifacts (e.g. JSON reports).
Python `aigametools.assets.list()/search()/latest()/get()` uses this endpoint.

### `POST /api/assets/inspect`

Inspects an existing allowed file (`{path}`) and returns
`{path, analysis}` using the same content-based inspection as job validation.

### SDK highlights (`import aigametools`)

```python
import aigametools
from aigametools import run

job = aigametools.image.create(prompt="a red fox", seed=7)
print(job.artifacts[0].path)

step = run.python("from pathlib import Path; Path('outputs/x.txt').write_text('ok')",
                  outputs=["outputs/x.txt"])
run.publish("outputs/x.txt", title="Result")
run.ffmpeg(input=job.artifacts[0].path, output="outputs/small.png", args=["-vf", "scale=64:-1"])
run.blender("adjust.py", outputs=["outputs/adjusted.glb"])
```

Tool functions are generated from `tools.json`; each accepts the tool fields as
keyword (or positional) arguments plus `wait`, `quiet`, `timeout`, `advanced`,
`raise_on_error` and `pipeline_id`. Jobs created by a script inherit
`pipeline_id = run id` and remain visible independently in history/UI.

Additional Python modules:
- `aigametools.deps` — `status/install/ensure/remove/cancel/pause/resume`;
- `aigametools.assets` — asset history list/search/latest/get;
- `aigametools.download(source, dest)` / `aigametools.downloads` — host download
  requests materialized by the CLI `py` command;
- `aigametools.docs` — `packages()` and `show("PIL.Image")` inline docs;
- `aigametools.jobs` — global job list/get/cancel/delete.
- `aigametools.character` — experimental Google GNM characters: `catalog`/`presets`/`controls`/`identity_names`/`expression_names`/`joint_names`/`options`/`create` (web UI and Python SDK; `deps.ensure("character")`). Complete guide: `docs/character-python.md` or `aigametools.help("character")`.
- `aigametools.vegetation` — TreeGen Studio: `catalog` (`scope=all|plants|rocks|scenery`)/`schema`/`preset`/`kinds`/`catalog_scopes`, `create` for any single catalog object, `ground` for scenic grass/ground tiles, `BranchSketch`/`PaintSet`/`ShaderGraph` authoring helpers, plus `lods`/`engine`/`maps`/`rig`/`shader_graph`/`leaves`/`growth`/`collision`/`atlas`/`sprites`/`snapshot` jobs (`deps.ensure("treegen", parts="runtime")`).
`Asset`/`Artifact`/`Job` objects are accepted directly in tool file/job fields.

## Dependencies

### `GET /api/dependencies?since=N`

Status of every runtime/model package (`tools[]` with `status`, `parts`,
`installed_size`, `total_size`), the running operations, the `queue` and recent
`history`.

- `operations[]` lists every active install/remove operation (they run in
  parallel; each has its own `id`, `tool`, `parts`, `status`, `progress`,
  `logs` since `N` and `log_seq`).
- `active` is kept for compatibility and holds the first item of `operations`
  (or `null`).
- `queue[]` holds operations waiting for a required dependency or a paused one.

### `POST /api/dependencies/{tool}/install`

```json
{"parts": "runtime,models", "token": "optional HF token"}
```

Starts an installation (or returns the current state when those parts are
already queued/running). Required tools are queued first and the dependent waits
for them.

### `POST /api/dependencies/{tool}/remove`

`{"parts": "all", "purge": false}`

Returns `400` with the reason when a dependent is still installed (or
downloading): a shared package (e.g. Qwen3-4B) can only be removed after its
dependents (FLUX, TRELLIS, Local AI runtime...) are removed.

### `POST /api/dependencies/{tool}/{cancel|pause|resume}`

Controls every active/queued operation of that tool.

### `POST /api/dependencies/operations/{opId}/{cancel|pause|resume}`

Controls one operation by id (used by the UI for parallel downloads).

## End-to-end example

```bash
PORT=7860
BASE=http://127.0.0.1:$PORT

# 1. upload an input image
PATH_IN=$(curl -sS -X POST --data-binary @photo.png \
  -H 'X-Filename: photo.png' "$BASE/api/upload" | python3 -c 'import json,sys;print(json.load(sys.stdin)["path"])')

# 2. create the job
JOB=$(curl -sS -X POST "$BASE/api/jobs" -H 'Content-Type: application/json' \
  -d "{\"tool\":\"model3d.create\",\"values\":{\"image\":\"$PATH_IN\"}}" \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["id"])')

# 3. follow it
curl -sS -N "$BASE/api/jobs/$JOB/stream"

# 4. download the artifacts listed in the final "done" event
curl -sS -O -J "$BASE/api/jobs/$JOB/files/<artifact-name>"
```

The Python SDK does exactly this for tool calls, mapping keyword arguments to
`values` from `tools.json`; `aigametools py -o` downloads the published
artifacts.
