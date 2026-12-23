# ardy - generate options

| Field | Flag | Default | Notes |
|---|---|---|---|
| Target | (positional) | - | rigged model |
| Prompt | `--prompt` | - | required unless `--timeline` |
| Checkpoint | `--model` | `soma` | `soma`, `core`, `g1` (only installed ones resolve) |
| Duration | `--duration` | `5.0` | seconds, max ~10 s per window |
| Seed | `--seed` | random | reproducible results |
| Diffusion steps | `--diffusion-steps` | checkpoint schedule | fewer = faster |
| CFG weight | `--cfg-weight` | `2.0` | prompt adherence |
| Profile | `--profile` | `low-vram` | `low-vram` puts the text encoder on CPU |
| Device | `--device` | `auto` | denoiser device |
| Text encoder device | `--text-encoder-device` | `auto` | follows the profile |
| History frames | `--history-frames` | auto | context per autoregressive step |
| Constraints | `--constraints` | - | ARDY constraint list JSON |
| Timeline | `--timeline` | - | merges clips from the web editor |
| Retarget mode | `--mode` | `retarget` | `retarget`/`simple` |
| Bone mapping | `--map` | `auto` | `auto`/`names`/`position` |
| Root motion | `--root-motion` | on | `--no-root-motion` disables |
| Postprocess | `--no-postprocess` | off | skips foot-skating correction |

## Memory behavior

- `low-vram` (default): denoiser on the GPU, LLM2Vec text encoder on CPU. Fits
  8 GB cards; the CPU encoder is the slow part (~16 GB RAM in bf16).
- `all-gpu`: everything on the GPU; needs ~16 GB VRAM for the encoder.
- `--device cpu`: pure CPU; slow but works on machines without a GPU.
- One job at a time: the queue already serializes everything.

## Outputs

- `output.glb` - the retargeted, animated model (primary artifact);
- `motion.npz` - raw ARDY motion (positions, rotations, contacts, fps, text);
- `output.report.json` - bone mapping, merged clips and GLB summary.
