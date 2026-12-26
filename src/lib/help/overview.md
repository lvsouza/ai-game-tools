# How aigametools works

Host (this CLI)                         Container (aigametools)
┌─────────────────────────────┐  HTTP   ┌──────────────────────────────────┐
│ aigametools (Rust)          │  loopback│ server.py                         │
│  ├ help / schema / tools    │────────► │  ├ JobManager (FIFO queue)        │
│  ├ tool commands            │  :7860  │  ├ ScriptManager (Python runs)    │
│  ├ jobs / deps              │         │  ├ DependencyManager (runtimes)   │
│  └ --py (upload + stream)   │         │  └ Tool adapters → engines        │
└─────────────────────────────┘         │                                  │
                                        │ /data/state   ◄─ ~/.aigametools/ │
                                        │ /data/workspace ◄─ .../workspace │
                                        └──────────────────────────────────┘

Everything heavy runs inside the container: model runtimes, weights, Blender,
FFmpeg and the Python script environment. The host only needs the Rust CLI and
Docker. The web UI uses the same HTTP API and the same job queue.

Three ways to use the tools:

1. Direct CLI commands:
   aigametools image create --prompt "a red fox" -o fox.png
2. A single job through the HTTP API (what the CLI and UI both do):
   POST /api/jobs {"tool":"image.create","values":{"prompt":"a red fox"}}
3. Python scripts running inside the container:
   aigametools --py pipeline.py
   import aigametools
   job = aigametools.image.create(prompt="a red fox")

Tools are declared in tools.json. That contract drives:
- web UI forms;
- CLI flags, validation and --help;
- server command construction and input validation (content capabilities);
- generated Python SDK functions.

Discovery:
  aigametools help tools             # list all tools and groups
  aigametools help <group>           # actions in a group
  aigametools help <group> <action>  # full parameter reference + examples
  aigametools help runtimes          # engines behind the tools
  aigametools schema [group]         # raw tools.json contract
  aigametools tools                  # tool id + label list
  aigametools --py --help            # Python SDK and script guide
  aigametools --py --help tool image.create
  aigametools --py --help examples

State lives in ~/.aigametools/:
  state/      jobs, scripts, runtimes, weights, Python venvs
  workspace/  uploads, outputs and run projects
