# Training — LoRA / LoKr, 100% CLI

You can fine-tune a style adapter on your own songs. The workflow is entirely
CLI: annotate → preprocess → train → use with `--lora`.

> **CPU warning:** training is extremely slow on CPU (hours to days depending on
> data/epochs). For real training, use a machine with a supported GPU and the same
> ACE-Step version. The commands below are functional on CPU, but intended for
> small experiments.

## 1. Prepare audio

Supported: `.wav`, `.mp3`, `.flac`, `.ogg`, `.opus`, `.m4a`.

The CLI preprocessor reads a combined **`dataset.json`** (recommended) or, without
annotations, uses the filename as caption and `[Instrumental]` lyrics. The
`annotate` command writes both the `dataset.json` and per-file sidecars
(`.caption.txt`, `.lyrics.txt`, `.json`); the sidecars are for review and for the
optional UI dataset builder — pass the `dataset.json` to `train preprocess`.

```json
{"samples": [
  {"filename": "song1.mp3", "audio_path": "/abs/song1.mp3",
   "caption": "...", "lyrics": "...", "bpm": 120, "keyscale": "C Major",
   "timesignature": "4", "language": "en", "is_instrumental": false}
]}
```

## 2. Auto-label (optional)

```sh
acestepmusic annotate --audio-dir ./songs --output ./songs/dataset.json --json
```

This writes the sidecars and `dataset.json`. Review the lyrics/caption, then edit
the text files if needed.

## 3. Preprocess (two-pass → tensors)

Recommended (uses the annotations):

```sh
acestepmusic train preprocess --dataset-json ./songs/dataset.json \
  --tensor-output ./tensors --model-variant turbo
```

Without annotations (filename caption + `[Instrumental]`):

```sh
acestepmusic train preprocess --audio-dir ./songs \
  --tensor-output ./tensors --model-variant turbo
```

`--model-variant turbo|base` selects the DiT used to encode the data. Match it to
the model you will train/use.

## 4. Train

**LoRA:**
```sh
acestepmusic train lora \
  --dataset-dir ./tensors \
  --output-dir ./my_lora \
  --model-variant turbo \
  --epochs 50 --lr 1e-4 --rank 64 --alpha 128 --batch-size 1
```

**LoKr:**
```sh
acestepmusic train lokr \
  --dataset-dir ./tensors \
  --output-dir ./my_lokr \
  --model-variant turbo \
  --epochs 200 --lr 0.03 --lokr-linear-dim 64 --lokr-factor -1
```

**Estimate (optional, gradient sensitivity):**
```sh
acestepmusic train estimate --dataset-dir ./tensors --model-variant turbo
```

Use `acestepmusic train <sub> --help` for every flag (the Side-Step parser is
passed through). `vanilla` is available for legacy behavior.

Outputs: the adapter directory (e.g. `./my_lora/final`), TensorBoard logs under
`<output-dir>/runs` (and `logs`). `sidestep.log` is written in the current
directory (where you run `acestepmusic train`).

## 5. Use the adapter

```sh
acestepmusic generate --prompt "in my style, warm analog mix" \
  --lora ./my_lora/final --lora-scale 0.8 --duration 120 --json

acestepmusic cover song.wav --prompt "my style cover" --lora ./my_lora/final --json
```

`--lora-scale 0..1` controls influence.

## LoRA vs LoKr

- **LoRA** (PEFT): classic, flexible, good default.
- **LoKr** (LyCORIS): often faster/compact; different decomposition controls.

Both train from the same preprocessed tensors.

## Notes

- Keep the dataset small while experimenting (e.g. 4–8 short clips).
- CPU training is impractical for large runs; the docs include this caveat so
  agents can choose an external GPU when needed.
- The external LoRA tutorial is linked in `80-external-docs.md`.
