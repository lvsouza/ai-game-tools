# Agent examples

Concrete, copy-paste flows. All prompts are English. Use `--json` and run GPU
jobs sequentially.

## Discover the environment

```bash
mosssfx info --json > info.json
mosssfx devices > devices.json
mosssfx models verify --json
```

## Single generation (shell + jq)

```bash
set -euo pipefail
out=$(mosssfx generate "A dog barking loudly in a park." \
  -o dog.wav --seconds 10 --steps 100 --seed 42 --json)
echo "$out" | jq .
path=$(echo "$out" | jq -r .path)
test -s "$path"
```

## Validate the WAV

```bash
ffprobe -v error \
  -show_entries format=duration:stream=codec_name,sample_rate,channels \
  -of default=noprint_wrappers=1 "$path"
# expect: codec_name=pcm_s16le, sample_rate=48000, channels=1
```

## Retry on runtime failure (bash)

```bash
attempt=0
while [ $attempt -lt 3 ]; do
  if out=$(mosssfx generate "A glass shattering on a tile floor." \
       -o "glass-$attempt.wav" --seconds 3 --seed $((42 + attempt)) --json 2>err.log); then
    echo "$out"
    break
  fi
  attempt=$((attempt + 1))
  sleep 2
done
[ $attempt -lt 3 ] || { echo "failed"; cat err.log; exit 1; }
```

## Sequential batch from a prompt file (bash)

```bash
set -euo pipefail
mkdir -p out
i=0
while IFS= read -r prompt; do
  [ -z "$prompt" ] && continue
  i=$((i + 1))
  mosssfx generate "$prompt" -o "out/sfx-$(printf '%03d' "$i").wav" \
    --seconds 10 --steps 100 --json >> results.jsonl \
    || echo "{\"index\":$i,\"error\":true}" >> results.jsonl
done < prompts.txt
```

Each successful line in `results.jsonl` is the JSON object from `generate`.

## Python driver (stdlib only)

```python
import json
import subprocess

def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"exit {p.returncode}: {p.stderr.strip()}")
    return json.loads(p.stdout)

info = run(["mosssfx", "info", "--json"])
assert run(["mosssfx", "models", "verify", "--json"])["ok"]

prompts = [
    "A chicken clucking and cackling loudly in a barnyard.",
    "A dog barking loudly in a park.",
    "Heavy rain hitting a window with distant thunder.",
]

for i, prompt in enumerate(prompts):
    result = run([
        "mosssfx", "generate", prompt,
        "-o", f"out/sfx-{i:03d}.wav",
        "--seconds", "10", "--steps", "100", "--json",
    ])
    print(result["path"], result["seed"], result["elapsed"])
```

## Parse the schema for tool calling

```bash
mosssfx schema generate | jq '.options | keys'
mosssfx schema generate | jq '.options.steps'
```

## Healthcheck the web UI

```bash
mosssfx --serve --port 17862 > serve.log 2>&1 &
pid=$!
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:17862/ >/dev/null 2>&1; then
    echo "UI up"
    break
  fi
  sleep 2
done
# ... use the UI ...
kill "$pid"
```

Remember: do not run `generate` while the server is running on an 8 GB card.

## Record metadata for reproducibility

```bash
mkdir -p runs/$(date +%Y%m%d-%H%M%S)
mosssfx info --json > runs/current/info.json
mosssfx generate "A campfire crackling with soft wind." \
  -o runs/current/fire.wav --seconds 15 --seed 42 --json \
  > runs/current/fire.json
```

Keep `info.json` (version, commit, GPU) with the audio and JSON result.

## Seed sweep and pick

```bash
for s in 1 2 3 42 1234; do
  mosssfx generate "A hen clucking in a barnyard." \
    -o "hen-$s.wav" --seconds 10 --seed "$s" --json
done
# listen and keep the best; the seed is in each JSON line
```
