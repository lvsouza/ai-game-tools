# Choosing the input mesh

`skintokensrig` expects a reasonably clean, single-object 3D mesh.

## Formats

- `.glb` / `.gltf` — preferred (materials and textures survive with transfer).
- `.obj`
- `.fbx`

A directory input is processed recursively; every supported file becomes one output
GLB.

## What works best

- **One character/creature/prop per file.** Multiple disconnected objects can confuse
  the skeleton generator; split them or rig the main body first.
- **Clean, manifold-ish surfaces.** Non-manifold edges, internal shells and very thin
  geometry can produce odd joints. A light cleanup (merge by distance, recalc normals,
  remove interior faces) helps.
- **A sensible, upright pose.** T/A-pose humanoids and animals work best. Extreme poses
  make bone orientation ambiguous.
- **Real-world scale.** The model estimates joint placement from the mesh; with transfer
  on, the original scale is preserved in the export.
- **Embedded textures.** `--use-transfer` (default) re-imports the original mesh, so
  embedded textures are kept. External texture files must be reachable at the same
  relative paths.

## Textured vs geometry-only

- **Textured result (default):** `rig` uses transfer. You get skeleton + skin and the
  original material/texture/scale.
- **Geometry + skin only:** add `--no-transfer`. The exporter rebuilds the mesh from the
  prediction, so materials are dropped; use this when you will bake/retopologize yourself.

## Inputs that already have a skeleton

If the mesh already contains an armature and you only want skin weights, use:

```sh
skintokensrig rig rigged_input.glb -o skin_only.glb --use-skeleton --json
```

`--use-skeleton` (alias `--skin-only`) feeds the existing skeleton to the model and
generates the skin only. Combine with transfer (default) to keep the texture.

## Batch

```sh
skintokensrig rig meshes/ -o rigged/ --json
```

Each input keeps its relative path, with the extension replaced by `.glb`.

## Not the input for this tool

- Images (that is a different pipeline; SkinTokens rigs meshes, it does not generate
  them).
- Point clouds without faces.
- Animated clips: the output is a rig (skeleton + weights), not an animation. Existing
  animations are not transferred.

## Practical sources

Meshes from Tripo, Meshy, Rodin, Blender sculpts or game rips generally work. For best
results, export as `.glb` with textures embedded and a single mesh object.
