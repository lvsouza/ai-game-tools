# Research hints

Use these names and identifiers to search for more information. No network is needed to
use the tool; these are references only.

## This model

- **Paper:** “SkinTokens: A Learned Compact Representation for Unified Autoregressive
  Rigging” (Zhang, Pu, Guo, Cao, Hu), arXiv **2602.04805**.
- **Project page:** zjp-shadow.github.io/works/SkinTokens.
- **Weights / model card:** Hugging Face **VAST-AI/SkinTokens**.
- **Code:** GitHub **VAST-AI-Research/SkinTokens** (commit `273b691` is embedded).
- **Hosted demo:** Hugging Face Space **VAST-AI/SkinTokens**.

## Concepts to read about

- **TokenRig** — the unified autoregressive rig model used here.
- **UniRig** (VAST-AI-Research/UniRig, SIGGRAPH'25) — the predecessor.
- **FSQ** (Finite Scalar Quantization) — discretizes skinning weights into “SkinTokens”.
- **Qwen3-0.6B** — the transformer backbone (config embedded).
- **Michelangelo / 3DShape2VecSet** — 3D shape encoding.
- **GRPO** — RL refinement used to train the shipped checkpoint.

## Practical reading order

1. Project page teaser and comparisons (skeleton and skin quality).
2. Paper sections: SkinTokens representation, unified sequence, GRPO rewards.
3. Model card for checkpoint details and license.
4. UniRig for background on the two-stage predecessor.

## Licenses

- SkinTokens code: MIT.
- Checkpoints: see the Hugging Face model card.
- Qwen3: see the Qwen model license.
