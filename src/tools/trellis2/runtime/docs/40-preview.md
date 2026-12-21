# Previews

`preview` renders a PNG contact sheet (four views: front, side, back, three-quarter)
from a GLB/OBJ, without OpenGL. It runs on the CPU by default so it does not disturb a
generation or the web UI.

```sh
trellis2model preview model.glb -o model.png
trellis2model preview model.glb                      # default output: model-preview.png
trellis2model preview model.glb --size 1024 --cpu -o big.png
```

Options:

| Flag | Default | Notes |
|---|---|---|
| `-o`, `--output` | `<name>-preview.png` | Output PNG |
| `--size` | `512` | Tile size in pixels (the sheet is 2×2) |
| `--cpu` / `--gpu` | CPU | Render on CPU (safe) or GPU (faster, uses the card) |
| `--json` | off | Print `{input, output, size, views, device}` |

## Preview a saved job

```sh
trellis2model preview --job myjob --stage shape   -o shape.png
trellis2model preview --job myjob --stage texture -o textures.png
trellis2model preview --job myjob --shape myjob/shape/trellis2_512-s7
trellis2model preview --job myjob --texture myjob/texture/trellis2-2
```

Resolution order for `--job`:

- `--shape DIR` → `DIR/preview.glb` if present, else `DIR/mesh.glb`.
- `--texture DIR` → `DIR/model.glb`.
- `--stage shape` → newest shape artifact in the job.
- `--stage texture` → newest texture artifact in the job.
- Without a stage, it prefers the newest texture; if there is none, the newest shape.

## Preview from a saved state

`state.pt` is a **latent**, not an image. To see the shape, render the `preview.glb`
(or `mesh.glb`) saved next to it:

```sh
trellis2model preview myjob/shape/trellis2_512-s42/preview.glb -o shape.png
# or
trellis2model preview --job myjob --stage shape -o shape.png
```

## Statistics

`inspect` loads the mesh and prints JSON (vertices, faces, bounds, watertightness) —
useful to verify scale and complexity:

```sh
trellis2model inspect model.glb
```
