# Troubleshooting

## GPU not accessible (exit 5)

```
GPU not accessible: need /dev/kfd and /dev/dri (amdgpu driver, render group)
```

- Confirm the devices exist: `/dev/kfd` and `/dev/dri/renderD128`.
- If they belong to the `render` group, run as a user in that group.
- On AMD the host needs the `amdgpu` kernel driver; on NVIDIA a recent
  proprietary driver. ROCm/CUDA user-space comes with the installed runtime.
- Check the GPU with `trellis2model devices`.

## Wrong GPU architecture

The default is `gfx1102` (RX 7600/7600 XT). If your card differs, set `GPU_ARCH` before
running (for example `GPU_ARCH=gfx1100`). `trellis2model devices` shows the arch.

## Out of memory (OOM)

TRELLIS.2 is heavy. On 8 GB:

- Use `--pipeline 512`.
- Lower `--texture-size` (1024) and `--decimation` (100k).
- Force tiling: `--decode-tiles force --decode-tile-voxels 250000`.
- Try `--one-sided-remesh` for solid objects.
- Keep `--profile low-vram` and streaming on (default).
- Do not run the web UI and a Python generation job at the same time.

If a large object still fails during export, try `--bvh cpu` and a lower face budget.

## Export fails with `[CuMesh] CUDA error: invalid argument`

On some meshes the double-sided remesh produces topology that CuMesh cannot
initialize. Use `--one-sided-remesh` (works for solid objects and leaves no
inner shell):

```sh
trellis2model generate image.png -o out.glb --pipeline 512 --one-sided-remesh
```

## The model looks too smooth / lost detail

- Increase `--decimation` (more faces) and/or `--texture-size`.
- Keep `--normal-map` on, especially at low face counts.
- Use `--pipeline 1024_cascade` if VRAM allows.
- Improve the input image (see `help image`).

## Holes, gaps or thin parts broken

- Keep `--remove-hidden` on.
- Try `--simplifier meshopt` at low face budgets.
- Increase `--decimation`.
- `--one-sided-remesh` can help or hurt depending on the object; A/B test.
- Thin/transparent objects benefit from `--alpha-mask` and a clean alpha input.

## Transparent objects became black planes

Use `--alpha-mask`. If they are genuinely transparent (glass), the mask may also cut
them; compare with and without it.

## Background removal failed

- `--rembg-dtype fp32` (slower, more accurate).
- Provide an image with a clean background or a pre-cut RGBA PNG.
- Avoid shadows and multiple objects.

## `models verify` reports missing weights

The AppImage embeds the TRELLIS/BiRefNet weights; DINOv3 is downloaded on first
generation (set `HF_TOKEN` after accepting the DINOv3 License). If something is
missing, reinstall:

```sh
./Trellis2Model-x86_64.AppImage --uninstall
./Trellis2Model-x86_64.AppImage --install
trellis2model models verify --json
```

## Installer says "not enough disk space"

The installed copy needs ~25 GB. Free space or set `TRELLIS2MODEL_DATA_DIR` to a larger
filesystem, then install there.

## Paths break with `/home` vs `/var/home`

On some immutable Fedora/Bazzite systems `/home` is a symlink to `/var/home`. The CLI
resolves paths canonically; if you script around it, pass absolute canonical paths.

## Server and CLI conflict

The web UI holds models/VRAM. Stop `serve` before running heavy `generate`/`texture`
jobs, or use `--server` only for interactive work.

## Timeouts

Use `--timeout SECONDS` for automation. Timeout exits with code 4. For long
`1024_cascade` runs, budget minutes, not seconds.

## Preview renders grey shapes

Shape previews (`preview.glb`) have no texture by design; they are geometry-only. Use
the texture artifact (`model.glb`) for a textured preview.

## `state.pt` is not an image

`state.pt` is the shape latent used to re-texture. Render the sibling `preview.glb` or
`mesh.glb` instead (`trellis2model preview ...`).

## Getting help

```sh
trellis2model help
trellis2model help image
trellis2model help generate
trellis2model help stages
trellis2model help preview
trellis2model help agents
trellis2model help research
```
