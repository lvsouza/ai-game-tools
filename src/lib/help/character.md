# Character generation from Python (Google GNM)

`aigametools.character` generates experimental parametric human characters with
**Google GNM 4.0** (Apache-2.0). It is available in the **web UI** and **Python
SDK**. `aigametools py` is the generic runner for Python scripts inside the
container.

The engine produces **geometry-first** characters: full body, head, hands,
eyes, teeth, gums and tongue with a rig, skin weights, UVs and basic PBR
materials. It does **not** generate skin textures, hair, clothing or facial
blendshapes yet; expressions are baked into the geometry and colors are
material presets. The GNM Body release is a preview without trained pose
correctives, and its proportions come from adult cohorts.

---

## 1. Installation

### From the UI
Open **Settings → Tools** and install **Character (GNM, experimental)**. The
runtime and weights are downloaded on demand (~270 MB runtime + ~127 MiB of
model files); nothing is bundled in the container image.

### From Python
```python
import aigametools

status = aigametools.deps.ensure("character")       # install missing parts
print(aigametools.deps.status()["tools"])           # all dependency status
print(aigametools.deps.installed("character"))      # True when ready
print(aigametools.deps.missing("character"))        # [] when ready
```
- `deps.ensure("character")` installs `runtime` and `models` if missing.
- Partial installs are supported:
  `deps.ensure("character", parts="runtime")` or `parts="models"`.
- `deps.remove("character")` (or Settings) removes the runtime/weights;
  project artifacts and job history stay untouched.
- After installation, generation is fully local/offline.
- The runtime pins GNM commit `69a73d4e70c0daacdb2af9e71cc8e52260868781` and
  weights from `google/gnm-v4` revision `8d61589a34a9d2edbaf29a36bf280421f3aab632`.
  See `NOTICE.md` for licenses.

Catalog/help calls require the runtime metadata:

```python
catalog = aigametools.character.catalog()
help_text = aigametools.help("character")            # full offline guide
tool_doc = aigametools.help("character.create")     # generated field reference
```

---

## 2. Quick start

```python
import aigametools

aigametools.deps.ensure("character")

job = aigametools.character.create(
    preset="athletic",
    seed=7,
    height=1.82,
    build=1.35,
    face=1.0,
    expression="happy",
    skin_tone="olive",
    eye_color="brown",
    exports=["glb", "obj"],
)

print(job.status, job.error)
for artifact in job.artifacts:
    print(artifact.name, artifact.type, artifact.capabilities, artifact.path)

primary = next((a for a in job.artifacts if a.primary), None)
if primary:
    primary.download("characters/character.glb")
```

In an `aigametools py` script, write to `outputs/` or call
`aigametools.download(job, dest="characters/")` to request host downloads:

```bash
aigametools py create_character.py -o out/
```

A complete runnable example is in
`src/lib/help/examples/character_create.py` and
`src/lib/help/examples/character_workflow.py`.

---

## 3. Core concepts

### Variants
| Variant | Geometry | Identity | Expression | Control joints | Exported joints |
|---|---|---|---|---|---|
| `body` (default) | 37,105 vertices, 74,000 triangles | 352 (61 skel + 100 body + 100 face + 80 teeth + 8 hand + 3 eyes) | 383 | 64 (195 DoF) | 88 with `helper_joints=True`, 64 otherwise |
| `head` | 17,821 vertices, 35,324 triangles | 253 sampled from `gender` + `ethnicity` | 383 | 4 (neck, head, eyes) | 4 |

The body mesh includes skin, eyes (sclera/iris/pupil/cornea), upper/lower teeth
& gums, tongue and mouth interior. Coordinates are metres, Y-up, ground-planted
A-pose; template height is 1.708 m.

### Deterministic seed
`seed` drives body skeletal/body/face/hand sampling and the semantic expression
sampler. The same seed + parameters produce the same character. Seed range:
`0..2147483647`. Changing the seed changes the sampled identity and expression;
explicit `identity`/`expression_vector` arrays replace or override sampling.

