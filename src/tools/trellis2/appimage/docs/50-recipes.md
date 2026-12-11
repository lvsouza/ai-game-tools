# Recipes

Concrete starting points. Adjust seeds and sizes to taste; always keep the `--json`
report to reproduce a run.

## Fast draft (seconds, low memory)

```sh
trellis2model generate photo.png -o draft.glb --pipeline 512 \
  --steps 8 --texture-size 1024 --decimation 100000 --json
```

## Balanced default (good quality, fits 8 GB)

```sh
trellis2model generate photo.png -o model.glb --pipeline 512 \
  --steps 12 --texture-size 2048 --decimation 300000 --json
```

## High geometry detail (watch VRAM)

```sh
trellis2model generate photo.png -o detail.glb --pipeline 1024_cascade \
  --steps 16 --texture-size 2048 --decimation 500000 --json
```

On an 8 GB card this can be slow and may page to system RAM. If it is too slow or runs
out of memory, stay on `512`.

## Game-ready low poly

```sh
trellis2model generate photo.png -o gameasset.glb --pipeline 512 \
  --decimation 20000 --simplifier meshopt --normal-map --json
```

At ≤50 000 faces the auto simplifier already uses meshoptimizer; `--simplifier meshopt`
forces it at any budget. The normal map keeps most of the fine detail.

## Explore several shapes, then texture the best

```sh
for s in 42 7 123 999; do
  trellis2model shape photo.png --job myjob --pipeline 512 --seed $s --json
done
trellis2model artifacts --job myjob
# preview a few
trellis2model preview --job myjob --shape myjob/shape/trellis2_512-s7 -o shape7.png
# texture the chosen one, several times
for t in 1 2 3; do
  trellis2model texture --job myjob --shape myjob/shape/trellis2_512-s7 \
    --seed $t --texture-size 2048 --json
done
trellis2model artifacts --job myjob --json
```

## Iterate textures on a fixed shape

```sh
trellis2model shape photo.png --job myjob --pipeline 512 --seed 42
trellis2model texture --job myjob --seed 1 --texture-size 2048
trellis2model texture --job myjob --seed 2 --texture-size 2048
trellis2model preview --job myjob --stage texture -o textures.png
```

The shape is computed once; each texture run is independent.

## Texture your own mesh

```sh
trellis2model texture-mesh --job myjob --mesh authored.glb \
  --opt resolution=1024 --opt remesh=false \
  --seed 42 --texture-size 2048 --faces 200000 --json
```

`remesh=false` keeps your topology; `resolution=512` if memory is tight.

## Thin, transparent or foliage-like objects

- Use a PNG with alpha (or a very clean cut-out).
- Add `--alpha-mask` so transparent texels become cut-outs.
- Try `--rembg-dtype fp32` if the mask is poor.
- `--pipeline 512` first; inspect the GLB before going bigger.

```sh
trellis2model generate leaf.png -o leaf.glb --pipeline 512 \
  --alpha-mask --rembg-dtype fp32 --texture-size 2048 --json
```

## Reproducible comparison

```sh
trellis2model generate photo.png -o a.glb --seed 42 --json > a.json
trellis2model generate photo.png -o b.glb --seed 42 --json > b.json
```

Same seed, same input and same options reproduce the same result on the same stack.
Compare `total_seconds`, `glb_bytes` and the stage rows in the JSON.

## Low-memory fallback

If you hit OOM on a large object:

```sh
trellis2model generate photo.png -o out.glb --pipeline 512 \
  --texture-size 1024 --decimation 100000 \
  --decode-tiles force --decode-tile-voxels 250000 --json
```

Also try `--one-sided-remesh` for solid objects and `--bvh cpu` if the GPU BVH fails.

## Previews without touching the GPU

```sh
trellis2model preview --job myjob --stage texture --cpu -o textures.png
```

## Manual exploration with the UI

```sh
trellis2model serve --host 127.0.0.1 --port 7860
```

Use the Staged tab to compare shapes/textures interactively. Stop the server before
running heavy CLI jobs on the same GPU.
