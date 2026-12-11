# Analysis — understand audio (`analyze`) and auto-label (`annotate`)

The LM can listen to audio (via semantic codes) and describe it. This is useful
before editing, for choosing metadata, and for preparing training data.

## `analyze` — one file

```sh
acestepmusic analyze song.wav --json
```

JSON fields:

```json
{"command": "analyze", "device": "cpu", "filename": "song.wav",
 "caption": "warm lo-fi hip hop with mellow Rhodes and soft drums",
 "genre": "lo-fi hip hop", "lyrics": "...", "bpm": 82,
 "keyscale": "C Major", "timesignature": "4", "language": "en",
 "duration": 180, "is_instrumental": false, "audio_codes": "..."}
```

Options:
- `--codes-only` — output only the semantic codes.
- `--instrumental` — force `[Instrumental]`.
- `--model`/`--lm` — models used (default turbo + 0.6B).
- `--json`/`--quiet`.

Use it to:
- get BPM/key/language before a cover/repaint;
- write a caption/lyrics starting point;
- verify a reference or a generated track.

## `annotate` — a directory (training data)

```sh
acestepmusic annotate --audio-dir ./songs --output ./songs/dataset.json --json
```

For each audio it writes sidecars next to the file:

```
song1.mp3
song1.caption.txt
song1.lyrics.txt
song1.json          # caption, bpm, keyscale, timesignature, language
```

and a combined `dataset.json` (`{"samples": [...]}`) that `train preprocess
--dataset-json` reads. Pass the `dataset.json` to preprocessing; the sidecars are
for review (and for the optional UI dataset builder).

Options:
- `--no-sidecars` — only write the dataset JSON.
- `--instrumental` — mark everything instrumental.
- `--no-transcribe-lyrics` — do not keep LM lyrics (use `[Instrumental]`).
- `--model`/`--lm`.

## Caveats

- The LM's lyrics transcription may contain errors; review `.lyrics.txt` before
  training.
- Analysis is CPU-heavy: one file may take minutes.
- Run analysis one file at a time; `annotate` processes sequentially.
- The generated `.json`/sidecars are ordinary text files — edit them freely.
