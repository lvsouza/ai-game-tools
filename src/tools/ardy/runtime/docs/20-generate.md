# ardy - generate options

| Field | Flag | Default | Notes |
|---|---|---|---|
| Target | (positional) | - | rigged model |
| Prompt | `--prompt` | - | required unless `--timeline` |
| Checkpoint | `--model` | `soma` | `soma`, `core`, `g1` (only installed ones resolve) |
| Duration | `--duration` | `5.0` | default duration in seconds; capped by max prompt duration |
| Max prompt duration | `--max-prompt-seconds` | `10.0` | seconds per prompt segment (up to 60); longer prompts are generated autoregressively |
| Seed | `--seed` | random | reproducible results |
| Diffusion steps | `--diffusion-steps` | checkpoint schedule | fewer = faster |
| CFG weight | `--cfg-weight` | `2.0` | prompt adherence |
| Profile | `--profile` | `low-vram` | `low-vram` keeps the bf16 encoder on CPU |
| Device | `--device` | `auto` | denoiser device |
| Text encoder device | `--text-encoder-device` | `auto` | follows the encoder/profile |
| Text encoder | `--text-encoder` | `auto` | `auto`/`nf4`/`llama` (NF4 ~5 GB, bf16 ~16 GB) |
| Offload | `--offload` | off | forces the text encoder to the CPU |
| CPU fallback | `--auto-cpu-fallback` | on | retries on CPU after a GPU OOM |
| History frames | `--history-frames` | auto | context per autoregressive step |
| Constraints | `--constraints` | - | ARDY constraint list JSON |
| Timeline | `--timeline` | - | merges clips from the web editor (v2 exports named actions) |
| Batch | `--batch` | - | manifest JSON: generates several named clips in one job (legacy editor drafts) |
| Variation | `--variation` | - | editor variation manifest: one animation with multiple sequential prompts, or an export-only variation (`kind: export`) |
| Retarget mode | `--mode` | `retarget` | `retarget`/`simple` |
| Bone mapping | `--map` | `auto` | `auto`/`names`/`position` |
| Root motion | `--root-motion` | on | `--no-root-motion` disables |
| Loop | `--loop` | off | trims one gait cycle and keeps the root in place |
| In place | `--in-place` | off | removes horizontal root translation while keeping height and rotations |
| Align to ground | `--align-ground` | off | Y-up, origin at (0,0,0), lowest mesh point on y=0 |
| Postprocess | `--no-postprocess` | off | skips foot-skating correction |

## Memory behavior

- The text encoder is the memory hog: `nf4` (default, from the Aero-Ex low-VRAM
  work) is ~5 GB; the bf16 LLM2Vec is ~16 GB.
- With NF4 the encoder goes to the GPU when one is available (fits next to the
  192M-parameter denoiser on 8 GB cards); `--offload` forces it to the CPU.
- Without NF4 (`llama`) the encoder stays on the CPU in the `low-vram` profile.
- `--device cpu`: everything on the CPU - slow but works without a GPU.
- On a GPU OOM the wrapper first moves the encoder to the CPU and retries; with
  `--auto-cpu-fallback` (default) it can rerun the whole generation on CPU.
- One job at a time: the queue already serializes everything.

## Outputs

- `output.glb` - the retargeted, animated model (primary artifact);
- `motion.npz` - raw ARDY motion (positions, rotations, contacts, fps, text);
- `output.report.json` - bone mapping, merged clips and GLB summary.