### Presets
Presets set `seed`, `height`, `build`, `face`, `expression`, `skin_tone` and
`eye_color`; explicit arguments override them. Use
`aigametools.character.presets()` to inspect the live list.

| id | label | seed | height | build | face | expression | skin | eyes |
|---|---|---|---|---|---|---|---|---|
| `neutral` | Natural | 42 | 1.70 | 1.00 | 1.00 | neutral | medium | brown |
| `slim` | Slim | 7 | 1.78 | 0.55 | 0.85 | neutral | light | green |
| `athletic` | Athletic | 11 | 1.80 | 1.55 | 1.00 | neutral | olive | brown |
| `robust` | Robust | 23 | 1.75 | 1.90 | 1.15 | neutral | brown | brown |
| `compact` | Compact | 5 | 1.58 | 1.15 | 1.00 | neutral | medium | hazel |
| `tall` | Tall | 31 | 1.90 | 0.95 | 1.00 | neutral | dark | brown |
| `classic` | Classic | 17 | 1.66 | 1.00 | 1.20 | neutral | light | blue |
| `expressive` | Expressive | 29 | 1.72 | 1.05 | 1.25 | happy | medium | gray |

### Parameter precedence
```
engine defaults < preset recipe < recipe_file < explicit arguments
```
`create()` sends only arguments that were explicitly provided. Omitted
arguments keep the preset/recipe/default value, so reuse of a `recipe_file`
preserves its settings unless you override them.

### Materials and colors
`materials=True` splits the GLB into PBR materials: skin, mouth interior,
sclera, iris, pupil, cornea (alpha blend), teeth, gums and tongue. `skin_tone`
and `eye_color` choose material colors from the catalog; they do not generate
albedo textures. `materials=False` writes a single default material.

---

## 4. API reference

### `catalog()`
Returns the merged installed metadata:
- `kind`, `version`, `gnm_version`
- `variants`: per-variant `label`, `vertices`, `quads`, `triangles`,
  `identity_dim`, `expression_dim`, `joints`, `deformation_joints`,
  `identity_groups`, `identity_names`, `expression_groups`,
  `expression_names`, `joint_names`, `joint_parents`,
  `deformation_joint_names`, `deformation_joint_parents`, `mesh_components`,
  `vertex_groups`, `uv_tiles`, `template_height`
- `expressions` (`id`/`label`), `semantic_expressions`, `gender`, `ethnicity`
- `exports` (`glb`, `obj`, `ply`), `atlas` (`columns: 4`, `rows: 2`)
- `presets`, `skin_tones`, `eye_colors` (`id`/`label`/`color`),
  `material_colors`, `defaults`, `installed`

### `presets()`
Returns built-in presets: `[{"id", "label", "description", "recipe"}, ...]`.

### `controls(kind=None, variant="body")`
| Argument | Values | Result |
|---|---|---|
| `kind=None` | all | All sections below |
| `kind="identity"` | identity | `identity`, `identity_groups`, `identity_dim` |
| `kind="expression"` | expression | `expression`, `expression_groups`, `expression_dim` |
| `kind="pose"` | pose | `joints`, `joint_parents`, `deformation_joints`, `deformation_joint_parents`, `joint_count` |

`variant` is `"body"` (default) or `"head"`. Result always includes `variant`.
Unknown `kind`/`variant` raises `ValueError`.

```python
identity = aigametools.character.controls("identity", "body")
print(identity["identity_groups"].keys())
# dict_keys(['skel', 'body', 'face', 'teeth', 'hand', 'eyes'])
print(len(identity["identity"]))              # 352
pose = aigametools.character.controls("pose", "body")
print(pose["joints"][:4])                     # ['hips', 'spine_1', 'spine_2', 'spine_3']
print(len(pose["deformation_joints"]))        # 88
```

