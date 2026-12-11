# Troubleshooting

## Output is only hiss/noise

1. **Check the prompt language.** The model understands English and Chinese
   only. Portuguese/Spanish/French/etc. produce noise. Rewrite in English.
2. Keep `--max-inference-seconds 30` (the training window).
3. Make the prompt concrete: source + action + material + space.
4. Try `--negative-prompt "music, speech, hiss"`.
5. Try a different seed.

## `GPU not accessible` / exit 5

The runtime needs `/dev/kfd` and `/dev/dri` (amdgpu driver):

```bash
ls -l /dev/kfd /dev/dri/renderD128
groups | tr ' ' '\n' | grep -E 'render|video'
```

If the devices belong to the `render` group, run as a user in that group.

## `torch.cuda.is_available()` is false / no devices

```bash
mosssfx devices
```

- Confirm the AppImage is running on the target machine (not a VM without GPU
  passthrough).
- Confirm the amdgpu kernel driver is loaded.
- The embedded runtime targets `gfx1102`. If you see a kernel error, try:
  ```bash
  HSA_OVERRIDE_GFX_VERSION=11.0.0 mosssfx devices
  ```

## `no kernel image is available` / `shared object initialization failed`

Set the override for the current shell:

```bash
HSA_OVERRIDE_GFX_VERSION=11.0.0 mosssfx generate "..." --json
```

The device-gfx1102 wheels normally do not need this.

## OOM / crash on an 8 GB card

- Do not run `--serve` and `generate` together.
- Close other GPU applications.
- Keep bf16 (do not use `--dtype float16`).
- Reduce `--steps` or `--seconds`; keep `--max-inference-seconds 30`.
- Use `--device cpu` only as a last resort (very slow).

## NaN / silence / exit 4

- Use `--dtype bfloat16` (default). `float16` can overflow on ROCm.
- Retry with a different seed.
- If it persists, reduce `--steps` or regenerate with a simpler prompt.

## Very slow

- Ensure `--device cuda` (not `cpu`).
- Stop other GPU jobs.
- The first generation may compile a Triton helper (one-time).
- 10 s / 100 steps is about 75 s on an RX 7600; 30 s output is similar because
  the model always denoises a 30 s window.

## First run compiles `hip_utils.c`

Triton may compile a small helper with the host `gcc` on first use. The result is
cached in `~/.local/share/mosssfx/cache/triton`. If compilation fails, install a
C compiler and system headers (e.g. `gcc`, `glibc-devel`) on the host.

## AppImage does not start (FUSE)

If `libfuse2` is missing:

```bash
./MossSFX-x86_64.AppImage --appimage-extract-and-run --install
```

Or install `fuse2`/`libfuse2` for your distribution.

## `address already in use` (serve)

Another process is using the port. Choose another:

```bash
mosssfx --serve --port 17863
```

## `mosssfx: command not found`

The install creates `~/.local/bin/mosssfx` and adds it to your shell rc. Open a
new shell or:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

## Weights missing / `models verify` fails

```bash
mosssfx models verify --json
./MossSFX-x86_64.AppImage --install --force
```

Check free disk space (~19 GB for the install).

## Not enough disk space

The install copies ~11 GB of weights plus the runtime (~19 GB total). Free space
or use `MOSSSFX_DATA_DIR` on another filesystem:

```bash
MOSSSFX_DATA_DIR=/mnt/fast/mosssfx ./MossSFX-x86_64.AppImage --install
```

## Commercial use

See `50-licenses.md`. The model and code are permissive (Apache-2.0/MIT); the
generated audio can be used commercially under those licenses. This is not legal
advice.
