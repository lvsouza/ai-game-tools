# ardy - troubleshooting

## "Model ... not found under CHECKPOINTS_DIR"

The selected checkpoint is not installed. Install the weights:

```bash
aigametools deps install ardy --parts models
```

Only the SOMA checkpoint is installed by default; Core and G1 need a manual
snapshot download.

## "requer HF_TOKEN" / 401 from Hugging Face

The LLM2Vec text encoder is gated behind the Meta Llama 3 license. Accept it on
Hugging Face and pass a token:

```bash
aigametools deps install ardy --parts models --token hf_...
```

## Out of memory on the GPU

- Keep `--profile low-vram` (default): the text encoder stays on the CPU.
- Lower `--duration` or `--diffusion-steps`.
- Close other GPU jobs (the queue serializes jobs, but other apps count too).
- On 8 GB AMD cards keep one job at a time.

## Out of memory on the CPU

The text encoder needs ~16 GB of RAM in bf16. Close other apps or use a machine
with 32 GB. `--device cpu` moves everything to RAM (more is needed).

## Slow generation

Expected on 8 GB cards and on CPU. The first job also pays model download
(already done at install) and compilation. Reduce `--diffusion-steps` and
`--duration` for iteration, then regenerate the final clip with more steps.

## "target has no armature"

The input must be rigged. Run `rig create` (automatic) or `rig manual` first.

## "could not map ARDY bones to the target rig"

Try `--map position`, or provide pairs manually:
`--bone-map Hips=bone_0,Spine=bone_1,Head=bone_5`.

## Retargeting looks twisted

- Use `--mode retarget` (rest-pose compensation).
- Make sure the target's rest pose is a T/A-pose.
- Disable root motion (`--no-root-motion`) if the character slides.

## ROCm notes

Runtimes are built for the native gfx arch (default `gfx1102`). Do not set
`HSA_OVERRIDE_GFX_VERSION` unless the kernel driver does not support the card.
