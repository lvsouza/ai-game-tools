# Command: `help` and `docs`

## `mosssfx docs` — complete manual

```bash
mosssfx docs
```

Prints the **entire manual** as one Markdown document: index, quickstart,
concepts, prompting, language guide, cookbook, parameters, recipes, per-command
reference, agent contract, examples, troubleshooting, licenses and FAQ.

This is the recommended call for an AI agent that needs everything at once.

```bash
mosssfx docs > mosssfx-manual.md
```

## `mosssfx help` — one topic

```bash
mosssfx help                 # overview/quickstart
mosssfx help prompting       # prompt guide
mosssfx help language        # English vs Chinese
mosssfx help cookbook        # prompt examples
mosssfx help parameters      # flags and presets
mosssfx help recipes         # end-to-end workflows
mosssfx help generate        # generate reference
mosssfx help serve           # web UI
mosssfx help models          # weights
mosssfx help info            # info/devices
mosssfx help devices
mosssfx help schema          # JSON contract
mosssfx help install         # install/uninstall
mosssfx help agents          # agent contract
mosssfx help troubleshooting
mosssfx help licenses
mosssfx help faq
mosssfx help all             # same as `mosssfx docs`
```

## Topic list and machine index

```bash
mosssfx help --list          # human list
mosssfx help --json          # 90-topics.json (machine index)
```

The JSON index contains topic ids, titles, files, aliases and descriptions. Use
it to map a user request to a topic.

## How docs are resolved

- Bundle (AppImage mounted): `usr/share/mosssfx/docs`
- Installed: `~/.local/share/mosssfx/app/usr/share/mosssfx/docs`
- `mosssfx docs` concatenates `README.md` + every other `*.md` in order.

## Notes for agents

- Prefer `mosssfx docs` once, then keep the manual in context.
- Use `mosssfx help <topic>` for a focused refresh.
- Use `mosssfx schema` for the machine contract (JSON).
- All docs are English; prompt examples are English (the model does not
  understand Portuguese).
