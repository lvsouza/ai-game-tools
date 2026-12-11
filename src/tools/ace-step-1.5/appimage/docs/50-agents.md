# For AI agents

`acestepmusic` is built for terminal automation: no interactive prompts, clean
JSON on demand, deterministic exit codes, idempotent install. It is CPU-only;
there is no device selection.

## Contract

- **stdout** carries the result. With `--json`, exactly one JSON document.
- **stderr** carries logs/progress, always.
- No command asks for confirmation.
- `--dry-run` prints the resolved plan without loading models.
- `--timeout SECONDS` aborts a run (exit 4).
- `--quiet` reduces logs.
- **Exit codes**: `0` ok, `2` usage, `3` not found, `4` runtime/OOM/invalid
  audio/timeout, `6` install error.
- One track at a time. `--count N` and `stems` run sequentially; peak memory is
  one track.

## Discovery

```sh
acestepmusic info --json
acestepmusic devices
acestepmusic models verify --json
acestepmusic examples list --json
acestepmusic schema                # full JSON schema
acestepmusic schema generate       # one command
acestepmusic help --json           # topic index
acestepmusic help <topic>          # detailed manual
acestepmusic help all              # everything
```

## Recommended flow

1. `acestepmusic models verify --json` — stop if `ok` is false.
2. `acestepmusic analyze song.wav --json` — optional; get caption/BPM/key.
3. `acestepmusic generate ... --json` (or `cover`/`repaint`/…).
4. Parse `output`/`outputs`; each item has `path`, `duration_seconds`,
   `sample_rate`, `channels`, `bytes`, `seed`, `track`.
5. For variations, use `--count N` or change `--seed`.

## JSON examples

`generate --json`:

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
  "thinking": true
}
```

`analyze --json`:

```json
{"command": "analyze", "device": "cpu", "filename": "song.wav",
 "caption": "...", "genre": "...", "lyrics": "...", "bpm": 120,
 "keyscale": "C Major", "timesignature": "4", "language": "en",
 "duration": 180, "is_instrumental": false, "audio_codes": "..."}
```

`annotate --json`:

```json
{"command": "annotate", "audio_dir": "/abs/songs",
 "dataset": "/abs/songs/dataset.json", "count": 10, "sidecars": true,
 "elapsed_seconds": 300.0, "samples": [{"filename": "song1.mp3", "caption": "...",
 "bpm": 120, "keyscale": "C Major", "language": "en"}]}
```

## File naming

- Default outputs: `$DATA_DIR/outputs/`.
- Edits: `<source-stem>_cover`, `<source-stem>_repaint_<start>-<end>`,
  `<source-stem>_lego_<track>`, `<source-stem>_<track>`, `<source-stem>_complete`.
- `--count > 1` adds `_1`, `_2`, ….

## Error handling

- Exit 4 with a message on stderr for invalid audio/OOM/runtime.
- Exit 3 for missing files/models/examples.
- On failure, re-run with a shorter `--duration`, `--no-lm`, or a different seed.
- `ACESTEPMUSIC_SKIP_HEALTH=1` bypasses audio validation (debug only).

## Concurrency

Serialize calls. Do not run `serve` and `generate`/edits simultaneously. Training
and generation should not run at the same time on a CPU-only machine.
