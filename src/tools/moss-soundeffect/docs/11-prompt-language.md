# Prompt language (English and Chinese)

## Supported languages

| Language | Support | Recommendation |
|---|---|---|
| English | Best | Use this by default. |
| Chinese (Simplified) | Supported | Use natural Chinese captions. |
| Portuguese, Spanish, French, German, Japanese, etc. | Not supported | The output is usually noise/hiss. Translate to English. |

The model was trained on English and Chinese captions. It has no reliable
understanding of other languages, even if the words look similar.

## Why Portuguese produces noise

The text encoder (Qwen3) tokenizes any text, but the DiT was never trained on
Portuguese captions. The conditioning becomes effectively meaningless, so the
model falls back to unstructured noise. This is not a bug in the CLI; it is a
model limitation. If a prompt in Portuguese gives hiss, rewrite it in English.

## Writing good English prompts

- Use simple present tense and concrete nouns.
- Prefer sensory adjectives: sharp, muffled, bright, heavy, rhythmic, distant.
- Name materials and spaces: wood, metal, glass, tile, snow, hallway, tunnel.
- Keep it to one or two sentences.
- Avoid brand names, people's names and rare technical jargon.
- Do not include the duration; use `--seconds`.
- Do not ask for speech or music.

Good:
```
A hen clucking and cackling loudly in a barnyard, close perspective.
```

Weak:
```
som de galinha
```

## Writing Chinese prompts

Natural Simplified Chinese works. You do not need to translate to English if you
are comfortable writing Chinese.

Examples:
```
清晨的小鸟叽叽喳喳地叫着，叫声清脆悦耳。
刷牙的声音，牙刷毛摩擦牙齿的沙沙声。
水倒进玻璃杯里的声音，随着杯子变满音调升高，清爽。
```

Keep the same principles: one event, concrete material/space, 1–2 sentences.

## Portuguese → English glossary

Use these as a starting point; adapt the surrounding description.

| Portuguese | English prompt seed |
|---|---|
| galinha cacarejando | A chicken clucking and cackling |
| galo cantando | A rooster crowing |
| cachorro latindo | A dog barking |
| gato miando | A cat meowing |
| cavalo galopando | A horse galloping on a dirt road |
| pássaros cantando | Birds chirping |
| grilos | Crickets chirping at night |
| chuva forte | Heavy rain |
| chuva na janela | Rain hitting a window |
| chuva no telhado de metal | Rain pattering on a tin roof |
| trovão distante | Distant thunder |
| vento nas árvores | Wind through tall trees |
| folhas ao vento | Leaves rustling in the wind |
| fogo crepitando | A campfire crackling |
| água fervendo | Water boiling |
| água caindo | Water pouring/flowing |
| onda quebrando | Ocean waves crashing on a beach |
| passos na neve | Footsteps on fresh snow |
| passos no concreto | Footsteps on concrete |
| porta batendo | A door slamming |
| porta rangendo | A door creaking open |
| vidro quebrando | Glass shattering |
| metal batendo | Metal impact |
| madeira quebrando | Wood cracking/breaking |
| teclado mecânico | A mechanical keyboard typing |
| clique do mouse | A mouse click |
| digitação rápida | Fast typing |
| carro passando | A car passing by |
| trânsito | City traffic |
| buzina | A car horn |
| sirene | A siren |
| obra/construção | Construction site |
| metrô | A subway train |
| multidão | A crowd |
| máquina de lavar | A washing machine running |
| furadeira | An electric drill |
| serra elétrica | An electric saw |
| secador de cabelo | A hair dryer |
| aspirador de pó | A vacuum cleaner |
| campainha | A doorbell |
| notificação | A phone notification |
| clique de interface | A UI click |
| whoosh/transição | A fast whoosh transition |
| explosão | An explosion |
| tiro | A gunshot |
| magia/feitiço | A magical sparkle/energy burst |
| nave espacial | A sci-fi spaceship engine |
| laser | A laser blast |
| monstro | A deep monster growl |
| drone sombrio | A low ominous drone |
| tambor | A drum hit |
| prato/cymbals | A cymbal crash |
| batida de baixo | A deep bass hit |
| riser | A rising synth riser |

## Mixed language

Avoid mixing Portuguese and English in the same prompt. Even one Portuguese
sentence can dominate the conditioning and degrade the result. Write the entire
caption in English (or entirely in Chinese).

## If the output is noise

1. Confirm the prompt is English or Chinese.
2. Remove rare words, brand names and mixed languages.
3. Make the prompt more concrete (material + space).
4. Keep `--max-inference-seconds 30`.
5. Try `--negative-prompt "music, speech, hiss"`.
6. Try a different seed.
