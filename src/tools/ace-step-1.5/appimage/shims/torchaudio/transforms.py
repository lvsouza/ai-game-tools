"""Minimal torchaudio.transforms shim."""

from __future__ import annotations

import torch

from . import functional


class Resample(torch.nn.Module):
    def __init__(self, orig_freq: int, new_freq: int, **kwargs):
        super().__init__()
        self.orig_freq = int(orig_freq)
        self.new_freq = int(new_freq)
        self.kwargs = kwargs

    def forward(self, waveform: torch.Tensor) -> torch.Tensor:
        return functional.resample(waveform, self.orig_freq, self.new_freq, **self.kwargs)
