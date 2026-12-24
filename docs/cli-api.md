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

### `GET /api/tools`

The whole `tools.json` contract (`version`, `categories`, `types`, `tools`).
Each tool declares `fields` (name, type, `arg`, positional, required), `output`,
`artifacts` and `exec` (engine used by the server).

## Files

### `POST /api/upload`

Raw body with `X-Filename: <percent-encoded name>`.

```json
{"path": "/data/workspace/.aigametools/uploads/<sha>-name.ext", "name": "name.ext", "size": 123}
```

Content is deduplicated by hash. The returned `path` is what a `file` field of a
job expects.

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
