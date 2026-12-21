# AGENTS.md

Repository-level guide for AI agents working on this project. For agents **using**
the `mosssfx` command, read the bundled manual instead:

```bash
mosssfx docs
```

## Project

`mosssfx` packages MOSS-SoundEffect v2.0 (text-to-sound-effect, DiT + Flow
Matching) as a self-contained AppImage for AMD ROCm `gfx1102`, with a CLI as the
primary interface and `--serve` for a local Gradio UI.

- Canonical docs: `docs/` (English, bundled into the AppImage).
- Machine contract: `docs/schema.json` (also `mosssfx schema`).
- Prompt library: `docs/prompts.jsonl`.
- Runtime assets: `runtime/` (launcher, schema, docs, patches).
- Docker alternative: `Dockerfile`, `compose.yaml`, `entrypoint.sh`.

## Key commands

```bash
# Build the AppImage (runtime in Docker + weights + appimagetool)
./build-appimage.sh

# Rebuild reusing an existing runtime prefix
ENV_PREFIX=... SRC_DIR=... MODELS_OUT=... ./build-appimage.sh --no-docker

# Install/update the local copy from the AppImage
./MossSFX-x86_64.AppImage --install --force

# CLI
mosssfx docs
mosssfx info --json
mosssfx devices
mosssfx models verify --json
mosssfx generate "A chicken clucking in a barnyard." --json
mosssfx --serve --port 17862
```

## Rules

- Prompts must be English or Chinese; other languages produce noise.
- Run one GPU job at a time; never run `--serve` and `generate` together on an
  8 GB card.
- Use `--json` for automation; stdout is one JSON object, logs go to stderr.
- Validate WAVs (48 kHz mono, finite, peak about 0.891).
- Keep the model runtime choices: bf16 DiT, CPU VAE float32, AOTriton,
  `TORCHDYNAMO_DISABLE=1`.
- When changing docs, update `docs/90-topics.json` and the launcher topic
  mapping in `runtime/mosssfx`.
- Rebuild the AppImage after changing `docs/`, `runtime/mosssfx`, `runtime/AppRun`,
  `backend.py`, `app.py`, or `generate.py`.

## Environment

- Target GPU: AMD Radeon RX 7600 (Navi 33, `gfx1102`, 8 GB).
- Runtime: Python 3.12 (python-build-standalone), PyTorch 2.13.0+rocm10.2.0,
  torchaudio 2.11.1+rocm10.2.0.
- Weights: MOSS-SoundEffect-v2.0 (~11 GB), embedded flat (no HF cache).
- Disk: AppImage ~12 GB; installed ~19 GB.

## Do not commit

- `data/`, `outputs/`, `.build-runtime/`, `*.AppImage`, `.env`.
