# Parameters and presets

All flags belong to `mosssfx generate`.

| Flag | Type | Default | Range | Notes |
|---|---|---|---|---|
| `-o, --output` | path | `./<slug>-<seed>.wav` | — | Output WAV. If omitted, written to the current directory. |
| `--seconds` | float | `10.0` | `0.1`–`30` | Output duration (cropped from the 30 s window). |
| `--steps` | int | `100` | `10`–`150` | Diffusion steps. More is slower and usually cleaner. |
| `--cfg-scale` | float | `4.0` | `1.0`–`8.0` | Prompt adherence. Higher is more literal, sometimes harsher. |
| `--sigma-shift` | float | `5.0` | `0.0`–`10.0` | Flow-match schedule shift. Leave at 5 unless experimenting. |
| `--seed` | int | `-1` | any int | `-1` = random. Fix for reproducibility. |
| `--negative-prompt` | string | empty | — | What to discourage, e.g. `music, speech, hiss`. |
| `--max-inference-seconds` | int | `30` | `1`–`30` | Denoised latent window. Keep 30 for quality. |
| `--device` | enum | `cuda` | `cuda`, `cpu` | `cuda` uses the GPU (ROCm on AMD, CUDA on NVIDIA). `cpu` is a slow fallback. |
| `--dtype` | enum | `bfloat16` | `bfloat16`, `float16`, `float32` | Use bf16 (ROCm/CUDA); fp16 can overflow (NaN). |
| `--json` | flag | off | — | Print one JSON document on stdout. |
| `--dry-run` | flag | off | — | Print the plan without loading the model. |
| `--quiet, -q` | flag | off | — | Print only the output path. |

## Presets

| Preset | seconds | steps | cfg | sigma | negative | Use |
|---|---|---|---|---|---|---|
| Draft | 10 | 40–60 | 4.0 | 5.0 | empty | Fast iteration on wording. |
| Balanced | 10 | 100 | 4.0 | 5.0 | empty | Default; good quality. |
| High adherence | 10 | 100 | 5.0–6.0 | 5.0 | empty | Prompt is being ignored; may sound harsher. |
| Natural | 10 | 100 | 3.0–3.5 | 5.0 | empty | Softer, less literal results. |
| Final | 10–30 | 120–150 | 4.0 | 5.0 | as needed | Best quality, slower. |
| Impact | 1–3 | 100 | 4.0 | 5.0 | empty | Short one-shots. |
| Ambience | 20–30 | 100 | 4.0 | 5.0 | `music, speech` | Background beds. |

## Detailed notes

### `--seconds`

Output duration. The model denoises a fixed 30 s latent window and crops the
result. A 3 s clip costs about the same as a 30 s clip at the same `--steps`.
Choose a duration that fits the event:

- 1–3 s: impacts, clicks, one-shots.
- 3–8 s: foley, short actions, animals.
- 10–30 s: ambience, weather, rooms.

### `--steps`

Number of flow-matching solver steps. 100 is the recommended default. 40–60 is
useful while iterating. 120–150 can improve fine detail at the cost of time.
Very low values (< 30) usually sound rough.

### `--cfg-scale`

Classifier-free guidance. 4.0 is the default. Raise to 5–6 if the model ignores
the prompt; lower to 3–3.5 for a more natural, less forced result. Too high can
sound harsh or clipped.

### `--sigma-shift`

Shifts the noise schedule. The default 5.0 matches the model. Change only for
deliberate experimentation; extreme values can degrade quality.

### `--seed`

- `-1` (default): random; the chosen seed is returned in the JSON.
- Fixed integer: reproducible on the same model/runtime.
- To explore, try several seeds with the same prompt and parameters.

### `--negative-prompt`

Short list of things to avoid. Common values:

- `music, speech, hiss` for clean SFX/ambience.
- `music` to avoid musical tones.
- `speech, voices` to avoid vocal artifacts.

Do not negate the main subject.

### `--max-inference-seconds`

Denoised latent window. Keep `30`. Lowering it deviates from training and can
reduce quality. It does not make short clips much faster in a meaningful way
compared with the default.

### `--device`

- `cuda`: ROCm GPU (the AppImage embeds ROCm; `torch.cuda` is the ROCm API).
- `cpu`: slow fallback; needs ~9 GB RAM and can take many minutes per clip.

### `--dtype`

- `bfloat16`: recommended on ROCm.
- `float16`: can overflow and produce NaN/silence on ROCm; avoid.
- `float32`: stable but slower and uses more VRAM; only if you have headroom.

### `--json`

Prints one JSON document on stdout. Logs and warnings go to stderr. Use this for
automation. See `20-command-generate.md` for the fields.

### `--dry-run`

Prints the planned parameters and output path without importing the model or
touching the GPU. Useful to validate an agent's arguments.

### `--quiet`

Prints only the output path on stdout. Useful in shell pipelines. For structured
output, prefer `--json`.

## Environment variables

| Variable | Default | Effect |
|---|---|---|
| `MOSSSFX_DATA_DIR` | `~/.local/share/mosssfx` | Install/data directory. |
| `MOSSSFX_MODELS_DIR` | `$DATA_DIR/models` | Weights directory. |
| `MOSSSFX_BIN_DIR` | `~/.local/bin` | Where the command symlink is created. |
| `GPU_ARCH` | `gfx1102` | ROCm target architecture. |
| `MOSSSFX_TIMEOUT` | unset | If set, `generate` aborts after N seconds. |
| `MAX_INFERENCE_SECONDS` | `30` | Default latent window. |
| `NORMALIZE_DBFS` | `-1.0` | Peak normalization target. |

## Time and resource estimates (RX 7600, 8 GB)

| Workload | Time |
|---|---|
| Model load (cached) | ~15 s |
| 10 s clip, 100 steps | ~75 s |
| 30 s clip, 100 steps | ~75–90 s |
| 10 s clip, 50 steps | ~40–50 s |
| Peak VRAM | ~3.4 GB |
| Host RAM while loaded | ~7 GB |
