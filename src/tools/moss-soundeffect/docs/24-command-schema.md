# Command: `schema`

Print the JSON contract for commands and options. Use it for function calling or
to validate an agent's plan.

## Usage

```bash
mosssfx schema                # full schema
mosssfx schema generate       # one command
mosssfx schema serve
mosssfx schema models
```

The schema is also available as a file in the payload (`schema.json`) and in the
repository (`docs/schema.json`).

## What it contains

- `name`, `version`, `upstream_commit`, `description`.
- `stdout`/`stderr` contract.
- `requirements` (platform, GPU, devices, disk, network, concurrency, language).
- `exit_codes`.
- `commands`: `generate`, `serve`, `models`, `info`, `devices`, `schema`,
  `help`, `docs`, `install`, `uninstall`, `version`.
- For each command: `summary`, `usage`, `inputs`, `options`, `outputs`,
  `examples`, and error notes.

## Example

```bash
mosssfx schema generate | jq '.options.steps'
# {"type":"integer","default":100,"minimum":10,"maximum":150,"description":"..."}
```

## Agent usage

1. Load `mosssfx schema` once.
2. Build a `generate` call from the `generate` command schema.
3. Validate required fields (`prompt`) and ranges before invoking.
4. Use `mosssfx generate ... --dry-run` to confirm the plan without using the
   GPU.

## Relationship to the docs

- `schema` is the machine contract (JSON).
- `mosssfx docs` is the human/agent manual (Markdown).
- `mosssfx help <topic>` is one topic.
