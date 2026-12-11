# Concepts and limits

## What the model is

MOSS-SoundEffect v2.0 is a text-to-audio model for **sound effects and
ambience**:

- **DiT backbone** (1.3B parameters) trained with the **Flow Matching**
  objective.
- **DAC VAE** audio decoder (48 kHz mono).
- **Qwen3-1.7B** text encoder.
- Bilingual prompts: **English** (best) and **Chinese**.

It supersedes the v1 discrete-token model. It is not a speech/TTS model and not a
music model.

## What it can generate

- Natural environments: rain, wind, fire, water, forests, oceans, snow.
- Urban scenes: traffic, crowds, construction, doors, elevators, sirens.
- Animals and creatures: chickens, dogs, cats, horses, birds, insects.
- Human actions and foley: footsteps, typing, cooking, pouring, tools.
- Impacts and transitions: glass, metal, wood, whooshes, UI clicks.
- Short musical/percussive clips: drums, cymbals, risers, sparkles.

## What it cannot do well

- **Speech/dialogue** (use a TTS model).
- **Music** (full arrangements, melodies, songs).
- **Languages other than English/Chinese.** Portuguese, Spanish, French, etc.
  are not understood and usually produce noise.
- **Stereo.** Output is mono by design.
- **Exact sound design.** It generates plausible sounds, not sample-accurate
  copies of a specific recording.

## Output and duration

- WAV, **48 kHz, mono**, 16-bit PCM.
- Duration: `0.1` to `30` seconds (`--seconds`).
- The DiT always denoises a **30 s latent window** (`--max-inference-seconds 30`)
  and the output is cropped to `--seconds`. Keep 30 for quality; lowering it
  deviates from the training setup and can hurt quality.
- Because the compute window is fixed, a 3 s clip costs about the same as a 30 s
  clip at the same `--steps`.

## Language

- **English**: recommended, best prompt adherence.
- **Chinese**: supported.
- **Other languages**: not supported; expect noise/hiss.

## Runtime and memory

The AppImage runs the model with these ROCm-specific choices:

- DiT weights in **bfloat16**.
- Qwen3 text encoder in bfloat16.
- **DAC VAE on the CPU in float32** (the GPU decoder is unstable on ROCm and
  produces artifacts/NaN).
- **CPU offload**: only the component in use is on the GPU.
- **AOTriton** attention (`TORCH_ROCM_AOTRITON_ENABLE_EXPERIMENTAL=1`).
- `torch.compile` disabled (`TORCHDYNAMO_DISABLE=1`).

Measured on an RX 7600 (8 GB):

| Metric | Value |
|---|---|
| Peak VRAM | ~3.4 GB |
| Host RAM while loaded | ~7 GB |
| Model load (cached weights) | ~15 s |
| 10 s clip, 100 steps | ~75 s |
| Output peak | normalized to `-1 dBFS` (about `0.891`) |

The first generation may compile a small Triton helper with the host `gcc`; the
result is cached in `~/.local/share/mosssfx/cache/triton`.

## Determinism

With the same model version, prompt, seed and parameters, the output is
reproducible on the same stack. `--seed -1` (default) picks a random seed and
reports it in the JSON result. Seeds are not guaranteed to be identical across
different model versions or runtimes.

## Licensing

The model and code are permissive (Apache-2.0/MIT). Generated audio can be used
commercially under those licenses. See `50-licenses.md`.
