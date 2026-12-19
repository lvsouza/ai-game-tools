# Web UI (`serve` / `--server`)

`trellis2model serve` (or `trellis2model --server`) starts the Gradio interface from
the installed copy. It uses the same engine and weights as the CLI.

```sh
trellis2model serve                          # 127.0.0.1:7860
trellis2model serve --host 0.0.0.0 --port 7860
trellis2model --server --port 8080
trellis2model serve --host 0.0.0.0 --auth user:pass
```

## Tabs

- **Generate** — upload an image, choose pipeline/seed/steps/texture size/faces,
  advanced export options, get a GLB and a summary. The 3D viewer renders in the
  browser.
- **Staged** — background → shape → texture in separate phases, each saved. Use it to
  keep a shape and try several textures, or to texture an external mesh. Equivalent to
  the `shape`/`texture` CLI stages.
- **History** — every GLB produced under the data directory, with download links.
- **Models** — weight inventory and download status. In the AppImage the TRELLIS/BiRefNet
  weights are embedded; DINOv3 is downloaded on first generation (HF token), so this is
  mostly informational.

## Behaviour

- One generation runs at a time; additional requests wait in a queue.
- Browse with any modern browser; the server does not render previews server-side.
- Outputs are written under `~/.local/share/trellis2model/outputs` (`app/` and
  `staged/`).
- Stop with Ctrl-C.
- Do **not** run `serve` and a separate `generate` at the same time on an 8 GB card:
  both compete for VRAM. Use one at a time.

## Gradio REST

The UI also exposes Gradio's own API under `/gradio_api` (upload + `/generate`). For
automation, prefer the `trellis2model` CLI with `--json`: it has stable exit codes,
clean stdout and no server.

## Headless previews

For previews without a browser use:

```sh
trellis2model preview model.glb -o model.png --cpu
trellis2model preview --job myjob --stage texture -o previews.png
```
