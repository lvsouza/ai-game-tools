# Parameters — every flag

All commands accept `-h/--help`. With `--json` the result is one JSON document on
stdout; logs go to stderr. `--timeout SECONDS` is handled by the wrapper (exit 4
on timeout). `--quiet` reduces logs. `--dry-run` prints the resolved plan without
loading models.

## Text-to-music and editing (`generate`, `cover`, `repaint`, `lego`, `extract`, `complete`, `stems`)

| Flag | Default | Notes |
|---|---|---|
| `-p, --prompt TEXT` | — | Caption/description. Required for text2music (unless lyrics/example/sample-query), cover, repaint, lego, complete. |
| `--lyrics TEXT` | — | Lyrics with structure tags. |
| `--lyrics-file PATH` | — | Read lyrics from a file. |
| `--example NAME` | — | Bundled `examples/text2music/<name>.json` (text2music only). |
| `--instrumental` | off | Forces `[Instrumental]` (no vocals). |
| `--duration SECONDS` | 120 (text2music) | 10–600. Edits use the source length; ignored for cover/repaint/lego/extract/complete. |
| `--bpm N` | LM | 30–300. Metadata anchor. |
| `--keyscale TEXT` | LM | e.g. `C Major`, `Am`, `F# Minor`. |
| `--timesignature N` | LM | `2`, `3`, `4`, `6`. |
| `--vocal-language CODE` | LM | e.g. `en`, `pt`, `ja`. |
| `--format FMT` | wav | `wav`, `wav32`, `flac`, `mp3`, `opus`, `aac`. |
| `-o, --output PATH` | auto | File or directory. Default: `$DATA_DIR/outputs/...`. |
| `--count N` (`--batch`) | 1 | Tracks per run, **sequential**. |
| `--seed N` | -1 | `-1` = random. |
| `--steps N` | auto | turbo 8; base 32. Use 32–64 for base. |
| `--shift F` | auto | turbo 3.0; base 1.0. |
| `--guidance-scale F` | auto | turbo 1.0 (CFG baked in); base 7.0. |
| `--infer-method ode\|sde` | ode | Euler (fast/deterministic) or stochastic. |
| `--sampler-mode euler\|heun` | euler | First-order or predictor-corrector. |
| `--velocity-norm-threshold F` | 0 | Clamp velocity norms (0=off; try 2.0). |
| `--velocity-ema-factor F` | 0 | Velocity EMA smoothing (0=off; try 0.1). |
| `--cfg-interval-start F` | 0.0 | CFG start ratio (0–1). |
| `--cfg-interval-end F` | 1.0 | CFG end ratio (0–1). |
| `--use-adg` | off | Adaptive Dual Guidance (base model only). |
| `--timesteps LIST` | — | Comma-separated timesteps; overrides steps/shift. |
| `--model NAME` | auto | turbo for text2music/cover/repaint; base for lego/extract/complete/stems. |
| `--lm NAME` | `acestep-5Hz-lm-0.6B` | LM checkpoint. |
| `--no-lm` | off | DiT-only; faster drafts (no LM). |
| `--constrained-decoding` | off | FSM constrained decoding (off by default on CPU). |
| `--dcw` / `--no-dcw` | auto | Force DCW on/off (turbo default on). |
| `--src-audio FILE` | — | Source audio (cover/repaint/lego/extract/complete). |
| `--reference-audio FILE` | — | Style reference (text2music only). |
| `--start S` / `--end E` | — | Repaint range in seconds; `--end -1` = to the end. |
| `--chunk-mask-mode M` | auto | `auto` or `explicit`. |
| `--repaint-mode M` | balanced | `balanced`, `conservative`, `aggressive`. |
| `--repaint-strength F` | 0.5 | 0.0 (aggressive) – 1.0 (conservative). |
| `--cover-strength F` | 1.0 | 0–1; lower = more free interpretation (0.2 = style transfer). |
| `--instruction TEXT` | auto | Override the task instruction. |
| `--track-name T` | — | lego/extract track (e.g. `vocals`, `guitar`, `drums`). |
| `--tracks LIST` | — | complete/stems tracks (comma-separated). |
| `--sample-query TEXT` | — | Simple Mode: LM writes caption/lyrics/metas (text2music). |
| `--format-input` | off | LM enhances your caption/lyrics (text2music). |
| `--lora PATH` | — | Load a trained LoRA/LoKr adapter. |
| `--lora-scale F` | 1.0 | Adapter influence 0–1. |
| `--json` | off | One JSON document on stdout. |
| `--quiet` | off | Reduce logs. |
| `--dry-run` | off | Print the plan without loading models. |
| `--timeout S` | — | Wrapper timeout (exit 4). |

