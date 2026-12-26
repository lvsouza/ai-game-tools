"""Generate until an inspection metric passes, then publish the result."""
import json
from pathlib import Path

import aigametools
from aigametools import run

accepted = None
for attempt, seed in enumerate([1, 2, 3, 4], start=1):
    model = aigametools.model3d.create(
        image="input.png", seed=seed, steps=8, quiet=True
    )
    report_job = aigametools.mesh.inspect(mesh=model.artifacts[0].path, quiet=True)
    report = json.loads(Path(report_job.artifacts[0].path).read_text())
    stats = report.get("stats", {})
    print("attempt", attempt, stats.get("watertight"), stats.get("faces"))
    if stats.get("watertight") and stats.get("faces", 0) > 0:
        accepted = model
        break

if accepted is None:
    raise RuntimeError("no acceptable model produced")
run.publish(accepted.artifacts[0].path, type="model", title="Accepted model")