### Convenience helpers
- `identity_names(variant="body")` → ordered identity control names.
- `expression_names(variant="body")` → ordered 383 expression names.
- `joint_names(variant="body")` → ordered control joint names (64 / 4).
- `options()` → `{"expressions": [...], "skin_tones": [...], "eye_colors": [...], "exports": [...], "variants": [...]}`.

### `create(...)`
All arguments are optional keyword arguments. Defaults shown are the effective
defaults when no preset/recipe is provided.

| Argument | Type | Default | Range / values | Notes |
|---|---|---|---|---|
| `preset` | str | `"neutral"` | preset ids | Sets seed/height/build/face/expression/colors |
| `seed` | int | `42` | 0..2147483647 | Deterministic sampling |
| `variant` | str | `"body"` | `body`, `head` | Head uses `gender`/`ethnicity`; ignores height/build/face |
| `height` | float | `1.70` | 1.45..2.10 m | Standing height target (body only) |
| `build` | float | `1.0` | 0..2 | Soft-tissue/body variation (0 slim, 2 robust) |
| `face` | float | `1.0` | 0..2 | Facial identity variation |
| `expression` | str | `"neutral"` | `neutral`, `happy`, `smile_wide`, `surprise`, `squint`, `wink_left`, `wink_right`, `corners_down`, `pucker`, `disgust`, `snarl`, `tongue_center` | Semantic expression sampled deterministically |
| `expression_strength` | float | `1.0` | 0..2 | Multiplier for sampled expression |
| `skin_tone` | str | `"medium"` | `light`, `medium`, `olive`, `brown`, `dark` | Skin material color |
| `eye_color` | str | `"brown"` | `brown`, `blue`, `green`, `hazel`, `gray` | Iris material color |
| `materials` | bool | `True` | true/false | PBR material splits |
| `rig` | bool | `True` | true/false | GLB skeleton + skin weights; false = static |
| `helper_joints` | bool | `True` | true/false | 88 joints (with twist helpers) vs 64 |
| `bone_naming` | str | `"gnm"` | `gnm`, `canonical` | GLB bone names: GNM joint names or Mesh2Motion-style canonical names (`pelvis`, `spine_01..03`, `upperarm_l`, `lowerarm_l`, `hand_l`, `thigh_l`, `calf_l`, `foot_l`, `ball_l`, fingers/twists); pose/recipe controls still use GNM names and `summary.json` stores `bone_name_map` |
| `exports` | list/tuple/str | `["glb"]` | `glb`, `obj`, `ply` | CSV/JSON string also accepted; `recipe.json`/`summary.json` always written |
| `gender` | str | `"female"` | `female`, `male` | Head variant identity sampler |
| `ethnicity` | str | `"white"` | `middle_eastern`, `asian`, `white`, `black` | Head variant identity sampler |
| `identity` | list/dict/str | `None` | 352 body / 253 head values, or named dict | List replaces sampled identity; dict overrides named controls |
| `expression_vector` | list/dict/str | `None` | 383 values, or named dict | List replaces full expression; dict overrides named values on top of semantic expression |
| `pose` | list/dict/str | `None` | `(joints, 3)` bone-aligned axis-angle radians, or `{joint: [x,y,z]}` | Body 64, head 4; zeros = A-pose |
| `translation` | list/tuple/str | `None` | `[x, y, z]` metres | Root translation |
| `recipe_file` | str/Path/Artifact | `None` | previous `recipe.json` | Base values; explicit kwargs override |
| `wait` | bool | `True` | | Return queued job if `False` |
| `quiet` | bool | `None` | | Suppress job log forwarding |
| `timeout` | float | `None` | seconds | Wait timeout |
| `advanced` | str | `None` | | Raw engine flags (rarely needed) |
| `raise_on_error` | bool | `True` | | Raise `JobError`/`JobCancelled` |
| `pipeline_id` | str | `None` | | Grouping id (defaults to current script run) |

`**extra` keyword values are forwarded unchanged to the job payload (useful
for test hooks such as `mock_sleep`); prefer the documented fields.

