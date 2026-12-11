# Command: `models`

Inspect the embedded model weights. All weights are bundled in the AppImage and
copied to the install directory; no network is needed at runtime.

## Usage

```bash
mosssfx models list
mosssfx models verify [--json]
mosssfx models path
```

## Subcommands

| Subcommand | Output |
|---|---|
| `list` | Human-readable check; prints a success line if all required files exist. |
| `verify` | Machine-readable check; prints `{"ok":true|false,"path":"..."}`. Exits `3` if anything is missing. |
| `path` | Prints the weights directory. |

## Required files

```
model_index.json
transformer/config.json
transformer/diffusion_pytorch_model.safetensors
text_encoder/config.json
text_encoder/model.safetensors.index.json
text_encoder/model-*.safetensors
tokenizer/tokenizer.json
tokenizer/tokenizer_config.json
vae/config.json
vae/vae_128d_48k.pth
scheduler/scheduler_config.json
```

## Locations

- Bundle (AppImage mounted): `usr/share/mosssfx/models/MOSS-SoundEffect-v2.0`
- Installed: `~/.local/share/mosssfx/models/MOSS-SoundEffect-v2.0`
- Override: `MOSSSFX_MODELS_DIR`

## Examples

```bash
mosssfx models path
mosssfx models verify --json
# {"ok":true,"path":"/home/user/.local/share/mosssfx/models/MOSS-SoundEffect-v2.0"}
```

## If weights are missing

Reinstall from the AppImage:

```bash
./MossSFX-x86_64.AppImage --install --force
```

or check disk space; the install copies about 11 GB of weights.
