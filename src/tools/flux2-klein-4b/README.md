# Flux Image (FLUX.2 Klein 4B)

> **Note:** this tool is installed and executed by the aigametools
> container (`aigametools deps install <tool>`). The standalone AppImage build
> (`build-appimage.sh`, `AppRun`, desktop files, `Dockerfile.build`,
> `fetch-models.sh`) was removed; `runtime/` keeps only the launcher, schema,
> docs and patches used by the container recipes.


Offline image generation and editing with [FLUX.2 \[klein\] 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B),
packaged as a portable **AppImage** with a `fluximage` CLI.

The AppImage bundles the inference engine (`stable-diffusion.cpp`, Vulkan),
the CLI and the Q8 model weights for two profiles:

| Profile | Model | Default settings |
| --- | --- | --- |
| `distilled` (default) | `flux-2-klein-4b-Q8_0.gguf` | 4 steps, cfg 1.0 |
| `base` | `flux-2-klein-base-4b-Q8_0.gguf` | 20 steps, cfg 4.0 |

Shared: the Qwen3-4B Q8 text encoder (installed by the `qwen3` package) and the
FLUX.2 VAE.

On first use the AppImage installs the engine and models into the user
directory (`~/.local/share/fluximage`) and creates the `fluximage` command.
Later runs use that installed copy directly.

## Run (no Docker)

Running the AppImage does **not** require Docker, Python or ROCm. It only needs:

- Linux x86_64;
- a working Vulkan driver (on Bazzite/AMD this is Mesa RADV — already present);
- the standard system libraries (`libstdc++`, `libgcc`, `libgomp`, glibc).

**First run** installs the engine and the Q8 weights into
`~/.local/share/fluximage` (with progress and sha256 verification) and creates
`~/.local/bin/fluximage`. After that, use `fluximage` directly: it runs from the
user directory — no AppImage mount, no extraction — and prints only
model-loading and generation progress.

```sh
chmod +x FluxImage-x86_64.AppImage
./FluxImage-x86_64.AppImage --prompt "a red fox reading a book, watercolor" -o fox.png

# subsequent runs (no AppImage mount/extraction)
fluximage --prompt "a lovely cat" -o cat.png
```

The first run copies ~9 GB, so ensure you have free disk space. The AppImage
remains the offline installer and can be kept or deleted after installation.

If FUSE is unavailable (only relevant while executing the AppImage):

```sh
./FluxImage-x86_64.AppImage --appimage-extract-and-run --help
```

## Build (Docker is allowed here)

Docker is used only to compile `sd-cli` (Vulkan). The resulting AppImage is
self-contained. On a machine that already has `.build-runtime/sd-cli` (or a
prebuilt binary via `SDCLI_BIN`), Docker is skipped.

Requirements: `bash`, `tar`, `curl` or `wget`, `sha256sum`; plus Docker (first
build) or `SDCLI_BIN=/path/to/sd-cli`.

```sh
./build-appimage.sh
```

Output: `FluxImage-x86_64.AppImage` (~9 GB, models embedded).

Optional environment variables:

- `SDCLI_BIN` — use a prebuilt `sd-cli` and skip the Docker build.
- `SDCPP_REF` — stable-diffusion.cpp commit (default: pinned).
- `APPIMAGETOOL_URL`, `MODELS_BASE_URL` — override download sources.

## Install, reinstall and uninstall

```sh
./FluxImage-x86_64.AppImage --install          # copy engine+models and create the command
./FluxImage-x86_64.AppImage --install --force  # reinstall the app, keep valid models
./FluxImage-x86_64.AppImage --uninstall        # remove command, PATH block and ~/.local/share/fluximage
```

Installed layout:

```
~/.local/share/fluximage/
├── app/usr/bin/{fluximage,sd-cli}
├── app/usr/share/fluximage/schema.json
├── models/                 # flux distilled/base Q8, VAE (+ shared Qwen3 if installed)
└── .installed              # version + engine commit + timestamp
~/.local/bin/fluximage -> ~/.local/share/fluximage/app/usr/bin/fluximage
```

If `~/.local/bin` is not in `PATH`, an idempotent block is added to the shell rc
file (`~/.bashrc`, `~/.zshrc` or `~/.profile`). Use another location with
`FLUXIMAGE_DATA_DIR` (install/data dir) and `FLUXIMAGE_BIN_DIR` (command dir).
`--uninstall` removes the entire `FLUXIMAGE_DATA_DIR`.
`--path-install`/`--path-uninstall` are accepted as deprecated aliases.

