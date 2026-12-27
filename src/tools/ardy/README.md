# ARDY - text-to-motion animation

Integration of [ARDY](https://research.nvidia.com/labs/sil/projects/ardy/)
(NVIDIA, SIGGRAPH 2026): an autoregressive diffusion model that generates
humanoid motion from text and kinematic constraints. The motion is retargeted
onto a rigged model with Blender and exported as an animated GLB.

> This tool is installed and executed by the aigametools container
> (`aigametools deps install ardy`). `runtime/` keeps the scripts, schema and
> docs used by the container recipes.

## What it does

- Input: a **rigged** model (`.glb/.gltf/.fbx`) plus a **prompt** (and optional
  constraints or a timeline).
- Generation: SOMA (default), Core or G1 checkpoint; LLM2Vec text encoder.
- Retarget: ARDY skeleton -> your rig (auto/name/position/manual mapping).
- Output: `output.glb` with the animation baked, game-engine ready.

## Requirements

- Linux x86_64. GPU optional: AMD ROCm (`gfx1102`), NVIDIA CUDA or CPU.
- 8 GB VRAM works with the default `low-vram` profile and the NF4 text encoder
  (~5 GB): denoiser and encoder fit the GPU, or use `--offload` to keep the
  encoder on CPU (32 GB RAM recommended for the CPU paths).
- The default NF4 encoder is public; only the bf16 fallback needs a Hugging Face
  token with access to the gated Llama 3 license.

## Use

```bash
aigametools deps install ardy
```

```python
import aigametools
job = aigametools.animation.ardy(target="hero.glb", prompt="A person waves.")
aigametools.download(job, dest="wave.glb")
```

See `runtime/docs/` for options, constraints, timeline format and
troubleshooting.

## Credits and licenses

- Code: [nv-tlabs/ardy](https://github.com/nv-tlabs/ardy) - Apache-2.0.
- Checkpoints: [nvidia/ardy collection](https://huggingface.co/collections/nvidia/ardy) -
  NVIDIA Open Model Agreement (commercial use allowed; NVIDIA does not claim
  ownership of outputs).
- Text encoder: LLM2Vec on Meta Llama 3 8B - Llama 3 Community License.
