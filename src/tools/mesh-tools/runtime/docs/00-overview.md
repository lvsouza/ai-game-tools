# meshtools — 3D mesh post-processing

**Blender headless** runtime (4.5 LTS) to make AIGameTools-generated GLBs
game-ready: cleanup, retopology, LODs, animation retargeting and manual rigging.

## Commands

```bash
meshtools cleanup model.glb -o model_clean.glb
meshtools cleanup model.glb -o model_clean.glb --target-faces 50000
meshtools retopo model.glb -o model_retopo.glb --target-faces 8000
meshtools retopo model.glb -o model_retopo.glb --quad-format obj,fbx,blend
meshtools lod model.glb -o model_lod0.glb --preset desktop
meshtools lod model.glb --out-dir out/ --levels 4 --bake-normals
meshtools inspect model.glb --json
```

The `mesh postprocess` UI tool (CuMesh repair) runs in the TRELLIS.2 runtime,
not in Blender; see the "Repair with CuMesh" section.

## Cleanup

`cleanup` merges vertices, fills holes, removes interior/degenerate/loose
geometry, recalculates normals and optionally decimates. **It keeps UVs,
materials, rig, weights and animations.** `--merge-distance 0` derives the
threshold from the bounding box; `--max-hole-sides` leaves large open
boundaries untouched; `--objects`/`--skip-objects` restrict which meshes are
processed (the file is exported whole).

The report (`*.report.json`) includes `watertight`, `boundary_edges`,
`non_manifold_edges`, components and bone/animation counts before and after.
Legitimately open meshes (foliage, cloth, planes) stay open; the report only
informs.

`--repair-mode split` separates non-manifold sheets by duplicating vertices
(rig, UV and weights are kept; boundary edges may increase). `delete` removes
the offending faces instead. The `repair` block of the report compares the
welded non-manifold count before and after.

## Retopology

`retopo` rebuilds the topology as quads with **QuadriFlow** and exports a new
GLB. It is destructive by design: **rig, UVs and animations are dropped**, and
a fresh UV map is created at the end (`--no-unwrap` to skip).

- Non-watertight input is voxel-closed first (`--pre-remesh auto`, the default),
  which is what keeps QuadriFlow from failing on ragged meshes. The voxel
  surface is smoothed (`--pre-smooth`, default 10) because QuadriFlow cancels
  on stair-stepped geometry.
- QuadriFlow runs in a child Blender with `--quadriflow-timeout` (default 300s);
  on timeout it retries without sharp preservation and only then fails.
  `--target-faces` is capped to the input face count (QuadriFlow can run for
  hours when asked to upsample).
- `--object` restricts the operation to one mesh (name glob); without it every
  mesh in the file is joined.
- `--project 0..1` shrinkwraps the quads back to the original surface;
  `--project-limit` avoids pulling vertices across big holes.
- `--quad-format obj,fbx,blend` writes quad-preserving companions next to the
  GLB (the GLB itself is always triangulated: glTF only stores triangles).
- The report (`*.report.json`) has quad ratio, watertight status, components,
  mean/max distance to the original surface and the GLB summary.

`solid` cleanup mode was removed; it now fails with a pointer to `retopo`.

### AutoRemesher (optional comparison)

The `autoremesher` runtime recipe builds AutoRemesher for benchmarking. On the
three-model corpus it delivered 97-99% quads and near-zero surface error, but
non-watertight output with non-manifold edges and several components (and it
failed on one smooth organic mesh), while QuadriFlow stayed watertight and
connected. It is **not** part of the default retopo path; reproduce with
`python3 build/compare_retopo.py` and `AUTOREMESHER_BIN`.

## Inspect

`inspect` welds the glTF-split vertices before measuring (`--no-weld` to keep
the raw index buffer) and reports faces, boundary/non-manifold edges,
components, watertight, and rig coverage (`unweighted_vertices`,
`max_influences`, `weighted_bones`). The raw numbers stay under `raw`, so a
"fragmented" GLB can be told apart from a genuinely broken mesh.

## Repair with CuMesh

`mesh postprocess` repairs a shape-only mesh on the GPU through the TRELLIS.2
runtime: duplicate/degenerate faces, non-manifold edges/faces, small
components, orientation, hole filling (perimeter as a fraction of the bbox
diagonal), weighted simplification (`lambda_edge_length`, `lambda_skinny`,
`lambda_curvature`, `lambda_boundary`, `lambda_area`, `qem_regularization`) and
an optional xatlas unwrap. It drops rig/UV/animation by design; use `cleanup`
for rigged assets. `--repair` splits vertices on non-manifold edges;
`--drop-non-manifold-faces` deletes those faces instead (destructive). The
report measures the repaired geometry **before** the UV unwrap, since xatlas
splits vertices on chart seams by design (`after_unwrap` shows those numbers).

## LODs

- `--preset mobile|desktop|hero` picks default ratios; `custom` uses
  `--ratios` (e.g. `0.5,0.25,0.125`) or `--faces` (e.g. `50000,15000,5000`).
- Output: `<base>_lod0.glb` … `<base>_lodN.glb`, `lods.json` (relative paths)
  and, if bake is enabled, `<base>_lodN_<object>_normal.png`.
- Decimation happens on the base mesh, **before** the Armature modifier, so
  poses are never baked and vertex groups survive.
- The normal map bake runs on **Cycles CPU** (selected→active), per object and
  with its own cage distance. Each LOD gets its own material copy. If the low
  level lacks UVs, a `smart_project` is done. Bake failures do not abort the
  job: the LOD is written without a normal map and the reason goes into
  `warnings`.
- Rig/animation are preserved in the LODs (the Armature modifier remains targeted).

## Input format

Accepts `.glb`, `.gltf`, `.obj` and `.fbx`. The glTF axis is kept (`export_yup`),
with no automatic rescale.

GLB/glTF inputs compressed with `EXT_meshopt_compression` (or
`KHR_meshopt_compression`) are decompressed transparently before Blender imports
them, using the runtime's Python 3.12 venv (`meshopt`). Only the container is
rewritten: materials, rigs, skins, morph targets, animations and other extensions
are kept, and the temp file preserves relative image URIs. Outputs are always
standard uncompressed GLBs. If the runtime was installed before this helper
existed, reinstall it with `aigametools deps install meshtools --parts runtime`.

## Variables

- `MESHTOOLS_BLENDER`: explicit path to the Blender binary.
- `MESHTOOLS_DATA_DIR`: Blender config/scripts/temp (defaults to the data dir).
- `MESHTOOLS_PYTHON`: Python 3.12 interpreter from the meshtools venv used by the
  meshopt helper (auto-detected next to `scripts/` when unset).

## Animation (retarget)

The `meshtools animation create TARGET.glb` command applies clips to a rig
using the same embedded Blender. Accepted sources: a `.glb/.gltf/.fbx` file with
clips or the Mesh2Motion catalog (`--catalog human/walk`).

- `--map auto|names|position` and `--bone-map source=target` control the mapping.
- `--mode retarget` compensates the rest pose; `simple` copies local rotations.
- `--root-motion/--no-root-motion` controls root-bone translation.
- `animation catalog list|search` reads the catalog; `animation inspect` summarizes a GLB.
- The original catalog uses `EXT_meshopt_compression`; the Blender scripts now
  decompress it transparently, and the build still generates a decompressed
  `ui/dist/animation-catalog-cli` for the browser with
  `src/ui/web/scripts/decompress-animation-catalog.mjs`.
