# Command: install / uninstall

The AppImage is an **offline installer**. The first install copies the runtime
and weights to your home directory and creates the `mosssfx` command.

## Install

```bash
chmod +x MossSFX-x86_64.AppImage
./MossSFX-x86_64.AppImage --install
```

What it does:

1. Checks disk space.
2. Copies the runtime to `~/.local/share/mosssfx/app`.
3. Copies the weights (~11 GB) to `~/.local/share/mosssfx/models/MOSS-SoundEffect-v2.0`.
4. Fixes embedded shebangs for the installed Python path.
5. Creates `~/.local/bin/mosssfx` and adds `~/.local/bin` to your shell rc if
   needed.

Run from the installed command afterwards:

```bash
mosssfx --version
mosssfx devices
```

## Reinstall / force

```bash
./MossSFX-x86_64.AppImage --install --force
```

This replaces the installed app and weights.

## Uninstall

```bash
mosssfx --uninstall
```

Removes the command symlink, the PATH block and `~/.local/share/mosssfx`.

## Disk requirements

| Item | Size |
|---|---|
| AppImage | ~12 GB |
| Installed runtime + weights | ~19 GB |
| Total (both) | ~32 GB |

## Directories

| Path | Purpose |
|---|---|
| `~/.local/share/mosssfx/app` | installed runtime and code |
| `~/.local/share/mosssfx/models/MOSS-SoundEffect-v2.0` | weights |
| `~/.local/share/mosssfx/outputs` | WAVs from `--serve` |
| `~/.local/share/mosssfx/cache/triton` | Triton cache |
| `~/.local/bin/mosssfx` | command |

Overrides: `MOSSSFX_DATA_DIR`, `MOSSSFX_MODELS_DIR`, `MOSSSFX_BIN_DIR`.

## Notes

- No network is required at runtime; weights are local.
- The AppImage itself can be kept as a backup installer or deleted after install.
- If `mosssfx` is not found after install, open a new shell or add
  `~/.local/bin` to `PATH`.
- On systems without FUSE2, run the AppImage with
  `--appimage-extract-and-run --install`.
