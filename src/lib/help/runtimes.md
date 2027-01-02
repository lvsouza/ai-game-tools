# Tool runtimes (engines behind the tools)

Each tool maps to one or more engines inside the container. The runtime is
installed on demand from Settings → Tools or:

  aigametools deps status
  aigametools deps install <runtime> [--parts runtime,models] [--token TOKEN]
  aigametools deps remove <runtime> [--purge]

A tool help page (`aigametools help <tool_id>` or
`aigametools py --help tool <tool_id>`) prints the exact runtime(s) used by
that tool, hardware requirements, dependency relation, license and the install
command.

Runtime map (see `tools.json` `exec.tool` and `pipeline[*].exec.tool`):

  pipertts        Piper TTS (CPU)                        audio.speak
  acestepmusic    ACE-Step 1.5 (CPU/GPU PyTorch)         audio.music
  mosssfx         MOSS SoundEffect v2 (GPU PyTorch)      audio.effect
  ffmpeg          FFmpeg (built in the container image)  audio.editor, run.ffmpeg
  fluximage       FLUX.2 Klein 4B via stable-diffusion.cpp/Vulkan
                                                         image.create, image.edit
  birefnet        BiRefNet (background removal, PyTorch)  model3d.background
                                                         required by trellis2model
  trellis2model   TRELLIS.2-4B + DINOv3                  model3d.create, model3d.shape,
                                                         model3d.texture, mesh.postprocess
  meshtools       Blender 4.5.9 headless + mesh scripts  mesh.*, animation.retarget,
                  + Python 3.12/meshopt helper           rig.manual (browser)
  nodejs          Node.js 24 shared runtime (node/npm)   shared by treegen; future JS tools
  skintokensrig   SkinTokens (PyTorch ROCm/CUDA + bpy)   rig.create (canonicalizes humanoid bone names)
  ardy            ARDY text-to-motion + LLM2Vec          animation.ardy
                  (retargeting with Blender/meshtools)
  qwen3           Qwen3-4B shared text model             helper for flux/trellis/prompt AI
  localai         llama.cpp CPU runtime                   prompt translate/improve/asset naming
  autoremesher    AutoRemesher (quad remesh comparison)  optional mesh tooling
  animationcatalog CC0 Mesh2Motion clips                 animation.create (browser only)
  character       Google GNM 4.0 (CPU, Apache-2.0)        character.create (UI + Python SDK)

Important notes:
- `vegetation.create` runs ProcThreeTree recipes headlessly through the shared
  `nodejs` runtime plus `gl` (headless-gl WebGL2): catalog discovery uses
  scopes `all`, `plants`, `rocks` and `scenery`; full recipe control for any
  individual catalog object (trees, shrubs, grasses, flowers, ferns, cacti,
  fungi, rocks and other items), branch sketches, bark/leaf 2D/projected paint,
  shader graphs, GLB/glTF/OBJ/PTT/PLY/STL/FBX exports, mesh LODs, TGE1 engine
  packs, PBR maps, rigs with wind clips, leaf transforms, impostor atlas,
  sprites and snapshots. `vegetation.ground` generates seamless scenic
  grass/ground tiles (GLB + PBR maps + ground.json). `TREEGEN_RENDERER=auto`
  tries Mesa GLES (GPU) when `/dev/dri` exists and falls back to SwiftShader
  (CPU); `gpu`/`cpu` force a backend. Other JS tools can declare
  `requires: ["nodejs"]` and reuse `runtimes/nodejs/usr/bin/node` (and `npm`).
- `birefnet` is independent from `trellis2model`: it installs the BiRefNet runtime
  and weights only, and `model3d.background` can run without TRELLIS. TRELLIS requires
  `birefnet` for its 3D pipelines and shares its weights. On 8 GB cards both FP16
  (~2.5 GB VRAM) and FP32 (~5 GB VRAM) fit; FP32 uses the same downloaded weights.
- `character.create` runs Google GNM 4.0 headlessly (Python 3.12 + NumPy) and
  is experimental: geometry-first full-body/head characters with rig, skin
  weights, packed UV atlas, basic PBR materials, semantic expressions, pose
  JSON and glb/obj/ply exports. It is available in the Settings -> Tools
  screen and Python SDK. The Python SDK exposes every identity, expression
  and pose control; see `aigametools.character` and
  `aigametools.help("character")` / `docs/character-python.md`.
- Tools using CUDA/ROCm need a compatible GPU; CPU fallback depends on the
  specific engine. GPU tasks run one at a time through the serialized queue.
- `mesh.*`, `animation.retarget` and `run.blender` use Blender inside the
  `meshtools` runtime. Python orchestration code cannot `import bpy`; run a bpy
  script through `run.blender(...)` (see `aigametools py --help steps`).
- `rig.manual` and `animation.create` are browser-side tools and are not
  available through the container Python SDK.
- `ffmpeg` is part of the base container image (no deps install required).
- Models/runtimes are not embedded in the image: the first install downloads
  weights into `state/`, so disk space and network are required.
