# AIGameTools

[![Build](https://github.com/lvsouza/ai-game-tools/actions/workflows/build.yml/badge.svg)](https://github.com/lvsouza/ai-game-tools/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/lvsouza/ai-game-tools?include_prereleases&sort=semver)](https://github.com/lvsouza/ai-game-tools/releases)
[![Container](https://img.shields.io/badge/ghcr.io-ai--game--tools-2496ED?logo=docker&logoColor=white)](https://github.com/lvsouza/ai-game-tools/pkgs/container/ai-game-tools)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

**A local-first AI asset pipeline for games.** AIGameTools brings image
generation, image-to-3D, game-ready mesh processing, rigging, animation and
audio into one workspace — with a browser UI, a container Python SDK and a
single container that does the heavy work.

Instead of juggling disconnected notebooks, model downloads and export scripts,
you move an asset through the whole pipeline from one place:

**concept / reference → 2D image → 3D model → repair & cleanup → retopology &
LODs → rig → animation → audio → export**.

Everything runs on your own machine. Models and runtimes are downloaded only
when you choose a tool, results stay in your workspace, and the same queue is
shared by the web UI, Python scripts (`aigametools py`) and AI agents.

<p align="center">
  <img src="docs/assets/screenshots/studio-3d.webp" alt="AIGameTools 3D studio with a generated character model" width="100%">
</p>
<p align="center"><sub><b>One studio, every stage</b> — generated model in the 3D workspace, ready to clean up, retopologize, rig or animate.</sub></p>

## Screenshots

| Image generation | Game-ready mesh pipeline |
|:---:|:---:|
| [![Image creation](docs/assets/screenshots/image-generation.webp)](docs/assets/screenshots/image-generation.webp) | [![Mesh retopology](docs/assets/screenshots/mesh-pipeline.webp)](docs/assets/screenshots/mesh-pipeline.webp) |
| *Prompt-driven image creation with automatic asset naming and history.* | *Mesh repair, retopology, LODs and inspection reports in the 3D workspace.* |

| Rigging | ARDY text-to-motion |
|:---:|:---:|
| [![Manual rigging](docs/assets/screenshots/rigging.webp)](docs/assets/screenshots/rigging.webp) | [![ARDY motion](docs/assets/screenshots/ardy-motion.webp)](docs/assets/screenshots/ardy-motion.webp) |
| *Automatic rigging with SkinTokens and manual skeleton/weight editing in the browser.* | *Text-driven humanoid motion with the ARDY editor, previews and batch variations.* |

<p align="center">
  <img src="docs/assets/screenshots/settings-dependencies.webp" alt="Settings and on-demand dependencies" width="86%">
</p>
<p align="center"><sub><b>Only download what you use</b> — runtimes, weights and catalogs are installed on demand from Settings → Tools.</sub></p>

## The game asset pipeline

```mermaid
flowchart LR
    A[Prompt / reference image] --> B[Image create / edit]
    B --> C[Image to 3D]
    C --> D[Repair & cleanup]
    D --> E[Retopology]
    E --> F[Rigging]
    F --> G[Animation retargeting]
    F --> H[ARDY text-to-motion]
    E --> I[LODs & mesh inspection]
    A --> J[Voice, music & SFX]
```

| Stage | Tools | Runtime |
|---|---|---|
| Speech, music, sound effects | Piper TTS, ACE-Step 1.5, MOSS SoundEffect v2 | CPU / GPU |
| Concept art, image editing, background removal | FLUX.2 Klein 4B | Vulkan / RDNA3 |
| Image → 3D and texturing | TRELLIS.2 | GPU |
| Work profiles (quality-preserving / low VRAM) | TRELLIS.2 `work_profile` (auto, current, economy, emergency) | GPU |
| Mesh repair and simplification | CuMesh (TRELLIS runtime) | GPU |
| Cleanup, retopology, LODs and inspection | Blender headless | CPU |
| Procedural trees, plants, rocks and ground tiles | TreeGen Studio (ProcThreeTree) | CPU |
| Experimental rigged human characters | Google GNM 4.0 (web UI + Python SDK) | CPU |
| Automatic and manual rigging | SkinTokens + browser rig workspace | GPU / browser |
| Animation retargeting and text-to-motion | Mesh2Motion catalog, Blender, ARDY (NVIDIA) | CPU / GPU |

`rig.manual` and `animation.create` (the Animation tab) are client-side tools:
they run in the browser using the Mesh2Motion presets and animation catalog.

## Installation

AIGameTools ships two parts:

- **Container**: the web UI, API, dependency installer and tool engines in one
  Docker image (`ghcr.io/lvsouza/ai-game-tools`). All generation and state live
  inside the container.
- **CLI (`aigametools`)**: a small native client that manages the container
  (`setup`, `update`, `unsetup`), runs Python scripts inside it (`py`) and
  manages dependencies, jobs and host downloads. Linux ships it as an AppImage
  and a `.deb` package, macOS as a `.pkg` installer and Windows as a `.exe`
  installer.

### Supported platforms

| Host | Native CLI | Container | GPU acceleration |
|---|---|---|---|
| **Linux x86_64** | AppImage or `.deb` package | Docker Engine + Compose | AMD ROCm/Vulkan, NVIDIA CUDA (best-effort), CPU |
| **macOS Intel / Apple Silicon** | `.pkg` installer (universal binary) | Docker Desktop (Linux amd64 image) | CPU only; Apple Silicon runs the amd64 container via emulation |
| **Windows x64** | `.exe` installer | Docker Desktop / WSL2 | CPU via Docker Desktop; use Linux/WSL2 with a supported GPU for accelerated tools |

> The container image is Linux x86_64. Native CLI builds exist for Linux,
> macOS and Windows, so you can drive the same container from any host Docker
> supports. GPU passthrough is a Linux-host feature.

### Release artifacts

Download from the [Releases](https://github.com/lvsouza/ai-game-tools/releases)
page. Executables are attached as GitHub Release assets (not committed to the
repository), together with SHA-256 checksum files and the license:

| Artifact | Platform | Purpose |
|---|---|---|
| `aigametools-<version>-linux-x86_64.appimage` | Linux x86_64 | Single-file CLI executable + `AppRun` |
| `aigametools-<version>-linux-x86_64.deb` | Debian/Ubuntu x86_64 | CLI package (`/usr/bin/aigametools` + desktop entry) |
| `aigametools-<version>-macos-universal.pkg` | macOS Intel + Apple Silicon | Installer (`/usr/local/bin/aigametools` + `PATH` via `/etc/paths.d/aigametools`) |
| `aigametools-<version>-windows-x86_64.exe` | Windows x64 | Per-user installer (adds install dir to user `PATH`) |
| `LICENSE` | All | Apache-2.0 license text |

Releases are currently published on the **alpha** channel
(`v1.0.0-alpha.N`), marked as pre-releases on GitHub. Verify downloads with
`sha256sum -c <file>.sha256` (Linux), `shasum -a 256 -c <file>.sha256` (macOS)
or `Get-FileHash` (Windows).

### Requirements

- **Docker** with the Compose plugin (Docker Engine on Linux; Docker Desktop on
  macOS/Windows).
- **~2 GB** for the base container image; runtimes/weights are downloaded on
  demand and can exceed **80 GB** depending on the tools you install.
- **Optional GPU**: AMD ROCm (supported focus) or NVIDIA CUDA 12.8+
  (best-effort). CPU-only works for Piper, ACE-Step, Blender mesh/animation
  tools and ARDY with `--device cpu` / low-VRAM flags.
- An optional `HF_TOKEN` for gated Hugging Face repositories; it is requested
  by the UI/CLI and never persisted.

<details>
<summary><b>Linux (AppImage — recommended, or .deb)</b></summary>

```bash
# Download the AppImage and its checksum from the Releases page
sha256sum -c aigametools-<version>-linux-x86_64.appimage.sha256
chmod +x aigametools-<version>-linux-x86_64.appimage

# Create ~/.aigametools, pull the matching container image,
# start it, and link the CLI on PATH
./aigametools-<version>-linux-x86_64.appimage setup

# Open the web UI
aigametools ui --open
```

On Debian/Ubuntu you can install the `.deb` package instead:

```bash
sha256sum -c aigametools-<version>-linux-x86_64.deb.sha256
sudo apt install ./aigametools-<version>-linux-x86_64.deb
aigametools setup
aigametools ui --open
```

The package installs `/usr/bin/aigametools`, a desktop entry and the app icon.

For GPU containers on Linux, `setup` detects `/dev/kfd` + `/dev/dri` (AMD) or
NVIDIA device files and writes the device configuration automatically. Use
`--image IMAGE` to override the container image or `--port N` to change the
local port.

</details>

<details>
<summary><b>macOS (Intel and Apple Silicon)</b></summary>

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/).
2. Download the `.pkg` installer and its `.sha256` file from Releases.
3. Verify and install the package:

```bash
shasum -a 256 -c aigametools-<version>-macos-universal.pkg.sha256
sudo installer -allowUntrusted -pkg aigametools-<version>-macos-universal.pkg -target /
# or double-click the .pkg to use the graphical installer
```

The installer places `aigametools` in `/usr/local/bin` and registers
`/usr/local/bin` in `/etc/paths.d/aigametools`, so new terminals resolve the
command on `PATH`. Open a new terminal and run:

```bash
aigametools setup
aigametools ui --open
```

While builds are unsigned, Gatekeeper may warn; right-click the `.pkg` and
choose Open, or use the `installer` command above. The CLI runs natively on both
architectures and manages the Linux container through Docker Desktop. Apple
Silicon runs the amd64 container via emulation; GPU runtimes are not available
inside Docker Desktop, so generation tools are CPU-only/slower. For GPU
workflows, run the container on a Linux host.

</details>

<details>
<summary><b>Windows (Docker Desktop / WSL2)</b></summary>

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/)
   with the WSL2 backend.
2. Download the `aigametools-<version>-windows-x86_64.exe` installer and its
   `.sha256` file from Releases, verify the hash, and run the installer. It
   installs per-user in `%LOCALAPPDATA%\Programs\AIGameTools` and adds that
   directory to your user `PATH` without requiring administrator privileges.
3. Open a new PowerShell terminal and run:

```powershell
aigametools setup
aigametools ui --open
```

The installer handles the CLI installation and `PATH`; `setup` configures and
starts the container through Docker Desktop. Windows may show a SmartScreen
prompt for unsigned installers (`More info → Run anyway`). For better Linux
parity and GPU access, use WSL2 with a Linux host-compatible GPU setup.

</details>

<details>
<summary><b>Container only (any OS with Docker)</b></summary>

You can run the web UI without the CLI on Linux, macOS or Windows:

```bash
docker run --rm --name aigametools \
  -p 127.0.0.1:7860:7860 \
  -v aigametools-data:/data \
  ghcr.io/lvsouza/ai-game-tools:latest
```

Open <http://127.0.0.1:7860>. On Linux with an AMD GPU, add the device flags:

```bash
docker run --rm --name aigametools \
  -p 127.0.0.1:7860:7860 \
  --device=/dev/kfd --device=/dev/dri \
  --group-add video --group-add render \
  -v aigametools-data:/data \
  ghcr.io/lvsouza/ai-game-tools:latest
```

</details>

### What `setup` does

`setup` is idempotent:

1. creates `~/.aigametools/` with `docker-compose.yml`, `.env`, `state/` and
   `workspace/`;
2. selects the container image matching the CLI version
   (`ghcr.io/lvsouza/ai-game-tools:<version>`) unless `--image` or
   `AIGAMETOOLS_IMAGE` is provided, and pulls it;
3. starts the container and waits for `/api/health`;
4. links the AppImage/binary as `aigametools` and adds `~/.local/bin` to `PATH`
   (shell profiles on Linux/macOS, user `Path` on Windows).

Useful commands:

```bash
aigametools update              # refresh PATH, pull the matching image and recreate the container
aigametools unsetup             # stop the container and remove the PATH link/entry
aigametools unsetup --purge     # also delete ~/.aigametools (state, weights, workspace)
aigametools version             # CLI version + build commit
aigametools info                # client and container versions, API, disk and GPU
```

After downloading a newer release, install the new package/binary (or run
`<new>.appimage update` for the AppImage) and then run `aigametools update`.
This pulls the container image matching the new CLI version and recreates the
container while preserving `~/.aigametools` data, workspace and installed
tools. Open a new terminal if `aigametools` is not found immediately after
installation or `PATH` changes.

## Quick start

```bash
# Open the browser UI (install tools on demand from Settings → Tools)
aigametools ui --open

# Or install just what you need from the CLI
aigametools deps install pipertts

# Generate speech with Python inside the container
aigametools py hello.py -o out/
```

```python
# hello.py
import aigametools

job = aigametools.audio.speak(text="Hello from AIGameTools", language="en")
aigametools.download(job, dest="speech.wav")
```

Inside the UI, after a result is ready, use the action bar to send it to the
next stage — for example **Edit this image**, **Image to 3D**, **Clean mesh**,
**Retopologize**, **Rig this mesh**, **Animate this model** or **Animate with
ARDY**.

### End-to-end Python example

```python
# pipeline.py — run with: aigametools py pipeline.py -o out/
import aigametools

warrior = aigametools.image.create(
    prompt="Stylized fantasy warrior, full body, neutral T-pose, plain background",
    seed=7,
)
model = aigametools.model3d.create(image=warrior.artifacts[0].path)
clean = aigametools.mesh.cleanup(
    mesh=model.artifacts[0].path, target_faces=50000
)
retopo = aigametools.mesh.retopo(
    mesh=clean.artifacts[0].path, target_faces=5000
)
rig = aigametools.rig.create(input=retopo.artifacts[0].path)
walk = aigametools.animation.ardy(
    target=rig.artifacts[0].path,
    animation="Walk=A warrior walks forward confidently@3",
)
voice = aigametools.audio.speak(
    text="The journey begins.", language="en"
)

for job, name in [
    (warrior, "warrior.png"),
    (model, "warrior.glb"),
    (clean, "warrior_clean.glb"),
    (retopo, "warrior_retopo.glb"),
    (rig, "warrior_rigged.glb"),
    (walk, "warrior_walk.glb"),
    (voice, "voice.wav"),
]:
    aigametools.download(job, dest=name)
```

Every job is shared with the web UI and stored in the workspace. `-o file.ext`
writes the primary artifact at that path; `-o DIR/` writes every artifact by
name; `--no-download` keeps results in the container. No Python is required
on the host.

## Python scripts in the container

Asset generation is Python-only: `aigametools py` (alias `--py`) runs Python
inside the container with the `aigametools` SDK, streams stdout/stderr live,
installs runtimes, reads asset history and downloads assets to the host.
Administrative commands (`setup`, `update`, `ui`, `deps`, `jobs`, `help`)
manage the container and its queue:

```bash
aigametools py pipeline.py -o out/
aigametools py --help
aigametools py --help tool image.create
aigametools py --help examples image_to_lod_rig_animation
```

```python
import aigametools
job = aigametools.image.create(prompt="a red fox", steps=4)
print(job.status, job.artifacts[0].path)
aigametools.deps.ensure("meshtools")
history = aigametools.assets.latest(type="model")
aigametools.download(job, dest="assets/fox.png")
```

Tool jobs created by a script appear in history/assets with `pipeline_id = run
id`; the script run itself and internal steps (`run.python`, `run.ffmpeg`,
`run.blender`) do not. Experimental character generation is documented in
[docs/character-python.md](docs/character-python.md) (also offline:
`aigametools.help("character")`). Complete offline documentation:

```bash
aigametools help overview|runtimes|queue|scripts|sdk|steps|artifacts|env|errors|examples
aigametools help <tool_id>
aigametools py --help all
```

## Tools

| Python SDK | Tool | Task |
|---|---|---|
| `aigametools.audio.speak` | Piper TTS | speech synthesis (CPU) |
| `aigametools.audio.music` | ACE-Step 1.5 | music generation (CPU) |
| `aigametools.audio.effect` | MOSS SoundEffect v2 | sound effects (GPU) |
| `aigametools.audio.editor` | FFmpeg | trim, cuts, gain, 3-band EQ and loudness normalization (CPU) |
| `aigametools.image.create/edit` | FLUX.2 Klein 4B | image creation, editing and background removal (Vulkan/RDNA3) |
| `aigametools.model3d.create/shape/texture` | TRELLIS.2 | image → 3D, shape-only and texturing (GPU) |
| `aigametools.mesh.cleanup` | Blender headless | cleanup, hole filling and validation (CPU) |
| `aigametools.mesh.postprocess` | CuMesh | mesh repair, hole filling and simplification (GPU) |
| `aigametools.mesh.retopo` | Blender QuadriFlow | quad retopology (CPU) |
| `aigametools.mesh.lod` | Blender headless | LOD generation (CPU) |
| `aigametools.mesh.inspect` | Blender headless | mesh quality and rig report (CPU) |
| `aigametools.mesh.reattach` | Blender headless | reattach data after reprocessing (CPU) |
| `aigametools.rig.create` | SkinTokens | automatic skeleton + skinning (GPU) |
| `aigametools.animation.retarget` | Blender + Mesh2Motion | animation retargeting (CPU) |
| `aigametools.animation.ardy` | ARDY (NVIDIA) | text-to-motion animation (GPU/CPU) |

Use `aigametools help <tool_id>` or `aigametools py --help tool <tool_id>` for
every option — the tool reference is generated from `src/lib/tools.json`, 1:1
with the UI. Unknown engine flags can be forwarded with `advanced="..."` in
Python.

## Jobs and dependencies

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

`jobs delete` removes job assets from the container workspace only; files
already downloaded to your host are not touched.

## How it works

```
Host                                      Container (aigametools)
┌──────────────────────────────┐  HTTP    ┌──────────────────────────────────┐
│ aigametools (Rust)           │ 127.0.0.1│ server.py                        │
│  ├ help/version/schema/tools │ ───────► │  ├ JobManager (queue, artifacts) │
│  ├ setup/update/unsetup      │  :7860   │  ├ ScriptManager (Python runs)   │
│  ├ ui (opens the browser)    │          │  ├ DependencyManager (installer) │
│  ├ jobs / deps               │          │  └ ToolAdapter → tool engine     │
│  └ py (upload + stream)      │          │                                  │
└──────────────────────────────┘          │ /data/state    ◄─ ~/.aigametools/│
                                          │ /data/workspace ◄─ .../workspace │
                                          └──────────────────────────────────┘
```

- Every generation becomes a job in a single serialized queue, shared by
  Python scripts (`aigametools py`) and the web UI.
- The server resolves the tool runtime (binary, models, GPU environment) and
  runs the engine directly; no CLI layer inside the container.
- Uploads, outputs, history and presets live in the workspace, so Python
  scripts and the UI see the same files.
- State (queue, metadata, logs, caches, runtimes, weights) lives in
  `~/.aigametools/state`; content lives in `~/.aigametools/workspace`.
- The HTTP contract is documented in [docs/cli-api.md](docs/cli-api.md).

## Development

```bash
# Development container: Vite HMR on :7860, backend reload on :7861
./build-container.sh --dev
./build-container.sh --dev-logs
./build-container.sh --dev-down

# Frontend build (needed for the production container)
(cd src/ui/web && npm ci && npm run build)

# Container image
./build-container.sh --tag aigametools:slim

# CLI + AppImage + .deb (needs Rust + musl target)
./build-appimage.sh
python3 scripts/package-deb.py
./build-appimage.sh --prepare
./build-appimage.sh --skip-cli
./build-appimage.sh --cpu-limit 16

# Native installers (run on macOS / Windows respectively)
bash scripts/package-native-cli.sh universal-apple-darwin
./scripts/package-native-cli.ps1 -Target x86_64-pc-windows-msvc

# Validate built artifacts
VERSION="$(tr -d '[:space:]' < VERSION)"
bash scripts/smoke-test.sh \
  "./dist/aigametools-${VERSION}-linux-x86_64.appimage" \
  aigametools:slim \
  "$VERSION" \
  "./dist/aigametools-${VERSION}-linux-x86_64.deb"
```

`build-appimage.sh` writes `dist/aigametools-<version>-linux-x86_64.appimage`,
`scripts/package-deb.py` writes `dist/aigametools-<version>-linux-x86_64.deb`,
`scripts/package-native-cli.sh` writes
`dist/aigametools-<version>-macos-universal.pkg`, and
`scripts/package-native-cli.ps1` writes
`dist/aigametools-<version>-windows-x86_64.exe`, each with a `.sha256` file
alongside. The macOS pkg requires `pkgbuild`/`pkgutil` (Xcode Command Line
Tools); the Windows installer uses Inno Setup 6 or newer (`ISCC.exe`,
installed via Chocolatey automatically if missing). Intermediates stay in
`.build-aigametools/` (ignored by git); use `./build-appimage.sh --clean` to
remove them.

### Tests

```bash
python3 src/ui/test_server.py          # server/API unit tests
python3 src/ui/test_adapters.py        # tool adapter tests
python3 src/ui/test_meshopt.py         # EXT_meshopt_compression helper and fixtures
python3 src/ui/test_scripts.py         # Python-in-container scripts/SDK/help
python3 src/ui/test_character.py       # Character/GNM recipe and runtime smoke tests
(cd src/cli && cargo test)             # CLI unit tests
./build/test_appimage.sh --shell-only  # setup + info/deps/jobs through the container
./build/test_appimage.sh --deps-only   # install CPU runtimes used by the tests
./build/test_appimage.sh               # piper + mesh + optional GPU
python3 build/compare_retopo.py        # retopology comparison (needs local runtimes)
python3 build/validate_cow.py          # cow.glb end-to-end production validation
```

Interface standards and design rules live in
[docs/ui-standards.md](docs/ui-standards.md).

## Versioning and releases

AIGameTools follows [Semantic Versioning](https://semver.org/) and is currently
released on the **alpha** channel (`v1.0.0-alpha.N`).

- [Semantic Release](https://semantic-release.gitbook.io/) runs on every push
  to `main` from [Conventional Commits](https://www.conventionalcommits.org/).
- Each release updates `VERSION`, `CHANGELOG.md` and the CLI/web manifests,
  creates a GitHub pre-release with generated notes, builds and smoke-tests the
  Linux AppImage, `.deb` package and container **before** tagging, attaches
  them with the macOS `.pkg` and Windows `.exe` installers, `LICENSE` and
  checksums, and publishes the container image to GHCR with tags for the exact
  version, `latest`, `alpha` and the commit SHA.
- While in alpha, releases stay in the `1.0.0-alpha.N` line; `main` is the
  alpha prerelease branch and `stable` is a dormant release branch reserved
  for promotion. See [CONTRIBUTING.md](CONTRIBUTING.md) for the release
  process and how to move to `beta` or stable `1.0.0`.
- Release history: [CHANGELOG.md](CHANGELOG.md).

## Contributing

Contributions are welcome — bug reports, tool recipes, UI/UX improvements,
docs, screenshots and new pipeline integrations.

- Open an issue with the output of `aigametools version` and
  `aigametools info` for bugs or setup problems.
- Fork the repository, create a branch and open a pull request.
- PR titles and commits follow Conventional Commits (`feat:`, `fix:`,
  `docs:`, `refactor:`, `test:`, ...). The `semantic-pr` workflow validates PR
  titles.
- Run the relevant tests before opening a PR. New tools should include their
  `tools.json` contract, adapter/recipes and tests.
- Read [CONTRIBUTING.md](CONTRIBUTING.md) for commit scopes, local checks, the
  release flow and artifact details.

## License and credits

Copyright 2026 Lucas Souza. The code of this project is licensed under the
**Apache License 2.0** (see [LICENSE](LICENSE)).

AIGameTools integrates and packages third-party software. Authors,
repositories, pinned commits and licenses are listed in
[NOTICE.md](NOTICE.md); licenses of vendored components are kept alongside their
code. Third-party models and runtimes are not distributed in this repository —
they are downloaded from their upstream projects by the installer. Generated
outputs may be used commercially, subject to the license of the model that
produced them.
