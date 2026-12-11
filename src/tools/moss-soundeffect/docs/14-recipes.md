# Recipes

Copy-paste workflows for common tasks. All prompts are English; the model does
not understand Portuguese.

## 1. First sound

```bash
mosssfx generate "A chicken clucking and cackling loudly in a barnyard."
# -> ./a-chicken-clucking-and-cackling-loudly-in-a-barn_seed<seed>.wav
```

## 2. Short impact

```bash
mosssfx generate "A single wine glass shattering on a tile floor, sharp transient with scattered debris." \
  -o glass.wav --seconds 3 --steps 100 --json
```

## 3. Long ambience

```bash
mosssfx generate "Steady rain pattering on a tin roof at night, no thunder." \
  -o rain.wav --seconds 30 --steps 100 --negative-prompt "music, speech" --json
```

## 4. Reproducible result

```bash
mosssfx generate "A dog barking loudly in a park." \
  -o dog.wav --seconds 10 --seed 42 --json
```

Re-running with the same seed, prompt, parameters and model version reproduces
the result on the same stack.

## 5. Seed sweep

```bash
for s in 1 2 3 42 1234; do
  mosssfx generate "A hen clucking in a barnyard, close perspective." \
    -o "hen-$s.wav" --seconds 10 --seed "$s" --json
done
```

Listen and keep the best. The JSON reports the seed.

## 6. Avoid unwanted music/hiss

```bash
mosssfx generate "Quiet office room tone, faint computer fans and distant typing." \
  -o office.wav --seconds 25 \
  --negative-prompt "music, speech, hiss" --json
```

## 7. Layered scene (stems)

Generate each layer separately, then mix outside the model:

```bash
mosssfx generate "Steady rain on a tin roof, close perspective." -o rain.wav --seconds 20 --json
mosssfx generate "Distant rolling thunder, wide outdoor space." -o thunder.wav --seconds 20 --json
mosssfx generate "Wind through tall trees, leaves rustling." -o wind.wav --seconds 20 --json

ffmpeg -i rain.wav -i thunder.wav -i wind.wav \
  -filter_complex "[0:a][1:a][2:a]amix=inputs=3:duration=longest:normalize=0" \
  -ar 48000 -ac 1 mix.wav
```

## 8. Batch loop (sequential, safe on 8 GB)

There is no parallel batch command by design: on an 8 GB card you must run one
job at a time. Loop and capture JSON:

```bash
set -euo pipefail
while IFS= read -r prompt; do
  [ -z "$prompt" ] && continue
  slug=$(printf '%s' "$prompt" | tr '[:upper:]' '[:lower:]' | tr -cs 'a-z0-9' '-')
  mosssfx generate "$prompt" -o "out/${slug:0:48}.wav" --seconds 10 --json \
    >> results.jsonl || echo "{\"error\":true,\"prompt\":\"$prompt\"}" >> results.jsonl
done < prompts.txt
```

Each line of `results.jsonl` is one JSON object from `generate` (or an error
marker).

## 9. Validate a WAV

```bash
ffprobe -v error -show_entries format=duration:stream=codec_name,sample_rate,channels \
  -of default=noprint_wrappers=1 out.wav
# codec_name=pcm_s16le  sample_rate=48000  channels=1
```

The JSON from `generate` includes `peak_before_norm`; a healthy run has a finite
value and the saved file peaks near `0.891` (`-1 dBFS`).

## 10. CPU fallback

```bash
mosssfx generate "A dog barking loudly in a park." -o dog.wav \
  --device cpu --seconds 5 --steps 30 --json
```

Slow and RAM-hungry; use only if the GPU is unavailable.

## 11. Web UI for interactive tests

```bash
mosssfx --serve --port 17862
curl -fsS http://127.0.0.1:17862/ >/dev/null && echo "UI up"
```

Stop with Ctrl-C. Do not run `generate` while `--serve` is running.

## 12. Update / reinstall

```bash
# reinstall from the AppImage (copies runtime + weights again)
./MossSFX-x86_64.AppImage --install --force

# or remove everything
mosssfx --uninstall
```

## 13. Discover capabilities

```bash
mosssfx info --json
mosssfx devices
mosssfx models verify --json
mosssfx schema
```

Record `info --json` (version, upstream commit, GPU) alongside generated files so
results can be reproduced later.
