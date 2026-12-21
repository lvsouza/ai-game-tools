# meshtools — 3D mesh post-processing

**Blender headless** runtime (4.5 LTS) to make AIGameTools-generated GLBs
game-ready: cleanup/watertight and LODs.

## Commands

```bash
meshtools cleanup model.glb -o model_clean.glb
meshtools cleanup model.glb -o model_clean.glb --mode solid --target-faces 50000
meshtools lod model.glb -o model_lod0.glb --preset desktop
meshtools lod model.glb --out-dir out/ --levels 4 --bake-normals
meshtools inspect model.glb --json
```

## Cleanup modes

- `preserve` (default): vertex merge, holes, degenerates, loose geometry,
  interior faces, normals and optional decimation. **Keeps UVs, materials, rig,
  weights and animations.**
- `solid`: joins the meshes, applies voxel remesh (guarantees a closed surface)
  and then decimates. **Destroys UVs/rig/animation** — use it for static props.

The report (`*.report.json`) includes `watertight`, `boundary_edges`,
`non_manifold_edges`, components and bone/animation counts before and after.
Legitimately open meshes (foliage, cloth, planes) stay open in
`preserve`; the report only informs.

## LODs

- `--preset mobile|desktop|hero` picks default ratios; `custom` uses
  `--ratios` (e.g. `0.5,0.25,0.125`) or `--faces` (e.g. `50000,15000,5000`).
- Output: `<base>_lod0.glb` … `<base>_lodN.glb`, `lods.json` and, if bake is
  enabled, `<base>_lodN_normal.png`.
- The normal map bake runs on **Cycles CPU** (selected→active). If the low
  level lacks UVs, a `smart_project` is done. Bake failures do not abort the job:
  the LOD is written without a normal map and the reason goes into `warnings`.
- Rig/animation are preserved in the LODs (the Armature modifier remains targeted).

## Input format

Accepts `.glb`, `.gltf`, `.obj` and `.fbx`. The glTF axis is kept (`export_yup`),
with no automatic rescale.

## Variables

- `MESHTOOLS_BLENDER`: explicit path to the Blender binary.
- `MESHTOOLS_DATA_DIR`: Blender config/scripts/temp (defaults to the data dir).

## Animation (retarget)

The `meshtools animation create TARGET.glb` command applies clips to a rig
using the same embedded Blender. Accepted sources: a `.glb/.gltf/.fbx` file with
clips or the Mesh2Motion catalog (`--catalog human/walk`).

- `--map auto|names|position` and `--bone-map source=target` control the mapping.
- `--mode retarget` compensates the rest pose; `simple` copies local rotations.
- `--root-motion/--no-root-motion` controls root-bone translation.
- `animation catalog list|search` reads the catalog; `animation inspect` summarizes a GLB.
- The original catalog uses `EXT_meshopt_compression`, which Blender cannot import.
  The build generates a decompressed `ui/dist/animation-catalog-cli` with
  `src/ui/web/scripts/decompress-animation-catalog.mjs`.
