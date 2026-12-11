# FAQ

**Why does my Portuguese prompt produce noise?**
The model was trained on English and Chinese captions only. Rewrite the prompt in
English. See `11-prompt-language.md`.

**Why is the output mono?**
The DAC VAE is mono at 48 kHz by design. Create stereo width in a DAW or with
`ffmpeg` during mixing.

**Can it generate speech or music?**
No. It is a sound-effects/ambience model. Use a TTS model for speech and a music
model for music.

**Why does a 3 s clip take as long as a 30 s clip?**
The DiT always denoises a 30 s latent window and crops the output to
`--seconds`. Keep `--max-inference-seconds 30` for quality.

**Why is the output peak at -1 dBFS?**
The CLI normalizes the peak to about `0.891` (`-1 dBFS`) so clips are usable
without clipping. `peak_before_norm` and `norm_gain_db` are in the JSON.

**How do I get reproducible results?**
Fix `--seed` and keep the same prompt, parameters and model version. Record
`mosssfx info --json` with the output. Seeds are not guaranteed across versions.

**How many seeds should I try?**
3–5 seeds per prompt is a good start; keep the best.

**How do I reduce hiss or unwanted music?**
Use `--negative-prompt "music, speech, hiss"`, keep the prompt concrete, and
check the language.

**How do I make a complex scene?**
Generate separate stems (rain, thunder, wind) and mix them outside the model.
The model is best at one event per clip.

**How do I batch?**
Loop sequentially with `--json` and unique `-o` paths. Do not parallelize on an
8 GB card. See `31-agent-examples.md`.

**Why bf16 and not fp16?**
On ROCm, fp16 can overflow and produce NaN/silence without an error. bf16 is
stable and is the default.

**Why is the VAE on the CPU?**
The DAC decoder on ROCm's GPU path uses a generic MIOpen solver that is slow and
can produce artifacts/NaN. CPU float32 is stable; decoding happens once per
generation.

**How does it fit in 8 GB?**
DiT in bf16, CPU offload for the text encoder and VAE, and AOTriton attention.
Peak VRAM is about 3.4 GB.

**Why does the first run take longer?**
Triton may compile a helper on first use. It is cached in
`~/.local/share/mosssfx/cache/triton`.

**Can I use the audio commercially?**
Yes, under the permissive licenses (Apache-2.0/MIT). See `50-licenses.md`. Not
legal advice.

**Can I redistribute the AppImage or weights?**
Yes, under Apache-2.0/MIT, keeping the license/NOTICE texts. See
`50-licenses.md`.

**How do I update?**
Reinstall from a newer AppImage:

```bash
./MossSFX-x86_64.AppImage --install --force
```

**Where are the docs?**
`mosssfx docs` prints the full manual. `mosssfx help <topic>` prints one topic.
`mosssfx help --json` returns the machine index.