**Returns** a `aigametools.Job`. **Raises** `aigametools.ApiError` for
validation/HTTP/runtime errors, `JobError`/`JobCancelled` while waiting (unless
`raise_on_error=False`).

#### Identity overrides
```python
# Dict: override named controls on top of seeded sampling
create(identity={"face_000": 0.8, "hand_003": -0.4})

# List: replace the complete sampled vector (no seed/height/build/face sampling)
create(identity=[0.0] * 352)

# Discover valid names
print(aigametools.character.identity_names("body")[:5])
print(aigametools.character.controls("identity", "body")["identity_groups"]["body"][:5])
```
A dict is applied to the sampled identity. A list replaces sampling; the
effective height is then measured from the resulting mesh (summary
`measured_height_m`).

#### Expression overrides
```python
create(expression="happy", expression_strength=0.8)
create(expression="happy", expression_vector={"pupils_000": 0.5})
create(expression_vector=[0.0] * 383)
```
A dict overrides named values on the semantic base; a list replaces the whole
383-value vector. Expression labels are case-insensitive ids from
`options()["expressions"]`.

#### Pose
```python
create(pose={"right_arm": [0.0, 0.0, 0.35], "left_arm": [0.0, 0.0, -0.35]})
create(pose=[[0.0, 0.0, 0.0]] * 64)   # body; head uses 4 rows
```
Rotations are **axis-angle radians in bone-aligned joint space**, relative to
the A-pose (zeros). Joint order/names come from `controls("pose", variant)`.
With `rig=True`, GLB vertices remain in bind pose (identity + expression) and
the pose lives on skeleton node transforms with inverse bind matrices from the
GNM rest pose. OBJ/PLY and `rig=False` GLB bake the pose (and translation) into
vertices. No facial blendshapes/animation clips are generated.

#### Head variant
```python
create(
    variant="head",
    seed=11,
    gender="female",
    ethnicity="asian",
    expression="smile_wide",
    skin_tone="light",
    eye_color="brown",
)
```
Head uses the semantic identity sampler (`gender`, `ethnicity`) and the 4-joint
head rig. `height`, `build` and `face` are ignored; `summary.json` records
warnings when they differ from defaults. Head geometry is only ~0.34 m tall
(head only), not a full body.

---

## 5. Control catalog

### Identity groups (body)
| Group | Count | Meaning |
|---|---|---|
| `skel` | 61 | Per-bone axial scale modes (correlated skeletal proportions) |
| `body` | 100 | Full-mesh soft-tissue/build PCA modes |
| `face` | 100 | Head/face residual identity modes |
| `teeth` | 80 | Teeth/gums identity modes |
| `hand` | 8 | Shared hand identity modes |
| `eyes` | 3 | Eyeball identity modes |

Head variant identity has 253 values (teeth 80, eyes 3 and head/face modes);
use `identity_names("head")` for exact names.

### Expression groups (body and head)
| Group | Count |
|---|---|
| `left_eye_region` | 100 |
| `right_eye_region` | 100 |
| `lower_face_region` | 150 |
| `tongue` | 32 |
| `pupils` | 1 |

Semantic labels are sampled from `ExpressionSampler` (GNM decoder); the same
seed gives the same vector. Labels: `neutral`, `happy`, `smile_wide`,
`surprise`, `squint`, `wink_left`, `wink_right`, `corners_down`, `pucker`,
`disgust`, `snarl`, `tongue_center`.

### Pose joints
Body control joints: `hips` (root), `spine_1..3`, `neck`, `head`, left/right
eyes, shoulders/arms/elbows/hands, 4 joints per finger per hand, legs, knees,
feet and toe bases. The deformation rig adds 24 twist helpers
(`*_arm_twist_1..3`, `*_elbow_twist_1..3`, `*_leg_twist_1..3`,
`*_knee_twist_1..3`). Inspect exact order and parents via `controls("pose",
"body")`. Do not hardcode indices; resolve names with a lookup.

