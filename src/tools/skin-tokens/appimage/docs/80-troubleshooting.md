# Troubleshooting

## GPU not accessible (exit 5)

```
GPU not accessible: need /dev/kfd and /dev/dri (amdgpu driver). Use --device cpu ...
```

- Confirm the devices exist: `/dev/kfd` and `/dev/dri/renderD128`.
- If they belong to the `render`/`video` group, run as a user in those groups.
- On AMD the host needs the `amdgpu` kernel driver; on NVIDIA a recent
  proprietary driver. ROCm/CUDA user-space comes with the installed runtime.
- Check with `skintokensrig devices`.

## Out of memory (OOM)

- Use `--num-beams 1` (fastest, lowest VRAM) and `--no-postprocess`.
- Keep `--auto-cpu-fallback` on (default) to retry on CPU; or pass
  `--no-auto-cpu-fallback` to fail fast.
- Prefer smaller/simpler meshes; split multi-object files.
- Do not run `serve` and `rig` at the same time; stop the UI first.
- CPU fallback is correct but can take from minutes to hours.

## Texture missing in Blender

- The default `rig` uses transfer and should keep the texture. If you passed
  `--no-transfer`, the output intentionally has **no** materials/textures.
- Verify with `skintokensrig inspect OUT.glb --json`: `materials` and `textures` must be
  greater than 0 for a textured result.
- Import with **File → Import → glTF 2.0 (.glb/.gltf)** and switch the viewport to
  Material Preview/Rendered.
- A `glTF_not_exported` empty node can be deleted; it does not affect the rig.
- The Draco warning (“Draco mesh compression is not available…”) is harmless.

## Wrong scale

Use transfer (default). It re-imports the original mesh and keeps its scale. Without
transfer the output uses the predicted asset space.

## Skin-only run fails

`--use-skeleton` requires an input that already contains an armature/skin. If the input
has no skeleton, run without `--use-skeleton`.

## `models verify` reports missing weights

The AppImage embeds all weights. If something is missing, reinstall:

```sh
./SkinTokensRig-x86_64.AppImage --uninstall
./SkinTokensRig-x86_64.AppImage --install
skintokensrig models verify --json
```

## Installer says "not enough disk space"

The installed copy needs ~27 GB. Free space or set `SKINTOKENS_DATA_DIR` to a larger
filesystem, then install there.

## Paths break with `/home` vs `/var/home`

On some immutable Fedora/Bazzite systems `/home` is a symlink to `/var/home`. The CLI
resolves paths canonically; if you script around it, pass absolute canonical paths.

## Timeouts

Use `--timeout SECONDS` for automation. Timeout exits with code 4. Budget more time for
large meshes or higher beam counts.

## `bpy_server failed to start` / porta 59876 em uso

- Cada rig escolhe uma **porta livre** (`SKINTOKENS_BPY_PORT`) e o `bpy_server`
  é encerrado junto do processo pai (`PR_SET_PDEATHSIG` + SIGTERM/SIGKILL),
  evitando órfãos.
- Se restarem processos antigos `bpy_server.py`, encerre-os (ou reinicie o
  container/instalação). O sintoma clássico é um servidor órfão preso na porta
  59876: o novo filho falha com `OSError: [Errno 98] Address already in use` e o
  pai espera até `bpy_server failed to start`.
- Para fixar uma porta (debug): `SKINTOKENS_BPY_PORT=60000 skintokensrig rig ...`.

## It is very slow

- You may be on the CPU fallback (check stderr for “CUDA OOM … switching to CPU”).
- Reduce `--num-beams` (10 → 1) and disable postprocess.
- Stop the Gradio server to free VRAM.

## Wrong GPU architecture

The default is `gfx1102` (RX 7600/7600 XT). If your card differs, set `GPU_ARCH` before
running (for example `GPU_ARCH=gfx1100`). `skintokensrig devices` shows the arch.

## Getting help

```sh
skintokensrig help
skintokensrig help input
skintokensrig help rig
skintokensrig help texture
skintokensrig help recipes
skintokensrig help agents
skintokensrig help research
```
