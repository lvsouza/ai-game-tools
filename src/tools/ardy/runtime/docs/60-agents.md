# ardy - contract for AI agents

- Every command exits `0` on success, `2` on invalid input/missing runtime and
  `3` when generation fails.
- Progress is emitted as marker lines: `[progress] <0..1> <stage>`.
- The final artifact path is the last stdout line; reports are JSON next to it.
- Job creation is the same API used by every other tool: `POST /api/jobs` with
  `{"tool": "animation.ardy", "values": {...}, "advanced": ""}`.
- `values` keys mirror `tools.json` field names: `target`, `prompt`, `model`,
  `duration`, `seed`, `diffusion_steps`, `cfg_weight`, `profile`, `device`,
  `text_encoder_device`, `constraints`, `timeline`, `mode`, `map`,
  `root_motion`.
- File values must be paths already inside the workspace (upload first with
  `POST /api/upload`).
- Poll `GET /api/jobs/{id}` and download artifacts from
  `/api/jobs/{id}/files/{name}`.
- The timeline JSON is stable and versioned:
  `{"version":1,"fps":30,"clips":[{"path","start","trim_in","trim_out"}],
  "markers":[{"type":"root2d|fullbody","time","x","z","heading","clip","frame"}]}`.
