# MOSS-SoundEffect v2.0 — AppImage/CLI + Docker (AMD ROCm gfx1102)

> **Note:** this tool is installed and executed by the aigametools
> container (`aigametools deps install <tool>`). The standalone AppImage build
> (`build-appimage.sh`, `AppRun`, desktop files, `Dockerfile.build`,
> `fetch-models.sh`) was removed; `runtime/` keeps only the launcher, schema,
> docs and patches used by the container recipes.


Text-to-sound-effect running locally, optimized for the **Radeon RX 7600 (8 GB)**,
in two formats:

- **AppImage + CLI `mosssfx`** (main): self-contained, no Python/ROCm on the host,
  with the weights embedded. The CLI is the main interface; `--serve` starts the local web UI.
- **Docker** (alternative): the container used during development, with a Gradio UI.

> **Important:** the model was trained with prompts in **English and Chinese**.
> Portuguese prompts **do not work** (the output turns into noise/hiss). Write
> the sound description in English.

- Upstream: <https://github.com/OpenMOSS/MOSS-TTS/tree/main/moss_soundeffect_v2>
- Weights: <https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0>
- Pinned upstream commit: `6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0`

## AppImage / CLI (`mosssfx`)

The relocatable runtime (Python 3.12 + PyTorch ROCm `gfx1102` + dependencies) and the
weights (~11 GB) are embedded in the AppImage. Only the kernel `amdgpu` driver comes from the host.

### Install / use
```bash
chmod +x MossSFX-x86_64.AppImage

# first run: installs runtime + weights into ~/.local/share/mosssfx and creates ~/.local/bin/mosssfx
./MossSFX-x86_64.AppImage --install

# CLI (without -o saves ./<slug>-<seed>.wav in the current directory)
mosssfx generate "A chicken clucking and cackling loudly in a barnyard."
mosssfx generate "A dog barking loudly in a park." -o dog.wav --seconds 10 --json

# local web UI for testing
mosssfx --serve --port 17862
```

The AppImage is an offline installer: after `--install`, use `mosssfx` directly.
`--install --force` reinstalls; `--uninstall` removes the command, PATH entry and
`~/.local/share/mosssfx`.

### Commands
```bash
mosssfx generate "PROMPT" [-o out.wav] [--seconds --steps --cfg-scale --sigma-shift
                            --seed --negative-prompt --max-inference-seconds
                            --device --dtype --json --dry-run --quiet]
mosssfx --serve [--host 127.0.0.1] [--port 17862]
mosssfx models list|verify|path
mosssfx info | devices | schema
mosssfx docs [topic] | help [topic] | help --list | help --json
mosssfx --version
mosssfx --install [--force] | --uninstall
```

`--json` prints a single JSON object to stdout (path, seed, times, peak, VRAM);
logs go to stderr. Prompts in English/Chinese only.

### Variables
- `MOSSSFX_DATA_DIR` (default `~/.local/share/mosssfx`)
- `MOSSSFX_MODELS_DIR` (default `$DATA_DIR/models`)
- `MOSSSFX_BIN_DIR` (default `~/.local/bin`)
- `GPU_ARCH` (default `gfx1102`)

### Documentation
The canonical documentation (in English) lives in `docs/` and is bundled into the AppImage:

- `mosssfx docs` — complete manual in Markdown (TOC + all guides);
- `mosssfx help <topic>` / `help --list` / `help --json`;
- `mosssfx schema [comando]` — JSON contract for function calling;
- guides for prompting, language, cookbook, parameters, recipes, agents and troubleshooting.
- `docs/prompts.jsonl` — prompt library loadable by agents.

### Building the AppImage
```bash
./build-appimage.sh                 # builds the runtime in Docker (runtime/Dockerfile.build)
# or reuse an already-built prefix:
ENV_PREFIX=/caminho/prefix SRC_DIR=/caminho/src MODELS_OUT=/caminho/models \
  ./build-appimage.sh --no-docker
```
Output: `MossSFX-x86_64.AppImage` (~12 GB; installation ~19 GB). Structure: `runtime/` (Dockerfile.build, build-env.sh,
fetch-models.sh, AppRun, launcher, desktop) and `docs/` (manual, schema, prompts).

AppImage requirements: Linux x86_64, `/dev/kfd` + `/dev/dri`, ~32 GB of disk
(AppImage + installation). If FUSE2 is missing, use `--appimage-extract-and-run`.

## How it fits in 8 GB

The model has ~11 GB of weights. The upstream default loading keeps the DiT in
fp32 (~5.7 GB) and moves everything to the GPU, which blows past VRAM. Here:

1. the **DiT is converted to bf16** (~2.8 GB) — the officially recommended dtype;
2. **Qwen3 (text encoder, bf16)** and the **VAE (fp32, quality)** stay in system
   RAM and only move to the GPU during the phase in which they are used (CPU offload);
3. peak usage stays at ~3–4 GB of VRAM, so it comfortably generates up to 30 s.

`torch.compile`/Triton is disabled (`TORCHDYNAMO_DISABLE=1`) for stability
on ROCm.

### ROCm-specific fixes

Based on the `VladimirTalyzin/MOSS-SoundEffect_v2.0_MPS_ROCm` project:

1. **BF16**, never FP16 (FP16 overflows and produces NaN/silence without an error).
2. **VAE on CPU/float32** (`CPU_VAE=1`): the DAC decode on the GPU uses a generic
   MIOpen solver, becomes ~20× slower and produces artifacts/NaN.
3. **`TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`**: hardware attention (avoids the
   `math` fallback, ~2× faster).
4. **Peak normalization** to `-1 dBFS` (`NORMALIZE=1`), so the audio is usable.

