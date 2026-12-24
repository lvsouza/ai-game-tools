# CLI API

HTTP contract between the `aigametools` CLI (Rust, in the AppImage) and the
container server (`src/ui/server.py`). The web UI uses the same API.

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

The client prints `log` lines, and on `done` downloads the artifacts.

### `POST /api/jobs/{id}/cancel`

Requests cancellation (running jobs are terminated; queued jobs are canceled).

### `POST /api/jobs/{id}/variations`

Appends a variation to an existing ARDY editor job (the same FIFO job queue).

### `DELETE /api/jobs/{id}/ardy-animations/{animationId}`

Removes one ARDY editor animation together with its variations, clips, reports
and published artifacts. Any final exported GLB is also invalidated/removed.
Returns `409` while the animation variation is queued or running. The editor
job and target model are kept, so a new empty tab can immediately continue in
the same job.

### `DELETE /api/jobs/{id}?delete_files=1`

Removes the job record. With `delete_files=1` (default) it also deletes the job
directory and artifacts inside the container workspace/outputs - never files the
user downloaded outside the container.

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

The Rust CLI does exactly this, mapping command flags to `values` with
`tools.json` and writing the downloaded artifacts to `-o`.
