# AIGameTools

Local media generation suite with seven AI tools, a unified CLI
(`aigametools`) and a single web interface.

There are two artifacts:

- **AppImage (shell)**: only our code (CLI, server, compiled UI,
  installer, recipes and small assets). The user chooses, in
  **Settings → Tools**, which runtimes, weights and animations to download from
  the upstream repositories; tools with a gated model request the user's own
  token at download time.
- **Slim container**: the same model, running in Docker, with state persisted
  in `/data`.

## Tools

| Command | Tool | Task |
|---|---|---|
| `aigametools audio speak` | Piper TTS | speech (CPU) |
| `aigametools audio music` | ACE-Step 1.5 | music (CPU) |
| `aigametools audio effect` | MOSS SoundEffect v2 | sound effects (GPU) |
| `aigametools image create/edit` | FLUX.2 Klein 4B | images (Vulkan/RDNA3) |
| `aigametools rig create` | SkinTokens | automatic mesh rigging (GPU) |
| `aigametools rig manual` | Blender + Mesh2Motion presets | manual rig: presets, joints, skinning and weight painting (CPU) |
| `aigametools model3d create` | TRELLIS.2 | image → 3D (GPU) |
| `aigametools mesh cleanup/lod` | Blender headless | cleanup/watertight and LODs (CPU) |
| `aigametools animation create` | Blender headless | animation retargeting (CPU) |

The **mesh** tools (`mesh.cleanup`/`mesh.lod`) also appear directly in the side
rail when the **3D** type is active (alongside Shape, Texture, 3D fast, Rig and
Animation), and as shortcuts in the footer of the Shape viewport (and of any
GLB): they clean the model and generate LODs with `lods.json` and normal maps.

In the UI, the central header switch toggles between **Audio**, **Image** and
**3D**; the left rail shows the tools of the active type. The route is
synchronized in `/:type/:tool` (e.g. `/3d/model3d.shape`) and the selected job in
`?jobid=...`, enabling direct links; the sidebars live in the backend state.

### Local job and asset naming (optional)

With the **Local AI runtime** and the shared **Qwen3-4B** model installed, in
addition to the prompt buttons described below, each completed job receives a
`snake_case` English name
and each media asset (image, audio, model, texture) receives its own name,
generated after the output exists. The job name appears in
history/queue/details and the asset name in cards, players and viewport
selectors; published files use `<asset_slug>.<ext>`. One model call is made per
name (one for the job and one per asset). Internal files (`thumbnail`,
`lods.json`, `*.report.json`, logs) are not named.

The behavior is enabled by default and can be disabled in **Settings →
General → Job and asset naming**. Without the package installed (or with the
option off), nothing is downloaded automatically and names stay as before:
a title derived from the prompt and files `<tool>-<jobid>.<ext>`. In the
AppImage and the container, the runtime and the ~547 MB of weights are
installed/removed manually through the card in **Settings → Tools**.

The same animation capability as the browser tab is available in the CLI via
`aigametools animation create`, with clips from a file or the Mesh2Motion catalog.
The aliases `model3d cleanup|watertight|lod` also point to the mesh
tools.

The **Animation** tab (`animation.create`) runs entirely in the browser: load
a rigged model (e.g. output of `rig create`), upload a GLB/GLTF/FBX with clips
or choose from the **ready-made animation catalog**, map the bones (auto +
manual) and export a combined GLB, saved to history/assets. It uses no GPU or
extra runtime.

