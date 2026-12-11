"""Minimal torchaudio.functional shim."""

from __future__ import annotations

import torch
import torch.nn.functional as F


def resample(waveform: torch.Tensor, orig_freq: int, new_freq: int,
             lowpass_filter_width: int = 6, rolloff: float = 0.99,
             resampling_method: str = "sinc_interp_hann", beta=None,
             **kwargs) -> torch.Tensor:
    if int(orig_freq) == int(new_freq):
        return waveform
    x = waveform
    squeeze = False
    if x.dim() == 1:
        x = x.unsqueeze(0)
        squeeze = True
    out_len = max(1, int(round(x.shape[-1] * float(new_freq) / float(orig_freq))))
    y = F.interpolate(x.unsqueeze(1), size=out_len, mode="linear", align_corners=False).squeeze(1)
    return y.squeeze(0) if squeeze else y


def gain(waveform: torch.Tensor, gain_db: float, **kwargs) -> torch.Tensor:
    return waveform * (10.0 ** (gain_db / 20.0))
