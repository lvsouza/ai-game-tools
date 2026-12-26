"""Install a runtime, search history/assets, generate a new job and download to host."""
import aigametools
from aigametools import run

# 1. Install/ensure a runtime from Python (logs/progress go to stderr)
aigametools.deps.ensure("pipertts")

# 2. Search asset history (from previous jobs/scripts)
previous = aigametools.assets.latest(type="model", capability="model")
if previous:
    print("found history asset:", previous.job_id, previous.name, previous.capabilities)
    # Use it directly as input to a new job (no manual download/re-upload)
    job = aigametools.mesh.lod(mesh=previous, levels=2, quiet=True)
    # Ask the CLI to save the new LOD to the host after the run
    aigametools.download(job, dest="outputs/hero_lod.glb")

# 3. Generate speech and download a trimmed version to the host project root
speech = aigametools.audio.speak(text="Ready for export.", language="en", quiet=True)
trimmed = run.ffmpeg(
    input=speech.artifacts[0].path,
    output="outputs/voice_trimmed.wav",
    args=["-ss", "0", "-t", "2.0", "-af", "loudnorm"],
    quiet=True,
)
# dest is relative to the CLI output root (cwd by default; override with -o DIR/)
aigametools.download(trimmed, dest="assets/voice_trimmed.wav")
run.publish("outputs/voice_trimmed.wav", type="audio", title="Trimmed voice")
print("downloaded requests:", aigametools.downloads.list())
