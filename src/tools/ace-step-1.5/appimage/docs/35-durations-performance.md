# Durations and performance (CPU-only)

## Duration

- Supported: **10–600 s** per generation.
- Default: **120 s** for text2music.
- Short drafts (20–40 s) are ideal for iterating.
- Full songs: 120–240 s. Long pieces: up to 600 s (the model may repeat or lose
  structure on very long generations).
- Edits (cover/repaint/lego/extract/complete) use the source length; `--duration`
  is ignored.

## CPU timing (rough)

Timing depends heavily on the CPU, `--steps`, LM on/off and duration. On a modern
desktop CPU (e.g. i7-14700) expect **minutes per track**:

| Setting | Rough time |
|---|---|
| 10–20 s, `--no-lm` | ~1–3 min |
| 10–20 s, LM on | ~3–6 min |
| 60 s, LM on | ~8–20 min |
| 120 s, LM on | ~15–30 min |
| `stems` (12 tracks) | hours |

Use `--no-lm` for drafts; enable the LM for the final take. Measure on your
machine with a short run first.

## Faster drafts

```sh
acestepmusic generate --prompt "..." --duration 20 --no-lm --json
acestepmusic generate --prompt "..." --duration 20 --steps 6 --json
```

## Quality vs speed

- Steps default to auto: **turbo 8**, **base 32**. More steps rarely help turbo;
  the base model uses 32–64.
- Shift defaults to auto: **turbo 3.0**, **base 1.0**. Guidance defaults to
  **turbo 1.0**, **base 7.0**.
- DCW is on by default for turbo; `--no-dcw` disables it (usually not needed).
- `--seed` fixes reproducibility; omit for variations.

## `--count` and memory

`--count N` generates N tracks **sequentially**, one child process per track.
Peak memory is the same as one track; only time scales. Output names get `_1`,
`_2`, … when N > 1.

```sh
acestepmusic generate --prompt "cinematic orchestral" --duration 60 --count 3 --json
```

## Long tracks

- Generate up to 600 s directly if your CPU/time allows.
- For very long pieces, generate a base track and use `repaint` to extend or fix
  sections (3–90 s per repaint).
- Keep one track at a time; do not run `serve` and `generate` together.

## Reproducibility

Same model + settings + seed reproduce the same result on the same stack. Store
the JSON report and the seed for each take.

## Memory safety

Workers release RAM/VRAM at the end (`gc`, `empty_cache`, `malloc_trim`), and the
CLI sets `MALLOC_ARENA_MAX=2`. If the machine is under pressure, close other apps
and use shorter durations or `--no-lm`.
