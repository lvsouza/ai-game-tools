# Command: `generate`

Generate one sound effect from a text prompt.

## Usage

```bash
mosssfx generate "PROMPT" [options]
mosssfx generate --prompt "PROMPT" [options]
```

- `PROMPT` must be **English** (best) or **Chinese**. Other languages produce
  noise.
- If `-o/--output` is omitted, the WAV is written to the **current directory**
  as `<slug>-<seed>.wav`.
- Output is a 48 kHz mono WAV, peak-normalized to about `-1 dBFS`.

## Options

See `13-parameters.md` for the full reference and presets. Summary:

```text
-o, --output FILE              output WAV
--seconds N                    duration (default 10, max 30)
--steps N                      diffusion steps (default 100)
--cfg-scale N                  guidance (default 4.0)
--sigma-shift N                flow-match shift (default 5.0)
--seed N                       -1 = random (default)
--negative-prompt TXT          e.g. "music, speech, hiss"
--max-inference-seconds N      latent window (default 30; keep 30)
--device cuda|cpu              default cuda
--dtype bfloat16|float16|float32
--json                         one JSON document on stdout
--dry-run                      print the plan, do not generate
--quiet, -q                    print only the output path
```

## JSON output (`--json`)

One JSON object on stdout; logs/warnings go to stderr.

| Field | Type | Meaning |
|---|---|---|
| `path` | string | Absolute path of the written WAV. |
| `sample_rate` | int | Always `48000`. |
| `seconds` | float | Requested output duration. |
| `compute_seconds` | int | Denoised latent window (normally `30`). |
| `elapsed` | float | Wall-clock generation time in seconds. |
| `seed` | int | Seed used (resolved from `-1`). |
| `device` | string | `cuda` or `cpu`. |
| `dtype` | string | e.g. `torch.bfloat16`. |
| `vram_peak_gb` | float or null | Peak VRAM in GB (`null` on CPU). |
| `peak_before_norm` | float | Peak before normalization. |
| `norm_gain_db` | float | Gain applied by normalization (dB). |

Example:

```json
{"path":"/work/hen_seed42.wav","sample_rate":48000,"seconds":10.0,"compute_seconds":30,"elapsed":74.6,"seed":42,"device":"cuda","dtype":"torch.bfloat16","vram_peak_gb":3.44,"peak_before_norm":0.9995,"norm_gain_db":-1.0}
```

## Exit codes

| Code | Meaning | Action |
|---|---|---|
| `0` | Success | Read the JSON, validate the file. |
| `2` | Usage error (bad args/prompt) | Fix arguments. |
| `3` | Not found (model/files) | Run `mosssfx models verify`. |
| `4` | Runtime error (NaN, OOM, etc.) | Retry with a new seed; reduce steps; close GPU apps. |
| `5` | GPU not accessible | Check `/dev/kfd`, `/dev/dri`, groups. |
| `6` | Install/disk error | Free space; reinstall. |

## Examples

```bash
# default output in the current directory
mosssfx generate "A chicken clucking and cackling loudly in a barnyard."

# explicit path + JSON
mosssfx generate "A dog barking loudly in a park." -o dog.wav --seconds 10 --json

# reproducible
mosssfx generate "Glass shattering on tile." -o glass.wav --seed 42 --json

# clean ambience
mosssfx generate "Quiet office room tone with distant typing." \
  -o office.wav --seconds 25 --negative-prompt "music, speech, hiss" --json

# plan only (no GPU)
mosssfx generate "Rain on a tin roof." --dry-run
```

## Behavior notes

- The DiT always denoises a 30 s window (`compute_seconds`); `--seconds` only
  crops the output. Keep `--max-inference-seconds 30`.
- The first generation may compile a Triton helper with the host `gcc`; it is
  cached in `~/.local/share/mosssfx/cache/triton`.
- Model load is ~15 s (cached weights); a 10 s / 100-step clip takes ~75 s on an
  RX 7600.
- `--seed -1` picks a random seed and reports it.
- `--json` is the recommended mode for agents; see `30-agents.md`.

## Common errors

| Symptom | Cause | Fix |
|---|---|---|
| Only hiss/noise | Prompt not in English/Chinese | Rewrite in English. |
| NaN/exit 4 | fp16 overflow or unlucky seed | Use bf16 (default); retry with another seed. |
| Exit 5 | GPU not accessible | Check devices and groups. |
| Very slow | CPU device or GPU contention | Use `--device cuda`; stop other GPU jobs. |
| Output clipped | Peak normalization at -1 dBFS is expected | This is normal. |
