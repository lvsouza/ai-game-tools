# Python scripts in the container

The authoritative user guide is available offline from the CLI:

```bash
aigametools py --help
aigametools py --help overview
aigametools py --help tools
aigametools py --help tool image.create
aigametools py --help sdk
aigametools py --help scripts
aigametools py --help steps
aigametools py --help queue
aigametools py --help artifacts
aigametools py --help env
aigametools py --help errors
aigametools py --help examples
aigametools py --help examples audio_trim
```

Also in-script:

```python
import aigametools
aigametools.help()
aigametools.help("image.create")
aigametools.help("steps")
```

Key points:
- Asset generation is Python-only: `aigametools py <script.py|"code">` (alias
  `--py`) uploads the project and runs it in the container; stdout/stderr
  stream live and exit code is propagated. Administrative commands (`setup`,
  `update`, `unsetup`, `ui`, `deps`, `jobs`, `help`, `schema`, `tools`, `info`,
  `devices`, `version`) manage the container.
- `aigametools.deps` installs runtimes/models; `aigametools.assets` reads asset
  history; `aigametools.download(source, dest)` requests a host download to the
  CLI output root (cwd by default, override with `-o/--output DIR`);
  `aigametools.docs` shows inline docs for installed Python libraries.
- Tool functions are generated from `tools.json`: `audio`, `image`, `model3d`,
  `mesh`, `rig`, `animation`, plus `run` for `python`/`ffmpeg`/`blender` steps,
  `publish`, `inspect` and `list_jobs`.
- `aigametools.vegetation` controls TreeGen Studio (ProcThreeTree): `catalog`
  (scopes: `all`, `plants`, `rocks`, `scenery`), `schema`, `preset`, `kinds`,
  `catalog_scopes` for discovery; `create` generates any single
  catalog object (trees, shrubs, grasses, flowers, ferns, cacti, fungi, rocks
  and other items) and `ground` generates a seamless scenic grass/ground tile.
  `lods`/`engine`/`maps`/`rig`/`shader_graph`/`leaves`/`growth`/`collision`/
  `atlas`/`sprites`/`snapshot` helpers produce extra outputs in one job.
  Python authoring helpers: `BranchSketch` (branchSketch), `PaintSet` (bark/leaf
  2D and projected paint) and `ShaderGraph` (shader graph presets/editing).
  Install its runtime with `aigametools.deps.ensure("treegen", parts="runtime")`
  (pulls the shared `nodejs` runtime automatically; WebGL ops use headless-gl
  with `TREEGEN_RENDERER=auto|gpu|cpu`).
  Example: `aigametools.vegetation.create(species="English Oak", seed=42,
  height=12, exports=["glb","lods","engine"])`.
  Scenic tile: `aigametools.vegetation.ground(preset="meadow", size=4)`.
- `aigametools.character` controls the experimental Google GNM character
  generator   (web UI and Python SDK):
  `catalog`, `presets`, `controls`, `identity_names`, `expression_names`,
  `joint_names`, `options` and `create` for full-body or head GLBs with
  skeleton, skin weights, UV atlas, PBR materials, expressions, pose overrides
  and reusable recipes. Install with `aigametools.deps.ensure("character")`;
  full reference and cookbook in [`docs/character-python.md`](character-python.md)
  and offline via `aigametools.help("character")`.
  Example: `aigametools.character.create(preset="athletic", seed=7,
  height=1.82, expression="happy", exports=["glb","obj"])`.
- Real tool jobs appear in job history/assets with `pipeline_id = run_id`;
  script runs and internal steps do not.
- Steps share the same FIFO serialized queue and execute in arrival order.
- Requirements install into a cached venv; use `--offline`/`--no-install` for
  controlled environments.
- bpy/Blender scripts run via `run.blender(...)` using the `meshtools`
  runtime's Blender 4.5.9; orchestration Python cannot import `bpy`.
- See `docs/cli-api.md` for the low-level HTTP contract.