---

## 6. Outputs and artifacts

| Artifact | Generated when | Content |
|---|---|---|
| `model.glb` (primary) | `glb` in exports | Rigged/skinned or static GLB; 9 PBR materials when `materials=True`; TEXCOORD_0 packed atlas |
| `model.obj` | `obj` in exports | Static posed mesh with UVs/normals and per-material groups |
| `model.ply` | `ply` in exports | Static posed mesh (ASCII; no material split) |
| `recipe.json` | always | Reproducible input: params + full identity/expression/pose/translation arrays + resolved metadata |
| `summary.json` | always | Measured height, bounds, counts, material list, atlas mapping, files, elapsed time, warnings |

The server publishes user-facing asset names derived from the job/asset naming
rules; inspect artifacts through `job.artifacts` (names, `primary`,
`capabilities`, `path`, `download()`). `recipe.json`/`summary.json` are
internal in the assets panel but remain available to SDK scripts.

### GLB conventions
- Units: metres; Y-up; A-pose at rest.
- `rig=True`: skin with top-4 normalized weights, up to 88 joints (or 64 without
  helpers; 4 for head), inverse bind matrices, skeleton node transforms carrying
  the requested pose. `rig=False`: static mesh with no skin/joints.
- `bone_naming="gnm"` keeps GNM joint names in the GLB. `bone_naming="canonical"`
  exports Mesh2Motion-style canonical names (`pelvis`, `spine_01..03`,
  `neck_01`, `clavicle_l/r`, `upperarm_l/r`, `lowerarm_l/r`, `hand_l/r`,
  `thigh_l/r`, `calf_l/r`, `foot_l/r`, `ball_l/r`, finger and twist helpers).
  `pose`/`controls()` still use GNM names; the name map is in
  `summary.json["bone_name_map"]`.
- `materials=True`: primitives split across `GNM_skin`, `GNM_mouth_sock`,
  `GNM_sclera`, `GNM_iris`, `GNM_pupil`, `GNM_cornea` (alpha blend), `GNM_teeth`,
  `GNM_gums`, `GNM_tongue`. Colors come from `skin_tone`/`eye_color` and fixed
  material presets (converted sRGB → linear).
- UVs: seven GNM UDIM tiles (1001–1007) are packed into a 4×2 0..1 atlas in
  `TEXCOORD_0`; tile mapping is in `summary.json` under `atlas.tiles`.
- No textures, hair, clothing, facial blendshapes or animation clips are
  generated. Expressions are baked into positions; pose is in skeleton
  transforms for rigged GLB and baked for OBJ/PLY/static GLB.

### `recipe.json`
Keys: `kind` (`character-gnm`), `version`, `preset`, `seed`, `variant`,
`height`, `build`, `face`, `expression`, `expression_strength`, `skin_tone`,
`eye_color`, `gender`, `ethnicity`, `materials`, `rig`, `helper_joints`,
`bone_naming`, `exports`, `identity` (352/253 floats), `expression` (383 floats), `pose`
(64×3 or 4×3), `translation`, `resolved` (`gnm_version`, `measured_height`).

Because the recipe stores full vectors, changing only `seed` while reusing the
recipe keeps the recipe's identity/expression/pose unless you override
`identity`/`expression_vector`/`pose` or omit them. Use `recipe_file` for
reproducibility; edit the JSON or pass explicit overrides to vary it.

### `summary.json`
Keys: `generator`, `gnm_version`, `variant`, `preset`, `seed`,
`measured_height_m`, `bounds.min`/`max`, `vertices`, `triangles`, `joints`,
`helper_joints`, `bone_naming`, `bone_name_map`, `rigged`, `materials`,
`skin_tone`, `eye_color`, `expression`,
`atlas` (`columns`, `rows`, `tiles`, `description`), `exports`, `files`,
`warnings`, `elapsed_seconds`.

---

