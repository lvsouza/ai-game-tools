# skintokensrig — overview

`skintokensrig` rigs a **single 3D mesh** into a **skeleton hierarchy plus dense
per-vertex skin weights**. It is the TokenRig model from SkinTokens, running offline on
AMD ROCm (`gfx1102`). The AppImage embeds the runtime, PyTorch/ROCm and all weights; the
host only needs the `amdgpu` kernel driver and `/dev/kfd` + `/dev/dri`.

## What it does

Input: one mesh (`.glb`, `.obj` or `.fbx`).
Output: a GLB with an armature (bones/joints), a `skin` and `JOINTS_0`/`WEIGHTS_0`
vertex attributes. With `--use-transfer` (default) the original texture and scale are
preserved; without it the output is geometry + skin only.

## Pipeline (TokenRig)

1. **Shape encoding** — a Michelangelo-style 3D encoder turns the mesh into conditioning
   tokens (surface samples / point cloud).
2. **Autoregressive rig decoding** — a Qwen3-0.6B transformer generates the whole rig as
   one token sequence: the skeleton hierarchy followed by learned skin tokens.
3. **SkinTokens** — an FSQ-CVAE decodes the discrete skin tokens into dense per-vertex
   skinning weights.
4. **Optional postprocess** — `--use-postprocess` applies a voxel-based skin refinement.
5. **Export** — bpy builds the armature + mesh and exports a GLB. With transfer, the
   original mesh is re-imported so materials/textures/scale survive.

## Requirements

- Linux x86_64, AMD GPU supported by the embedded ROCm (default `gfx1102`), `amdgpu`
  driver, `/dev/kfd` and `/dev/dri/renderD128`.
- ~33 GB disk total: AppImage (~5.5 GB) + installed copy (~27 GB).
- One GPU job at a time on an 8 GB card. Do not run `serve` and `rig` together.

## First run

```sh
./SkinTokensRig-x86_64.AppImage --install   # copies runtime + ~1.6 GB weights to ~/.local/share/skintokensrig
skintokensrig info                          # paths, torch/ROCm, GPU
skintokensrig models verify --json          # {ok:true}
```

After `--install` the AppImage is only an installer; the `skintokensrig` command runs
from the installed copy and never mounts the AppImage again.

## Quick start

```sh
skintokensrig rig model.glb -o model_rigged.glb --json
skintokensrig inspect model_rigged.glb --json
skintokensrig serve --host 127.0.0.1 --port 7860
```

Batch a directory:

```sh
skintokensrig rig meshes/ -o rigged/ --json
```

## Commands

| Command | Purpose |
|---|---|
| `rig INPUT -o OUT.glb` | Rig a mesh (or a directory) |
| `serve` / `--serve` | Gradio web UI |
| `inspect FILE.glb` | Geometry + skin + texture inventory |
| `models list\|verify\|path` | Embedded weight inventory |
| `devices`, `info`, `schema` | Diagnostics and machine schema |
| `help`, `docs <topic>` | This manual |
| `--install`, `--uninstall` | Installer / removal |

## Timing (RX 7600, 8 GB, defaults: num_beams=10, transfer on)

| Run | Time |
|---|---|
| `rig examples/cow.glb -o cow.glb` | ~60–70 s (~45 s inference) |
| model load (inside the run) | ~10–15 s |
| `serve` startup | ~30 s |

Larger meshes and more beams take longer; `--num-beams 1` is the fastest, lowest-memory
setting.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | success |
| `2` | invalid usage / bad arguments |
| `3` | file or artifact not found |
| `4` | runtime error / out of memory / timeout |
| `5` | operation not allowed (GPU not accessible) |
| `6` | install/uninstall failure |

## Environment variables

| Variable | Default |
|---|---|
| `SKINTOKENS_DATA_DIR` | `~/.local/share/skintokensrig` |
| `SKINTOKENS_BIN_DIR` | `~/.local/bin` |
| `RIG_DEVICE` | `auto` |
| `RIG_AUTO_CPU_FALLBACK` | `1` |
| `GPU_ARCH` | `gfx1102` |

## Where things go

- Code and runtime: `~/.local/share/skintokensrig/app`
- Weights: `~/.local/share/skintokensrig/app/usr/share/skintokensrig/src/{experiments,models}`
- Outputs default next to the input unless `-o` is given.
- Docs: `~/.local/share/skintokensrig/app/usr/share/skintokensrig/docs`

Next topics: `skintokensrig help input`, `help rig`, `help texture`, `help recipes`,
`help agents`, `help troubleshooting`.
