# ardy - overview

ARDY (NVIDIA, SIGGRAPH 2026) is an autoregressive diffusion model that turns a
**text prompt** (plus optional kinematic constraints: root waypoints, full-body
keyframes, hand/foot targets) into **humanoid motion**. In this project the
motion is retargeted onto your own **rigged model** and exported as a GLB with
baked animation clips, ready for a game engine.

## Pipeline in a job

1. **Generate** - `ardy_generate.py` loads a SOMA/Core/G1 checkpoint, encodes
   the prompt with the LLM2Vec text encoder, runs the denoiser, post-processes
   the motion and writes `motion.npz` (joint positions/rotations, hierarchy,
   rest pose, fps, text).
2. **Retarget** - `ardy_motion.py` runs in Blender: it rebuilds the ARDY
   armature from the NPZ, maps its bones onto the target rig (auto/name/
   position) and bakes the clips. With a timeline JSON it also merges
   already-generated clips at their offsets.
3. **Export** - the final `output.glb` plus an internal report.

## Requirements

- Linux x86_64. GPU optional: AMD ROCm (`gfx1102` native), NVIDIA CUDA or CPU.
- 8 GB VRAM works with the default `low-vram` profile and the NF4 text encoder
  (~5 GB): the denoiser and the encoder fit the GPU, or the encoder stays on CPU
  with `--offload`. 32 GB of RAM is recommended for the CPU paths.
- The default NF4 text encoder (`Aero-Ex/KIMODO-Meta3_llm2vec_NF4`) is public.
  Only the bf16 fallback (`--text-encoder llama`) needs a Hugging Face token with
  access to the Meta Llama 3 license.

## Quick start

```bash
aigametools deps install ardy          # runtime + SOMA checkpoint + NF4 text encoder
aigametools py script.py -o out/
```

```python
import aigametools
job = aigametools.animation.ardy(target="hero.glb", prompt="A person waves.")
aigametools.download(job, dest="hero_wave.glb")
```

## Credits and licenses

- Code: https://github.com/nv-tlabs/ardy (Apache-2.0).
- Low-VRAM text encoder and offload ideas: Aero-Ex fork
  (https://github.com/Aero-Ex/ardy), NF4 weights
  https://huggingface.co/Aero-Ex/KIMODO-Meta3_llm2vec_NF4, `bitsandbytes` (MIT).
- Checkpoints: https://huggingface.co/collections/nvidia/ardy (NVIDIA Open Model
  Agreement - commercial use allowed, outputs not owned by NVIDIA).
- Text encoder: LLM2Vec on Meta Llama 3 8B (Llama 3 Community License).
