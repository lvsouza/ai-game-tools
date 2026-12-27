# Artifacts and validation

Three kinds of outputs:

1. Job artifacts
   - Produced by real tool jobs (image.create, mesh.cleanup, rig.create, ...).
   - The server validates inputs and inspects published outputs
     (kind/format/capabilities) before exposing them.
   - Jobs and their artifacts are visible in /api/jobs, /api/assets, history
     and the web UI.
   - Download: `aigametools py -o/--output DIR` (default: cwd where CLI runs),
     or `aigametools jobs download ID` / Python `aigametools.download(asset, dest)`.
   - History query from Python: `aigametools.assets.list/search/latest/get`.
   - `DELETE /api/jobs/{id}` removes the job record and container files
     (`?delete_files=0` keeps files).

2. Step artifacts (internal run steps)
   - Returned to the Python SDK as step.artifacts (path, name, type, size,
     capabilities); declared paths stay in the run project.
   - Not registered in jobs/assets/history and not copied to workspace outputs.
   - Use `run.publish` or write to the project `outputs/` directory to expose
     them for download.

3. Run artifacts (direct script outputs)
   - `run.publish(path, ...)` publishes inside the current run; files under
     the project `outputs/` directory are auto-published on successful exit.
   - Listed in GET /api/scripts/{id} (`artifacts`) and downloadable from
     /api/scripts/{id}/files/{name}.
   - `aigametools py -o/--output DIR` downloads them at the end (default: cwd), unless --no-download.
   - `aigametools.download(asset, dest="sub/file")` registers an explicit host
     download request; dest is relative to the output root.
   - They are run outputs, not job history/assets entries.

Content validation:
- File fields declare `accept` (extensions/MIME-like kinds) and
  `requires_capabilities` (image, audio, model, rigged, animated, json).
- The server inspects actual bytes (GLB/glTF/FBX/OBJ/PLY, image/audio
  signatures, JSON) before creating a job; invalid files return 400 before
  queueing. The same check applies to `run.publish` with an explicit type.
- Artifacts expose `capabilities` so chained tools can verify compatibility
  (e.g., animation needs model+rigged; animated source needs model+animated).

Output naming/download rules (`aigametools py` and `aigametools jobs download`):
- `-o` omitted: download into cwd (`./`).
- `-o DIR/` (or existing directory): each artifact by its published name.
- `-o file.ext`: primary artifact at that path, others beside it.
- `--force` overwrites existing files; `--no-download` skips downloading.
