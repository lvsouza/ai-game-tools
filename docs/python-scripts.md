# Python scripts in the container

The authoritative user guide is available offline from the CLI:

```bash
aigametools --py --help
aigametools --py --help overview
aigametools --py --help tools
aigametools --py --help tool image.create
aigametools --py --help sdk
aigametools --py --help scripts
aigametools --py --help steps
aigametools --py --help queue
aigametools --py --help artifacts
aigametools --py --help env
aigametools --py --help errors
aigametools --py --help examples
aigametools --py --help examples audio_trim
```

Also in-script:

```python
import aigametools
aigametools.help()
aigametools.help("image.create")
aigametools.help("steps")
```

Key points:
- `aigametools --py <script.py|"code">` uploads the project and runs it in the
  container; stdout/stderr stream live and exit code is propagated.
- Tool functions are generated from `tools.json`: `audio`, `image`, `model3d`,
  `mesh`, `rig`, `animation`, plus `run` for `python`/`ffmpeg`/`blender` steps,
  `publish`, `inspect` and `list_jobs`.
- Real tool jobs appear in job history/assets with `pipeline_id = run_id`;
  script runs and internal steps do not.
- Steps share the same FIFO serialized queue and execute in arrival order.
- Requirements install into a cached venv; use `--offline`/`--no-install` for
  controlled environments.
- bpy/Blender scripts run via `run.blender(...)` using the `meshtools`
  runtime's Blender 4.5.9; orchestration Python cannot import `bpy`.
- See `docs/cli-api.md` for the low-level HTTP contract.
