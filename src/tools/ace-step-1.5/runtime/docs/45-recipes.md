# Recipes

Copy/paste starting points. Add `--json` for agent use.

## Full song (vocals)
```sh
acestepmusic generate --prompt "emotional pop ballad, piano and strings, breathy female vocal, powerful chorus" \
  --lyrics "[Verse 1]\n...\n[Chorus - anthemic]\n..." --bpm 72 --duration 180 -o ballad.wav --json
```

## Instrumental loop
```sh
acestepmusic generate --prompt "warm lo-fi hip hop, vinyl crackle, mellow Rhodes, instrumental, no vocals" \
  --instrumental --bpm 82 --duration 30 -o loop.wav --json
```

## Cinematic trailer
```sh
acestepmusic generate --prompt "epic cinematic trailer, hybrid orchestra, massive drums, rising tension, no vocals" \
  --instrumental --bpm 100 --duration 90 -o trailer.wav --json
```

## Two variations
```sh
acestepmusic generate --prompt "melancholic indie folk, acoustic guitar, soft harmonies" \
  --bpm 90 --duration 120 --count 2 --json
```

## Reproducible take
```sh
acestepmusic generate --prompt "synthwave, retro analog synths, 80s drums" \
  --seed 42 --duration 150 -o synthwave.wav --json
```

## Simple Mode
```sh
acestepmusic generate --sample-query "a soft Bengali love song for a quiet evening" --json
```

## Format my caption/lyrics
```sh
acestepmusic generate --prompt "rock ballad" --lyrics "..." --format-input --duration 150 --json
```

## Cover / remix
```sh
acestepmusic cover song.wav --prompt "orchestral cinematic version" --cover-strength 0.7 -o cover.wav --json
acestepmusic cover song.wav --prompt "acoustic folk" --lyrics "new words here" --cover-strength 0.8 --json
```

## Repaint a section
```sh
acestepmusic repaint song.wav --start 30 --end 45 --prompt "guitar solo" --json
acestepmusic repaint song.wav --start 60 --end -1 --prompt "soft outro" --json
```

## Style reference
```sh
acestepmusic generate --reference-audio ref.wav --prompt "same warm analog vibe, new song" --duration 120 --json
```

## Add a guitar track
```sh
acestepmusic lego backing.wav --track guitar --prompt "bluesy lead guitar" --json
```

## Isolate vocals / all stems
```sh
acestepmusic extract mix.wav --track vocals -o vocals.wav --json
acestepmusic stems mix.wav --tracks vocals,drums,bass --json
```

## Accompaniment for vocals
```sh
acestepmusic complete vocal.wav --tracks drums,bass,guitar,keyboard --prompt "warm pop" --json
```

## Analyze audio
```sh
acestepmusic analyze song.wav --json
acestepmusic analyze song.wav --codes-only --json
```

## Annotate a dataset (for training)
```sh
acestepmusic annotate --audio-dir ./songs --output ./songs/dataset.json --json
```

## Train a LoRA (CPU is slow)
```sh
acestepmusic annotate --audio-dir ./songs --output ./songs/dataset.json --json
acestepmusic train preprocess --dataset-json ./songs/dataset.json --tensor-output ./tensors --model-variant turbo
acestepmusic train lora --dataset-dir ./tensors --output-dir ./my_lora --model-variant turbo --epochs 50 --rank 64
acestepmusic generate --prompt "in my style" --lora ./my_lora/final --json
```
