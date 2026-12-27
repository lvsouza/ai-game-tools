# `rig` — options, quality and best practices

```sh
skintokensrig rig INPUT.glb -o OUT.glb [options]
skintokensrig INPUT.glb -o OUT.glb               # shorthand
skintokensrig rig DIR -o OUT_DIR                 # batch
```

`rig` runs the TokenRig model and writes a GLB with a skeleton hierarchy, a `skin`, and
`JOINTS_0`/`WEIGHTS_0` per-vertex attributes. With transfer (default) the source
material/texture/scale are preserved.

Humanoid skeletons that come out with generic names (`bone_0`, `bone_1`, ...) are
renamed in a post-pass to the canonical Mesh2Motion-style names (`pelvis`,
`spine_01..03`, `clavicle_l`, `upperarm_l`, `lowerarm_l`, `hand_l`, `thigh_l`,
`calf_l`, `foot_l`, `ball_l`, finger chains). Original names are stored in node
`extras`; low-confidence/non-humanoid skeletons keep their original names. Pass
`canonicalize_bones=false` (`--no-canonicalize`) to skip this post-pass.

`--json` prints one JSON report on stdout (logs go to stderr) and is the recommended
mode for agents. `--dry-run` prints the underlying Python command without running it.

## Core options

| Flag | Default | Allowed | Guidance |
|---|---|---|---|
| `--use-transfer` / `--no-transfer` | on | flag | Keep the original texture and scale by re-importing the source mesh. Recommended. `--no-transfer` rebuilds the mesh from the prediction: geometry + skin only, no materials. |
| `--use-skeleton` | off | flag | Generate skin only, using the skeleton already present in the input. Aliases: `--skin-only`. |
| `--use-postprocess` | off | flag | Voxel-based skin refinement. Smoother weights but slower and more memory. |
| `--num-beams` | `10` | 1–20 | Beam-search width. Higher = better rig quality, slower, more VRAM. `1` is fastest and lowest memory. See the memory note below. |
| `--top-k` | `5` | 1–200 | Top-k sampling. Keep low for deterministic-looking rigs. |
| `--top-p` | `0.95` | 0.1–1.0 | Nucleus sampling. |
| `--temperature` | `1.0` | 0.1–2.0 | Lower (0.7–0.9) for conservative, higher (1.0–1.2) for varied. |
| `--repetition-penalty` | `2.0` | 0.5–3.0 | Penalizes repeated token patterns. The upstream default is a good starting point. |
| `--device` | `auto` | `auto`,`cuda`,`cpu` | `auto` uses the GPU when accessible, otherwise fails fast. `cpu` is a very slow fallback. |
| `--auto-cpu-fallback` / `--no-auto-cpu-fallback` | on | flag | On GPU OOM, move the model to CPU and retry automatically. Disable to fail fast. |
| `--timeout` | none | seconds | Abort long runs (exit code 4). |
| `--json`, `--dry-run`, `--quiet` | off | flag | Automation helpers. |

## Quality vs speed

- **Default (10 beams)** is the quality setting validated on the RX 7600 8 GB:
  a ~15 MB mesh rigged in ~60–70 s (~45 s inference).
- **`--num-beams 1`** is much faster and uses less VRAM; quality may drop slightly.
  Use it for drafts, batch runs or when a larger mesh OOMs.
- **`--num-beams 4–6`** is a good compromise when 10 is too slow but 1 is not enough.
- **Temperature/top-k/top-p** mostly change how “adventurous” the skeleton is. For
  production, keep the defaults or lower `--temperature` to ~0.8.
- **Postprocess** can smooth the skin but is optional; try it if weights look noisy.

## Memory on 8 GB

- Default transfer + 10 beams worked for a ~15 MB mesh. Larger meshes may OOM.
- If OOM: keep `--auto-cpu-fallback` on (default) or pre-emptively use
  `--num-beams 1 --no-postprocess`.
- Do not run `serve` and `rig` at the same time; they share the GPU.
- CPU fallback is correct but can take from minutes to hours. Use only when needed.

## Output and automation

| Flag | What it does |
|---|---|
| `-o`, `--output` | Output path (file, or directory for a directory input). Default: `<input>-rigged.glb`. |
| `--json` | One JSON report on stdout. |

## The JSON report

```json
{
  "settings": {
    "transfer": true, "skeleton": false, "postprocess": false,
    "device": "auto", "top_k": 5, "top_p": 0.95,
    "temperature": 1.0, "repetition_penalty": 2.0, "num_beams": 10
  },
  "outputs": [
    {
      "file": "model_rigged.glb",
      "bytes": 42746220,
      "vertices": 36858,
      "faces": 73712,
      "bounds": [[-1.2, 0.0, -0.5], [1.2, 1.8, 0.6]],
      "skins": 1, "joints": 30, "has_weights": true,
      "materials": 1, "textures": 3, "images": 3, "nodes": 32
    }
  ]
}
```

Verify a riggable output with `skins >= 1`, `joints > 0` and `has_weights == true`.
For a textured output also check `materials > 0` / `textures > 0`.

## Examples

```sh
# Textured default
skintokensrig rig model.glb -o model_rigged.glb --json

# Geometry + skin only (no materials)
skintokensrig rig model.glb -o model_geo.glb --no-transfer --json

# Skin-only for an already-rigged input
skintokensrig rig rigged.glb -o skins.glb --use-skeleton --json

# Fast / low memory
skintokensrig rig big.glb -o big.glb --num-beams 1 --no-postprocess --json

# Batch
skintokensrig rig meshes/ -o rigged/ --json
```

## Reproducibility

Sampling is stochastic (no seed flag is exposed). For stable results lower
`--temperature` (e.g. 0.8) and `--num-beams` (beam search is more deterministic than
sampling). Keep the input file and the JSON report to compare runs.
