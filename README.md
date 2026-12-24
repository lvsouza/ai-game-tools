# AIGameTools

[![Build](https://github.com/lvsouza/ai-game-tools/actions/workflows/build.yml/badge.svg)](https://github.com/lvsouza/ai-game-tools/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/lvsouza/ai-game-tools?include_prereleases&sort=semver)](https://github.com/lvsouza/ai-game-tools/releases)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

Local media generation suite with seven AI tools, a single web interface and a
container that does all the work.

There are two artifacts:

- **AppImage (CLI shell)**: a small Rust binary (`aigametools`) plus `AppRun`.
  It has no UI, no Python and no runtimes. It talks to the container API, sends
  generation jobs and downloads the results.
- **Container**: one Docker service with the web UI, the API, the dependency
  installer and the tool runtimes. State lives in `/data/state` and generated
  files in `/data/workspace`, both bind-mounted from `~/.aigametools`.

The AppImage is meant to be used by people and by AI agents in a terminal;
the browser UI is always available while the container runs.

## Tools

| Command | Tool | Task |
|---|---|---|
| `aigametools audio speak` | Piper TTS | speech (CPU) |
| `aigametools audio music` | ACE-Step 1.5 | music (CPU) |
| `aigametools audio effect` | MOSS SoundEffect v2 | sound effects (GPU) |
| `aigametools image create/edit` | FLUX.2 Klein 4B | images (Vulkan/RDNA3) |
| `aigametools rig create` | SkinTokens | automatic mesh rigging (GPU) |
| `aigametools model3d create` | TRELLIS.2 | image → 3D (GPU) |
| `aigametools mesh cleanup/retopo/lod` | Blender headless | cleanup, quad retopology and LODs (CPU) |
| `aigametools mesh postprocess` | CuMesh (TRELLIS runtime) | mesh repair, hole filling and simplification (GPU) |
| `aigametools mesh inspect` | Blender headless | mesh quality and rig report |
| `aigametools animation create` | Blender headless | animation retargeting (CPU) |
| `aigametools animation ardy` | ARDY (NVIDIA) | text-to-motion animation (GPU/CPU) |

`rig manual` and `animation.create` (browser animation tab) are client-side
tools: they run only in the web UI, using the Mesh2Motion presets/animations.

## Quick start

```bash
chmod +x AIGameTools-x86_64.AppImage
./AIGameTools-x86_64.AppImage setup     # ~/.aigametools + container + PATH link
aigametools deps install pipertts       # install what you need (or use the UI)
aigametools audio speak --text "Hello" --language en -o speech.wav
```

`setup` is idempotent and does:

1. creates `~/.aigametools/` with `docker-compose.yml`, `.env`, `state/` and
   `workspace/`;
2. selects the container image matching this CLI version
   (`ghcr.io/lvsouza/ai-game-tools:<version>`) unless `--image` or
   `AIGAMETOOLS_IMAGE` is given, and pulls it from GHCR if not present;
3. starts the container and waits for `/api/health`;
4. links the AppImage as `~/.local/bin/aigametools` (warns if the directory is
   not on PATH).

`aigametools update` pulls the image matching the current CLI version and
recreates the container (`--image` overrides it). Update the AppImage to move
the CLI to a newer release. `aigametools unsetup` stops the container and
removes the link; `--purge` also deletes `~/.aigametools` (runtimes, weights and
workspace).

The web UI is served by the same container:
`aigametools ui` prints its URL, `aigametools ui --open` opens the browser.
`aigametools version` prints the CLI version and build commit;
`aigametools info` shows both client and container versions and warns when they
differ.

## Versioning and releases

AIGameTools follows [Semantic Versioning](https://semver.org/) and is currently
in the **alpha** channel (`v1.0.0-alpha.N`).

- Releases are automated by [Semantic Release](https://semantic-release.gitbook.io/)
  on every push to `main` using
  [Conventional Commits](https://www.conventionalcommits.org/).
- Each release updates `VERSION`, `CHANGELOG.md`, the CLI/web manifests, creates
  a GitHub pre-release with generated notes, attaches
  `AIGameTools-x86_64.AppImage` and its SHA-256 checksum, and publishes the
  container image to GHCR with tags for the exact version, `latest`, `alpha`
  and the short commit SHA.
- Release artifacts are built and smoke-tested before the tag/release is
  published.
- While in alpha, every release stays in the `1.0.0-alpha.N` line; to move to
  `beta` or a stable `1.0.0`, change the prerelease channel and restore the
  normal minor/major release rules in `.releaserc.json`; the next release will
  follow the new channel.
- See [CONTRIBUTING.md](CONTRIBUTING.md) for commit conventions, PR rules and
  the release process.

## CLI

```
aigametools <group> <action> [options]

groups: audio, image, model3d, mesh, rig, animation
other:  jobs, deps, schema, info, devices, ui, setup, update, unsetup, help, version
```

- `aigametools help <group>` lists the actions; `aigametools <group> <action> --help`
  lists every field with its flag (generated from `tools.json`, 1:1 with the UI).
- Flags the API does not model are forwarded verbatim through `--advanced "..."`.
- Input files are uploaded to the container before the job starts.

### Output (`-o`)

The artifact is always generated inside the container workspace and then
downloaded by the CLI:

- no `-o`: same as `-o ./` (each artifact by its published name in the cwd);
- `-o DIR/` (or an existing directory): each artifact inside `DIR` by name;
- `-o file.ext`: the primary artifact at that exact path, the others beside it.

`--no-download` keeps the result only in the workspace, `--force` overwrites an
existing file, `--json` prints a machine-readable result (logs go to stderr)
and `--detach` returns right after creating the job.

### Jobs and dependencies

```bash
aigametools jobs list [--limit N] [--terminal]
aigametools jobs show ID [--json]
aigametools jobs logs ID
aigametools jobs cancel ID
aigametools jobs delete ID [--keep-files]
aigametools jobs download ID [-o PATH]

aigametools deps status
aigametools deps install TOOL [--parts runtime,models] [--token TOKEN]
aigametools deps remove TOOL [--parts runtime,models] [--purge]
aigametools deps cancel|pause|resume TOOL
```

`jobs delete` removes the job assets from the container workspace only; files
already downloaded by the user are left untouched.

## How it works

```
Host                                      Container (aigametools)
┌──────────────────────────────┐  HTTP    ┌──────────────────────────────────┐
│ aigametools (Rust)           │ 127.0.0.1│ server.py                        │
│  ├ help/version              │ ───────► │  ├ JobManager (queue, artifacts) │
│  ├ setup/update/unsetup      │  :7860   │  ├ DependencyManager (installer) │
│  ├ ui (opens the browser)    │          │  └ ToolAdapter → tool engine     │
│  └ API client                │          │                                  │
└──────────────────────────────┘          │ /data/state    ◄─ ~/.aigametools/│
                                          │ /data/workspace ◄─ .../workspace │
                                          └──────────────────────────────────┘
```

- Every generation becomes a job in a single serialized queue, shared by the
  CLI and the UI.
- The server resolves the tool runtime (binary, models, GPU environment) and
  runs the engine directly; there is no CLI layer inside the container.
- Uploads, outputs, history and presets live in the workspace, so the CLI and
  the UI see the same files.
- The API is documented in [docs/cli-api.md](docs/cli-api.md).

## Layout

```
.
├── .github/             # build/release + PR title workflows and PR template
├── .releaserc.json      # Semantic Release configuration (alpha channel)
├── CHANGELOG.md         # release history generated from Conventional Commits
├── CONTRIBUTING.md      # commit conventions, tests and release process
├── VERSION              # current application version (source of truth)
├── appimage/            # AppRun, .desktop and icon of the CLI shell
├── build/               # manifest, tests and build utilities
├── build-appimage.sh    # builds the Rust CLI and the AppImage
├── build-container.sh   # builds the container image
├── scripts/             # version sync, release prepare/publish and smoke tests
├── src/cli/             # Rust CLI (Cargo project)
├── src/lib/             # shared contract: tools.json, arg parsing, runtime adapters
├── src/installer/       # installer.py, dependencies.json and shell recipes
├── src/ui/              # Python backend (server.py) + compiled dist
├── src/ui/web/          # React/Vite SPA (compiles to src/ui/dist)
└── src/tools/<tool>/    # engines, patches, schemas and docs
```

Weights, build stages, `node_modules`, Rust `target/` and artifacts are ignored
by git. What is versioned is what's needed to rebuild everything from scratch.

## Requirements

- Linux x86_64 (the CLI is designed to be portable; Linux is what ships today).
- **Docker** with the compose plugin for the container.
- **No Python on the host**: the CLI is a static Rust binary.
- **Node.js 20+ / npm** only to build the frontend (container image).
- **Rust (cargo)** only to build the CLI/AppImage.
- **AMD GPU (ROCm) or CPU** is the supported focus; NVIDIA (CUDA 12.8+) is
  best-effort. FLUX uses Vulkan (AMD or NVIDIA driver); Piper, ACE-Step and
  Blender run on CPU. ARDY runs on ROCm/CUDA/CPU with the NF4 text encoder
  (~5 GB) on the GPU next to the denoiser, or on CPU with `--offload` /
  `--device cpu`.
- Space: the AppImage is ~1.5 MB; runtimes and weights live in
  `~/.aigametools/state` (everything can exceed ~80 GB - install only what you
  use).
- Optional `HF_TOKEN` for gated repositories (requested by the UI/CLI and not
  persisted).

## Build from source

```bash
# container (needs the frontend)
(cd src/ui/web && npm ci && npm run build)
./build-container.sh                 # aigametools:slim

# CLI + AppImage (needs Rust)
./build-appimage.sh                  # cargo build --release + appimagetool
./build-appimage.sh --prepare        # validate dependencies and show the plan
./build-appimage.sh --skip-cli       # repackage an existing binary
./build-appimage.sh --cpu-limit 16   # limit mksquashfs to 16 cores

# validate the built artifacts
bash scripts/smoke-test.sh ./AIGameTools-x86_64.AppImage aigametools:slim "$(tr -d '[:space:]' < VERSION)"
```

`build-appimage.sh` writes `AIGameTools-x86_64.AppImage` to the root and all
intermediates to `.build-aigametools/` (ignored by git). Use
`./build-appimage.sh --clean` to remove them.

## Tests

```bash
python3 src/ui/test_server.py        # server/API unit tests
(cd src/cli && cargo test)           # CLI unit tests
./build/test_appimage.sh --shell-only  # setup + info/deps/jobs through the container
./build/test_appimage.sh --deps-only   # install the CPU runtimes used by the tests
./build/test_appimage.sh               # piper + mesh + optional GPU
python3 build/compare_retopo.py         # retopo comparison: voxel baseline vs QuadriFlow vs AutoRemesher
python3 build/validate_cow.py           # cow.glb end-to-end production validation (needs local runtimes)
```

`compare_retopo.py` generates a small corpus when the input folder is empty,
runs every engine to the same face budget, renders shaded/wireframe previews and
writes `report.json`/`report.md` under `.build-aigametools/retopo-compare/`.
AutoRemesher is used when `AUTOREMESHER_BIN` (or `--autoremesher`) points to a
binary; otherwise that engine is skipped.

`build/test_appimage.sh` starts the container from a local image
(`--image`, default `aigametools:test`), runs the real commands through the
AppImage CLI and writes logs/outputs to `.build-aigametools/tests/`.

## Container and GPU notes

- One service only (`docker compose` in `~/.aigametools`), running as the host
  UID/GID so files are never owned by root.
- AMD: `/dev/kfd` and `/dev/dri` plus the host `video`/`render` GIDs (generated by
  `setup`). CPU-only works without any device.
- NVIDIA: requires `nvidia-container-toolkit`; `setup` writes the device
  reservation when it detects an NVIDIA GPU.
- The tools' HF/Triton caches grow inside `~/.aigametools/state`.
- On 8 GB cards use the low-VRAM profile (`--profile low-vram`) and one job at a
  time (the queue already serializes).

## UI development (dev container)

Interface standards: [docs/ui-standards.md](docs/ui-standards.md).

```bash
./build-container.sh --dev        # build + start
./build-container.sh --dev-logs   # follow logs
./build-container.sh --dev-down   # tear down
```

- **Frontend**: Vite with HMR at <http://localhost:7860>
- **Backend**: `server.py` at <http://localhost:7861>, reloading on changes
  (`watchfiles`)
- **Runtimes and weights**: downloaded by the UI in **Settings → Tools** (or
  `deps install`), written to `/data/state`
- **Workspace**: `./.dev-workspace/.aigametools/`
- **GPU**: `/dev/kfd` + `/dev/dri` with the host GIDs; runtimes are compiled for
  native gfx1102 - do not set `HSA_OVERRIDE_GFX_VERSION`

## Data and cleanup

- **Execution state** (queue, metadata, logs, caches, runtimes, weights):
  `~/.aigametools/state` (in the container: `/data/state`).
- **UI/CLI content** (uploads, results, presets): `~/.aigametools/workspace`
  (in the container: `/data/workspace`), with `.aigametools/{uploads,outputs}`.
- **Install files**: `~/.aigametools/docker-compose.yml` and `.env`.
- **Build**: `.build-aigametools/`.

To remove everything:

```bash
aigametools unsetup --purge
./build-appimage.sh --clean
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
- `src/tools/mesh-tools/runtime/scripts/**` - GPL-3.0-or-later (runs inside
  Blender's `bpy`, which is GPL-3.0).
- `src/tools/skin-tokens/app/**` - MIT (VAST-AI-Research).
- `src/tools/moss-soundeffect/**` - Apache-2.0/MIT/BSD components, see its
  `LICENSES/` and `THIRD_PARTY_NOTICES.md`.
- `src/tools/local-llm/licenses/**` - Apache-2.0 notices of the shared text
  model.
- `src/ui/web/public/animation-catalog/**` - CC0-1.0 (Mesh2Motion), adapted
  Mesh2Motion code in `src/ui/web/src/rig/**` is MIT.

Third-party models and runtimes are not distributed in this repository; they are
downloaded from their upstream projects by the installer.
