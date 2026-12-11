# Prompting guide

The model is a **caption-to-audio** model: it was trained on natural-language
descriptions of sounds. Write a caption of the sound you want, not an
instruction to the model. "A chicken clucking in a barnyard" works; "generate a
chicken sound" is weaker.

## Language first

- **English** is best.
- **Chinese** is supported.
- **Any other language produces noise.** Portuguese, Spanish, French, etc. are
  not understood. If you get hiss, check the language before anything else.
- See `11-prompt-language.md` for a Portuguese→English glossary.

## The prompt formula

A strong prompt usually covers most of these slots:

```
[source/actor] + [action/event] + [material/surface] + [space/acoustics] +
[distance/perspective] + [texture/mood]
```

Example:

```
A heavy wooden door slamming shut in a stone hallway, close perspective,
sharp impact with a long reverb tail.
```

- **Source/actor**: who or what makes the sound (a hen, a dog, rain, a drill).
- **Action/event**: what happens (clucking, barking, pouring, shattering).
- **Material/surface**: wood, metal, glass, concrete, snow, leaves, tile.
- **Space/acoustics**: small room, hallway, tunnel, open field, forest, street.
- **Distance/perspective**: close-up, distant, overhead, inside, outside.
- **Texture/mood**: sharp, muffled, bright, heavy, rhythmic, eerie, warm.

You do not need all six every time, but the more concrete the caption, the more
control you have.

## Rules of thumb

1. **One primary event per clip.** The model renders a single scene best. For
   complex scenes, generate separate stems (rain, thunder, wind) and mix them
   outside the model.
2. **Be concrete and sensory.** "A crisp, rhythmic click-clack of fast typing on
   a mechanical keyboard" beats "keyboard sound".
3. **Name the material and the space.** "Glass shattering on a tile floor" is
   much better than "breaking sound".
4. **Use 1–2 sentences.** Long paragraphs dilute the signal.
5. **Do not include the duration.** The pipeline appends the duration tag
   automatically (`duration: 10.0s`). Adding it yourself duplicates/confuses it.
6. **Do not ask for speech or music.** This is an SFX/ambience model.
7. **Use the negative prompt for what you do not want**, e.g.
   `--negative-prompt "music, speech, hiss"`.
8. **Iterate with seeds.** Generate 3–5 seeds per prompt and keep the best.

## Do / Don't

| Do | Don't |
|---|---|
| Write in English or Chinese | Write in Portuguese/Spanish/French/etc. |
| Describe one event | Cram many unrelated events |
| Name material and space | Use vague words ("nice", "good sound") |
| Use concrete nouns and sensory adjectives | Use abstract concepts ("sadness sound") |
| Keep it to 1–2 sentences | Write a paragraph of backstory |
| Put unwanted things in `--negative-prompt` | Put "no music" inside the prompt |
| Include duration via `--seconds` | Type "duration: 10s" in the prompt |
| Generate separate stems for layers | Ask for a full mix in one prompt |

## Duration

- **Impact/one-shot**: 1–3 s.
- **Foley/action**: 3–8 s.
- **Ambience/background**: 10–30 s.
- The DiT always denoises a 30 s window and crops to `--seconds`. Keep
  `--max-inference-seconds 30`; lowering it deviates from training and can reduce
  quality. Short clips still take about the same time as long clips.

## Negative prompts

Use a negative prompt only when the output repeatedly contains something you do
not want. Common values:

- `music, speech, hiss` — clean ambience/SFX.
- `music` — avoid musical tones in ambience.
- `speech, voices` — avoid vocal-like artifacts.
- `silence` — discourage empty output (use sparingly).

Keep it short. Do not negate the main subject.

## Seeds and variation

- `--seed -1` (default) picks a random seed and reports it in the JSON.
- Fix `--seed` to reproduce a result on the same model/runtime.
- To explore, run the same prompt with several seeds (e.g. 1, 2, 3, 42, 1234)
  and pick the best.
- Changing `--steps`, `--cfg-scale`, `--sigma-shift` or the model version also
  changes the result.

## Layering

The model is best at one scene per clip. For rich scenes:

1. Generate each layer separately with its own prompt (e.g. "steady rain on a tin
   roof", "distant thunder", "wind through trees").
2. Mix/duck/pan them in a DAW or with `ffmpeg`.
3. Keep each layer mono; create stereo width in the mix.

## Improving weak prompts

| Weak | Better |
|---|---|
| `rain` | `Steady rain pattering on a tin roof at night, close perspective, no thunder.` |
| `dog` | `A large dog barking loudly in a park, close-up, outdoors with light ambience.` |
| `glass` | `A single wine glass shattering on a tile floor, sharp transient with scattered debris.` |
| `scary` | `A low, rumbling drone with occasional metallic creaks in a dark concrete tunnel.` |
| `click` | `A crisp mechanical keyboard click, single key press, close-up.` |

## Quality checklist

Before accepting a result:

- [ ] Prompt is in English or Chinese.
- [ ] One primary event.
- [ ] Material/space described.
- [ ] Duration appropriate for the event.
- [ ] `--steps 100`, `--cfg-scale 4.0`, `--sigma-shift 5.0` (defaults) unless you
      have a reason.
- [ ] `--max-inference-seconds 30`.
- [ ] Negative prompt only if needed.
- [ ] Output is 48 kHz mono, finite, peak about `0.891`.
- [ ] You listened to it; if it is noise, check the language and the prompt.
