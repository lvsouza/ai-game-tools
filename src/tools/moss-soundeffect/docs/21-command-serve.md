# Command: `serve` / `--serve`

Start the local Gradio web UI for interactive tests. The CLI remains the primary
interface.

## Usage

```bash
mosssfx --serve [--host 127.0.0.1] [--port 17862]
mosssfx serve   [--host 127.0.0.1] [--port 17862]
```

Defaults: host `127.0.0.1`, port `17862`. To expose on the LAN, use
`--host 0.0.0.0` (and consider firewall rules; there is no authentication).

## Healthcheck

```bash
curl -fsS http://127.0.0.1:17862/ >/dev/null && echo "UI up"
```

The server preloads the model at startup (~15 s). Wait for
`Running on local URL` in the logs before sending requests.

## What the UI provides

- Prompt (English/Chinese), presets, duration, steps, CFG, sigma shift, seed and
  negative prompt.
- Audio player, WAV download and status (time, seed, VRAM, normalization gain).
- Queue with concurrency 1 (one generation at a time).

Outputs are written to `~/.local/share/mosssfx/outputs`.

## Gradio API

The UI also exposes Gradio's API under `/gradio_api`. For automation, prefer the
CLI with `--json`: it has a stable contract, no server and no port conflicts.

## Concurrency and resources

- One generation at a time.
- Do **not** run `--serve` and `generate` simultaneously on an 8 GB card; both
  compete for VRAM.
- Stop with Ctrl-C.

## Security

- The default bind is `127.0.0.1` (localhost only).
- There is no authentication. If you bind `0.0.0.0`, anyone on the network can
  use the GPU.
- The server does not require network access to run the model; weights are
  local.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `address already in use` | Choose another `--port`. |
| UI not reachable | Check `--host`, firewall, and the logs. |
| Slow or OOM | Do not run CLI generations concurrently; close other GPU apps. |
