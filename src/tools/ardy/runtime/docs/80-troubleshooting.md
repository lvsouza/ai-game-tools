# ardy - troubleshooting

## "Model ... not found under CHECKPOINTS_DIR"

The selected checkpoint is not installed. Install the weights:

```bash
aigametools deps install ardy --parts models
```

Only the SOMA checkpoint is installed by default; Core and G1 need a manual
snapshot download.

## "requer HF_TOKEN" / 401 from Hugging Face

Only the bf16 fallback (`--text-encoder llama`) is gated behind the Meta Llama 3
license. The default NF4 encoder is public. If you really need the bf16 path,
accept the license on Hugging Face and pass a token:

```bash
aigametools deps install ardy --parts models --token hf_...
```

## Out of memory on the GPU

- Keep `--profile low-vram` (default) and the NF4 text encoder (`--text-encoder auto`).
- Add `--offload` to keep the text encoder in system RAM.
- Lower `--duration` or `--diffusion-steps`.
- `--auto-cpu-fallback` (default) retries on CPU after an OOM, but that is slow.
- Close other GPU jobs (the queue serializes jobs, but other apps count too).
- On 8 GB AMD cards keep one job at a time.

## Out of memory on the CPU

The bf16 text encoder needs ~16 GB of RAM; the NF4 one needs ~5 GB. Prefer NF4,
close other apps or use a machine with 32 GB. `--device cpu` moves everything to
RAM (more is needed).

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
