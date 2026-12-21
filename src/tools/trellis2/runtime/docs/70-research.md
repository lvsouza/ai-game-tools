# Researching further (no links embedded)

This topic explains **what to look for and how to search**, without embedding URLs.
Use your browser/search engine.

## Where to look (by name)

- **Official TRELLIS.2 GitHub repository** (Microsoft): the README, `example.py`,
  `app.py`, and the `trellis2/` package. The pipeline definition and defaults live there.
- **TRELLIS.2-4B model card** on Hugging Face: intended use, limitations, license, file
  list, and the pipeline description.
- **The TRELLIS.2 paper** (arXiv identifier 2512.14692): architecture (O-Voxel, sparse
  latents, DiTs, VAEs), training data and reported resolutions.
- **The project page** for qualitative examples and comparisons.
- **The fork used by this AppImage**: `4lbi3/trellis2-consumer` on GitHub. Its README
  documents the staged mode, memory optimizations, weight streaming, `--opt` options,
  patches and measured behavior on consumer GPUs. Its `docs/` folder (for example
  `MODEL_REGISTRY.md`) documents model specs, memory rules and licenses.
- **GitHub issues** in the official repository. Search for ROCm, `gfx1102`, gated
  DINOv3, boundary holes, texture quality. Useful issue numbers to search for: 74
  (non-CUDA backends), 169 (ROCm surface holes), 147 (DINOv3/transformers wrapper).
- **The Hugging Face Space demo** of TRELLIS.2: useful to compare your outputs against
  the reference.
- **DINOv3 license** (the image encoder) if you redistribute weights; this project
  downloads them from Meta's official repository instead.

## Search queries that work

- `TRELLIS.2 image to 3D`
- `TRELLIS.2-4B Hugging Face model card`
- `TRELLIS.2 arxiv 2512.14692`
- `4lbi3 trellis2-consumer staged`
- `TRELLIS.2 ROCm gfx1102`
- `TRELLIS.2 boundary holes ROCm`
- `single image to 3D input image best practices`
- `background removal for 3D asset generation`
- `sparse voxel 3D generation texture baking`

## What to read first

1. **Model card** — intended use, limitations, license. It tells you what the model is
   and is not meant for.
2. **Paper** — the stage list and why resolution/cascade matters. It explains the
   failure modes you will see (thin structures, transparency, occlusion).
3. **Fork README/docs** — the exact CLI semantics of this AppImage: staged mode,
   `--opt` names, memory behavior, supported resolutions, known quirks.
4. **Issues** — concrete ROCm bugs and workarounds (for example tiling, attention,
   boundary defects). Issues often include minimal reproductions.

## How to evaluate changes

- Compare with the **same seed** and input; change one option at a time.
- Use `trellis2model artifacts --job DIR --json` to find comparable artifacts.
- Use `trellis2model preview` for quick visual checks and `inspect` for geometry stats.
- Keep the `--json` report / `meta.json` next to each result.

## Pitfalls

- Avoid unofficial weight conversions or mismatched checkpoints: they can silently
  change quality.
- Respect model licenses (DINOv3 has its own license and is downloaded by the user
  from Meta's official repository; it is not redistributed). RMBG-2.0 is
  non-commercial and is not offered by this project - use the bundled BiRefNet (MIT).
- Do not judge quality from one seed; sample a few.
- Do not compare runs across different pipelines, resolutions or texture sizes.