The manual rig uses the skeleton presets (human, fox, bird, dragon, kaiju,
spider, snake, fish and horse) and the weight solver/painting adapted from
[Mesh2Motion](https://github.com/Mesh2Motion/mesh2motion-app). The same layout
edited in the UI can be reproduced in the CLI via `rig-layout.json`; see the
[complete manual rig CLI guide](docs/rig-manual-cli.md).

The catalog embeds 342 CC0 animations from [Mesh2Motion](https://github.com/Mesh2Motion/mesh2motion-app)
(SVG thumbnails and metadata in the package; the ~21 MB GLBs are downloaded in
**Settings → Tools → Animation catalog**). To regenerate:

```bash
python3 build/vendor-mesh2motion-animations.py           # downloads/builds thumbnails
python3 build/vendor-mesh2motion-animations.py --verify  # validates the files
```

`aigametools ui` starts the single web interface (serialized queue, one job at a time).

To post-process a mesh via the CLI:

```bash
aigametools mesh cleanup model.glb -o model_clean.glb            # watertight/clean
aigametools mesh cleanup model.glb -o model_solid.glb --mode solid
aigametools mesh lod model.glb -o model_lod0.glb --preset mobile  # LOD0..N + lods.json
aigametools mesh inspect model.glb --json

aigametools animation create rigged.glb --catalog horse/walk -o animated.glb
aigametools animation create rigged.glb --source clips.glb -o animated.glb
aigametools animation catalog list --rig human --query walk
```

## Layout

```
.
├── .github/             # build workflow (AppImage + container on push to main)
├── appimage/            # AppRun, .desktop and icon of the unified AppImage
├── build/               # manifest, tests and build utilities
├── build-appimage.sh    # build of the shell AppImage (CLI + UI + installer)
├── build-container.sh   # builds the slim image (assembled context + Dockerfile)
├── download-weights.sh  # legacy: downloads/verifies weights via Docker (dev)
├── src/cli/             # dispatcher, fetch and dependency installer
│   ├── dependencies.json  # catalog of runtimes/weights/animations and recipes
│   ├── python-runtime.env # portable Python used if the host lacks 3.10+
│   └── recipes/           # shell recipes per tool
├── src/ui/              # Python backend (server.py, tools.json) + compiled dist
├── src/ui/web/          # React/Vite SPA (compiles to src/ui/dist)
└── src/tools/<tool>/    # packaging sources, Dockerfiles, patches and .env.example
    # e.g. mesh-tools = Blender headless (cleanup/watertight and LODs)
    #      local-llm = CPU runtime (llama.cpp) for prompts and naming
    #      qwen3     = shared Qwen3-4B text model (FLUX + Local AI)
```

Weights, build stages, `node_modules` and artifacts are ignored by git — see
`.gitignore`. What is versioned is what's needed to rebuild everything from
scratch.

## Requirements

- Linux x86_64.
- **Python 3.10+** on the host is optional: the AppImage uses the system
  `python3` when compatible and, if absent, downloads a portable Python to the
  data folder on first run.
- **Docker** only for the container.
- **Node.js 20+ / npm** only to build the frontend.
- **AMD GPU (ROCm) or NVIDIA (CUDA 12.8+)** for FLUX, MOSS, SkinTokens and
  TRELLIS.2; Piper, ACE-Step and Blender (mesh/LOD) run on CPU.
- Blender headless uses the host's X11/OpenGL libraries (present on conventional
  Linux desktops). The development host is an RX 7600 (gfx1102, target
  `gfx1100`).
- Space: the AppImage is a few MB; downloaded runtimes and weights occupy the
  data folder (installing everything can exceed ~80 GB). Download only what
  you'll use.
- Network on first use (dependency download) and at build time (base images,
  Python packages and frontend).
- Optional: `HF_TOKEN` for gated repositories. In the UI, the token is requested
  on the tool card and is not persisted.

## Rebuild on a new machine

```bash
git clone <URL_DESTE_REPO> aigametools
cd aigametools

# local settings (not versioned), when using the container
cp src/tools/flux2-klein-4b/.env.example src/tools/flux2-klein-4b/.env

# 1) build the frontend + package the shell AppImage (no Docker)
./build-appimage.sh

# 2) shell tests (and, optionally, generation)
build/test_appimage.sh --shell-only
build/test_appimage.sh --deps-only   # downloads piper/mesh to the test directory
build/test_appimage.sh
```

`build-appimage.sh` builds the frontend automatically (`npm ci` when
needed) and writes the AppImage to the root. Everything else is generated in
`.build-aigametools/` (ignored by git). Useful stages:

```bash
./build-appimage.sh --prepare        # validates dependencies and shows the plan
./build-appimage.sh --skip-web       # repackages using the existing src/ui/dist
./build-appimage.sh --cpu-limit 16   # limits mksquashfs to 16 cores
```

## Usage

```bash
./AIGameTools-x86_64.AppImage info
./AIGameTools-x86_64.AppImage devices
./AIGameTools-x86_64.AppImage ui                # results in ./.aigametools/
./AIGameTools-x86_64.AppImage ui --workspace ~/projects/game
./AIGameTools-x86_64.AppImage model3d create photo.jpg -o model.glb
./AIGameTools-x86_64.AppImage mesh cleanup model.glb -o model_clean.glb
./AIGameTools-x86_64.AppImage mesh lod model.glb -o model_lod0.glb --preset desktop
./AIGameTools-x86_64.AppImage audio speak "text" -o speech.wav
```

The UI keeps state, logs, cache and weights in `~/.local/share/aigametools`.
Uploads and outputs, in turn, stay in the directory where `aigametools ui` was
opened:

```
<workspace>/.aigametools/
  uploads/
  outputs/
```

Deleting that folder removes uploads and outputs at once. In the container, the
equivalent layout uses `/data/state` and `/data/workspace`.

## CLI and UI: a single queue

On the same machine (AppImage), CLI and UI share the queue and history:

- **Every CLI generation with `-o` is recorded** in `<data>/jobs/` and appears
  in real time in the UI's History and Assets — if the UI is open, the
  CLI job joins the shared queue, runs after the UI jobs and the result returns
  to the terminal
- Without the UI open, the CLI runs locally (serialized by queue lock)
- To disable: `AIGAMETOOLS_RECORD_JOBS=0` or `--no-record`
- Full help: `aigametools help` and `aigametools help <group>`
  (flags 1:1 with the form fields)

## Weights

Weights are downloaded on demand by the UI (**Settings → Tools**) or by
the CLI (`aigametools deps install <tool>`). Everything goes to
`$AIGAMETOOLS_DATA_DIR` (AppImage/CLI) or `/data/state` (container).

`build/weights.json` + `download-weights.sh` remain available as a
development utility to pre-populate caches (legacy, outside the AppImage
flow):

```bash
./download-weights.sh --all
./download-weights.sh --only ace,trellis
./download-weights.sh --verify
```

## Settings → Tools

The topbar gear opens a **modal** with two tabs:

- **General**: catalog version, mode (AppImage/container), endpoint, workspace,
  uploads/outputs, state directory, disk space, GPU (vendor/architecture).
- **General**: reads `/api/health` and `/api/ui-state`; includes the toggle for
  automatic job/asset naming (default on) and the warning when the `localai`
  runtime or the `qwen3` model is not installed.
- **Tools**: one card per dependency, with model, license, origin, runtime/weights
  status, size and download/reinstall/remove actions. Downloads join a
  **queue** (one installation at a time) with **pause/resume/cancel**,
  real progress (bytes, speed, ETA), current stage and log on the card itself.
  It applies equally in the AppImage and the container, including the **Local AI
  runtime** card (`llama.cpp` CPU) and the **Qwen3-4B** card for the shared text
  model weights used by FLUX and by prompt/naming.

The catalog lives in `src/cli/dependencies.json` and the recipes in
`src/cli/recipes/`. Each recipe downloads from upstream repositories pinned by
commit and applies only our wrappers/patches. Tools with an external token
(TRELLIS.2/DINOv3) request the token when starting the download.

## Tests

`build/test_appimage.sh` runs all tests in sequence, monitors
RAM/VRAM/`rocm-smi` before and after each job, validates the output formats and
writes logs/outputs to `.build-aigametools/tests/`:

```bash
build/test_appimage.sh --shell-only   # shell: info, deps status and UI (without downloading)
build/test_appimage.sh --deps-only    # downloads piper/mesh to the test directory
build/test_appimage.sh                # full suite
build/test_appimage.sh --only trellis,ui
build/test_appimage.sh --skip-gpu
```

## Slim container (on-demand downloads)

The container ships only our code: CLI, server, compiled UI, manifest and
installation recipes. **No** third-party runtime, weights or animation is
embedded. To build, compile the frontend first (`dist` is not versioned):

```bash
cd src/ui/web && npm ci && npm run build && cd ../../..
./build-container.sh                 # generates aigametools:slim
```

`build-container.sh` assembles a lean context in
`.build-aigametools/slim-context` and copies, via
`build/stage-installer-assets.py`, only our wrappers/patches/docs. These small
assets (wrappers, recipes and licenses) are embedded in the image at build time:
after adding/changing a dependency in the manifest, run `./build-container.sh`
again and recreate the container (an old image doesn't gain the new assets).

Running with AMD GPU (ROCm) + Vulkan:

```bash
docker run --rm -p 7860:7860 \
  --device=/dev/kfd --device=/dev/dri --group-add video --group-add render \
  -v aigametools-data:/data aigametools:slim
```

With NVIDIA (nvidia-container-toolkit):

```bash
docker run --rm -p 7860:7860 --gpus all \
  -v aigametools-data:/data aigametools:slim
```

Open the UI, go to **Settings → Tools** and download the runtime and/or weights
of the desired tool. The files go to `/data/state` (persistent in the volume):

- runtimes: `/data/state/runtimes/<tool>`
- weights/voices: `/data/state/tools/<tool>`
- animation catalog: `/data/state/animation-catalog`

Via the CLI, the same commands exist in the container:

```bash
docker run --rm -v aigametools-data:/data aigametools:slim deps status
docker run --rm -v aigametools-data:/data aigametools:slim deps install pipertts
docker run --rm -v aigametools-data:/data aigametools:slim deps install trellis2model --parts runtime
docker run --rm -v aigametools-data:/data aigametools:slim deps install trellis2model --parts models --token hf_...
docker run --rm -v aigametools-data:/data aigametools:slim deps remove fluximage
```

The Hugging Face token (DINOv3 gated) is requested at the start of the download
and is valid only for that run; DINOv3 weights are downloaded from Meta's
official repository and are never redistributed with this project.
`AIGAMETOOLS_FETCH_ON_JOB` stays `0` in the slim container: jobs of a
tool without a runtime fail with a message pointing to Settings → Tools.

The **AppImage** follows the same shell model (`./build-appimage.sh`), running
directly on the host and storing runtime/weights/caches in
`~/.local/share/aigametools`. Python libs shared between installed runtimes are
pinned in `build/constraints-common.txt`; the exceptions (mosssfx,
skintokensrig) are documented in that file.

## NVIDIA (CUDA)

The AppImage and the container detect an NVIDIA GPU automatically (`nvidia-smi`
or `/dev/nvidiactl`) and use CUDA instead of ROCm. The target is the most common
8 GB cards (Ampere `8.6`, Ada `8.9`, Blackwell `12.0`), with PyTorch **cu128**
wheels by default.

- The shell, the download queue and the CPU tools don't change; on NVIDIA the
  recipes install CUDA `torch` and, in TRELLIS.2, compile the extensions with
  `nvcc` vendored in `$AIGAMETOOLS_DATA_DIR` (nothing in the system).
- The CUDA architecture is detected via `nvidia-smi` (e.g. `8.9`); to compile
  for several cards or pin it: `TORCH_CUDA_ARCH_LIST="8.6 8.9 12.0+PTX"`.
- Older driver: override the index, e.g.
  `AIGAMETOOLS_CUDA_INDEX_URL=https://download.pytorch.org/whl/cu126`.
- FLUX uses Vulkan by default (works with the NVIDIA driver); to build with
  CUDA: `FLUX_BACKEND=cuda`.
- Container with NVIDIA: use `--gpus all` (nvidia-container-toolkit) instead of
  `--device=/dev/kfd`.
- On 8 GB, use the low-VRAM profile (`--profile low-vram`) and one job at a time.
- The project's reference machine is AMD/ROCm; the NVIDIA path is maintained in
  parallel and should be validated when hardware is available.

## UI development (dev container)

Interface standards and rules (forms, chains between tools,
viewport, assets and checklist for new tools): see
[docs/ui-standards.md](docs/ui-standards.md).

Dev environment with the code mounted via bind mount, live reload and
**real generation** (RX 7600 GPU):

- **Frontend**: Vite with HMR at <http://localhost:7860>
- **Backend**: `server.py` at <http://localhost:7861>, restarts on its own (watchfiles) when editing `server.py`/`tools.json`
- **Real runtimes and weights**: downloaded by the UI in **Settings →
  Tools** (or `deps install`), written to `/data/state/runtimes/<tool>`
  and `/data/state/tools/<tool>`. No mock (`AIGAMETOOLS_UI_MOCK=0`); the
  tools really generate in the container after the download
- **Installer assets**: `./build-container.sh --dev` stages
  `.build-aigametools/installers` and mounts it at `/opt/aigametools/cli/installers` —
  so the card of any dependency finds recipes/wrappers in dev
- **Animation catalog**: downloaded in **Settings → Tools →
  Animation catalog** to `/data/state/animation-catalog` (in the browser the
  development catalog at `src/ui/web/public/animation-catalog` continues to be
  served by Vite)
- **Sidebar by readiness**: tools whose runtime/model package is not
  `installed`/`embedded` don't appear in the rail menus or chain actions; when at
  least one is missing, the **Extensions** button appears at the end of the rail, which opens
  `Settings → Tools`. `localai` and `qwen3` are optional and don't block tools.
- **GPU**: `/dev/kfd` + `/dev/dri` with the host's `video`/`render` GIDs; on
  the AMD path the runtimes are compiled for **native gfx1102** — do not set
  `HSA_OVERRIDE_GFX_VERSION` (it breaks code object matching)
- **Workspace**: uploads/outputs in `./.dev-workspace/.aigametools/`
- **State**: named volume `aigametools-dev-state` (`/data/state`); the tools'
  HF/Triton caches grow there

```bash
./build-container.sh --dev        # build + start
./build-container.sh --dev-logs   # follow logs
./build-container.sh --dev-down   # tear down
```

The browser uses Vite (7860); `/api` and `/tools.json` are proxied to the
backend at `7861` (the target is configurable via `VITE_BACKEND_URL` in
`vite.config.ts`). Edit `src/ui/web/src/**` (instant HMR) and
`src/ui/server.py` (automatic reload) directly on the host. The container's
`node_modules` lives in its own volume, with `npm ci` on first boot; `npm run
build` inside the container writes `dist` to the host (shared with the
backend and the AppImage packaging).

## Data and cleanup

The project separates internal state from generated files:

- **Execution state** (queue, job metadata, logs, caches, portable Python
  and downloaded dependencies): `~/.local/share/aigametools` (honors
  `XDG_DATA_HOME`), configurable via `AIGAMETOOLS_DATA_DIR`. In the slim container:
  `/data/state`, with `runtimes/<tool>`, `tools/<tool>`, `animation-catalog/`,
  `cache/`, `toolchain/` and `setup/`. Deleting this folder uninstalls everything the
  app downloaded (runtimes, weights, Python, caches and download history).
- **UI content** (uploads, results and previews/artifacts):
  `<workspace>/.aigametools/`. The workspace is the folder where `aigametools ui` was
  called (cwd), or `--workspace`/`AIGAMETOOLS_WORKSPACE`. A `.gitignore` with
  `*` is created there automatically. Each file's path is recorded in the
  job state, so history keeps displaying/serving the results
  between sessions.
- **Build**: `.build-aigametools/` (staging, caches and tests), removable with
  `./build-appimage.sh --clean`.
- **Temporaries**: `TMPDIR` is redirected to `.build-aigametools/tmp` during
  the build and to `$AIGAMETOOLS_DATA_DIR/.../cache` in the runtimes. The build cleans up
  `appimagetool` extractions on exit; the runtimes clean their temporaries.

Deleting the project folder leaves no residue: only the state in
`~/.local/share/aigametools` survives. To remove everything:

```bash
./build-appimage.sh --clean
rm -rf ~/.local/share/aigametools
rm -rf <pasta-do-workspace>/.aigametools
```

## Credits and licenses

This project integrates and packages third-party software. Authors, repositories,
pinned commits and licenses are listed in [NOTICE.md](NOTICE.md). The license
files of vendored components are kept alongside the corresponding code.

## License

Copyright 2026 Lucas Souza.

The code of this project is licensed under the **Apache License 2.0**
(see [LICENSE](LICENSE)). Generated outputs (music, images, 3D models, rigs,
audio) may be used commercially, subject to the license of the model that
produced them; the commercial-use status of every component is listed in
[NOTICE.md](NOTICE.md).

Exceptions, which keep their own upstream licenses and are not covered by the
Apache-2.0 grant:

- `src/tools/skin-tokens/app/src/model/michelangelo/**` - GPL-3.0-or-later
  (Michelangelo subtree from the upstream SkinTokens/UniRig lineage).
- `src/tools/mesh-tools/appimage/scripts/**` - GPL-3.0-or-later (runs inside
  Blender's `bpy`, which is GPL-3.0).
- `src/tools/skin-tokens/app/**` - MIT (VAST-AI-Research).
- `src/tools/moss-soundeffect/**` - Apache-2.0/MIT/BSD components, see its
  `LICENSES/` and `THIRD_PARTY_NOTICES.md`.
- `src/tools/local-llm/licenses/**` - Apache-2.0 notices of the shared text
  model.
- `src/ui/web/public/animation-catalog/**` - CC0-1.0 (Mesh2Motion), adapted
  Mesh2Motion code in `src/ui/web/src/rig/**` is MIT.

Third-party models and runtimes are not distributed in this repository; they are
downloaded at install time under their own licenses (see NOTICE.md).
