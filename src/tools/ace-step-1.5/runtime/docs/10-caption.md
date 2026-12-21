# Captions — the most important input

The **caption** (the `--prompt`) is the single biggest factor in output quality.
It can be style words, comma-separated tags, or a full natural-language
description. Format matters less than content; be specific and consistent.

## The dimensions of a good caption

| Dimension | Examples |
|---|---|
| Style / genre | pop, rock, jazz, electronic, hip-hop, R&B, folk, classical, lo-fi, synthwave, metal, reggae, Latin |
| Emotion / atmosphere | melancholic, uplifting, energetic, dreamy, dark, nostalgic, euphoric, intimate, tense |
| Instruments | acoustic guitar, piano, synth pads, 808 bass, strings, brass, electric bass, flute, saxophone |
| Timbre / texture | warm, bright, crisp, muddy, airy, punchy, lush, raw, polished, gritty |
| Era / reference | 80s synth-pop, 90s grunge, 2010s EDM, vintage soul, modern trap |
| Production | lo-fi, high-fidelity, live recording, studio-polished, bedroom pop, cinematic |
| Vocals | female/male vocal, breathy, powerful, falsetto, raspy, choir, spoken word |
| Tempo / groove | slow, mid-tempo, fast, groovy, driving, laid-back, swung |
| Structure hints | building intro, catchy chorus, dramatic bridge, fade-out ending |

## Principles

1. **Specific beats vague.** "sad piano ballad with breathy female vocal" works
   better than "a sad song".
2. **Combine dimensions.** Style + emotion + instruments + timbre anchors the
   result much better than a single word.
3. **Use references.** "in the style of 80s synthwave" conveys a lot quickly.
4. **Texture words matter.** warm, crisp, airy, punchy influence mixing/timbre.
5. **Don't chase a perfect description.** Write a direction, generate, iterate.
6. **Specificity = control.** More detail constrains the model; less detail gives
   it more freedom (and more surprises).
7. **Avoid contradictions.** "classical strings + hardcore metal" usually
   degrades. If you need both, make it a **temporal evolution**:
   "starts with soft strings, middle becomes heavy metal, ends in hip-hop".
8. **Do not put metadata in the caption.** Set BPM/key/time signature via
   `--bpm`/`--keyscale`/`--timesignature` (see `20-metadata.md`), not in the
   caption.
9. **Instrumental phrasing.** Say "instrumental, no vocals, no drums" and also
   pass `--instrumental` so lyrics become `[Instrumental]`.

## Examples

**Good:**
```text
warm lo-fi hip hop, dusty vinyl crackle, mellow Rhodes piano, soft boom-bap drums,
late-night study atmosphere, instrumental, no vocals
```

**Good (with vocals):**
```text
emotional pop ballad, grand piano and lush strings, breathy female vocal,
building to a powerful chorus, intimate and nostalgic, studio-polished
```

**Weak:**
```text
nice music
```

**Conflicting:**
```text
fast slow classical metal lullaby
```

**Better (temporal):**
```text
starts as a gentle classical piano lullaby, builds into a powerful orchestral
rock section with distorted guitars, then fades back to solo piano
```

## Iteration strategy

1. Start with a caption that names genre + mood + 2–3 instruments + production.
2. Generate a short draft (`--duration 20 --no-lm`).
3. Adjust the caption based on what you hear (add/remove instruments, change
   texture words, tighten the mood).
4. For the final, use the LM (`--sample-query` or `--format-input`) and a longer
   duration.

## Simple Mode and Format Input

- `--sample-query "a soft Bengali love song for a quiet evening"` — the LM writes
  the caption, lyrics and metadata for you. Great for quick starts.
- `--format-input` — the LM expands/enhances your caption and lyrics into a
  richer description.

Both require the LM (do not combine with `--no-lm`).
