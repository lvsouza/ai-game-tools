# Web UI (`serve` / `--serve`)

`skintokensrig serve` (or `skintokensrig --serve`) starts the Gradio interface from the
installed copy. It uses the same engine and weights as the CLI.

```sh
skintokensrig serve                          # 127.0.0.1:7860
skintokensrig serve --host 0.0.0.0 --port 7860
skintokensrig --serve --port 8080
```

## What the UI offers

- **Upload** one or more `.glb`/`.obj`/`.fbx` meshes.
- **Model checkpoint / HF path** selectors (the embedded checkpoint is preselected).
- **Generation parameters**: `top_k`, `top_p`, `temperature`, `repetition_penalty`,
  `num_beams`.
- **Use skeleton** — only generate skin for an input that already has a skeleton.
- **Use transfer** — keep the original texture and scale (recommended; on by default in
  `rig`, a checkbox in the UI).
- **Use postprocess** — voxel-based skin refinement.
- **Load Model** — preloads the checkpoint; **Run** — rigs the uploaded meshes and
  returns a downloadable GLB.

## Behaviour

- One generation runs at a time. The GPU is shared, so do not run `serve` and a separate
  `rig` at the same time on an 8 GB card.
- The server binds `127.0.0.1` by default. Use `--host 0.0.0.0` to expose it on the
  network.
- The same `bpy_server` helper used by the CLI runs inside the process; it listens on an
  internal port and needs no configuration.
- Stop with Ctrl-C.

## Gradio API

The UI also exposes Gradio's own HTTP API. For automation, prefer the CLI with `--json`:
stable exit codes, clean stdout, no server to manage.

## Headless

```sh
skintokensrig rig model.glb -o model_rigged.glb --json
```
