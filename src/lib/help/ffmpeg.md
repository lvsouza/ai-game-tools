# FFmpeg in Python scripts

Two ways to use FFmpeg:

1. Internal step (custom arguments):
   from aigametools import run
   run.ffmpeg(
       input="input.wav",
       output="outputs/trimmed.wav",
       args=["-ss", "0", "-t", "2.5", "-af", "loudnorm"],
   )
   The step runs in the same FIFO queue as jobs, streams logs, and returns
   artifacts. Declared outputs stay in the project and are not auto-published.

2. `audio.editor` tool (validated audio job with trim/cuts/EQ/normalize):
   import aigametools
   job = aigametools.audio.editor(
       audio="speech.wav",
       trim_start=0.0,
       trim_end=2.5,
       gain_db=0.0,
       eq_low_db=0.0,
       eq_mid_db=0.0,
       eq_high_db=0.0,
       normalize=True,
       format="wav",
   )
   It appears in job history/assets and returns the edited audio artifact.

FFmpeg is bundled in the container image (no deps install needed). Common flags:
  -ss SECONDS         start time (trim start)
  -t SECONDS          duration
  -af loudnorm        loudness normalization
  -af volume=3dB      gain
  -ar 44100 -ac 2     sample rate/channels
  -y                  overwrite (run.ffmpeg already adds -y with input/output)
See also: aigametools py --help examples audio_trim,
aigametools py --help tool audio.editor
