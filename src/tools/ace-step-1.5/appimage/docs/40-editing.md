# Editing music — cover, repaint, reference, lego, extract, complete, stems

ACE-Step can edit existing audio. The embedded **turbo** model handles
cover/repaint/reference; the embedded **base** model handles the advanced
track-level tasks.

| Mode | What it does | Model | Command |
|---|---|---|---|
| Cover / remix | keep melody/structure, change style, lyrics or timbre | turbo | `acestepmusic cover` |
| Repaint / edit | regenerate a 3–90 s region | turbo | `acestepmusic repaint` |
| Reference | control timbre/mix/performance globally | turbo | `generate --reference-audio` |
| Lego | add one track to existing audio | base | `acestepmusic lego` |
| Extract / stem | isolate one track from a mix | base | `acestepmusic extract` |
| Complete | add accompaniment to a track | base | `acestepmusic complete` |
| Stems | extract all 12 tracks sequentially | base | `acestepmusic stems` |
| Vocal2BGM | accompaniment for vocals | base | `acestepmusic complete --src-audio vocals.wav --tracks drums,bass,guitar,...` |

## Cover / remix

Keeps the source melody/rhythm/chords and changes style, lyrics, emotion or
timbre. `--cover-strength` controls adherence (1.0 = strict, 0.2 = loose style
transfer).

```sh
acestepmusic cover pop.wav --prompt "orchestral cinematic arrangement, lush strings" \
  --cover-strength 0.7 -o pop_orchestral.wav --json

acestepmusic cover song.wav --prompt "acoustic folk version" \
  --lyrics "[Verse 1]\nNew words for the same melody\n..." --cover-strength 0.8 --json
```

Tips:
- Change **style** via the caption; change **words** via `--lyrics`.
- Lower strength for a bigger transformation; higher to preserve the original.
- Use `--seed` to reproduce a take; vary it for remixes.

## Repaint / edit

Regenerates a region while keeping the context. Range 3–90 s. `--end -1` goes to
the end.

```sh
acestepmusic repaint song.wav --start 30 --end 45 --prompt "expressive guitar solo" --json
acestepmusic repaint song.wav --start 60 --end -1 --prompt "soft outro, fade out" --json
```

Options:
- `--repaint-mode balanced|conservative|aggressive`
- `--repaint-strength 0..1` (balanced mode)
- `--chunk-mask-mode auto|explicit` (`explicit` uses the exact start/end mask)

Tips:
- Use `analyze song.wav` first to find BPM/key and plan the edit.
- Repaint can **extend** a track: select the last seconds and ask for a
  continuation/outro; repeat to build long pieces.
- Keep the region musical (start/end on section boundaries when possible).

## Reference audio (style transfer)

`--reference-audio` controls global acoustic features (timbre, mix, performance)
without copying the melody. It is a text2music option.

```sh
acestepmusic generate --reference-audio reference.wav \
  --prompt "same vibe, new song, warm analog mix" --duration 120 --json
```

The engine normalizes to stereo 48 kHz and uses ~30 s of the reference (front,
middle, back). It is global, not structural.

## Lego (add a track)

Adds one instrument track in context with the source. Base model.

Tracks: `woodwinds`, `brass`, `fx`, `synth`, `strings`, `percussion`, `keyboard`,
`guitar`, `bass`, `drums`, `backing_vocals`, `vocals`.

```sh
acestepmusic lego backing.wav --track guitar --prompt "bluesy lead guitar" --json
acestepmusic lego vocals.wav --track drums --prompt "tight pop drums" --json
```

## Extract / stems (isolate tracks)

Isolates a track from a mix. Base model. `stems` runs all 12 tracks sequentially
(slow; hours on CPU).

```sh
acestepmusic extract mix.wav --track vocals -o vocals.wav --json
acestepmusic stems mix.wav --tracks vocals,drums,bass --json
```

## Complete (add accompaniment)

Adds one or more tracks to a source (e.g. a cappella → full band).

```sh
acestepmusic complete vocals.wav --tracks drums,bass,guitar,keyboard \
  --prompt "warm pop arrangement" --json
```

## Vocal2BGM

Use `complete` with a vocal source and the accompaniment tracks:

```sh
acestepmusic complete vocal.wav --tracks drums,bass,guitar,keyboard,strings \
  --prompt "cinematic pop accompaniment" --json
```

## Using trained adapters

Load a LoRA/LoKr adapter with `--lora PATH` and control its influence with
`--lora-scale`:

```sh
acestepmusic generate --prompt "..." --lora ~/.local/share/acestepmusic/train/my_lora/final --lora-scale 0.8 --json
acestepmusic cover song.wav --prompt "..." --lora ./my_lora --json
```

See `65-training.md` for training.

## General tips

- Analyze first: `acestepmusic analyze song.wav --json` gives BPM/key/language.
- One job at a time; do not run `serve` and an edit together.
- Use `--dry-run` to see the resolved task/model/output before a long run.
- The JSON report includes `task_type`, `source`, `start`, `end`,
  `cover_strength`, `track`, `lora`.