## 7. Cookbook

### Preset and simple overrides
```python
import aigametools

job = aigametools.character.create(
    preset="expressive",
    seed=31,
    height=1.62,
    expression="surprise",
    expression_strength=0.7,
    skin_tone="dark",
    eye_color="gray",
    exports=["glb"],
)
print(job.status, job.error, [a.name for a in job.artifacts])
```

### Inspect and download artifacts
```python
glb = next(a for a in job.artifacts if a.name.endswith(".glb"))
print(glb.name, glb.capabilities, glb.primary)   # capabilities includes model, rigged
glb.download("characters/hero.glb")              # writes inside the script/container
# In an `aigametools py` run, request a host download instead:
# aigametools.download(job, dest="characters/")
```

### Custom identity
```python
names = aigametools.character.identity_names("body")
print(names[:3], names[-3:])

identity = {name: 0.0 for name in names}
identity["face_000"] = 0.8
identity["body_005"] = 1.2
job = aigametools.character.create(seed=7, identity=identity)
```

### Custom expression
```python
expr_names = aigametools.character.expression_names("body")
vector = [0.0] * len(expr_names)
vector[expr_names.index("pupils_000")] = 0.5
job = aigametools.character.create(
    expression="smile_wide",
    expression_vector={"pupils_000": 0.5},
)
job2 = aigametools.character.create(expression_vector=vector)
```

### Pose
```python
job = aigametools.character.create(
    preset="slim",
    pose={"right_arm": [0.0, 0.0, 0.3], "left_arm": [0.0, 0.0, -0.3]},
    exports=["glb", "obj"],
)
```

### Head variant
```python
job = aigametools.character.create(
    variant="head",
    seed=11,
    gender="male",
    ethnicity="middle_eastern",
    expression="smile_wide",
    skin_tone="olive",
    eye_color="brown",
)
```
Use `identity_names("head")` and `joint_names("head")` for head controls (253
identity values, 4 joints). Height/build/face warnings are recorded in
`summary.json`.

### Static mesh and multiple exports
```python
job = aigametools.character.create(
    preset="compact",
    rig=False,
    materials=False,
    exports=["glb", "obj", "ply"],
)
```

### Reuse a recipe
```python
first = aigametools.character.create(preset="slim", seed=19, exports=["glb"])
recipe = next(a for a in first.artifacts if a.name.endswith("recipe.json"))
second = aigametools.character.create(
    recipe_file=recipe.path,      # Artifact objects are accepted too
    expression="smile_wide",
    exports=["glb"],
)
```
The second job preserves the first job's seed/height/identity/pose and changes
only the expression and export list.

### Batch variations
```python
jobs = [
    aigametools.character.create(
        preset="athletic",
        seed=100 + index,
        height=1.65 + 0.03 * index,
        wait=False,
    )
    for index in range(5)
]
for job in jobs:
    job.wait()
    print(job.id, job.status, [a.name for a in job.artifacts])
```
Jobs share the container's serialized FIFO queue; submit and wait sequentially
or submit with `wait=False` and wait in order.

### Chain with other tools
```python
job = aigametools.character.create(preset="neutral", exports=["glb"])
glb = next(a for a in job.artifacts if a.name.endswith(".glb"))

lod = aigametools.mesh.lod(mesh=glb)
inspect = aigametools.mesh.inspect(mesh=glb)
print(lod.status, inspect.status)
```
The GLB is a normal model artifact and can be inspected, cleaned, retopologized,
LOD-generated or passed to other tools that accept a model file. The animation
mapper understands GNM names (`left_arm`, `left_elbow`, `left_leg`, `left_knee`,
fingers, twist helpers) and automatically maps catalog clips and ARDY motion;
use `bone_naming="canonical"` when you want Mesh2Motion-style names directly in
the GLB. Head outputs contain only `neck`, `head` and eye bones, so they are not
full-body animation targets.

