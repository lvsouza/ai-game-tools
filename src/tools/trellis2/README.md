# TRELLIS.2 — AppImage/CLI (`trellis2model`) + Docker

> **Note:** this tool is installed and executed by the aigametools
> container (`aigametools deps install <tool>`). The standalone AppImage build
> (`build-appimage.sh`, `AppRun`, desktop files, `Dockerfile.build`,
> `fetch-models.sh`) was removed; `runtime/` keeps only the schema, docs and
> patches used by the container recipes.


**Image → textured 3D GLB (PBR)** generation with TRELLIS.2 on AMD ROCm (gfx1102),
in two formats:

- **AppImage + CLI `trellis2model`** (main): self-contained, no Python/ROCm on the
  host, with the TRELLIS/BiRefNet weights embedded (DINOv3 is downloaded on first
  use) and a staged flow (re-texture as many times as you want on the same shape).
  It also starts the web UI with `--server`.
- **Docker** (alternative): the container used during development.

Both use the fork [`4lbi3/trellis2-consumer`](https://github.com/4lbi3/trellis2-consumer)
(ROCm via pip, weight streaming, lean decoders), pinned at `577fb7c`.

---

## AppImage / CLI

### Requirements
- Linux x86_64, `amdgpu` driver with `/dev/kfd` and `/dev/dri` (RX 7600 = `gfx1102`).
- **No** Docker, Python or ROCm is needed on the host: ROCm/Torch and `gfx1102` are
  embedded. Only the kernel driver comes from the host.
- ~25 GB of disk for the installation (~16 GB AppImage + installed copy).
- Embedded weights: **512, 1024, 1024_cascade** pipelines + shape encoder (~17 GB).
  DINOv3 is **not** redistributed: on first use the wrapper downloads it from Meta's
  official repository (`facebook/dinov3-vitl16-pretrain-lvd1689m`) with your HF token
  after you accept the DINOv3 License.

### Install / use
```bash
chmod +x Trellis2Model-x86_64.AppImage

# first run: installs engine + weights into ~/.local/share/trellis2model and creates the command
./Trellis2Model-x86_64.AppImage --install

# direct generation (no server)
trellis2model generate foto.png -o modelo.glb --pipeline 512
```

The AppImage is only the offline installer: after `--install`, use `trellis2model`
directly (it does not mount the AppImage again). `--install --force` reinstalls;
`--uninstall` removes the command, PATH entry and `~/.local/share/trellis2model`.

### Main commands
```bash
# one-shot: image -> GLB
trellis2model generate foto.png -o modelo.glb \
  --pipeline 512 --seed 42 --steps 12 --texture-size 1024 --decimation 200000 \
  --normal-map --remove-hidden --simplifier auto --json

# STAGES (repeatable textures on the same shape)
trellis2model shape foto.png --job meujob --pipeline 512 --seed 42
trellis2model texture --job meujob --seed 1 --texture-size 1024
trellis2model texture --job meujob --seed 2 --texture-size 2048   # another texture, same shape
trellis2model texture-mesh --job meujob --mesh externo.glb         # texture any mesh

# web UI (Gradio: Generate / Staged / History)
trellis2model serve --host 0.0.0.0 --port 7860      # alias: --server
trellis2model --server

# PREVIEW / ARTIFACTS (headless, CPU)
trellis2model preview modelo.glb -o modelo.png      # 4 views
trellis2model preview --job meujob --stage shape -o shape.png
trellis2model preview --job meujob --stage texture -o texturas.png
trellis2model artifacts --job meujob --json         # list the job's shapes/textures

# utilities
trellis2model models list|verify|path
trellis2model devices
trellis2model info [--json]
trellis2model schema [comando]   # complete JSON schema (for function calling)
trellis2model inspect modelo.glb
trellis2model help [topico]      # complete bundled manual
```

### Bundled documentation (English)
The complete manual ships inside the AppImage and the installed copy; every command accepts
`-h/--help`. Topics:

```bash
trellis2model help                 # overview and quick start
trellis2model help image           # best input format/image
trellis2model help generate        # every parameter, values, when to use, report
trellis2model help stages          # multiple shapes, multiple textures, artifact layout
trellis2model help preview         # preview of the GLB and the saved state
trellis2model help recipes         # ready-made recipes
trellis2model help agents          # JSON/exit-code contract for AI agents
trellis2model help research        # how and where to research (no links)
trellis2model help troubleshooting # errors and fixes
trellis2model help all             # complete manual
trellis2model help --list          # list of topics
trellis2model help --json          # index for agents
trellis2model schema               # JSON schema (all options)
trellis2model schema generate      # sub-schema for a command
```

### `generate` options
`--pipeline 512|1024|1024_cascade` · `--seed` · `--steps` · `--texture-size 1024|2048|4096` ·
`--decimation` (faces) · `--normal-map/--no-normal-map` · `--remove-hidden` ·
`--one-sided-remesh` · `--remesh-project F` · `--simplifier auto|cumesh|meshopt` ·
`--alpha-mask` · `--rembg birefnet` · `--rembg-dtype` · `--profile low-vram|all-gpu` ·
`--no-stream` · `--attn auto|sdpa` · `--decode-tiles` · `--json` · `--dry-run`.

On the RX 7600 (8 GB), use `512` (default). `1024_cascade` is available but may
exceed VRAM; weight streaming (`low-vram`) is the default.

### Work profiles (AIGameTools UI and Python SDK)

The app-level `work_profile` field wraps the engine flags without changing
TRELLIS.2 model weights or sampling quality unless the machine truly cannot fit
the current configuration:

| Profile | Behaviour |
|---|---|
| `current` (API default when omitted) | Exact existing configuration and argv: no extra flags or overrides. |
| `auto` (UI default) | Resolves to `current` when VRAM/RAM fit. On tight memory (6 GB VRAM / 8 GB RAM) it keeps `current` quality and only turns on lossless options (forced tiled decoding, smaller decode tiles, CPU BVH). It falls back to `economy`/`emergency` only when capacity is below the current profile's needs. |
| `economy` | Caps texture to 1024 and faces to 100k, keeps the selected pipeline/steps/seed and adds lossless tiling/streaming/CPU BVH. |
| `emergency` | Last resort: caps texture 1024, faces 50k, texture-mesh latent resolution 512 and pipeline 512 (when a higher one was selected), plus lossless tiling/streaming/CPU BVH. |

`model3d.shape` and `model3d.texture` expose the same memory/attention/export
fields as `model3d.create`; staged commands pass `TRELLIS_DECODE_TILES`,
`TRELLIS_DECODE_TILE_VOXELS`, `TRELLIS_BVH` and attention backends through the
command environment while `model3d.create` passes the equivalent engine flags.
The staged pipeline remains byte-identical to the integrated one for the same
input, seed, pipeline and export options.

Known issue: on some meshes the export crashes with
`[CuMesh] CUDA error: invalid argument` from the double-sided remesh. Use
`--one-sided-remesh` (verified on the RX 7600).

### First run / measured times (RX 7600, 8 GB)
| Stage | Time |
|---|---|
| `--install` (copies ~25 GB) | ~1–2 min |
| `generate --pipeline 512` (cow, 200k faces, texture 1024) | ~65–70 s |
| `shape 512` (saves `state.pt`) | ~46 s |
| `texture` (each re-texture) | ~24 s |

### Environment variables
- `TRELLIS2MODEL_DATA_DIR` (default `~/.local/share/trellis2model`)
- `TRELLIS2MODEL_MODELS_DIR` (default `$DATA_DIR/models`)
- `TRELLIS2MODEL_BIN_DIR` (default `~/.local/bin`)
- `GPU_ARCH` (default `gfx1102`)

### Building the AppImage
```bash
./build-appimage.sh                 # builds the environment in Docker (runtime/Dockerfile.build)
# or reuse an already-built prefix:
ENV_PREFIX=/caminho/prefix SRC_DIR=/caminho/src MODELS_HF=/caminho/hf ./build-appimage.sh --no-docker
```
Output: `Trellis2Model-x86_64.AppImage` (~16 GB compressed, ~25 GB uncompressed).

Details:
- `runtime/Dockerfile.build`: relocatable standalone Python + `torch 2.14+rocm10.2` +
  `gfx1102` HIP extensions (CuMesh, FlexGEMM, o‑voxel, cubvh), removes `_rocm_sdk_devel`
  (7 GB, build-time only).
- `runtime/fetch-models.sh`: assembles the HF cache with the 4 required repos and validates
  `present()` for all checkpoints.
- `runtime/build-env.sh`: clones pinned sources, applies patches, builds and validates.

### Troubleshooting
- **`GPU not accessible`**: check `ls -l /dev/kfd /dev/dri/renderD128`; if the devices
  belong to the `render` group, run as a user in that group. Wrong `GPU_ARCH` → adjust it.
- **Space**: the install copies ~25 GB. `--uninstall` frees everything.
- **1024 without enough VRAM**: use `--pipeline 512`; `1024_cascade` may page/exceed 8 GB.
- **Paths**: the AppImage resolves `~` to the canonical path (`/var/home/...` on Bazzite);
  this avoids the `os.path.relpath` problem between `/home` and `/var/home`.

---

## Docker (alternative)

The container uses the same fork and serves the web UI (port 7860). See `compose.yaml`.

```bash
cp .env.example .env          # HF_TOKEN is only needed if downloading weights manually
docker compose build
docker compose up -d
docker compose logs -f        # first start prepares the ROCm environment in the container
```

Open <http://localhost:7860>. Structure: `Dockerfile`, `compose.yaml`,
`entrypoint.sh`, `data/` (venv, third_party, cache, outputs, huggingface).

Note: Docker downloads the weights on first use (Models tab) and DINOv3 is **gated**
(Facebook). The AppImage embeds the TRELLIS/BiRefNet weights and downloads DINOv3 on
first use, with a token, from the official repository.

---

## Licenses
TRELLIS.2 code: MIT. TRELLIS.2/TRELLIS-image-large weights: MIT. BiRefNet: MIT.
DINOv3: DINOv3 License (<https://ai.meta.com/resources/models-and-libraries/dinov3-license/>).
Built with DINOv3. The DINOv3 weights are downloaded by the user from Meta's official
repository and are not redistributed with this project.

The model-generated 3D assets may be used commercially: MIT and the DINOv3 License
place no non-commercial restriction on outputs (the DINOv3 License imposes export
controls and attribution obligations on the DINO materials themselves).
