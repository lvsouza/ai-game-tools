# For AI agents

`skintokensrig` is designed to be driven by autonomous agents: no interactive prompts,
clean JSON on demand, deterministic exit codes, idempotent install.

## Contract

- **stdout** carries the result: with `--json`, one JSON document per command.
- **stderr** carries progress and logs, always.
- **No command asks for confirmation.**
- **`--dry-run`** prints the underlying Python command without executing it.
- **`--timeout SECONDS`** aborts long runs (exit code 4).
- **`--quiet`** suppresses the wrapper's informational lines.
- **Exit codes**: `0` ok, `2` usage, `3` not found, `4` runtime/OOM/timeout,
  `5` not allowed (GPU), `6` install error.
- **One GPU job at a time** on an 8 GB card. Serialize calls; never run `serve` and
  `rig` together.

## Discovery

```sh
skintokensrig info --json            # paths, mode, torch backend, GPU
skintokensrig devices                # JSON device list
skintokensrig models verify --json   # {ok, models:[{key, path, present, bytes}]}
skintokensrig schema                 # full JSON schema (function calling)
skintokensrig schema rig             # subtree for one command
skintokensrig help --json            # documentation topic index
```

Install once and check readiness:

```sh
./SkinTokensRig-x86_64.AppImage --install
skintokensrig models verify --json
```

## Recommended flow

1. `skintokensrig models verify --json` — stop if `ok` is false.
2. `skintokensrig rig INPUT.glb -o OUT.glb --json` — parse `outputs[0]`.
3. Validate: `outputs[0].skins >= 1`, `joints > 0`, `has_weights == true`.
   For a textured result: `materials > 0` and `textures > 0`.
4. Optional: `skintokensrig inspect OUT.glb --json` for a focused report.
5. Iterate: rerun with different sampling parameters, or `--no-transfer` for
   geometry-only output.

## JSON outputs

`rig --json` →

```json
{
  "settings": {
    "transfer": true, "skeleton": false, "postprocess": false,
    "device": "auto", "top_k": 5, "top_p": 0.95,
    "temperature": 1.0, "repetition_penalty": 2.0, "num_beams": 10
  },
  "outputs": [
    {
      "file": "OUT.glb",
      "bytes": 42746220,
      "vertices": 36858, "faces": 73712,
      "bounds": [[-1.2, 0.0, -0.5], [1.2, 1.8, 0.6]],
      "skins": 1, "joints": 30, "has_weights": true,
      "materials": 1, "textures": 3, "images": 3, "nodes": 32
    }
  ]
}
```

For a directory input, `outputs` has one entry per produced GLB.

`inspect FILE --json` → the same per-file object (without `settings`).

`models verify --json` →

```json
{
  "ok": true,
  "models": [
    {"key": "tokenrig", "path": "experiments/.../grpo_1400.ckpt", "present": true, "bytes": 1130000000},
    {"key": "skin_vae", "path": "experiments/skin_vae_2_10_32768/last.ckpt", "present": true, "bytes": 490000000},
    {"key": "qwen3_config", "path": "models/Qwen3-0.6B/config.json", "present": true, "bytes": 16000000}
  ]
}
```

`info --json` → `{version, root, mode, data, models, python, gpu_arch, torch, hip, gpu:{name,arch,vram_gib}}`.

## Choosing parameters programmatically

- Start with defaults (texture preserved, 10 beams).
- If `rig` exits `4` (OOM/timeout): retry with
  `--num-beams 1 --no-postprocess --no-auto-cpu-fallback` to get a fast, low-memory run,
  or allow the CPU fallback (`--auto-cpu-fallback`, default) and budget a lot of time.
- If the result has no materials because you passed `--no-transfer`, that is expected;
  re-run with `--use-transfer` to keep the texture.
- For an input that already has a skeleton, pass `--use-skeleton` to generate skin only.

## Batch

```sh
skintokensrig rig meshes/ -o rigged/ --json
```

Outputs mirror the input tree with a `.glb` extension. Use the JSON `outputs` array
instead of globbing.

## Determinism

Generation is stochastic; there is no seed flag. Lower `--temperature` (~0.8) and prefer
beam search (the default) for the most stable results. Keep the JSON report to compare
runs.

## Research hints

See `skintokensrig help research` for what to read (paper, model card, predecessor).

## Do not

- Do not run `serve` and `rig` concurrently on an 8 GB GPU.
- Do not assume `--no-transfer` outputs contain textures.
- Do not call `download.py` or expect network access; weights are embedded and the
  runtime is offline.
