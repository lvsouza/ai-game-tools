"""Error handling, retries and validation in a Python pipeline."""
import aigametools
from aigametools import run

for attempt in range(1, 4):
    try:
        job = aigametools.image.create(
            prompt="a stylized wooden barrel, game asset",
            seed=attempt,
            quiet=True,
        )
        break
    except aigametools.JobError as exc:
        print("attempt failed:", attempt, exc)
else:
    raise RuntimeError("all attempts failed")

try:
    aigametools.image.edit(ref_image="not_an_image.glb", prompt="edit", quiet=True)
except aigametools.ApiError as exc:
    print("validation rejected:", exc)
    run.python("print('fallback step ran', flush=True)")
