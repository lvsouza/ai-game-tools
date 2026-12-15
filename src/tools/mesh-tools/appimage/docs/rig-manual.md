# meshtools rig — rig manual com presets Mesh2Motion

```bash
meshtools rig list-presets [--json]
meshtools rig create MODEL.glb --preset human [opções] -o OUT.glb
```

Opções principais: `--preset human|fox|bird|dragon|kaiju|spider|snake|shark|horse`,
`--hand all-fingers|thumb-and-index|simplified-hand|single-bone`, `--scale auto|N`,
`--layout rig-layout.json`, `--weights weights.json`, `--paint-script paint.json`,
`--head-correction --head-plane 1.4`, `--clips all|none|id,id`, `--catalog-dir`,
`--preset-dir`, `--bone-pos`, `--bone-rot`, `--bone-quat`, `--json`.

O guia completo, incluindo formato dos JSONs e receitas, está em
`docs/rig-manual-cli.md` no repositório.
