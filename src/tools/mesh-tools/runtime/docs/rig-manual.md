# meshtools rig — manual rigging with Mesh2Motion presets

```bash
meshtools rig list-presets [--json]
meshtools rig create MODEL.glb --preset human [options] -o OUT.glb
```

Main options: `--preset human|fox|bird|dragon|kaiju|spider|snake|shark|horse`,
`--hand all-fingers|thumb-and-index|simplified-hand|single-bone`, `--scale auto|N`,
`--layout rig-layout.json`, `--weights weights.json`, `--paint-script paint.json`,
`--head-correction --head-plane 1.4`, `--clips all|none|id,id`, `--catalog-dir`,
`--preset-dir`, `--bone-pos`, `--bone-rot`, `--bone-quat`, `--json`.

The full guide, including the JSON formats and recipes, lives in
`docs/rig-manual-cli.md` in the repository.
