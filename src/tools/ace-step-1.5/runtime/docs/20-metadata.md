# Metadata — BPM, key, time signature, language, duration

Most of the time you do not need to set metadata: the LM infers it from the
caption and lyrics (`thinking` / `use_cot_metas`). Set it when you have a clear
requirement or need to match other material.

| Parameter | Range | Notes |
|---|---|---|
| `--bpm` | 30–300 | Slow 60–80, mid 90–120, fast 130–180. Common values are stable; extremes are less reliable. |
| `--keyscale` | e.g. `C Major`, `Am`, `F# Minor` | Common keys are stable; rare keys may be shifted. |
| `--timesignature` | `2`, `3`, `4`, `6` (2/4, 3/4, 4/4, 6/8) | `4/4` is most reliable; `3/4` waltz, `6/8` swing feel. |
| `--vocal-language` | ISO code, e.g. `en`, `pt`, `ja` | LM usually detects it from the lyrics. |
| `--duration` | 10–600 s | Target length; the result may vary slightly. |

> In this CLI the metadata flags are available on `generate` (text2music). For
> edits, the source audio provides the timing; `--duration` is ignored for
> cover/repaint/lego/extract/complete.

## Guidance vs precise commands

The model treats metadata as an **anchor**, not a metronome: `--bpm 120` may
produce 118 or 122. That is normal.

## When to set it manually

| Scenario | Suggestion |
|---|---|
| Daily generation | Let the LM infer (omit the flags) |
| Clear tempo requirement | Set `--bpm` |
| Waltz / swing | Set `--timesignature 3` or `6` |
| Match other material | Set `--bpm` and `--duration` |
| Specific key color | Set `--keyscale` |

## Avoid conflicts

If the caption says "slow ballad" but you set `--bpm 160`, the model gets
confused. Keep caption, lyrics and metadata consistent.

## Examples

```sh
acestepmusic generate --prompt "slow emotional piano ballad" --bpm 72 \
  --keyscale "C Major" --timesignature 4 --duration 120 --json

acestepmusic generate --prompt "fast drum and bass, energetic" --bpm 174 \
  --timesignature 4 --duration 90 --instrumental --json
```
