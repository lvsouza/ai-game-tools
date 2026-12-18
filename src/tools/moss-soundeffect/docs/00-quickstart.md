# Quickstart

## Requirements

- Linux x86_64.
- AMD GPU with the `amdgpu` kernel driver; `/dev/kfd` and `/dev/dri` must be
  readable. The AppImage targets `gfx1102` (RX 7600 / 7600 XT, Navi 33).
- ~32 GB free disk for the AppImage (~12 GB) plus the installed copy (~19 GB).
- No Python, ROCm/CUDA or PyTorch needed on the host: the shell bootstraps what is missing. Only the
  kernel driver is provided by the host.

## Install

```bash
chmod +x MossSFX-x86_64.AppImage

# Copies runtime + ~11 GB of weights to ~/.local/share/mosssfx
# and creates ~/.local/bin/mosssfx.
./MossSFX-x86_64.AppImage --install
```

If your shell does not see `mosssfx` yet, either open a new shell or add
`~/.local/bin` to `PATH`.

## Verify

```bash
mosssfx --version
mosssfx info                 # paths, torch/HIP, GPU
mosssfx devices              # JSON: torch version, HIP, GPU arch, VRAM
mosssfx models verify --json # {"ok":true,"path":"..."}
```

Expected GPU line: `AMD Radeon RX 7600 gfx1102 (8.0 GiB)`, torch
`2.13.0+rocm10.2.0`.

## First sound effect

The model understands **English** (best) and **Chinese**. Other languages
produce noise. Start with a concrete English description:

```bash
mosssfx generate "A chicken clucking and cackling loudly in a barnyard."
```

Without `-o`, the WAV is written to the current directory as
`<slug>-<seed>.wav`. Use `-o` for an explicit path:

```bash
mosssfx generate "A dog barking loudly in a park." -o dog.wav --json
```

A 10 s clip with 100 steps takes about 75 s on an RX 7600 and peaks around
3.4 GB of VRAM. The model always denoises a 30 s latent window and crops the
result to `--seconds`; this is why short clips take about the same time as long
ones.

## Local web UI (for interactive tests)

```bash
mosssfx --serve --port 17862
# open http://127.0.0.1:17862
```

Do not run `--serve` and a `generate` at the same time on an 8 GB card; both
compete for VRAM.

## Where things live

| Path | Purpose |
|---|---|
| `~/.local/bin/mosssfx` | command |
| `~/.local/share/mosssfx/app` | installed runtime and code |
| `~/.local/share/mosssfx/models/MOSS-SoundEffect-v2.0` | weights |
| `~/.local/share/mosssfx/outputs` | WAVs produced by `--serve` |
| `~/.local/share/mosssfx/cache/triton` | Triton kernel cache |

Overrides: `MOSSSFX_DATA_DIR`, `MOSSSFX_MODELS_DIR`, `MOSSSFX_BIN_DIR`,
`GPU_ARCH`.

## Uninstall

```bash
mosssfx --uninstall
```

This removes the command, the PATH entry and `~/.local/share/mosssfx`.
