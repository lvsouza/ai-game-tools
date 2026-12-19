# trellis2model — overview

`trellis2model` turns **one input image** into a **textured 3D GLB** (PBR: base color,
metallic, roughness, alpha) with TRELLIS.2 4B, running locally on AMD ROCm
(`gfx1102`). The AppImage is self-contained: ROCm, PyTorch and the TRELLIS/BiRefNet
weights are embedded (DINOv3 is downloaded on first use from Meta's official
repository with your HF token); the host only needs the `amdgpu` kernel driver and
`/dev/kfd` + `/dev/dri`.

## Pipeline

1. **Background removal** — BiRefNet (MIT) removes the backdrop (RGBA output).
2. **Image encoding** — DINOv3 ViT-L/16 turns the image into conditioning tokens.
3. **Sparse structure** — a DiT samples a 64³ occupancy field.
4. **Shape SLAT** — a structured-latent flow samples the shape; a sparse ConvNeXt
   VAE decoder upsamples to 512³ (or 1024³).
5. **Mesh** — dual-grid extraction + remeshing produces the surface.
6. **Texture** — a texture SLAT flow + texture VAE decoder produce 6-channel PBR.
7. **Export** — UV unwrap, projection, simplification and GLB bake.

## Pipelines

| `--pipeline` | What it does | Typical use |
|---|---|---|
| `512` (default) | 512 shape + 512 texture models | Fast, fits 8 GB comfortably |
| `1024` | 1024 shape + 1024 texture directly (no 512 models) | More geometry detail, heavier |
| `1024_cascade` | 512 shape, then refine to 1024 + 1024 texture | Best detail, slowest, highest VRAM |

Times below are for the RX 7600 8 GB with the bundled environment (single object,
default settings), for reference only:

| Run | Time | Notes |
|---|---|---|
| `generate --pipeline 512` (texture 1024, 200k faces) | ~65–75 s | default |
| `shape` 512 (saves `state.pt`) | ~45–50 s | stage 1 |
| `texture` per run (512 shape) | ~25–35 s | stage 2, repeatable |
| `1024_cascade` | minutes; may exceed 8 GB VRAM | use only if it fits |

## First run

```sh
./Trellis2Model-x86_64.AppImage --install   # copies ~25 GB to ~/.local/share/trellis2model
trellis2model info                          # check paths and GPU
trellis2model generate photo.png -o model.glb
```

After `--install`, the AppImage is only an installer; the `trellis2model` command runs
from the installed copy and never mounts the AppImage again.

## Quick start

```sh
trellis2model generate photo.png -o model.glb --pipeline 512 --json
trellis2model preview model.glb -o model.png
trellis2model inspect model.glb
```

Staged workflow (shape once, many textures):

```sh
trellis2model shape photo.png --job myjob --pipeline 512 --seed 42
trellis2model texture --job myjob --seed 1 --texture-size 2048
trellis2model texture --job myjob --seed 2 --texture-size 2048
trellis2model preview --job myjob --stage texture -o previews.png
trellis2model artifacts --job myjob --json
```

Web UI:

```sh
trellis2model serve --host 127.0.0.1 --port 7860   # alias: --server
```

## Commands

| Command | Purpose |
|---|---|
| `generate IMAGE -o OUT.glb` | One-shot image → textured GLB |
| `shape IMAGE --job DIR` | Stage 1: background + shape, saves `mesh.glb`, `state.pt`, `preview.glb` |
| `texture --job DIR` | Stage 2: texture a saved shape; repeatable |
| `texture-mesh --job DIR --mesh FILE` | Texture an arbitrary GLB/OBJ |
| `background IMAGE --job DIR` | Only background removal |
| `post reproject --job DIR` | Optional photo reprojection (landmarks not bundled) |
| `preview INPUT` / `preview --job DIR` | Render PNG previews (4 views) |
| `artifacts --job DIR` | List every artifact (shapes, textures, previews) |
| `serve` / `--server` | Gradio web UI |
| `models list\|verify\|path` | Weight inventory |
| `devices`, `info`, `inspect`, `schema` | Diagnostics and machine schema |
| `help`, `docs <topic>` | This manual |
| `--install`, `--uninstall` | Installer / removal |

## Requirements

- Linux x86_64, AMD GPU with ROCm (gfx arch detected) or NVIDIA GPU with CUDA
  driver, `/dev/kfd` and `/dev/dri/renderD128`.
- ~25 GB disk for the installed copy.
- One generation at a time: the GPU is shared, so do **not** run `--server` and
  `generate` simultaneously on an 8 GB card.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | success |
| `2` | invalid usage / bad arguments |
| `3` | file or artifact not found |
| `4` | runtime error / out of memory / timeout |
| `5` | operation not allowed (e.g. GPU not accessible) |
| `6` | install/uninstall failure |

## Environment variables

| Variable | Default |
|---|---|
| `TRELLIS2MODEL_DATA_DIR` | `~/.local/share/trellis2model` |
| `TRELLIS2MODEL_MODELS_DIR` | `$DATA_DIR/models` |
| `TRELLIS2MODEL_BIN_DIR` | `~/.local/bin` |
| `GPU_ARCH` | `gfx1102` |
| `ATTN_BACKEND` | `sdpa` |

## Where things go

- Code and runtime: `~/.local/share/trellis2model/app`
- Weights (embedded HF cache): `~/.local/share/trellis2model/models/hf`
- Outputs and job artifacts: `~/.local/share/trellis2model/outputs`
- Docs: `~/.local/share/trellis2model/app/usr/share/trellis2model/docs`

Next topics: `trellis2model help image`, `help generate`, `help stages`,
`help preview`, `help recipes`, `help agents`, `help research`,
`help troubleshooting`.
