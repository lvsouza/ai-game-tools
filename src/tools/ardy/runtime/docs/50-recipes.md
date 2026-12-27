# ardy - recipes

## Python

```python
import aigametools

# basic: text -> animation on your rig
job = aigametools.animation.ardy(
    target="hero.glb", prompt="A person walks in a circle."
)
aigametools.download(job, dest="walk.glb")

# reproducible, longer clip
job = aigametools.animation.ardy(
    target="hero.glb",
    prompt="A person does a victory dance.",
    duration=8,
    seed=7,
)
aigametools.download(job, dest="dance.glb")

# faster (fewer denoising steps), CPU-only text encoder is the default on 8 GB cards
job = aigametools.animation.ardy(
    target="hero.glb",
    prompt="A person jumps.",
    diffusion_steps=8,
)
aigametools.download(job, dest="jump.glb")

# pin a root path with a constraint file
job = aigametools.animation.ardy(
    target="hero.glb",
    prompt="A person sneaks forward.",
    constraints="waypoints.json",
)
aigametools.download(job, dest="sneak.glb")

# merge clips produced by the timeline editor
job = aigametools.animation.ardy(
    target="hero.glb",
    timeline="timeline.json",
)
aigametools.download(job, dest="sequence.glb")

# force CPU for everything (no GPU)
job = aigametools.animation.ardy(
    target="hero.glb",
    prompt="A person waves.",
    device="cpu",
)
aigametools.download(job, dest="wave.glb")
```

## Web

1. Open the **Animation** type and pick **ARDY motion**.
2. Upload a rigged model (or drag one from the Assets panel).
3. Write a prompt and press **Generate**.
4. The result opens in the viewport with its clip; the timeline workspace lets
   you add prompt segments, root waypoints, pose keyframes and arrange clips.
5. **Export timeline** submits the merged timeline as another ARDY job.

## Retargeting tips

- If auto mapping picks the wrong bones, open the report and use
  `--bone-map` or switch to `--map position`.
- Feet sliding: keep post-processing enabled (default) and root motion on.
- Rigs with extra twist bones usually map fine with `position`; leaf helper
  bones are ignored.
