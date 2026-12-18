# For AI agents

`trellis2model` is designed to be driven by autonomous agents: no interactive prompts,
clean JSON on demand, deterministic exit codes, idempotent install.

## Contract

- **stdout** carries the result: with `--json`, one JSON document per command.
- **stderr** carries progress and logs, always.
- **No command asks for confirmation.**
- **`--dry-run`** prints the underlying Python command without executing.
- **`--timeout SECONDS`** aborts long runs (exit code 4).
- **`--quiet`** suppresses the wrapper's informational lines.
- **Exit codes**: `0` ok, `2` usage, `3` not found, `4` runtime/OOM/timeout,
  `5` not allowed (GPU), `6` install error.
- **One GPU job at a time** on an 8 GB card. Serialize calls; do not run `serve` and
  `generate` simultaneously.

## Discovery

```sh
trellis2model info --json          # paths, torch backend, GPU
trellis2model devices              # JSON device list
trellis2model models verify --json # {ok, models:[{key, present, ...}]}
trellis2model schema               # full JSON schema (function calling)
trellis2model schema generate      # subset for one command
trellis2model help --json          # documentation topic index
```

Install once and check readiness:

```sh
./Trellis2Model-x86_64.AppImage --install
trellis2model models verify --json
```

## Recommended flow

1. `trellis2model models verify --json` — stop if `ok` is false.
2. `trellis2model generate IMAGE -o OUT.glb --pipeline 512 --json` — parse the report.
3. `trellis2model preview OUT.glb -o OUT.png --json` — optional visual check.
4. `trellis2model inspect OUT.glb` — vertices/faces/bounds.
5. If iterating: `shape` once, then `texture` with several seeds, using `artifacts`
   to discover outputs.

## JSON outputs

`generate --json` →

```json
{
  "image": "photo.png",
  "args": {"pipeline": "512", "seed": 42, "steps": 12, "texture_size": 1024, "decimation": 200000, "...": "..."},
  "stages": [{"name": "load", "seconds": 4.7}, {"name": "generate", "seconds": 52.8}, {"name": "export_glb", "seconds": 7.8}],
  "total_seconds": 67.6,
  "glb_bytes": 9358356,
  "bvh_calls": [],
  "decode_tiles": {"mode": "auto", "decoders": []}
}
```

`shape --json` / `texture --json` →

```json
{
  "artifact": "myjob/shape/trellis2_512-s42",
  "meta": {"stage": "shape", "model": "trellis2_512", "params": {"seed": 42}, "seconds": 46.4, "info": {"..." : "..."}}
}
```

`preview --json` →

```json
{"input": "model.glb", "output": "model-preview.png", "size": 512, "views": 4, "device": "cpu"}
```

`artifacts --json` →

```json
{
  "job": "myjob",
  "stages": {
    "background": [{"folder": "myjob/background/birefnet", "meta": {"...": "..."}, "rgba": "myjob/background/birefnet/rgba.png"}],
    "shape": [{"folder": "myjob/shape/trellis2_512-s42", "mesh": ".../mesh.glb", "state": ".../state.pt", "preview": ".../preview.glb", "meta": {"...": "..."}}],
    "texture": [{"folder": "myjob/texture/trellis2", "glb": ".../model.glb", "meta": {"...": "..."}}],
    "post": []
  }
}
```

## Artifact discovery

- Shapes: `myjob/shape/<model>-s<seed>/`
- Textures: `myjob/texture/<model>[-n]/model.glb`
- `state.pt` is the shape latent; `preview.glb` is the renderable shape preview.
- `meta.json` records model, params, seconds and memory peaks.
- Use `artifacts --json` instead of globbing.

## Choosing a shape/texture programmatically

```sh
trellis2model artifacts --job myjob --json
trellis2model preview --job myjob --shape myjob/shape/trellis2_512-s7 -o s7.png --json
trellis2model texture --job myjob --shape myjob/shape/trellis2_512-s7 --seed 3 --json
```

## Reproducibility

Fix `--seed`, keep the input image, and store the JSON report/meta. The same stack and
options produce the same result.

## Research hints

See `trellis2model help research` for search terms and what to read (no links embedded).
