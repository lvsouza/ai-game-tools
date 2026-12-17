# acestepmusic — CLI manual (CPU-only)

`acestepmusic` generates and edits music locally with **ACE-Step 1.5**. This
build is **CPU-only** and **self-contained**: Python, PyTorch (CPU), the ACE-Step
source and the model weights (turbo + base + LM + VAE + text encoder) are embedded
in the AppImage. No GPU, ROCm or CUDA is required.

The tool is designed for **terminal/agent use**: stable commands, JSON output,
deterministic exit codes, no interactive prompts. `serve` exists for optional
manual UI testing and is not part of the normal workflow.

## Install

```sh
chmod +x acestepmusic-x86_64.AppImage
./acestepmusic-x86_64.AppImage --install          # ~18 GB: runtime + weights
acestepmusic info --json
acestepmusic models verify --json
```

After `--install`, the command runs from `~/.local/share/acestepmusic` and the
AppImage is no longer needed. `--install --force` reinstalls; `--uninstall`
removes the command, the PATH entry and the data dir.

## Quick start

```sh
# text -> music
acestepmusic generate --prompt "warm lo-fi hip hop, vinyl crackle, mellow piano" \
  --instrumental --duration 60 -o lofi.wav --json

# full song with lyrics
acestepmusic generate --prompt "emotional pop ballad, piano and strings" \
  --lyrics "[Verse 1]\nWalking down the empty street\n..." --duration 150 --json

# edit an existing track
acestepmusic cover song.wav --prompt "orchestral cinematic version" --cover-strength 0.7 --json
acestepmusic repaint song.wav --start 30 --end 45 --prompt "guitar solo" --json

# enhance prompt/lyrics with the native LM only (no audio generated)
acestepmusic format-input --prompt "melancholic piano ballad" --json

# analyze audio (caption, BPM, key, language, lyrics)
acestepmusic analyze song.wav --json

# two variations, sequentially (memory-safe)
acestepmusic generate --prompt "cinematic trailer music" --duration 90 --count 2 --json
```

## Command index

| Command | Purpose |
|---|---|
| `generate` | text/lyrics → music (text2music) |
| `format-input` | enhance caption/lyrics with the native LM only (no audio) |
| `cover` / `remix` | keep structure, change style/lyrics/timbre |
| `repaint` / `edit` | regenerate a 3–90 s region |
| `lego` | add one track (guitar, drums, …) — base model |
| `extract` / `stem` | isolate one track — base model |
| `complete` | add accompaniment to a track — base model |
| `stems` | extract all 12 tracks sequentially — base model |
| `analyze` | audio → caption, lyrics, BPM, key, language, genre |
| `annotate` | auto-label a directory for training (sidecars + dataset.json) |
| `train` | `preprocess` / `lora` / `lokr` / `vanilla` / `estimate` |
| `models` | `list` / `verify` / `path` / `download` |
| `info`, `devices`, `examples`, `schema`, `help` | discovery |
| `--install`, `--uninstall`, `--version` | installer / removal |
| `serve` | optional local UI/API for manual testing (not required) |

## Devices and performance

- There is **no device selection**: everything runs on the CPU.
- CPU generation is slower than GPU. A 60 s track can take a few minutes; a
  2-minute track can take ~10–20 minutes depending on the CPU and settings.
- `--count N` and `stems` run **sequentially**, each in its own process, so peak
  memory equals a single track.
- Use `--no-lm` for faster drafts (skips the 5Hz LM), and shorter `--duration`
  while iterating.

## Memory safety

Every track runs in a child process; the supervisor never loads torch. Workers
run `gc`, `torch.cuda.empty_cache` and `malloc_trim` at the end, and the CLI sets
`MALLOC_ARENA_MAX=2`. Do not run `serve` and `generate` at the same time.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | success |
| `2` | invalid usage |
| `3` | file/model/example not found |
| `4` | runtime error / OOM / invalid audio / timeout |
| `6` | install/uninstall failure |

## Environment

| Variable | Default |
|---|---|
| `ACESTEPMUSIC_DATA_DIR` | `~/.local/share/acestepmusic` |
| `ACESTEPMUSIC_MODELS_DIR` | `$DATA_DIR/models` |
| `ACESTEPMUSIC_BIN_DIR` | `~/.local/bin` |
| `ACESTEP_CONSTRAINED_DECODING` | `false` |
| `ACESTEPMUSIC_SKIP_HEALTH` | unset (set `1` to bypass audio validation) |

## Documentation map

| Topic | File |
|---|---|
| captions | `10-caption.md` |
| lyrics | `15-lyrics.md` |
| metadata | `20-metadata.md` |
| all parameters | `25-parameters.md` |
| music types | `30-music-types.md` |
| durations/performance | `35-durations-performance.md` |
| editing/remix | `40-editing.md` |
| recipes | `45-recipes.md` |
| agents/JSON | `50-agents.md` |
| models | `55-models.md` |
| analysis | `60-analysis.md` |
| training | `65-training.md` |
| troubleshooting | `70-troubleshooting.md` |
| external docs | `80-external-docs.md` |

Read a topic with `acestepmusic help <topic>`; read everything with
`acestepmusic help all`; machine index with `acestepmusic help --json`.

## Optional UI

`acestepmusic serve` starts a local Gradio UI/API for manual testing. It is not
needed for the CLI workflows in this manual.
