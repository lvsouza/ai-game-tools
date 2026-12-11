# Third-party notices

The `mosssfx` AppImage bundles the MOSS-SoundEffect v2.0 runtime and weights, plus
third-party software. This file summarizes the licenses; the full texts are in
`LICENSES/`.

## Model and code
- **MOSS-SoundEffect-v2.0** (weights) — Apache-2.0
  <https://huggingface.co/OpenMOSS-Team/MOSS-SoundEffect-v2.0>
- **MOSS-TTS** (runtime code) — Apache-2.0
  <https://github.com/OpenMOSS/MOSS-TTS>
- **Qwen3-1.7B-Base** (text encoder weights) — Apache-2.0
  <https://huggingface.co/Qwen/Qwen3-1.7B-Base>
- **DAC VAE / descript-audio-codec / descript-audiotools** — MIT
  <https://github.com/descriptinc/descript-audio-codec>
  <https://github.com/descriptinc/audiotools>

## Runtime and libraries
- **PyTorch** — BSD-style (see `LICENSES/PyTorch-BSD.txt`)
- **ROCm runtime** — AMD ROCm license terms (bundled with the PyTorch ROCm wheels)
- **Gradio** — Apache-2.0
- **Transformers / Diffusers** — Apache-2.0
- **NumPy** — BSD-3-Clause
- **soundfile** — BSD-3-Clause (bundles libsndfile under LGPL-2.1+)
- Other Python dependencies retain their own licenses in their `.dist-info` metadata.

## Notes on generated audio
The audio files produced with this model can be used commercially under the
permissive licenses above. Obligations to preserve license/NOTICE texts apply
when redistributing the software or weights, not to the generated audio itself.
AI-generated content may be subject to disclosure/labeling rules in some
jurisdictions.
