"""Speech -> FFmpeg trim/normalize step -> publish."""
import aigametools
from aigametools import run

speech = aigametools.audio.speak(
    text="Welcome to your new game asset.",
    language="en",
    length_scale=1.0,
    quiet=True,
)
trimmed = run.ffmpeg(
    input=speech.artifacts[0].path,
    output="outputs/speech_trimmed.wav",
    args=["-ss", "0", "-t", "2.5", "-af", "loudnorm"],
    quiet=True,
)
print("speech:", speech.status, speech.artifacts[0].name)
print("trimmed:", trimmed.status, trimmed.artifacts[0].path)
run.publish("outputs/speech_trimmed.wav", type="audio", title="Trimmed speech")
