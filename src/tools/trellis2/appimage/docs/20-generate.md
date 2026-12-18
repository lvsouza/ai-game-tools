# `generate` — one-shot image to textured GLB

```sh
trellis2model generate IMAGE -o OUT.glb [options]
trellis2model generate IMAGE OUT.glb [options]
```

`generate` runs the whole pipeline: background removal, shape, mesh and texture, then
exports a GLB. For iterating on textures, use the staged commands instead (see
`help stages`).

`--json` prints one JSON report on stdout (logs go to stderr) and is the recommended
mode for agents. `--dry-run` prints the underlying Python command without running it.

## Core options

| Flag | Default | Allowed | What it does / guidance |
|---|---|---|---|
| `--pipeline` | `512` | `512`, `1024`, `1024_cascade` | `512` = fastest, fits 8 GB. `1024` = more detail, direct 1024 shape. `1024_cascade` = 512 shape refined to 1024; best detail, slowest, may exceed 8 GB. |
| `--seed` | `42` | integer | Sampling seed. Same pipeline + settings + seed reproduces the same result on the same stack. Change it for variations. |
| `--steps` | `12` | ~4–50 | Flow sampling steps. 8–12 is a good default; more steps = slower, diminishing returns. Lower (6–8) for quick drafts. |
| `--texture-size` | `1024` | `1024`, `2048`, `4096` | Texture map resolution. 1024 is good for game/web; 2048 for close-ups/print; 4096 is heavy (time, VRAM, export). |
| `--decimation` | `200000` | 5 000–1 000 000 | Target face count of the exported GLB. Lower = lighter. At ≤50 000 faces the auto simplifier uses meshoptimizer on the CPU (fewer gaps); above it uses CuMesh. |
| `--normal-map` | on | `--normal-map` / `--no-normal-map` | Bake the full-resolution surface into a tangent-space normal map so low-poly meshes keep fine detail. Keep on unless you need a flat/simple asset. |
| `--remove-hidden` | on | `--remove-hidden` / `--no-remove-hidden` | Drop the inner surface created by remeshing (never visible from outside) before simplification, giving the face budget to the visible surface. Keep on. |
| `--one-sided-remesh` | off | `--one-sided-remesh` / `--no-one-sided-remesh` | Remesh only the outer side of the band: no inner shell inside thick parts or closed cavities. Useful for solid objects; can hurt open/thin geometry. |
| `--remesh-project` | `0.0` | 0.0–1.0 | Moves the remeshed surface back toward the extracted surface (fraction). If the result looks slightly inflated/offset, try 0.5–1.0. |
| `--simplifier` | `auto` | `auto`, `cumesh`, `meshopt` | Final simplification. `auto` = meshoptimizer (CPU) ≤50k faces, CuMesh above. `meshopt` is CPU and tends to close gaps better at low budgets; `cumesh` is GPU. |
| `--alpha-mask` | off | `--alpha-mask` / `--no-alpha-mask` | Convert transparent texels to a glTF alpha mask (cutoff 0.1) instead of black planes. Best for foliage, hair, cloth, cut-outs. May also cut genuinely transparent glass. |
| `--rembg` | `birefnet` | `birefnet`, `rmbg2` | Background removal model. `birefnet` (MIT) is bundled and offline. `rmbg2` is non-commercial and not bundled in the AppImage. |
| `--rembg-dtype` | `fp16` | `fp16`, `fp32` | BiRefNet precision. `fp32` is slower but more accurate on difficult masks (thin hair, low contrast). |

## Performance / memory

| Flag | Default | Allowed | What it does / guidance |
|---|---|---|---|
| `--profile` | `low-vram` | `low-vram`, `all-gpu` | `low-vram` loads models to the GPU one at a time (required for 8 GB). `all-gpu` keeps everything resident (more VRAM). |
| `--stream` / `--no-stream` | on | `--stream`, `--no-stream` | Weight streaming reads weights from disk straight to VRAM while a model runs, keeping RAM/VRAM low (default). `--no-stream` requires `--profile all-gpu` and more memory. |
| `--attn` | `sdpa` (ROCm) | `auto`, `flash_attn`, `sdpa` | Attention backend. `auto` picks flash_attn on CUDA when available and sdpa otherwise; on ROCm keep sdpa/auto. |
| `--decode-tiles` | `auto` | `auto`, `off`, `force` | Tiled decoding of the last VAE levels: same output, lower VRAM peak on large objects. `auto` tiles when the object is large; `force` always; `off` decodes whole (more VRAM). |
| `--decode-tile-voxels` | auto | number | Estimated last-level voxels per decoder tile (default from usable VRAM, 250k–2M). Lower it if you hit OOM; raise for speed. |
| `--max-chart-faces` | engine default | integer, `0` = never | Split UV clusters larger than this before xatlas. Smaller = more charts, faster/more robust unwrap; `0` disables splitting (may be slow/problematic on huge charts). |
| `--bvh` | `gpu` | `gpu`, `cpu` | Closest-point queries for export. `gpu` uses the MIT cubvh (fast). `cpu` uses libigl (same result, slower) as a fallback. |
| `--texture-fill` | `gpu` | `gpu`, `telea` | Fill texels outside the UV charts. `gpu` is fast; `telea` is the original OpenCV inpainting on the CPU. |
| `--no-chunk-norm` | off | flag | Disables chunked LayerNorm (a memory optimization). Only for debugging; keep off. |

## Output and automation

| Flag | What it does |
|---|---|
| `-o`, `--output` | Output GLB path (or pass it as the second positional). |
| `--report PATH` | Write the JSON report here. Default: `runs/<timestamp>/report.json` under the app source. |
| `--json` | Clean JSON report on stdout; logs on stderr. |
| `--dry-run` | Print the exact Python command instead of running. |
| `--quiet` | Suppress the wrapper's informational lines. |
| `--timeout SECONDS` | Abort the run after N seconds (exit code 4 on timeout). |

## The report

With `--json` (or in `--report`), the JSON contains at least:

- `image`, `args` — input and every option actually used.
- `stages` — list with `name`, `seconds`, peak memory fields (`peak_alloc_gib`,
  `peak_reserved_gib`, `device_peak_gib`, `max_rss_gib`).
- `total_seconds`, `glb_bytes`.
- `bvh_calls`, `decode_tiles` — export diagnostics.

Use it to compare runs, detect the slow stage and prove reproducibility.

## Examples

```sh
# Fast default
trellis2model generate photo.png -o model.glb --pipeline 512 --json

# Higher texture detail, same shape budget
trellis2model generate photo.png -o model.glb --pipeline 512 \
  --texture-size 2048 --decimation 300000

# Very light game asset (meshoptimizer at low poly + normal map)
trellis2model generate photo.png -o lowpoly.glb --pipeline 512 \
  --decimation 20000 --simplifier meshopt --normal-map

# Attempt more geometry (may not fit 8 GB)
trellis2model generate photo.png -o detail.glb --pipeline 1024_cascade \
  --steps 16 --texture-size 2048 --decimation 500000
```

## Reproducibility

The same pipeline, image, seed, steps and export options produce the same result on the
same software/GPU stack. Changing the seed changes details, not just noise. Keep the
input image and the JSON report to reproduce a run.
