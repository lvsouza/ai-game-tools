# Manual rig via CLI — complete guide (Mesh2Motion presets)

This guide explains how to use all **manual rig** (`rig.manual`) features from
the CLI: Mesh2Motion skeleton presets, joint adjustment, automatic
binding/skinning, deterministic weight painting via JSON and inclusion of
catalog clips. The same engine runs in the browser (`aigametools ui` → Rig → Manual);
in the UI you edit visually and export a `rig-layout.json` to reproduce in the
CLI.

## 1. Two rigging modes in AIGameTools

| Command | Engine | When to use |
|---|---|---|
| `aigametools rig create` | SkinTokens (AI, ROCm) | Generate skeleton + skin automatically with AI. |
| `aigametools rig manual create` | Blender headless + Mesh2Motion presets (CPU) | You want to choose a known rig (human, fox, bird, dragon, kaiju, spider, snake, fish, horse), position bones manually, control weights and paint/adjust weights. |

The presets are the same as [Mesh2Motion](https://github.com/Mesh2Motion/mesh2motion-app)
(CC0 assets). The UI and the CLI share the `rig-presets` directory.

## 2. Requirements and environment

- **AppImage**: everything included (`meshtools` + Blender + presets + catalog).
- **Container/dev**: download the meshtools runtime and the animation catalog in
  **Settings → Tools**, or via deps:
  ```bash
  aigametools deps install meshtools --parts runtime
  aigametools deps install animationcatalog --parts models
  ```
- No GPU needed. The manual rig uses CPU via Blender headless.

## 3. Concepts

- **Preset**: base skeleton (`human`, `fox`, `bird`, `dragon`, `kaiju`,
  `spider`, `snake`, `shark`, `horse`).
- **Hand variant** (human): `all-fingers`, `thumb-and-index`,
  `simplified-hand`, `single-bone`.
- **Scale/auto-fit**: `--scale auto` measures the mesh and the skeleton and fits
  them (height, center and floor).
- **Layout (`rig-layout.json`)**: reproducible snapshot of the rig: preset, hand,
  scale/offset/rotation, bone positions, skin options, weight overrides
  and clips. Exported from the UI or written by hand.
- **Skinning**: automatic weights with the same Mesh2Motion pipeline (distance
  by bone midpoint, extremity correction, categorized smoothing,
  normalization and optional head correction for humans).
- **Weight painting**: the CLI applies deterministic overrides
  (`--weights`) and/or declarative operations (`--paint-script`). Interactive
  brush painting is done in the UI; export the layout to reproduce the result.
- **Clips**: optionally imports clips from the Mesh2Motion catalog (same bone
  names as the preset) and exports the GLB already with animations.

## 4. Recommended flow (step by step)

### 4.1 List presets

```bash
aigametools rig manual list-presets
aigametools rig manual list-presets --json
```

The reference images of each preset are in
`src/ui/web/public/rig-presets/<preset>/reference.png` (or in the runtime
payload).

### 4.2 Create a base rig with auto-fit

```bash
aigametools rig manual create personagem.glb \
  --preset human \
  --hand all-fingers \
  --scale auto \
  -o personagem-rigged.glb
```

Result: GLB with the preset armature, bound mesh (skin), automatic weights
and 3D preview in the UI Assets/History.

### 4.3 Adjust joints manually

Use direct flags for targeted adjustments (coordinates in **glTF/Three Y-up**):

```bash
aigametools rig manual create personagem.glb \
  --preset human \
  --scale auto \
  --bone-pos head=0,1.72,0 \
  --bone-pos hand_l=-0.42,1.02,0 \
  --bone-rot upperarm_l=0,0,-25 \
  --bone-quat spine_02=0,0,0,1 \
  -o personagem-rigged.glb
```

- `--bone-pos BONE=x,y,z`: moves the bone head in world space.
- `--bone-rot BONE=rx,ry,rz`: increments rotation in degrees (pose).
- `--bone-quat BONE=x,y,z,w`: sets the pose quaternion.
- `--skeleton-offset x,y,z` / `--skeleton-rotation rx,ry,rz`: offsets/rotates the
  whole skeleton.
- Optionally `--head-correction --head-plane 1.4` for characters with a large
  head (human preset).

> For precise visual adjustments, the most productive flow is to open **Rig → Manual**
> in the UI, position with the gizmo/drag on the mesh, export `rig-layout.json` and
> use `--layout rig-layout.json` in the CLI.

### 4.4 Reproduce a layout exported from the UI

In the UI:
1. Adjust preset, scale, joints, skin, weights and clips.
2. In **Layout / CLI**, click **Export layout JSON** (`rig-layout.json`).
3. Optionally click **Copy CLI command** to copy the ready command.

In the terminal:

```bash
aigametools rig manual create personagem.glb \
  --layout rig-layout.json \
  -o personagem-rigged.glb
```

The `--layout` already contains `preset`, `hand_variant`, `skeleton`, `skinning`,
`weight_overrides` and `clips`; explicit flags override what is provided.

### 4.5 Weight painting from the CLI

#### a) Apply overrides exported from the UI / written by hand

Format (`weights.json`):

```json
{
  "weight_overrides": {
    "0": {
      "123": [
        { "bone": "spine_03", "weight": 1.0 }
      ],
      "124": [
        { "bone": "spine_03", "weight": 0.7 },
        { "bone": "spine_02", "weight": 0.3 }
      ]
    }
  }
}
```

Usage:

```bash
aigametools rig manual create personagem.glb \
  --preset human \
  --weights weights.json \
  -o personagem-rigged.glb
```

The first-level key is the **geometry/mesh index** (import order;
for single-mesh models it is always `"0"`) and the second level is the
**vertex index**. Weights are normalized and limited to the 4 largest influences
(glTF).

#### b) Declarative paint script (`--paint-script`)

Lets you add/subtract/smooth weights without the UI. Each operation can act on
explicit vertices or on a sphere in model space (Y-up):

```json
{
  "operations": [
    {
      "mode": "add",
      "bone": "spine_03",
      "mesh": 0,
      "center": [0, 1.35, 0],
      "radius": 0.18,
      "strength": 0.7
    },
    {
      "mode": "subtract",
      "bone": "pelvis",
      "mesh": 0,
      "vertices": [{ "index": 123, "falloff": 0.8 }],
      "strength": 0.5
    },
    {
      "mode": "smooth",
      "mesh": 0,
      "center": [0, 1.0, 0],
      "radius": 0.15,
      "strength": 0.6
    }
  ]
}
```

```bash
aigametools rig manual create personagem.glb \
  --preset human --scale auto \
  --paint-script paint.json \
  -o personagem-rigged.glb
```

- `add`: moves the bone weight toward `1.0`; `subtract`: reduces toward `0`;
  `smooth`: blends with the average of neighboring vertices.
- `vertices`: list of indices or `{index, falloff}` (falloff 0..1).
- `center` + `radius`: selects vertices by distance in 3D space (smoothstep
  falloff).
- After each change the weights are renormalized and limited to 4 influences.

### 4.6 Include catalog clips in the GLB

```bash
aigametools rig manual create personagem.glb \
  --preset human --scale auto \
  --clips human/idle,human/walk \
  -o personagem-animado.glb
```

- `--clips none`: exports only the rig.
- `--clips all`: includes all clips of the preset.
- `--clips id1,id2`: specific list; check with
  `aigametools animation catalog list --rig human --query walk`.
- The catalog must be available in the runtime/`AIGAMETOOLS_HOME` or provide
  `--catalog-dir`.

If you need to retarget from a skeleton different from the preset, export the rig without
clips and use the animation CLI:

```bash
aigametools animation create personagem-rigged.glb \
  --source animacao.glb \
  --map auto \
  --bone-map Hips=pelvis,Spine=spine_01,Head=head \
  --root-motion \
  -o personagem-final.glb
```

`--bone-map` accepts `source=target` pairs; `--mapping-file` accepts JSON
`{ "source": "target" }` (the bone mapping preset saved in the UI). Use
`--map names|position|auto`, `--mode retarget|simple` and `--clips` /
`--target-clips` as needed.

## 5. `rig-layout.json` schema

```json
{
  "version": 1,
  "preset": "human",
  "hand_variant": "all-fingers",
  "meshes": ["mesh-0"],
  "skeleton": {
    "scale": 1.0,
    "offset": [0, 0, 0],
    "rotation_deg": [0, 0, 0],
    "bones": {
      "root": {
        "parent": null,
        "head": [0, 0, 0],
        "position": [0, 0, 0],
        "quaternion": [0, 0, 0, 1],
        "scale": [1, 1, 1]
      }
    }
  },
  "skinning": {
    "head_correction": false,
    "head_plane_height": 1.4
  },
  "weight_overrides": {},
  "clips": []
}
```

- `head` is in **Y-up** coordinates (same as glTF/Three).
- `position`, `quaternion` and `scale` are local bone transforms (used when
  importing back in the UI).
- `weight_overrides` uses the geometry/vertex indices described above.

## 6. Best practices for better results

1. **Input pose**: send the model in T-pose or A-pose, upright, with arms
   away from the torso and legs apart. This greatly improves automatic
   weights.
2. **Preset choice**: use the one closest to the anatomy (human, quadruped,
   bird, fish, snake etc.); check the reference image at
   `rig-presets/<preset>/reference.png`.
3. **Scale/auto-fit**: leave `--scale auto` as default; use `--scale N` only
   to compensate for models with unexpected units.
4. **Joints**: in the CLI, use `--layout` produced by the UI for fine
   positioning. Manual joint adjustments in the CLI are good for small corrections and
   reproducibility.
5. **Hands**: in the human, `all-fingers` preserves all fingers;
   `thumb-and-index`, `simplified-hand` and `single-bone` reduce bones and make
   skinning simpler/faster.
6. **Large head**: enable `--head-correction` and set `--head-plane` to the
   neck height (in Y-up). Vertices above the plane stop being pulled
   by the arms.
7. **Weight painting**: start from automatic weights; use `subtract`/`smooth`
   on shoulders, hips, knees and neck; use `weights.json` for targeted,
   versionable corrections.
8. **Clips**: if the preset is the same as the catalog, include directly with `--clips`;
   if the rig was manually edited and some bone was removed, check the
   result in the Animation tab.
9. **Reproducibility**: save `rig-layout.json`, `weights.json` and
   `paint.json` with the model in version control; the same command generates the
   same rig/weights.

## 7. Auxiliary documentation and troubleshooting

- **Presets not found**: run
  `python3 build/vendor-mesh2motion-rig-presets.py --verify` in the checkout or
  pass `--preset-dir`.
- **Catalog not found**: install `animationcatalog` in the dependencies or
  pass `--catalog-dir`; in the checkout,
  `node src/ui/web/scripts/decompress-animation-catalog.mjs`.
- **Model with multiple meshes**: weight overrides use the mesh index in
  import order; prefer one mesh per file or validate the indices.
- **Vertices without weight**: the solver guarantees at least one influence; if a bone
  was removed by the hand variant, old weights of that bone are ignored.
- **GLB with `EXT_meshopt_compression`**: Blender doesn't import meshopt
  compression; use the decompressed CLI catalog or a GLB without compression.
- **Jobs and history**: every command with `-o` records a job in the UI history/Assets
  (same shared queue); `--no-record` disables recording.

## 8. Complete examples

```bash
# Human T-pose with auto-fit and head correction
aigametools rig manual create heroi.glb \
  --preset human --hand all-fingers --scale auto \
  --head-correction --head-plane 1.45 \
  -o heroi-rigged.glb

# UI layout + weight overrides + clips
aigametools rig manual create heroi.glb \
  --layout rig-layout.json \
  --weights weights.json \
  --clips human/idle,human/walk \
  -o heroi-final.glb

# Quadruped with joint adjustment and then animation
aigametools rig manual create lobo.glb \
  --preset fox --scale auto \
  --bone-pos head=0,0.95,0.55 \
  -o lobo-rigged.glb
aigametools animation create lobo-rigged.glb \
  --catalog fox/walk,fox/run --root-motion \
  -o lobo-animado.glb
```
