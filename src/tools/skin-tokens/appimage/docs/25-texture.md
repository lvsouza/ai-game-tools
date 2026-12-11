# Texture, scale and skin-only mode

## Why textures can disappear

The rig predicts **geometry + skeleton + skin weights**, not materials. How the GLB is
written decides whether the texture survives:

- **`--use-transfer` (default):** the original mesh is re-imported, the predicted
  skeleton and skin are transferred onto it, and it is exported. **Material, textures and
  scale are preserved.**
- **`--no-transfer`:** the exporter rebuilds the mesh from the prediction. The result has
  `JOINTS_0`/`WEIGHTS_0` but **no materials/textures** (`materials: 0`, `textures: 0`).

So a missing texture is expected only when transfer is off. In the CLI, transfer is **on
by default**. In the Gradio UI, tick **“Use transfer (maintain texture)”**.

## Checking the result

```sh
skintokensrig inspect model_rigged.glb --json
```

Look for `materials > 0`, `textures > 0`, `images > 0` and `skins >= 1`. Without transfer
you should expect `materials: 0`, `textures: 0`.

## Scale

Transfer re-imports the original mesh and applies a similarity transform estimated
between the predicted and original vertices, so the original scale and proportions are
kept. Without transfer, the output uses the predicted asset space.

## Skin-only mode (existing skeleton)

If the input already contains an armature and you want only skin weights:

```sh
skintokensrig rig rigged_input.glb -o skin_only.glb --use-skeleton --json
```

- The existing skeleton is fed to the model; only the skin is generated.
- Keep transfer on (default) to preserve the original texture/scale.
- The input must actually contain a skeleton/skin; otherwise the run fails or produces
  poor weights.

## Blender tips

- Import with **File → Import → glTF 2.0 (.glb/.gltf)**.
- Switch the viewport to **Material Preview** or **Rendered** to see textures.
- If Blender warns about a `glTF_not_exported` node, delete that empty node; it is a
  known artefact of the exporter and does not affect the mesh, armature or weights.
- A Draco compression warning (“Draco mesh compression is not available…”) is harmless;
  it only means the optional Draco library is not bundled.
- The armature is named `Armature`; bones are named `bone_*`.

## When to use `--no-transfer`

- You will retopologize and bake textures yourself.
- You only need the skeleton/skin to drive an existing custom mesh.
- The source mesh has broken external texture paths that would break the re-import.

Otherwise, keep transfer on for the best, most usable result.
