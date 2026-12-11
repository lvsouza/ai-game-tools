# Troubleshooting (CLI)

## Model or example not found (exit 3)

```sh
acestepmusic models verify --json
acestepmusic models path
./acestepmusic-x86_64.AppImage --install --force   # restore embedded models
```

Examples: `acestepmusic examples list`.

## Invalid audio (exit 4)

The CLI rejects NaN/Inf or near-silent output. Re-run; try `--no-lm`, a different
seed, or a shorter duration. For debugging only, `ACESTEPMUSIC_SKIP_HEALTH=1`
bypasses the check.

## Out of memory

- Use `--count 1` and a shorter `--duration`.
- Use `--no-lm` for drafts.
- Do not run `serve` and `generate`/edits together.
- Training and generation should not run at the same time.

## Generation is slow

CPU inference is slow: minutes per track. Use `--no-lm`, shorter durations and
`--steps 6–8` for drafts. Measure with a 20 s run first.

## Base-only tasks fail

`lego`, `extract`, `complete`, `stems` need `acestep-v15-base`. It is embedded;
check `models verify --json`. If missing, reinstall or
`models download --model acestep-v15-base`.

## LoRA won't load

- Check the path points to the adapter directory (e.g. `my_lora/final`).
- The adapter must match the model variant (turbo/base) used for training.
- Try `--lora-scale 1.0`; reduce if the output distorts.

## MP3/Opus export fails

The AppImage bundles a static ffmpeg (imageio-ffmpeg) on PATH. If export still
fails, use `--format wav` or `--format flac`.

## Analysis/annotate is slow or inaccurate

CPU analysis is slow. The LM lyrics/caption may be approximate; review and edit
the sidecars (`*.caption.txt`, `*.lyrics.txt`, `*.json`) before training.

## Training is extremely slow

CPU training is not practical for large runs. Use a supported GPU machine for
real training. The CLI commands work on CPU for small experiments.

## Disk space

Install ~18 GB; optional models add more. `--uninstall` removes the data dir.
Delete downloaded optional models with `rm -rf $ACESTEPMUSIC_DATA_DIR/models/<name>`.

## Exit codes

`0` ok · `2` usage · `3` not found · `4` runtime/OOM/invalid audio/timeout · `6`
install error.