### Task requirements

| Task | Required | Model |
|---|---|---|
| text2music | prompt/lyrics/example/sample-query | turbo |
| cover | `--src-audio`, `--prompt` | turbo |
| repaint | `--src-audio`, `--prompt`, `--start`, `--end` | turbo |
| lego | `--src-audio`, `--prompt`, `--track-name` | base |
| extract | `--src-audio`, `--track-name` | base |
| complete | `--src-audio`, `--prompt`, `--tracks` | base |
| stems | `--src-audio` (optional `--tracks`) | base |

## Prompt-only formatting (`format-input`)

| Flag | Default | Notes |
|---|---|---|
| `--prompt`, `-p TEXT` | — | Caption/description to enhance (one of prompt/lyrics required). |
| `--lyrics TEXT` | — | Lyrics to format (one of prompt/lyrics required). |
| `--bpm N`, `--keyscale TEXT`, `--timesignature N`, `--language CODE`, `--duration S` | — | Optional metadata anchors passed to the LM. |
| `--lm NAME` | `acestep-5Hz-lm-0.6B` | LM checkpoint. |
| `--temperature F` | 0.85 | Sampling temperature. |
| `--json` | off | One JSON document with `caption`, `lyrics` and metadata. |

Runs ACE-Step's native `format_sample` without loading the DiT or generating
audio. Useful for previewing/optimizing prompts and lyrics before applying them.

## Analysis (`analyze`, `annotate`)

| Flag | Default | Notes |
|---|---|---|
| `--src-audio FILE` | — | One file to analyze. |
| `--audio-dir DIR` | — | Directory to annotate (recursive). |
| `--output PATH` | `<dir>/dataset.json` | Dataset JSON for annotate. |
| `--sidecars` / `--no-sidecars` | on | Write `.caption.txt`/`.lyrics.txt`/`.json` next to each audio. |
| `--instrumental` | off | Force `[Instrumental]`. |
| `--no-transcribe-lyrics` | — | Do not keep LM lyrics. |
| `--codes-only` | off | Output only audio semantic codes. |
| `--model`, `--lm` | turbo, 0.6B | Models used for encoding/understanding. |
| `--json`, `--quiet` | — | Output/log control. |

## Training (`train`)

`train` wraps the Side-Step `train.py`. Use `acestepmusic train <sub> --help` to see
every flag. Common flags:

| Flag | Notes |
|---|---|
| `--audio-dir DIR` | Audio for preprocessing (recursive). |
| `--dataset-json FILE` | Annotated dataset JSON (optional). |
| `--tensor-output DIR` | Output for preprocessed `.pt` tensors. |
| `--dataset-dir DIR` | Preprocessed tensors for training. |
| `--output-dir DIR` | Adapter output directory. |
| `--model-variant turbo\|base` | Model to train (turbo/base). |
| `--adapter-type lora\|lokr` | Adapter type. |
| `--epochs N`, `--lr F`, `--batch-size N` | Training controls. |
| `--rank N`, `--alpha N`, `--dropout F` | LoRA controls. |
| `--lokr-linear-dim N`, `--lokr-factor N`, … | LoKr controls. |
| `--device cpu` | Injected by the wrapper (CPU-only). |
| `--checkpoint-dir DIR` | Injected as the embedded models dir. |

## Models (`models`)

`models list|verify|path|download [--json]`. `models download --model NAME` (or
`models download NAME`) downloads an optional model into the data dir.

## JSON report (generate/edit)

```json
{
  "command": "generate",
  "task_type": "text2music",
  "output": "/abs/out.wav",
  "outputs": [{"path": "/abs/out.wav", "format": "wav", "sample_rate": 48000,
               "channels": 2, "duration_seconds": 120.0, "bytes": 23040000,
               "seed": 12345, "track": null}],
  "count": 1,
  "format": "wav",
  "model": "acestep-v15-turbo",
  "lm": "acestep-5Hz-lm-0.6B",
  "device": "cpu",
  "elapsed_seconds": 600.0,
  "caption": "...",
  "instrumental": true,
  "thinking": true,
  "source": null,
  "reference": null,
  "start": null,
  "end": null,
  "cover_strength": 1.0,
  "track": null,
  "tracks": [],
  "instruction": "...",
  "lora": null,
  "lora_scale": null
}
```