## Usage

```sh
fluximage --prompt "a lighthouse at dusk, oil painting" -o out.png
fluximage generate -p "portrait of an astronaut" --aspect 3:4 --seed 123
fluximage --prompt "a cat" --profile base --preset quality -o hq.png
fluximage --prompt "a cat" --preset print -o print.png
fluximage inspect out.png --json
fluximage models list
fluximage devices
fluximage info
fluximage schema
fluximage engine-help          # all low-level sd-cli flags
```

Without `-o`, the output is `fluximage-<timestamp>.png` in the current
directory. `-o -` writes the PNG to stdout.

### Editing

```sh
# single reference
fluximage edit -p "make it sunset" -r photo.png -o edited.png

# multiple references (multi-reference)
fluximage edit -p "the person wearing the jacket from image 2" \
  -r person.png -r jacket.png -o composed.png

# img2img
fluximage --prompt "a watercolor version" --init-image photo.png --strength 0.6 -o wc.png

# masked edit
fluximage --prompt "replace the sky" --mask mask.png -r scene.png -o sky.png
```

`-r/--ref-image` is repeatable. `--img-cfg` controls image guidance (defaults
to `--cfg`).

### Profiles, presets and parameters

Profiles: `distilled` (fast) and `base` (best quality).

Presets: `standard`, `fast`, `quality`, `print`, `portrait`, `landscape`, `edit`.

Key options (see `fluximage help` for all):

- Prompt: `-p/--prompt`, `--prompt-file`, `--stdin-prompt`, `-n/--negative`.
- Size: `-W/--width`, `-H/--height`, `--size WxH`, `--aspect`, `--resolution`.
- Sampling: `--steps`, `--cfg`, `--guidance`, `--sampler`, `--scheduler`, `--sigmas`, `--seed`, `--batch`.
- VRAM: `--offload-to-cpu`/`--no-offload`, `--flash-attn`, `--backend`, `--vae-tiling`, `--threads`, `--max-vram`, `--max-ram`.
- Hires: `--hires`, `--hires-scale`, `--hires-steps`, `--hires-denoising-strength`.
- Pass-through: `--sd-arg ARG` and `--` (everything after goes to `sd-cli`).

On 8 GB VRAM, keep `--offload-to-cpu` (default) and `--flash-attn auto`.

### Notes for best results

- `distilled` is tuned for **4 steps / cfg 1.0**. At cfg 1.0 the negative
  prompt has no effect.
- `base` uses **20 steps / cfg 4.0** and honors the negative prompt.
- Prefer 1024×1024 or one of the trained aspect ratios (`--aspect`).
- Write descriptive prompts (subject, composition, lighting, style).

## For AI agents

- Use `--json` for machine-readable output on stdout; logs/progress go to stderr.
- No command asks for interactive confirmation.
- Use `--prompt-file`/`--stdin-prompt` to avoid shell quoting issues.
- `--seed -1` picks a random seed and reports it in the JSON result.
- `--dry-run` prints the exact engine command without executing.
- `fluximage schema` returns a JSON schema; `fluximage engine-help` lists every `sd-cli` flag.
- Exit codes: `0` ok, `2` invalid usage, `3` not found, `4` runtime/OOM/timeout,
  `5` operation not allowed, `6` install/uninstall failure.

Example:

```sh
fluximage --prompt "a cat" --seed 42 -o cat.png --json | jq -r .output
```

## Environment variables

- `FLUXIMAGE_DATA_DIR` — install/data dir (default `~/.local/share/fluximage`).
- `FLUXIMAGE_MODELS_DIR` — models dir (default `$FLUXIMAGE_DATA_DIR/models`).
- `FLUXIMAGE_SHARED_MODELS` — shared model dir (the `qwen3` package supplies the
  Qwen3-4B text encoder).
- `FLUXIMAGE_BIN_DIR` — command dir for `--install` (default `~/.local/bin`).
- `FLUXIMAGE_SDCLI` — engine path override (default installed/bundled).
- `FLUXIMAGE_PROFILE` — default profile (`distilled` or `base`).
- `FLUXIMAGE_OFFLOAD` — default offload (`1` or `0`).

## License

The CLI/build scripts follow the repository license. FLUX.2 \[klein\] 4B is
Apache-2.0; stable-diffusion.cpp is MIT.