## Requirements

**AppImage (`mosssfx`)**
- Linux x86_64, `amdgpu` driver with `/dev/kfd` and `/dev/dri`.
- **No** Docker, Python or ROCm is needed on the host.
- ~32 GB of disk (~12 GB AppImage + ~19 GB installation).

**Docker (alternative)**
- Docker + Docker Compose
- AMD GPU with ROCm on the host (`/dev/kfd` and `/dev/dri`), `amdgpu` driver
- ~12 GB of free disk for the image + ~11 GB for the weights in `./data`
- Enough free RAM for the offload (~5 GB; CPU mode needs ~9 GB)

## Usage

```bash
# 1) build + start (downloads the weights on first start)
docker compose up -d --build

# 2) follow the download/loading
docker compose logs -f

# 3) open the interface
xdg-open http://127.0.0.1:17861
```

The first start downloads ~11 GB into `./data/huggingface` and loads the pipeline.
The interface comes up at `http://127.0.0.1:17861` (localhost only).

### Generate from the terminal (no browser)

```bash
docker compose run --rm moss-soundeffect \
  python /opt/app/generate.py \
  --prompt "A chicken clucking and cackling loudly in a barnyard." \
  --seconds 10 --steps 100 --max-inference-seconds 30 \
  --output /data/outputs/galinha.wav
```

The WAV appears in `./outputs/`.

## Configuration

Everything in `.env` (see `.env.example`):

| Variable | Default | Description |
|---|---|---|
| `PORT` | `17861` | Local port (binds to `127.0.0.1`) |
| `DEVICE` | `cuda` | `cuda` (ROCm) or `cpu` |
| `DTYPE` | `bfloat16` | `bfloat16`, `float16` or `float32` |
| `MAX_INFERENCE_SECONDS` | `30` | Latent window. Keep `30` for quality (training uses 30 s) |
| `PRELOAD` | `1` | Downloads/loads the model on start |
| `CPU_VAE` | `1` | Decodes the VAE on CPU/float32 (ROCm stability) |
| `NORMALIZE` | `1` | Normalizes the WAV peak |
| `NORMALIZE_DBFS` | `-1.0` | Peak target when `NORMALIZE=1` |
| `TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL` | `1` | Hardware attention on ROCm |
| `HSA_OVERRIDE_GFX_VERSION` | empty | Fallback `11.0.0` if the kernel is missing |
| `HF_TOKEN` | empty | Optional (the model is public) |

To expose on the local network: change the port mapping in `compose.yaml` to
`"0.0.0.0:${PORT:-17861}:7861"`.

## CPU mode (fallback)

```bash
DEVICE=cpu DTYPE=bfloat16 MAX_INFERENCE_SECONDS=10 docker compose up -d
```

It works, but is **much** slower. Recommended only if the GPU is unavailable.
Needs ~9 GB of free RAM.

## Structure

| File | Purpose |
|---|---|
| `build-appimage.sh` | Build of `MossSFX-x86_64.AppImage` (Docker → prefix → weights → AppDir) |
| `runtime/Dockerfile.build` | Relocatable runtime (Python 3.12 + PyTorch ROCm gfx1102 + deps) |
| `runtime/mosssfx` | Launcher/CLI (`--install`, `generate`, `--serve`, `models`, `info`) |
| `runtime/fetch-models.sh` | Assembles the embedded weights (flat, offline) |
| `runtime/AppRun` | AppImage entrypoint (bootstrap/install) |
| `docs/` | Manual (English), JSON schema and prompt library |
| `AGENTS.md` | Short guide for agents working in the repository |
| `Dockerfile` | Python 3.12 + PyTorch ROCm gfx1102 + MOSS-SoundEffect |
| `constraints.txt` | Pins torch/torchaudio ROCm and numpy |
| `backend.py` | Loader with bf16 + CPU offload and the generation function |
| `app.py` | Gradio web interface |
| `generate.py` | Generation CLI |
| `entrypoint.sh` | Weights download and start (Docker) |
| `compose.yaml` | GPU passthrough, volumes and healthcheck (Docker) |
| `data/huggingface` | Weights cache (persistent) |
| `outputs` | Generated WAVs |
| `LICENSES/`, `THIRD_PARTY_NOTICES.md` | Licenses for redistribution |

## Troubleshooting

**The output is just hiss/noise**

- The prompt is not in English/Chinese. Rewrite it in English, for example:
  `A chicken clucking and cackling loudly in a barnyard.`
- Make sure `MAX_INFERENCE_SECONDS=30` (the model was trained on a 30 s window;
  smaller windows degrade the result).
- If noise remains, try the negative prompt `music, speech, hiss`.

**`torch.cuda.is_available()` returns False**

```bash
docker compose run --rm --entrypoint python moss-soundeffect -c \
  "import torch; print(torch.__version__, torch.version.hip, torch.cuda.is_available())"
```

Check `/dev/kfd`, `/dev/dri` and the `render`/`video` groups in `.env`.

**`no kernel image is available for execution on the device` / `shared object initialization failed`**

Set in `.env`:

```env
HSA_OVERRIDE_GFX_VERSION=11.0.0
```

and start again (`docker compose up -d`).

**VRAM OOM**

Reduce `MAX_INFERENCE_SECONDS` (e.g. `10`) or the duration. The offload already
keeps the peak low; if it still doesn't fit, use `DEVICE=cpu`.

**Build fails on `descript-audiotools` dependencies**

`constraints.txt` prevents the torch ROCm version from being swapped. If some
dependency requires an incompatible version, adjust the corresponding pin in `constraints.txt`.
