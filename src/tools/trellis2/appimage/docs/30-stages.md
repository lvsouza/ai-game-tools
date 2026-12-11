# Staged workflow — shape once, texture many times

The staged commands split the one-shot pipeline into saved steps. The main reason to
use them is to **build the shape once and then generate textures repeatedly**, or to
**generate several shape candidates** and texture the best one.

## Job and artifact layout

Everything for one project lives under a **job directory** (`--job DIR`):

```
<job>/
  input.png
  background/<model>/rgba.png          meta.json  thumbnail.png
  shape/<model>-s<seed>[-n]/mesh.glb   state.pt  preview.glb  meta.json  thumbnail.png
  shape/upload-<n>/mesh.glb            preview.glb  meta.json
  texture/<model>[-n]/model.glb        meta.json  thumbnail.png
  texture/<model>-<n>/post/<model>/model.glb   meta.json
```

- `mesh.glb` — full shape geometry.
- `preview.glb` — simplified shape for viewing (no texture; grey shaded).
- `state.pt` — the shape latent used to re-texture. **Not an image**; preview the
  sibling `preview.glb`/`mesh.glb`.
- `model.glb` — the final textured GLB.
- `meta.json` — model, params, parent artifact, seconds, memory peaks, `info`.
- Repeated shapes get `-s<seed>` and `-<n>` suffixes; repeated textures get `-<n>`.

## 1. Background + shape

```sh
trellis2model shape photo.png --job myjob --pipeline 512 --seed 42
```

This removes the background (BiRefNet) and builds the shape, saving `mesh.glb`,
`state.pt` and `preview.glb`. With `--json` it prints only the shape artifact JSON.

Options:

| Flag | Default | Notes |
|---|---|---|
| `--pipeline` | `512` | `512`, `1024`, `1024_cascade` (maps to model `trellis2_512` etc.) |
| `--seed` | `42` | Different seeds create different shape artifacts |
| `--steps` | model default (12) | More steps = slower, more detail |
| `--job DIR` | required | Job directory (created if needed) |
| `--image IMAGE` or positional | required | Input photo |

### Generate several shapes

Run `shape` again in the **same job** with different seeds (or pipelines). The folders
coexist:

```sh
trellis2model shape photo.png --job myjob --pipeline 512 --seed 42
trellis2model shape photo.png --job myjob --pipeline 512 --seed 7
trellis2model shape photo.png --job myjob --pipeline 512 --seed 123
trellis2model artifacts --job myjob
```

Pass `--shape` when texture-ing a specific one:

```sh
trellis2model texture --job myjob \
  --shape myjob/shape/trellis2_512-s7 --seed 1 --texture-size 2048
```

Without `--shape`, the newest shape in the job is used.

## 2. Texture (repeatable)

```sh
trellis2model texture --job myjob --seed 1 --texture-size 2048
trellis2model texture --job myjob --seed 2 --texture-size 2048
trellis2model texture --job myjob --seed 3 --texture-size 1024 --faces 100000
```

Each run creates a new `texture/trellis2`, `texture/trellis2-2`, ... and **reuses the
saved `state.pt`** — the shape is not recomputed.

Texture options:

| Flag | Default | Notes |
|---|---|---|
| `--shape DIR` | newest shape | Shape artifact to texture |
| `--seed` | `42` | Change per run for variations |
| `--steps` | state/model default | Texture sampling steps |
| `--texture-size` | `2048` | Texture map size (1024/2048/4096) |
| `--faces` | `200000` | Target face count of the exported GLB |
| `--simplifier` | `auto` | `auto`/`cumesh`/`meshopt` |
| `--normal-map` / `--no-normal-map` | on | Bake full-res detail |
| `--remove-hidden` / `--no-remove-hidden` | on | Drop inner surface |
| `--alpha-mask` | model default | Cuto-uts from transparent texels |
| `--opt NAME=VALUE` | — | Model-specific options (below) |
| `--background DIR` | newest background | RGBA used as texture conditioning |
| `--json` | off | Machine-readable result |

For native `trellis2` texturing, the latent resolution comes from the saved shape
(512 or 1024). `--texture-size` only changes the texture map size.

## 3. Texture an external mesh

```sh
trellis2model texture-mesh --job myjob --mesh external.glb \
  --opt resolution=1024 --opt remesh=true \
  --seed 42 --texture-size 2048 --faces 200000
```

The mesh is voxelized and encoded with the TRELLIS.2 shape encoder, then the texture
branch runs on it. The uploaded mesh is stored as `shape/upload-<n>`.

- `--opt resolution=512|1024` — texture latent resolution (512 if memory is tight).
- `--opt remesh=true|false` — remesh before simplifying. `false` keeps the given
  topology (useful for carefully modelled meshes); `true` is the default.

## 4. Background only

```sh
trellis2model background photo.png --job myjob
```

Writes `background/birefnet/rgba.png`. Useful to inspect the mask or reuse it. If the
mask is poor, try `--opt dtype=fp32` on newer builds or pass a pre-cut RGBA image.

## 5. Optional photo reprojection

```sh
trellis2model post reproject --job myjob --texture myjob/texture/trellis2 \
  --opt landmarks=false
```

Projects the original photo onto the visible texels and blends it into the base color.
This does not remove lighting. Options: `landmarks` (needs the optional MediaPipe
landmark environment, **not bundled** — leave `false`), `min_iou`, `min_ncc`, `flow`.
When the camera fit is not trusted, the GLB is left unchanged and the reason is written
to `meta.json`.

## 6. Inspect the job

```sh
trellis2model artifacts --job myjob           # human-readable
trellis2model artifacts --job myjob --json    # full inventory for agents
trellis2model preview --job myjob --stage shape   -o shape.png
trellis2model preview --job myjob --stage texture -o textures.png
trellis2model inspect myjob/texture/trellis2/model.glb
```

`artifacts` lists every stage folder newest-first with model, seed, seconds, face count,
texture size and the paths to `mesh.glb`, `state.pt`, `preview.glb`, `model.glb`.

## Choosing the best result

1. Build several shapes (different seeds/pipelines) and preview each.
2. Pick the best shape artifact.
3. Generate several textures with different seeds/texture sizes; preview them.
4. Keep the `model.glb` you like; the `meta.json` records exactly what produced it.
