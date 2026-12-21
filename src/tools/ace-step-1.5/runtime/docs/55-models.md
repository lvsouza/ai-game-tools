# Models

The AppImage embeds the models needed for generation and editing:

| Model | Role | Notes |
|---|---|---|
| `acestep-v15-turbo` | DiT for text2music, cover, repaint, reference | 8 steps, high quality, fast |
| `acestep-v15-base` | DiT for lego, extract, complete, stems | 32–64 steps, required for track-level edits |
| `acestep-5Hz-lm-0.6B` | planner LM | recommended on CPU |
| `acestep-5Hz-lm-1.7B` | larger planner LM | better structure, slower |
| `vae` | audio codec | decode/encode |
| `Qwen3-Embedding-0.6B` | text encoder | captions/lyrics |

## Task → model

| Task | Model |
|---|---|
| text2music | turbo |
| cover / repaint | turbo |
| reference audio | turbo |
| lego / extract / complete / stems | base |

The CLI selects the right model automatically. Override with `--model NAME` only
if you know what you are doing.

## Commands

```sh
acestepmusic models list [--json]
acestepmusic models verify [--json]     # ok=true when all embedded models are present
acestepmusic models path
acestepmusic models download --model acestep-v15-base   # optional extra models
acestepmusic models download --all
```

`models download` writes into `$ACESTEPMUSIC_DATA_DIR/models` (or the models dir).
The embedded models are already present; downloading is only for optional
variants (e.g. SFT/XL or extra LM sizes) and requires network.

## Choosing a model

- **turbo**: default; best speed/quality for full songs and cover/repaint.
- **base**: only needed for lego/extract/complete/stems. Slower (CFG, more steps).
- **LM 0.6B**: default; good quality on CPU.
- **LM 1.7B**: better planning; slower. Use `--lm acestep-5Hz-lm-1.7B`.
- **LM 4B**: not embedded; download it if you want maximum planning quality
  (`models download --model acestep-5Hz-lm-4B`); very slow on CPU.

## Disk

The install is ~18 GB (runtime + turbo + base + LM 0.6/1.7 + VAE + text encoder).
Optional downloads add more. Use `--uninstall` to reclaim the data dir.

## LoRA / LoKr adapters

Adapters trained with `acestepmusic train` are loaded with `--lora PATH`
(and `--lora-scale 0..1`). See `65-training.md`.
