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
- 8 GB VRAM is enough with the default `low-vram` profile: the denoiser runs on
  the GPU and the ~16 GB text encoder on the CPU. 32 GB of RAM is recommended
  for that split; `all-gpu` needs ~16 GB of VRAM.
- The LLM2Vec text encoder (Llama-3-8B based) is **gated**: a Hugging Face token
  with access to the Meta Llama 3 license is required at install time.

## Quick start

```bash
aigametools deps install ardy          # runtime + SOMA checkpoint + text encoder
aigametools animation ardy --target hero.glb --prompt "A person waves." -o hero_wave.glb
```

## Credits and licenses

- Code: https://github.com/nv-tlabs/ardy (Apache-2.0).
- Checkpoints: https://huggingface.co/collections/nvidia/ardy (NVIDIA Open Model
  Agreement - commercial use allowed, outputs not owned by NVIDIA).
- Text encoder: LLM2Vec on Meta Llama 3 8B (Llama 3 Community License).
