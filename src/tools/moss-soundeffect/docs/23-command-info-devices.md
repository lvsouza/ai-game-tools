# Commands: `info` and `devices`

Use these for capability discovery before generating.

## `info`

```bash
mosssfx info
mosssfx info --json
```

Human output shows version, install mode, paths, Python, GPU arch, upstream
commit, torch/HIP and GPU. `--json` returns a single object.

### JSON fields

| Field | Meaning |
|---|---|
| `version` | CLI version. |
| `root` | Installed/bundle root. |
| `mode` | `installed` or `bundle`. |
| `data` | Data directory. |
| `models` | Weights directory. |
| `python` | Embedded Python path. |
| `gpu_arch` | ROCm target (`gfx1102`). |
| `upstream_commit` | Pinned MOSS-TTS commit. |
| `torch` | PyTorch version (if importable). |
| `hip` | HIP version. |
| `gpu` | `{name, arch, vram_gib}` when a GPU is visible. |

Example:

```json
{
  "version": "1.0.0",
  "root": "/home/user/.local/share/mosssfx/app",
  "mode": "installed",
  "data": "/home/user/.local/share/mosssfx",
  "models": "/home/user/.local/share/mosssfx/models/MOSS-SoundEffect-v2.0",
  "python": "/home/user/.local/share/mosssfx/app/usr/share/mosssfx/python/bin/python3.12",
  "gpu_arch": "gfx1102",
  "upstream_commit": "6d24d68d3cb785c9ce8b627e18e1ae83c162c7f0",
  "torch": "2.13.0+rocm10.2.0",
  "hip": "7.17.26434",
  "gpu": {"name": "AMD Radeon RX 7600", "arch": "gfx1102", "vram_gib": 8.0}
}
```

## `devices`

```bash
mosssfx devices
```

Prints JSON with torch/HIP and every visible device.

| Field | Meaning |
|---|---|
| `torch` | PyTorch version. |
| `hip` | HIP version. |
| `devices[].index` | Device index. |
| `devices[].name` | GPU name. |
| `devices[].arch` | `gcnArchName` (e.g. `gfx1102`). |
| `devices[].vram_gib` | Total VRAM in GiB. |

If `devices` is empty or `torch.cuda.is_available()` is false, see
`40-troubleshooting.md` (GPU access).

## Agent usage

```bash
mosssfx info --json > run-info.json
mosssfx devices > devices.json
mosssfx models verify --json
```

Record `info --json` with your outputs so results can be reproduced (version,
upstream commit, GPU).
