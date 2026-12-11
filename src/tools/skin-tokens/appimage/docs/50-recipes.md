# Recipes

Concrete starting points. Keep the `--json` report to compare runs.

## Textured rig (recommended default)

```sh
skintokensrig rig model.glb -o model_rigged.glb --json
```

Skeleton + skin, original texture and scale preserved.

## Geometry + skin only (for retopo/bake)

```sh
skintokensrig rig model.glb -o model_geo.glb --no-transfer --json
```

No materials; useful when you will author UVs/textures yourself.

## Skin-only on an existing rig

```sh
skintokensrig rig rigged_input.glb -o skin_only.glb --use-skeleton --json
```

## Fast draft / low memory

```sh
skintokensrig rig model.glb -o draft.glb --num-beams 1 --no-postprocess --json
```

Beam width 1 is the fastest, lowest-VRAM setting; quality may drop slightly. Good for
batch previews and for large meshes on 8 GB.

## Higher-quality rig

```sh
skintokensrig rig model.glb -o hq.glb --num-beams 16 --temperature 0.8 --json
```

More beams = better structure, slower, more VRAM. If it OOMs, drop to 8–10 or keep the
CPU fallback on.

## Smooth skin (optional postprocess)

```sh
skintokensrig rig model.glb -o smooth.glb --use-postprocess --json
```

Voxel-based skin refinement; slower and more memory.

## Batch a directory

```sh
skintokensrig rig meshes/ -o rigged/ --json
```

Every `.glb`/`.obj`/`.fbx` recursively becomes `rigged/<relative path>.glb`.

## Compare transfer vs geometry-only

```sh
skintokensrig rig model.glb -o tex.glb --json > tex.json
skintokensrig rig model.glb -o geo.glb --no-transfer --json > geo.json
```

`tex.json` should show `materials/textures > 0`; `geo.json` will show 0. Both should show
`skins >= 1` and `has_weights: true`.

## CPU fallback (slow)

```sh
skintokensrig rig model.glb -o out.glb --device cpu --json
```

Use only if the GPU is unavailable or the mesh consistently OOMs. Expect minutes to
hours depending on the mesh and beam width.

## Verify an output programmatically

```sh
skintokensrig inspect out.glb --json
skintokensrig models verify --json
```
