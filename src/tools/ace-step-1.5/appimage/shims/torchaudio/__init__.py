"""Minimal torchaudio shim backed by soundfile + torch.

ACE-Step imports torchaudio for audio load/save/resample, but this CPU-only build
does not install torchaudio (it is not needed for the CPU inference path). This
shim provides the small surface the project uses (load, save, info,
functional.resample, transforms.Resample) using soundfile and torch.

It is placed in ``src/shims`` and picked up first via PYTHONPATH.
"""

from __future__ import annotations

import os
import subprocess
import tempfile

import numpy as np
import torch

from . import functional, transforms

__version__ = "2.11.1+rocm-shim"

_BACKEND = "soundfile"


class AudioInfo:
    def __init__(self, sample_rate: int, num_frames: int, num_channels: int,
                 bits_per_sample: int = 16, encoding: str = "PCM_S"):
        self.sample_rate = sample_rate
        self.num_frames = num_frames
        self.num_channels = num_channels
        self.bits_per_sample = bits_per_sample
        self.encoding = encoding


def info(uri, **kwargs) -> AudioInfo:
    import soundfile as sf

    i = sf.info(str(uri))
    return AudioInfo(i.samplerate, i.frames, i.channels, 16, i.format)


def load(uri, frame_offset: int = 0, num_frames: int = -1, normalize: bool = True,
         channels_first: bool = True, format=None, **kwargs):
    import soundfile as sf

    data, sr = sf.read(str(uri), dtype="float32", always_2d=True)
    if frame_offset:
        data = data[frame_offset:]
    if num_frames and num_frames > 0:
        data = data[:num_frames]
    tensor = torch.from_numpy(np.ascontiguousarray(data)).T  # [channels, samples]
    if not channels_first:
        tensor = tensor.T
    return tensor, sr


def _save_ffmpeg(path: str, data: np.ndarray, sr: int, fmt: str) -> None:
    import soundfile as sf

    fd, tmp = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        sf.write(tmp, data, sr, format="WAV")
        codec = {
            "mp3": "libmp3lame",
            "aac": "aac",
            "m4a": "aac",
            "opus": "libopus",
        }.get(fmt, fmt)
        subprocess.run(
            ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
             "-i", tmp, "-codec:a", codec, path],
            check=True,
        )
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def save(uri, src, sample_rate: int, channels_first: bool = True, format=None,
         backend=None, **kwargs) -> None:
    import soundfile as sf

    if not isinstance(src, torch.Tensor):
        src = torch.as_tensor(src)
    t = src.detach().cpu().float()
    if channels_first and t.dim() == 2:
        data = t.T.numpy()
    else:
        data = t.numpy()

    ext = os.path.splitext(str(uri))[1].lower().lstrip(".")
    fmt = (format or ext or "wav").lower()
    if fmt in ("wav", "wave", "flac", "ogg", "oga", "opus"):
        sfmt = "OGG" if fmt in ("ogg", "oga", "opus") else fmt.upper()
        try:
            sf.write(str(uri), data, int(sample_rate), format=sfmt)
            return
        except Exception:
            if fmt not in ("opus",):
                raise
    _save_ffmpeg(str(uri), data, int(sample_rate), fmt)


def set_audio_backend(backend: str) -> None:
    global _BACKEND
    _BACKEND = backend


def get_audio_backend() -> str:
    return _BACKEND


def list_audio_backends():
    return ["soundfile"]
