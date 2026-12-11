# mosssfx documentation

`mosssfx` is a self-contained CLI for **MOSS-SoundEffect v2.0**, a text-to-sound-effect
model (DiT + Flow Matching) running locally on AMD ROCm (`gfx1102`). It turns a
short English (or Chinese) description into a 48 kHz mono WAV.

This directory is the canonical documentation. It is bundled into the AppImage
and served by the CLI:

- `mosssfx docs` prints the **complete manual** (this index + every guide) as one
  Markdown document. Use this when an AI agent needs everything at once.
- `mosssfx help <topic>` prints a single topic.
- `mosssfx help --list` lists topics; `mosssfx help --json` prints the machine
  index (`90-topics.json`).
- `mosssfx schema [command]` prints the JSON contract for tool/function calling.

## For AI agents (read this first)

1. Discover the environment:
   ```bash
   mosssfx info --json
   mosssfx devices
   mosssfx models verify --json
   mosssfx schema
   ```
2. Always generate with `--json`; parse stdout as one JSON document. Logs go to
   stderr.
3. Prompts must be **English** (best) or **Chinese**. Other languages produce
   noise.
4. Run **one GPU job at a time**. Do not run `--serve` and `generate` together.
5. Validate the output: file exists, 48 kHz mono, finite, peak about `0.891`
   (`-1 dBFS`).
6. Exit codes: `0` ok, `2` usage, `3` not found, `4` runtime/NaN, `5` GPU not
   accessible, `6` install/disk.
7. Read `30-agents.md` for the full contract and `31-agent-examples.md` for
   copy-paste flows.

Quick example:
```bash
mosssfx generate "A chicken clucking and cackling loudly in a barnyard." \
  --seconds 10 --steps 100 --json
```

## Reading paths

| You want to... | Read |
|---|---|
| Install and make the first sound | `00-quickstart.md` |
| Understand the model and its limits | `01-concepts.md` |
| Write better prompts | `10-prompting.md` |
| Choose the right prompt language | `11-prompt-language.md` |
| Find ready-made prompts | `12-prompt-cookbook.md`, `prompts.jsonl` |
| Tune steps/cfg/sigma/duration | `13-parameters.md` |
| Copy end-to-end workflows | `14-recipes.md` |
| Automate with an AI agent | `30-agents.md`, `31-agent-examples.md` |
| Fix a problem | `40-troubleshooting.md` |
| Check commercial use | `50-licenses.md` |
| Get a short answer | `60-faq.md` |

## Contents

- [00 — Quickstart](00-quickstart.md)
- [01 — Concepts and limits](01-concepts.md)
- [10 — Prompting guide](10-prompting.md)
- [11 — Prompt language (EN/ZH)](11-prompt-language.md)
- [12 — Prompt cookbook](12-prompt-cookbook.md)
- [13 — Parameters and presets](13-parameters.md)
- [14 — Recipes](14-recipes.md)
- [20 — Command: generate](20-command-generate.md)
- [21 — Command: serve](21-command-serve.md)
- [22 — Command: models](22-command-models.md)
- [23 — Commands: info and devices](23-command-info-devices.md)
- [24 — Command: schema](24-command-schema.md)
- [25 — Command: install/uninstall](25-command-install.md)
- [26 — Command: help/docs](26-command-help.md)
- [30 — Agent contract](30-agents.md)
- [31 — Agent examples](31-agent-examples.md)
- [40 — Troubleshooting](40-troubleshooting.md)
- [50 — Licenses](50-licenses.md)
- [60 — FAQ](60-faq.md)
