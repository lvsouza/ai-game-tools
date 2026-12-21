# Music types — captions, instruments, settings

Use these as starting points. Combine genre + mood + instruments + production,
then iterate. BPM/key are typical anchors, not rules.

| Type | Caption template | Instruments | BPM | Duration | Vocals | Lyrics tips |
|---|---|---|---|---|---|---|
| Pop | "uplifting modern pop, catchy chorus, bright synths, punchy drums, polished production" | synth, drums, bass, piano | 100–128 | 150–210 s | yes | short lines, big chorus, repeat hook |
| Rock | "energetic rock, distorted electric guitars, driving drums, powerful male vocal" | guitar, bass, drums | 110–150 | 150–240 s | yes | anthemic chorus, guitar solo tag |
| Metal | "heavy metal, down-tuned guitars, double-kick drums, aggressive vocal" | guitars, bass, drums | 140–200 | 180–300 s | yes | intense, avoid conflicting soft tags |
| Punk | "fast punk rock, raw guitars, shouted vocals, live feel" | guitar, bass, drums | 160–200 | 90–150 s | yes | short, urgent lines |
| Indie | "melancholic indie folk, acoustic guitar, soft male vocal, intimate room sound" | acoustic guitar, piano, brushes | 80–110 | 150–240 s | yes | personal imagery, one metaphor |
| EDM | "high-energy EDM, big drop, sidechained synths, four-on-the-floor" | synth, kick, bass, fx | 124–130 | 150–240 s | optional | `[Build]` `[Drop]` tags |
| House/Techno | "deep house, groovy bassline, smooth chords, hypnotic groove" | synth, bass, drums | 118–128 | 180–360 s | optional | minimal or instrumental |
| Synthwave | "80s synthwave, retro analog synths, gated drums, neon atmosphere" | synth, drums, bass | 90–115 | 150–240 s | optional | nostalgic imagery |
| Hip-hop/Trap | "dark trap beat, deep 808 bass, rolling hi-hats, moody piano" | 808, hi-hats, piano, synth | 60–90 (half-time) | 120–200 s | yes (rap) | `[spoken word]`, dense rhythmic lines |
| R&B/Soul | "smooth R&B, warm Rhodes, soft drums, soulful female vocal" | keys, bass, drums, guitar | 70–100 | 150–240 s | yes | intimate, melisma-friendly |
| Jazz | "cool jazz trio, upright bass, brush drums, expressive piano" | piano, upright bass, drums | 80–140 | 120–300 s | optional | instrumental tags for solos |
| Blues | "slow blues, gritty electric guitar, harmonica, shuffling drums" | guitar, harmonica, bass, drums | 60–100 | 150–240 s | yes | AAB verse pattern |
| Classical/Orchestral | "cinematic orchestral, lush strings, French horns, timpani, emotional" | strings, brass, woodwinds, percussion | 60–120 | 120–360 s | no | `[Main Theme]` `[Climax]` |
| Cinematic | "epic trailer music, hybrid orchestra, massive drums, rising tension" | orchestra, percussion, synth | 70–140 | 90–180 s | no | build/drop tags |
| Folk/Acoustic | "warm acoustic folk, fingerpicked guitar, soft harmonies, natural room" | acoustic guitar, banjo, fiddle | 70–110 | 150–240 s | yes | storytelling |
| Country | "modern country, pedal steel, acoustic guitar, warm male vocal" | guitar, pedal steel, bass, drums | 80–120 | 150–210 s | yes | narrative verses |
| Reggae | "roots reggae, offbeat guitar skank, deep bass, relaxed drums" | guitar, bass, drums, organ | 60–90 | 150–240 s | yes | laid-back phrasing |
| Latin | "uplifting Latin pop, nylon guitar, percussion, warm vocal" | guitar, percussion, bass | 90–130 | 150–240 s | yes | Spanish/Portuguese lyrics |
| K-pop/J-pop | "energetic K-pop, bright synths, tight production, catchy hook" | synth, drums, bass | 110–130 | 150–210 s | yes | `[Pre-Chorus]` build, big chorus |
| Lo-fi | "warm lo-fi hip hop, vinyl crackle, mellow Rhodes, soft boom-bap" | keys, drums, bass | 70–90 | 60–180 s | optional | instrumental, no vocals |
| Ambient | "calm ambient, evolving pads, soft textures, slow drones" | synth pads, field recordings | 50–80 | 120–600 s | no | instrumental, sparse |
| Chiptune | "8-bit chiptune, square-wave leads, fast arpeggios, retro game feel" | synth, drums | 120–160 | 60–150 s | optional | instrumental |
| Funk/Disco | "funky disco, slap bass, tight drums, brass stabs" | bass, guitar, brass, drums | 100–125 | 150–240 s | optional | groove-focused |

## Full command examples

```sh
# Lo-fi study loop
acestepmusic generate --prompt "warm lo-fi hip hop, vinyl crackle, mellow Rhodes, soft boom-bap, instrumental, no vocals" \
  --instrumental --bpm 82 --duration 60 -o lofi.wav --json

# Cinematic trailer
acestepmusic generate --prompt "epic cinematic trailer, hybrid orchestra, massive drums, rising tension, no vocals" \
  --instrumental --bpm 100 --duration 90 -o trailer.wav --json

# Pop song with lyrics
acestepmusic generate --prompt "uplifting modern pop, bright synths, punchy drums, powerful female vocal, polished" \
  --lyrics "[Verse 1]\nCity lights are calling me\n...\n[Chorus - anthemic]\nWe are alive tonight" \
  --bpm 120 --duration 180 -o pop.wav --json

# Jazz trio instrumental
acestepmusic generate --prompt "cool jazz trio, upright bass, brush drums, expressive piano, instrumental" \
  --instrumental --bpm 110 --duration 150 -o jazz.wav --json

# Two variations
acestepmusic generate --prompt "melancholic indie folk, acoustic guitar, soft harmonies" \
  --bpm 90 --duration 120 --count 2 --json
```

## Adapting a type

- **Too generic?** Add timbre/production words and 2–3 specific instruments.
- **Wrong energy?** Adjust BPM and add/remove `[high energy]`/`[low energy]`.
- **Vocals unwanted?** Use `--instrumental` and say "no vocals".
- **Style clash?** Turn it into a temporal evolution in the caption or lyrics.
- **Need a reference?** Use `--reference-audio` for timbre/mix, or `cover` for structure.
