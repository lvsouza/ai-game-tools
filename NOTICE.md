# Credits, provenance and licenses

AIGameTools is an integration/packaging layer. All credit for the
tools, models and libraries goes to their respective authors. The components
below are obtained from public repositories, with versions pinned by commit
when applicable. See each project's `LICENSE`/`LICENSES` for the exact
terms; the license files of vendored components are kept alongside
the code.

This project is not affiliated with the authors of the listed components. Trademarks and names
belong to their respective owners.

## Project license

Copyright 2026 Lucas Souza.

The code of this project is licensed under the **Apache License 2.0**
(see [`LICENSE`](LICENSE)). This `NOTICE.md` is the NOTICE file of the
Apache-2.0 work: it must be kept with redistributions of the project.

Exceptions, which keep their own upstream licenses and are **not** covered by
the Apache-2.0 grant:

- `src/tools/skin-tokens/app/**` - MIT (VAST-AI-Research); the
  `src/tools/skin-tokens/app/src/model/michelangelo/**` subtree is
  **GPL-3.0-or-later**.
- `src/tools/mesh-tools/runtime/scripts/**` - **GPL-3.0-or-later** (they run
  inside Blender's `bpy`, which is GPL-3.0).
- `src/tools/moss-soundeffect/**` - Apache-2.0/MIT/BSD components, see its
  `LICENSES/` and `THIRD_PARTY_NOTICES.md`.
- `src/tools/local-llm/licenses/**` - Apache-2.0 notices of the shared text
  model.
- `src/ui/web/public/animation-catalog/**` - CC0-1.0 (Mesh2Motion); the
  adapted Mesh2Motion code in `src/ui/web/src/rig/**` is MIT.
- Every third-party tool, model and runtime listed below.

## Commercial use of generated content

The models used by this project allow the commercial use of their outputs
(music, images, 3D models, rigs, audio), subject to the terms below. The
project does not bundle or download by default any non-commercial model.

- Apache-2.0, MIT, BSD and CC0 components impose no restriction on outputs.
- The **DINOv3 License** allows commercial use and disclaims ownership of
  outputs/results; it imposes attribution and trade-control obligations on the
  DINOv3 materials themselves (see below).
- **GPL-3.0** components (Blender, the mesh scripts, the Michelangelo subtree,
  the libQEx/CoMISo libraries linked into AutoRemesher) do not cover the content
  they generate; outputs can be used commercially.
- The **NVIDIA Open Model Agreement** (ARDY checkpoints) states that the works
  "are commercially usable" and that NVIDIA "does not claim ownership to any
  outputs generated using the Works".
- The **Llama 3 Community License** (ARDY text encoder) allows commercial use
  of outputs, with attribution and a 700M monthly-active-users threshold for
  the model itself.
- Third-party services or models installed by the user outside this project
  (e.g. additional Piper voices) follow their own licenses.

## Tools and runtimes

| Component | Authors | Source | Version/commit | Use | License |
|---|---|---|---|---|---|
| ACE-Step 1.5 | ACE Music | https://github.com/ACE-Music/ACE-Step-1.5 | `ca1e85fe9430179831e6bc6be790c332190a3866` | music generation | MIT |
| MOSS-TTS / MOSS SoundEffect v2 | OpenMOSS | https://github.com/OpenMOSS/MOSS-TTS | `6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0` | sound effects | Apache-2.0 |
| SkinTokens | VAST-AI-Research | https://github.com/VAST-AI-Research/SkinTokens | `273b691d35989d71cd17ff2895fdc735097b92d1` | mesh rigging | MIT (Michelangelo subtree GPL-3.0-or-later) |
| TRELLIS.2 (consumer fork) | Microsoft / 4lbi3 | https://github.com/4lbi3/trellis2-consumer | `577fb7c8f57be2202d149188059ed5f76610f1a9` | image → 3D | MIT |
| Blender (headless, 4.5 LTS) | Blender Foundation | https://www.blender.org | `4.5.9` | cleanup, retopology and LODs | GPL-3.0 |
| meshopt (Python binding) | Aidan Newsome | https://github.com/aidannewsome/meshopt | `0.1.1` | EXT_meshopt_compression decoding helper | MIT |
| meshoptimizer | Arseny Kapoulkine | https://github.com/zeux/meshoptimizer | `1.3` (vendored in meshopt) | vertex/index codecs and filters | MIT |
| NumPy | NumPy developers | https://github.com/numpy/numpy | `2.5.5` | arrays for the meshopt helper | BSD-3-Clause |
| AutoRemesher | huxingyi (Jeremy HU) | https://github.com/huxingyi/autoremesher | `1068b15b6297fe530ff4f86a403e1b1365be322e` | optional quad retopology engine | MIT (bundled libQEx/CoMISo GPL-3.0; Qt5 LGPL-3.0) |
| stable-diffusion.cpp | leejet | https://github.com/leejet/stable-diffusion.cpp | `da1c031c0b1b0d3c4ee1a8fdfaa124be8eb8c723` | FLUX inference | MIT |
| Piper | rhasspy | https://github.com/rhasspy/piper | release `2023.11.14-2` | speech synthesis | MIT |
| piper-voices | rhasspy | https://huggingface.co/rhasspy/piper-voices | - | ONNX voices | per voice (see below) |
| llama.cpp | ggml-org | https://github.com/ggml-org/llama.cpp | release `b11556` | CPU runtime of Local AI | MIT |
| ARDY | NVIDIA | https://github.com/nv-tlabs/ardy | `e706e27acc88070918308a10922b8f7174d0825e` | text-to-motion animation | Apache-2.0 (checkpoints: NVIDIA Open Model Agreement) |

### Blender (GPL-3.0)

The `meshtools` runtime embeds the official Blender 4.5 LTS. Blender is distributed
under **GPL-3.0**; the scripts in `src/tools/mesh-tools/runtime/scripts/` use the
Python API (`bpy`) and are made available under **GPL-3.0-or-later** (SPDX headers
in each file) to maintain compatibility. The content generated by the scripts
(GLBs, reports, normal maps) is not affected by Blender's license.

When an AppImage bundles Blender, the corresponding source code is available from
the Blender Foundation at <https://www.blender.org> (version `4.5.9`).

Small GLBs using `EXT_meshopt_compression` are decompressed before import by a
Python 3.12 helper (`decompress_glb.py`) running inside the `meshtools` runtime
venv. The codecs come from the `meshopt` Python binding (MIT) over
meshoptimizer 1.3 (MIT); the helper uses NumPy (BSD-3-Clause). Their licenses are
copied into `usr/share/meshtools/licenses/` when the runtime is installed.

### AutoRemesher (MIT, GPL-3.0 dependencies)

AutoRemesher is an optional quad retopology engine installed on demand as its own
runtime (never embedded in the AppImage). The repository is MIT, but the built
binary links **libQEx** and **CoMISo** (GPL-3.0) and the **Qt5** runtime
(LGPL-3.0). Source code is available from the upstream projects
(<https://github.com/huxingyi/autoremesher> and its acknowledgements page).

### DINOv3 (DINOv3 License)

DINOv3 ViT-L/16 (<https://huggingface.co/facebook/dinov3-vitl16-pretrain-lvd1689m>)
is used by TRELLIS.2 for image conditioning. The DINOv3 License
(<https://ai.meta.com/resources/models-and-libraries/dinov3-license/>) permits
commercial use and does not restrict outputs.

The DINOv3 weights are **not redistributed** with this project: the user accepts
the license on Hugging Face and provides a read token; the application then
downloads them from Meta's official repository. Built with DINOv3.

## Weights and models

Weights are downloaded from the repositories below and are not versioned.

- ACE-Step: `ACE-Step/Ace-Step1.5`, `ACE-Step/acestep-v15-base`,
  `ACE-Step/acestep-5Hz-lm-0.6B` - MIT (commercial use of generated music
  confirmed by the authors).
- MOSS: `OpenMOSS-Team/MOSS-SoundEffect-v2.0` - Apache-2.0.
- SkinTokens: `VAST-AI/SkinTokens`, `Qwen/Qwen3-0.6B` - MIT;
  Qwen3-0.6B config Apache-2.0.
- TRELLIS.2: `microsoft/TRELLIS.2-4B`, `microsoft/TRELLIS-image-large` - MIT;
  `ZhengPeng7/BiRefNet` - MIT; `facebook/dinov3-vitl16-pretrain-lvd1689m` -
  DINOv3 License (downloaded by the user from the official repository, not
  redistributed).
- FLUX.2 Klein: `leejet/FLUX.2-klein-4B-GGUF`,
  `leejet/FLUX.2-klein-base-4B-GGUF`, `Comfy-Org/flux2-dev` (only the FLUX.2
  VAE, which Black Forest Labs releases under Apache-2.0).
- Shared text model (FLUX.2 Klein and Local AI): `unsloth/Qwen3-4B-GGUF`
  (`Qwen3-4B-Q8_0.gguf`, from `Qwen/Qwen3-4B`) - **Apache-2.0**. The `localai`
  runtime uses `llama.cpp` release `b11556` (MIT). The model license texts live
  in `tools/qwen3/licenses/` and the llama.cpp license in
  `usr/share/doc/localai/` in the runtime.
- Piper: only `pt_BR-cadu-medium` is shipped by default. Its training data is
  **CC0** (retrained from the CC0 `rdh` base), so it is on the Piper
  commercial-use list. The voice catalog still lists other voices for the user
  to download; many are non-commercial, so check the `MODEL_CARD` before using
  a voice commercially.
- ARDY: `nvidia/ARDY-SOMA-RP-30FPS-Horizon60` (and the other checkpoints in the
  `nvidia/ardy` collection) - **NVIDIA Open Model Agreement**, which permits
  commercial use and does not claim ownership of outputs; redistribution must
  keep the license and the NOTICE attribution. Text encoder:
  `Aero-Ex/KIMODO-Meta3_llm2vec_NF4` - NF4-quantized LLM2Vec encoder published by
  the Aero-Ex low-VRAM fork of ARDY (https://github.com/Aero-Ex/ardy), loaded
  with `bitsandbytes` (MIT); the bf16 fallback uses
  `McGill-NLP/LLM2Vec-Meta-Llama-3-8B-Instruct-mntp` and `...-mntp-supervised`
  (LLM2Vec project, MIT code) built on `meta-llama/Meta-Llama-3-8B-Instruct` -
  **Llama 3 Community License** (gated; accept it on Hugging Face and provide a
  token). The weights are downloaded by the user and are not redistributed with
  this project.

## Build and packaging tools

- AppImage / appimagetool - https://github.com/AppImage/appimage.github.io
- uv - Astral - https://github.com/astral-sh/uv
- python-build-standalone - https://github.com/astral-sh/python-build-standalone
- AMD ROCm (`rocm[libraries,devel,device]`, `rocm/whl-next` wheels)
- Ubuntu 24.04 and Python 3.10/3.12 official base images
- PyTorch, torchvision, transformers, diffusers, Hugging Face Hub and other
  Python dependencies installed from each project's pinned requirements

## Vendored code

Two directories were originally cloned with their own git history. To keep
the repository self-contained and avoid broken gitlinks in new clones, the
nested `.git` directories were removed and the trees were vendored. Provenance
is in [`build/vendor-commits.txt`](build/vendor-commits.txt):

- `src/tools/piper-tts` - local development history (no remote).
- `src/tools/skin-tokens/app` - upstream `VAST-AI-Research/SkinTokens`
  (keeps `app/LICENSE`).

## UI animation catalog (Mesh2Motion)

The **Animation** and **Manual rig** tabs embed assets from the Mesh2Motion project and
adapt parts of its rig solver/editor (MIT code) to run in the browser.

| Component | Authors | Source | Version/commit | License |
|---|---|---|---|---|
| Catalog animations (GLB) | Scott Petrovic / Mesh2Motion | https://github.com/Mesh2Motion/mesh2motion-app | `342da14956893dab0d2a4687588c2ce09f423e01` | CC0 1.0 |
| Skeleton presets (GLB) and reference images | Scott Petrovic / Mesh2Motion | https://github.com/Mesh2Motion/mesh2motion-app | `342da14956893dab0d2a4687588c2ce09f423e01` | CC0 1.0 |
| Skinning solver, weight painting and rig editing helpers (adapted) | Scott Petrovic / Mesh2Motion | https://github.com/Mesh2Motion/mesh2motion-app | `342da14956893dab0d2a4687588c2ce09f423e01` | MIT |

- Source of the files: `static/assets/<rig>/animations/*.glb` from the commit above,
  vendored in `src/ui/web/public/animation-catalog/` with `catalog.json`,
  SVG thumbnails (generated from the skeleton) and `LICENSE-CC0.MD`.
- We do **not** include `static/test-files/` (contains test Mixamo rigs, outside the
  CC0 collection) nor Mesh2Motion models/variants.
- Animation vendoring script: `build/vendor-mesh2motion-animations.py`;
  the thumbnails use three.js's `GLTFLoader`/`MeshoptDecoder` (MIT) via
  `src/ui/web/scripts/render-mesh2motion-thumbs.mjs`.
- Rig presets: `build/vendor-mesh2motion-rig-presets.py` downloads
  `static/assets/<rig>/skeleton.glb` and `static/rig-reference/<rig>.png` to
  `src/ui/web/public/rig-presets/`.
- Adapted code (MIT): `src/ui/web/src/rig/skinning/`,
  `src/ui/web/src/rig/weight-painting/` and
  `src/ui/web/src/rig/IndependentBoneMovement.ts`, originally in
  `src/lib/solvers/`, `src/lib/processes/weight-painting/` and
  `src/lib/processes/edit-skeleton/` of Mesh2Motion. Integration adjustments,
  coordinate space fixes and adaptation to React/TypeScript were made.

## Character (Google GNM)

The experimental `character` runtime (on-demand dependency) downloads pinned
upstream **Google GNM 4.0** code and weights, plus small AIGameTools wrapper
scripts. No character assets from Epic/MetaHuman, Reallusion or Humanoit are
used or redistributed.

- `src/tools/character/runtime/scripts/recipe.py` - validates tool/recipe
  values against `catalog.json` and `presets.json`;
- `src/tools/character/runtime/scripts/generate.py` - headless GNM evaluation,
  identity/expression/pose resolution, materials and exports;
- `src/tools/character/runtime/scripts/exporters.py` - AIGameTools GLB/OBJ/PLY
  writers, skeleton/skin export, UDIM-to-atlas packing and material splits;
- `src/sdk/aigametools/character.py` - complete Python SDK surface
  (`catalog`, `presets`, `controls`, `create`); the tool is available in the
  web UI and Python SDK.

| Component | Authors | Source | Version/commit | License |
|---|---|---|---|---|
| Google GNM (shape code + weights) | Google LLC | https://github.com/google/GNM | `69a73d4e70c0daacdb2af9e71cc8e52260868781`; weights `google/gnm-v4` revision `8d61589a34a9d2edbaf29a36bf280421f3aab632` | Apache-2.0 |
| NumPy | NumPy contributors | https://numpy.org | 2.5.5 | BSD-3-Clause |
| SciPy | SciPy contributors | https://scipy.org | 1.18.1 | BSD-3-Clause |
| etils | Google LLC | https://github.com/google/etils | 1.15.0 | Apache-2.0 |
| jaxtyping | Patrick Kidger | https://github.com/google/jaxtyping | 0.3.11 | MIT |
| absl-py | Google LLC | https://github.com/abseil/abseil-py | 2.5.1 | Apache-2.0 |
| immutabledict | Corentin Garcia | https://github.com/corenting/immutabledict | 4.3.1 | MIT |
| typing_extensions | Python Software Foundation | https://github.com/python/typing_extensions | 4.16.0 | PSF-2.0 |

The GNM code and weights are downloaded by the user during Settings -> Tools
installation and are not embedded in the repository or container image. GNM
outputs geometry only; skin tones and eye colors are AIGameTools material
presets, and default characters are experimental (no textures, hair or
clothing).

## TreeGen Studio / ProcThreeTree

The `treegen` runtime (on-demand dependency) downloads, bundles and executes
upstream code from **ProcThreeTree / TreeGen Studio** without modifying it.
Only small wrapper/adaptation files live in the repository:

- `src/tools/treegen/bundle/pack.mjs` - adapted from `editor/engine-pack.js`;
- `src/tools/treegen/bundle/exports.mjs` - adapted from `editor/export.js`
  and the export helpers (`editor/model-export.js`, `editor/leaf-files.js`,
  `editor/shader/files.js`, `editor/paint/wrap.js`, `editor/bark-bake.js`);
- `src/tools/treegen/bundle/ops.mjs`, `host.mjs`, `render.mjs`, `sprites.mjs`,
  `effects.mjs`, `sprite-capture.mjs`, `shim.mjs` - the headless Node/WebGL2
  host, sprite/snapshot adapters and DOM/PNG shim written for AIGameTools.
  `ops.mjs` also imports upstream `editor/paint/material.js`,
  `editor/paint/sheets.js`, `src/ground.js` and `src/grass.js` unmodified for
  paint baking and scenic ground tiles;
- `src/sdk/aigametools/vegetation_editors.py` and the `vegetation` SDK helpers -
  Python authoring adapters for TreeGen branch sketches, paint layers and
  shader graphs (the upstream recipe formats are unchanged).

| Component | Authors | Source | Version | License |
|---|---|---|---|---|
| ProcThreeTree / TreeGen Studio | SamG-Coder | https://github.com/SamG-Coder/ProcThreeTree | v2.22.0 | MIT |
| three.js | three.js authors | https://github.com/mrdoob/three.js | 0.187.0 | MIT |
| fflate | 101arrowz | https://github.com/101arrowz/fflate | 0.8.2 | MIT |
| Node.js (shared `nodejs` runtime) | OpenJS Foundation / Node.js contributors | https://github.com/nodejs/node | 24.24.0 LTS | MIT |
| headless-gl (`gl`) | stackgl contributors | https://github.com/stackgl/headless-gl | 10.0.0-rc.3 | MIT |
| ANGLE / SwiftShader (bundled in headless-gl prebuilt) | The ANGLE Project / Google | https://chromium.googlesource.com/angle/angle | Chromium 150 / Electron 43.8.6 | BSD-3-Clause / Apache-2.0 |
| esbuild (build-time only) | Evan Wallace | https://github.com/evanw/esbuild | 0.28.2 | MIT |
| @comfyorg/fbx-exporter-three | Comfy-Org | https://github.com/Comfy-Org/fbx-exporter-three | 1.0.2 | MIT |
