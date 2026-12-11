# External documentation

The embedded manual (`acestepmusic help all`) is the primary reference. If you
need deeper material, use the official sources below.

## ACE-Step 1.5

- GitHub repository: https://github.com/ACE-Music/ACE-Step-1.5
- Official site / demo: https://acemusic.ai
- Project page: https://ace-step.github.io/ace-step-v1.5.github.io/
- Hugging Face models: https://huggingface.co/ACE-Step/Ace-Step1.5
- Base model: https://huggingface.co/ACE-Step/acestep-v15-base
- ModelScope: https://modelscope.cn/models/ACE-Step/Ace-Step1.5
- Technical report: https://arxiv.org/abs/2602.00744
- DCW paper: https://arxiv.org/abs/2604.16044
- Discord: https://discord.gg/PeWDxrkdj7

## Embedded upstream docs (in the repository)

The AppImage payload includes the ACE-Step source and its `docs/en/` folder. If
you have the source checkout (or the installed copy), see:

- `docs/en/API.md` — REST API and task parameters
- `docs/en/INFERENCE.md` — `generate_music`, `create_sample`, `format_sample`, `understand_music`
- `docs/en/CLI.md` — interactive wizard/config
- `docs/en/Tutorial.md` — mental models, caption/lyrics/metadata/audio control, hyperparameters
- `docs/en/GPU_COMPATIBILITY.md` — GPU tiers (for reference; this build is CPU-only)
- `docs/en/LoRA_Training_Tutorial.md` — data prep, annotation, LoRA/LoKr training
- `docs/en/BENCHMARK.md` — profiling

From the installed copy:
```sh
ls ~/.local/share/acestepmusic/app/usr/share/acestepmusic/src/docs/en
```

## Prompting and lyrics

- Suno prompting guide (general prompting ideas, not ACE-Step-specific):
  https://www.notion.so/The-Complete-Guide-to-Mastering-Suno-Advanced-Strategies-for-Professional-Music-Generation-2d6ae744ebdf8024be42f6645f884221

## Training tools

- Side-Step (standalone training CLI): https://github.com/koda-dernet/Side-Step
- ACE-Step transcriber: https://huggingface.co/ACE-Step/acestep-transcriber
- Whisper (lyrics transcription): https://github.com/openai/whisper

## How to use external docs

1. Prefer the embedded manual for CLI usage and parameters.
2. Use the upstream `docs/en` for model internals and the REST API.
3. Use the technical report for architecture details.
4. Ask in Discord for community support.

The CLI is CPU-only; GPU-specific guidance in external docs does not apply to
this build, but model/task semantics do.
