# Lyrics — the temporal script

If the caption is the overall portrait, the **lyrics** are the timeline: they
control what happens over time, including structure, vocal style, energy and
instrumental sections.

Pass lyrics with `--lyrics "..."` or `--lyrics-file path.txt`. For instrumental
music use `--instrumental` (lyrics become `[Instrumental]`).

## Structure tags (the most powerful tool)

| Category | Tags |
|---|---|
| Basic structure | `[Intro]`, `[Verse]` / `[Verse 1]`, `[Pre-Chorus]`, `[Chorus]`, `[Bridge]`, `[Outro]` |
| Dynamics | `[Build]`, `[Drop]`, `[Breakdown]`, `[Fade Out]`, `[Silence]` |
| Instrumental | `[Instrumental]`, `[Guitar Solo]`, `[Piano Interlude]`, `[Drum Break]` |
| Vocal style | `[raspy vocal]`, `[whispered]`, `[falsetto]`, `[powerful belting]`, `[spoken word]`, `[harmonies]`, `[call and response]`, `[ad-lib]` |
| Energy / emotion | `[high energy]`, `[low energy]`, `[building energy]`, `[explosive]`, `[melancholic]`, `[euphoric]`, `[dreamy]`, `[aggressive]` |

Combine a section with a style using `-`:

```text
[Chorus - anthemic]
We are the champions
[Bridge - whispered]
Hold me close
```

**Do not stack many tags.** `[Chorus - anthemic - stacked harmonies - epic - powerful]`
confuses the model and can leak into the sung text. Keep tags short; put style in
the caption.

## Consistency with the caption

Caption and lyrics must tell the same story. If the caption says "violin solo,
classical", do not write `[Guitar Solo - distorted]`. Check:

- instruments in caption ↔ instrumental tags
- emotion in caption ↔ energy tags
- vocal description in caption ↔ vocal tags

## Writing lyric lines

- **6–10 syllables per line** works best; keep similar line lengths in the same
  position.
- **UPPERCASE** signals stronger vocal intensity.
- **Parentheses** are background vocals/harmonies: `We rise (together)`.
- Extending vowels (`Feeeling so aliiive`) is unstable; use sparingly.
- Separate sections with a blank line.
- One core metaphor per song; explore its facets instead of mixing unrelated
  images.
- Avoid adjective stacking ("neon skies, electric hearts, endless dreams"),
  forced rhymes, and lines that cannot be sung in one breath.

## Instrumental music

```text
[Instrumental]
```

or describe the arc with tags:

```text
[Intro - ambient]
[Main Theme - piano]
[Climax - powerful]
[Outro - fade out]
```

## Full example

Caption: `emotional pop ballad, piano and strings, breathy female vocal, building to a powerful chorus`

```text
[Intro - piano]

[Verse 1]
Moonlight on the window sill
I can hear your breathing still
The city sleeps so far away
Only we are wide awake

[Pre-Chorus]
This quiet moment holds a storm

[Chorus - powerful]
Let us burn like fireworks
Brief and bright against the night
THIS IS OUR MOMENT!

[Verse 2]
Time is slipping through our hands
We cannot hold what never stays
But here and now we have it all
The fire in each other's eyes

[Bridge - whispered]
If tomorrow fades away
At least we shone today

[Outro - fade out]
```

## Languages

Set `--vocal-language` (via metadata/`--sample-query`) or let the LM detect it.
Common codes: `en`, `pt`, `es`, `fr`, `de`, `it`, `ja`, `zh`, `ko`, `ru`, `hi`,
`bn`, `ar`. The lyrics text itself can be in any supported language.

## Editing lyrics

- `cover`: keep the melody/structure, write new lyrics to change the words.
- `repaint`: rewrite only the region you select (`--start/--end`).
- `complete`: add accompaniment to a vocal track (see `40-editing.md`).

## Lyrics files

`--lyrics-file lyrics.txt` reads the file verbatim. Keep the structure tags in
the file; blank lines separate sections.
