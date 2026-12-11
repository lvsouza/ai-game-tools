# Agent contract

This is the document an AI agent should follow when driving `mosssfx`. It is
designed for unattended, reliable generation.

## 0. TL;DR

```bash
mosssfx docs                                   # full manual (Markdown)
mosssfx info --json                            # environment
mosssfx devices                                # GPU/HIP
mosssfx models verify --json                   # weights present?
mosssfx generate "PROMPT" -o out.wav --json    # generate
```

Rules:

- Prompt in **English** (best) or **Chinese**. Never Portuguese.
- Always `--json`; parse stdout as one JSON object.
- One GPU job at a time. Never run `--serve` and `generate` together.
- Validate the WAV (48 kHz mono, finite, peak ~0.891).
- Exit `0` = success; `2/3/4/5/6` = actionable failures.

## 1. Discovery

```bash
mosssfx info --json        # version, paths, torch/hip, gpu
mosssfx devices            # JSON list of devices
mosssfx models verify --json
mosssfx schema             # machine contract
```

Record `info --json` alongside outputs. It contains the CLI version, upstream
commit and GPU, which are needed to reproduce results.

## 2. Building the call

Required: `prompt` (English/Chinese). Recommended defaults:

```text
--seconds 10 --steps 100 --cfg-scale 4.0 --sigma-shift 5.0
--max-inference-seconds 30 --seed -1
```

- Use `-o` to control the output path; otherwise the file goes to the current
  directory as `<slug>-<seed>.wav`.
- Use `--negative-prompt "music, speech, hiss"` only when unwanted content
  appears.
- Use `--dry-run` to validate arguments without loading the model.

Always quote the prompt as a single argument:

```bash
mosssfx generate "A dog barking loudly in a park." -o dog.wav --json
```

Do not interpolate untrusted text into a shell string without quoting.

## 3. Output contract

`--json` prints exactly one JSON object on stdout. Logs/warnings go to stderr.
Do not parse stderr for results.

| Field | Type | Use |
|---|---|---|
| `path` | string | File to read/validate. |
| `sample_rate` | int | Must be `48000`. |
| `seconds` | float | Requested duration. |
| `compute_seconds` | int | Latent window (normally `30`). |
| `elapsed` | float | Generation time. |
| `seed` | int | Reproducibility. |
| `device` | string | `cuda` or `cpu`. |
| `dtype` | string | e.g. `torch.bfloat16`. |
| `vram_peak_gb` | float/null | Peak VRAM. |
| `peak_before_norm` | float | Pre-normalization peak. |
| `norm_gain_db` | float | Normalization gain. |

## 4. Exit codes and actions

| Code | Meaning | Agent action |
|---|---|---|
| `0` | Success | Validate output. |
| `2` | Usage error | Fix arguments (missing prompt, bad range). Do not retry unchanged. |
| `3` | Not found | Run `models verify`; reinstall if missing. |
| `4` | Runtime error | Retry with a new seed; reduce steps; close other GPU jobs. |
| `5` | GPU not accessible | Check `/dev/kfd`, `/dev/dri`, groups; stop. |
| `6` | Install/disk | Free disk; reinstall. |

## 5. Validation checklist

After a successful call:

1. `path` exists and is non-empty.
2. `sample_rate == 48000`.
3. Audio is mono and finite; `peak_before_norm` is finite.
4. Duration matches `seconds` (within rounding).
5. Optionally run `ffprobe`:
   ```bash
   ffprobe -v error -show_entries format=duration:stream=codec_name,sample_rate,channels \
     -of default=noprint_wrappers=1 out.wav
   ```
6. If the content is clearly noise, check the prompt language first, then retry
   with a different seed and a negative prompt.

## 6. Retries

- **NaN / exit 4**: retry with `seed+1` (or a fresh random seed), up to 3 times.
  Do not retry the same seed.
- **Exit 5**: do not retry blindly; verify GPU access.
- **Exit 6**: do not retry; free space or reinstall.
- **Bad content but valid file**: try another seed, tighten the prompt, add a
  negative prompt. Do not loop forever; cap attempts.

Suggested policy: max 3 attempts per prompt, then report failure with the last
error.

## 7. Concurrency and resources

- **One GPU job at a time.** The model uses ~3.4 GB VRAM and ~7 GB RAM while
  loaded; a second job can OOM or thrash.
- Never run `--serve` and `generate` together.
- For batches, run sequentially. There is no parallel batch command by design.
- Expected timings on an RX 7600 (8 GB):
  - model load: ~15 s (cached);
  - 10 s clip, 100 steps: ~75 s;
  - first run may compile a Triton helper with the host `gcc` (cached in
    `~/.local/share/mosssfx/cache/triton`).

Use an external timeout around each call (e.g. `timeout 600 mosssfx ...`) or set
`MOSSSFX_TIMEOUT` (seconds) for `generate`.

## 8. Determinism and reproducibility

- Same model version + prompt + seed + parameters → reproducible on the same
  stack.
- `--seed -1` picks a random seed; the JSON reports the resolved seed.
- Record: `info --json`, prompt, seed, seconds, steps, cfg, sigma, negative
  prompt, and the output path.
- Seeds are not guaranteed to match across different model/runtime versions.

## 9. File management

- Use explicit `-o` paths for automation; create parent directories yourself.
- Avoid overwriting files: include a seed or index in the filename.
- Default filenames are `<slug>-<seed>.wav` in the current directory.
- The model outputs mono WAV. Create stereo in a DAW/`ffmpeg` if needed.

## 10. Security

- Treat prompts as data; quote them as a single shell argument.
- The runtime is offline; do not send prompts or audio to external services.
- `--serve` has no authentication; keep the default `127.0.0.1` bind.

## 11. Quality heuristics

- Prompt language: English/Chinese only.
- One primary event per clip.
- Concrete material + space + distance.
- Keep `--max-inference-seconds 30`.
- Use 100 steps for final; 40–60 for drafts.
- Use `--cfg-scale 4.0`; raise only if the prompt is ignored.
- Use `--negative-prompt "music, speech, hiss"` for clean ambience.
- Generate 3–5 seeds and choose the best.
- For layered scenes, generate separate stems and mix outside the model.

## 12. Minimal agent loop (pseudocode)

```python
info = run_json(["mosssfx", "info", "--json"])
assert run_json(["mosssfx", "models", "verify", "--json"])["ok"]

prompt = "A chicken clucking and cackling loudly in a barnyard."
for attempt in range(3):
    seed = -1 if attempt == 0 else random_seed()
    res = run_json([
        "mosssfx", "generate", prompt,
        "-o", f"out/hen-{attempt}.wav",
        "--seconds", "10", "--steps", "100",
        "--seed", str(seed), "--json",
    ])
    if validate_wav(res["path"]):
        break
else:
    raise RuntimeError("generation failed")
```

See `31-agent-examples.md` for full examples.
