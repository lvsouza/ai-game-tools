# SkinTokens / TokenRig — AppImage/CLI (`skintokensrig`)

> **Note:** this tool is installed and executed by the aigametools
> container (`aigametools deps install <tool>`). The standalone AppImage build
> (`build-appimage.sh`, `AppRun`, desktop files, `Dockerfile.build`,
> `fetch-models.sh`) was removed; `runtime/` keeps only the launcher, schema,
> docs and patches used by the container recipes.


Auto-rig of a **3D mesh → skeleton + skin weights** with SkinTokens/TokenRig on AMD
ROCm (`gfx1102`), packaged as a **single self-contained AppImage**: Python, ROCm,
PyTorch, bpy and the weights are embedded and work **offline**. It also starts the web UI with
`--serve`.

## Requirements

- Linux x86_64, `amdgpu` driver with `/dev/kfd` and `/dev/dri` (RX 7600 = `gfx1102`).
- **No** Docker, Python or ROCm is needed on the host; only the kernel driver.
- ~33 GB of disk in total: AppImage (~5.5 GB) + installed copy (~27 GB).
- Embedded weights: TokenRig + FSQ-CVAE + Qwen3-0.6B config (~1.6 GB).
- One GPU task at a time on 8 GB cards.

## Install / use

```bash
chmod +x SkinTokensRig-x86_64.AppImage

# first run: installs runtime + weights into ~/.local/share/skintokensrig and creates the command
./SkinTokensRig-x86_64.AppImage --install

# rig a mesh (texture/scale preserved by default)
skintokensrig rig modelo.glb -o modelo_rigged.glb --json
```

The AppImage is the offline installer: after `--install`, use `skintokensrig` directly
(it does not mount the AppImage again). `--install --force` reinstalls; `--uninstall` removes
the command, PATH entry and `~/.local/share/skintokensrig`.

## Main commands

```bash
# one-shot rig (texture transfer enabled)
skintokensrig rig modelo.glb -o modelo_rigged.glb --json

# geometry + skin only (no materials)
skintokensrig rig modelo.glb -o modelo_geo.glb --no-transfer --json

# skin-only on a mesh that already has a skeleton
skintokensrig rig rigged.glb -o skin_only.glb --use-skeleton --json

# batch over a directory
skintokensrig rig malhas/ -o rigged/ --json

# web UI (Gradio)
skintokensrig serve --host 127.0.0.1 --port 7860    # alias: --serve

# inspection and utilities
skintokensrig inspect modelo_rigged.glb --json
skintokensrig models list|verify|path
skintokensrig devices
skintokensrig info [--json]
skintokensrig schema [comando]      # JSON schema (function calling)
skintokensrig help [topico]         # bundled manual
```

## Bundled documentation (English, for agents)

The complete manual ships inside the AppImage and the installed copy; every command accepts
`-h/--help`.

```bash
skintokensrig help                 # overview and quick start
skintokensrig help input           # best input mesh/texture
skintokensrig help rig             # every parameter, quality vs speed, JSON
skintokensrig help texture         # transfer (texture/scale) and skin-only
skintokensrig help recipes         # ready-made recipes
skintokensrig help agents          # JSON/exit-code contract for agents
skintokensrig help troubleshooting # common errors (OOM, texture, Blender)
skintokensrig help all             # complete manual
skintokensrig help --list          # list of topics
skintokensrig help --json          # index for agents
skintokensrig schema               # JSON schema (all options)
skintokensrig schema rig           # sub-schema for a command
```

## `rig` options

`--use-transfer/--no-transfer` (default on) · `--use-skeleton` (skin only) ·
`--use-postprocess` · `--num-beams` (10) · `--top-k` (5) · `--top-p` (0.95) ·
`--temperature` (1.0) · `--repetition-penalty` (2.0) · `--device cuda|cpu|auto` ·
`--auto-cpu-fallback/--no-auto-cpu-fallback` · `--timeout` · `--json` · `--dry-run` ·
`--quiet`.

On the RX 7600 (8 GB) the default (`num_beams=10`, transfer enabled) rigs a ~15 MB mesh in ~60–70 s (~45 s of inference).
For OOM/slowness use `--num-beams 1` (faster and lighter); the automatic CPU fallback
exists, but it is much slower.

## Measured times (RX 7600, 8 GB)

| Stage | Time |
|---|---|
| `--install` (runtime + ~1.6 GB weights, ~27 GB copied) | ~1 min |
| `rig model.glb -o model_rigged.glb` (default) | ~60–70 s (~45 s of inference) |
| `rig ... --num-beams 1` | faster |
| `serve` startup | ~20 s |

## Environment variables

- `SKINTOKENS_DATA_DIR` (default `~/.local/share/skintokensrig`)
- `SKINTOKENS_BIN_DIR` (default `~/.local/bin`)
- `RIG_DEVICE` (`auto|cuda|cpu`, default `auto`)
- `RIG_AUTO_CPU_FALLBACK` (`1|0`, default `1`)
- `GPU_ARCH` (default `gfx1102`)

## Building the AppImage

```bash
./build-appimage.sh
# or reuse an already-built prefix:
ENV_PREFIX=/caminho/prefix SRC_DIR=/caminho/src SOURCE_MODELS=/caminho/data ./build-appimage.sh --no-docker
```

Output: `SkinTokensRig-x86_64.AppImage` (~5.5 GB compressed, ~27 GB installed).

Details:
- `runtime/Dockerfile.build`: relocatable standalone Python 3.11 + `torch 2.7.0+rocm6.3`
  + `bpy 4.2.0` + pinned dependencies.
- `runtime/patches/skintokens-rocm.patch`: swaps `flash_attention_2` for `sdpa`, adds
  the `flash_attn_interface.py` shim, device via `RIG_DEVICE`, automatic fallback to CPU
  and `serve` with host/port.
- `runtime/build-env.sh`: validates imports and runs a GLB export smoke test in bpy.
- `runtime/fetch-models.sh`: copies the weights from `data/` (or downloads them via `download.py`).
- `build-appimage.sh`: assembles the AppDir with hardlinks and runs `appimagetool`.

## Quick test

```bash
./build-appimage.sh
./SkinTokensRig-x86_64.AppImage --install
skintokensrig models verify --json
skintokensrig rig model.glb -o /tmp/model_rigged.glb --json
skintokensrig inspect /tmp/model_rigged.glb --json
```

Expect `skins >= 1`, `joints > 0`, `has_weights: true` and, with transfer,
`materials/textures > 0`.

## Troubleshooting

- **`GPU not accessible`**: check `ls -l /dev/kfd /dev/dri/renderD128`; if the devices
  belong to the `render` group, run as a user in that group. `skintokensrig devices` shows
  the GPU.
- **Missing texture**: use transfer (default). `--no-transfer` generates only geometry+skin.
  Check with `inspect --json` (`materials/textures > 0`).
- **OOM**: `--num-beams 1 --no-postprocess`; keep the CPU fallback or stop the UI first.
- **Space**: the install copies ~27 GB. `--uninstall` frees everything.
- **Paths**: the AppImage resolves `~` to the canonical path (`/var/home/...` on
  Bazzite), avoiding the problem between `/home` and `/var/home`.

## Licenses

- SkinTokens: MIT.
- Checkpoints: see the model card on Hugging Face (`VAST-AI/SkinTokens`).
- Qwen3: see the Qwen model license.
