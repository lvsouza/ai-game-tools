"""FIFO ordering: jobs enqueue immediately; steps share the same queue."""
import aigametools
from aigametools import run

first = aigametools.image.create(prompt="first", wait=False)
second = aigametools.audio.speak(text="second", wait=False)
step = run.python(
    "from pathlib import Path\n"
    "Path('outputs/note.txt').write_text('done')\n",
    outputs=["outputs/note.txt"],
    wait=False,
)
# Arrival order on the single FIFO worker is first -> second -> step.
first.wait(quiet=True)
second.wait(quiet=True)
step.wait()
print("order:", first.id, second.id, step.id)
