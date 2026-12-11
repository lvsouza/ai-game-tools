# Choosing the input image

TRELLIS.2 is an **image-to-3D** model: one image in, one asset out. There is no
multi-view fusion and no text prompt. The quality of the input dominates the result,
more than any sampling parameter. Treat the image like a clean product shot of the
single object you want in 3D.

## Format

- **PNG is best** (lossless, optional alpha). RGBA is accepted and the alpha channel
  helps background removal.
- **High-quality JPEG** is acceptable if it is not recompressed repeatedly.
- **WebP** is accepted. **GIF/screenshots** with UI, text or compression artifacts are
  poor choices.
- Keep **sRGB** color; avoid HDR/tone-mapped images that look washed out.

## Resolution and aspect

- Use at least **1024 px on the short side** (1024×1024 or larger). 1536–2048 px is
  better for fine detail. The model downsamples internally, but a sharper source
  preserves more structure.
- **Square or portrait** framing works best. Very wide panoramas crop the subject.
- Do not upscale a blurry image: it adds fake detail the model will reproduce as noise.

## Framing

- **One subject only**, centered, fully visible, occupying roughly **70–90 %** of the
  frame, with a small margin.
- Do not crop ears, legs, handles, tails or thin parts; the model cannot invent what is
  outside the frame.
- Avoid extreme perspective/fisheye. A **three-quarter front** or a clear **side** view
  usually gives the most informative silhouette. Top/back views are usually worse.
- If the object has a distinctive side (e.g. a vehicle or animal), use that view.

## Background

- A **simple, clean background** is best (white/neutral or transparent alpha).
- BiRefNet removes the backdrop automatically; busy backgrounds, cast shadows or
  multiple objects confuse it.
- If the source already has an alpha channel, keep it.
- For transparent/thin things (foliage, cloth, glass, hair) use `--alpha-mask` so
  transparent texels become cut-outs instead of black planes.

## Lighting and quality

- Prefer **even, diffuse lighting**. Harsh specular highlights and deep shadows bake
  into the texture and geometry.
- Avoid motion blur, low light, heavy denoise, filters, AI upscaling artifacts,
  watermarks, text and logos.
- Keep some surface detail (wood grain, fabric weave, markings); it is what the texture
  branch reproduces.

## Good vs bad examples (described)

- Good: a single shoe on white, 3/4 front, sharp, 1500 px, soft light.
- Good: a cow photographed from the side, clean pasture background, animal fully in
  frame.
- Bad: two objects touching, cluttered desk, heavy shadow under the subject.
- Bad: a tiny subject in a large scene, 400 px, motion-blurred, JPEG-blocked.
- Bad: a transparent glass with a busy background and no alpha.

## Practical preprocessing

- Crop to the object with a modest margin; keep the native resolution.
- Fix EXIF rotation before saving; save as PNG.
- If the object is small in frame, crop rather than upscale.
- If the background is complex, pre-remove it (or just let BiRefNet try; when the mask
  is wrong, use `--rembg-dtype fp32`, which is slower but more accurate).

## Why not multiple views?

TRELLIS.2-4B as shipped is single-image. Sending another view is a separate run with
another seed; the outputs are not combined. Choose the single most informative view
instead.