### Errors and retries
```python
try:
    job = aigametools.character.create(preset="missing")
except aigametools.ApiError as exc:
    print("validation:", exc)

job = aigametools.character.create(
    seed=7,
    raise_on_error=False,
)
if job.status != "done":
    print("job error:", job.error, job.status)
```

### Using with `aigametools py`
Save the script as `create_character.py` and run:

```bash
aigametools py create_character.py -o out/
```
Inside the run, relative paths resolve from the uploaded project and
`outputs/` files are auto-published. Call `aigametools.download(job,
dest="characters/")` to materialize the GLB/JSON on the host. See
`docs/python-scripts.md` and `aigametools.help("scripts")` for the generic
script runner.

---

## 8. Errors and troubleshooting

| Symptom / message | Cause and fix |
|---|---|
| `character runtime is not installed` | Install in **Settings → Tools** or run `aigametools.deps.ensure("character")` |
| `GNM model not found: .../gnm_body.npz` / `character weights are not installed` | Install the `models` part: `deps.ensure("character", parts="models")` |
| `Unknown preset: ...` | Use `presets()` ids or omit `preset` |
| `Unknown expression: ...` | Use `options()["expressions"]` ids |
| `Unknown skin_tone` / `Unknown eye_color` / `Unknown gender` / `Unknown ethnicity` | Use ids from `options()` / `catalog()` |
| `Unknown identity control` / `expression control` / `Unknown joint` | Get valid names from `controls()` / `identity_names()` / `expression_names()` / `joint_names()` |
| `identity must have 352 values` (or 253 for head) | Match variant dimension; use `len(identity_names(variant))` |
| `expression_vector must have 383 values` | Use `len(expression_names(variant))` |
| `pose must contain 64 joint rotations` (head: 4) | Use `(joints, 3)` or named dict |
| `height must be between 1.45 and 2.1`, etc. | Use documented ranges in the table above |
| `Unsupported export(s): ...` | Allowed exports: `glb`, `obj`, `ply` |
| `recipe_file not found` / `Unsupported recipe kind` | Pass a path from a previous `recipe.json` artifact; format is `character-gnm` |
| `RuntimeError: ... GNM Python package ...` | Reinstall the `character` runtime |
| Job status `error`, timeout | Check `job.error`; increase `timeout` or run with `raise_on_error=False` |

Common notes:
- `catalog()`, `presets()`, `controls()` and `options()` make an API request;
  install the runtime before calling them.
- Validation happens before queueing; bad values return `ApiError` (HTTP 400)
  and do not create a job.
- `job.status` is `done`, `error`, `canceled`, `queued` or `running`.
- JSON outputs stay in the container workspace/job directory; use
  `artifact.read_bytes()`, `artifact.path` inside scripts, or
  `artifact.download()`/`aigametools.download()` for host copies.

---

## 9. Performance and limits

- CPU-only; typical generation in the dev container is about 1–2 seconds after
  loading the model (inference itself is fast; process startup/model loading
  dominates). The queue is serialized FIFO.
- Model files: `gnm_body.npz` ~79 MB, `gnm_head.npz` ~54 MB; runtime ~270 MB
  installed. Keep the runtime installed for offline use.
- Output GLB size is typically ~3 MB (body) / ~1.5 MB (head); OBJ ~11 MB;
  PLY ~2.4 MB.
- Only `glb`, `obj`, `ply` exports are supported. No texture maps, hair,
  clothing, morph targets, rig animation clips or MetaHuman/Epic assets.
- Values outside the documented ranges or unknown names fail validation with a
  clear error; no silent fallback.

---

## 10. Licensing and scope

- Google GNM 4.0 code and weights: Apache-2.0; details and pinned revisions in
  `NOTICE.md`.
- No Epic/MetaHuman, Reallusion or Humanoit assets are used or redistributed.
- The tool is experimental: treat outputs as a geometry-first base for further
  texturing, grooming and clothing in your pipeline. Review results before
  production use.
- Available in the web UI and Python SDK.
