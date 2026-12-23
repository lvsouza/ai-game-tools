# ardy - recipes

## CLI

```bash
# basic: text -> animation on your rig
aigametools animation ardy --target hero.glb --prompt "A person walks in a circle." -o walk.glb

# reproducible, longer clip
aigametools animation ardy --target hero.glb \
  --prompt "A person does a victory dance." --duration 8 --seed 7 -o dance.glb

# faster (fewer denoising steps), CPU-only text encoder is the default on 8 GB cards
aigametools animation ardy --target hero.glb \
  --prompt "A person jumps." --diffusion-steps 8 -o jump.glb

# pin a root path with a constraint file
aigametools animation ardy --target hero.glb \
  --prompt "A person sneaks forward." --constraints waypoints.json -o sneak.glb

# merge clips produced by the timeline editor
aigametools animation ardy --target hero.glb --timeline timeline.json -o sequence.glb

# force CPU for everything (no GPU)
aigametools animation ardy --target hero.glb --prompt "A person waves." --device cpu -o wave.glb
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
