"""ROCm/CPU fallback for the `flash_attn_interface` module.

SkinTokens imports `flash_attn_func` from either `flash_attn_interface`
(FlashAttention 3) or `flash_attn` (FlashAttention 2). Both are NVIDIA CUDA
only. This shim implements the same call signature using PyTorch's
scaled_dot_product_attention, which is supported on ROCm and CPU.

Input/output layout matches the flash-attn varlen-free API:
    q, k, v: (batch, seqlen, nheads, headdim)
    returns: (out, None)  -- `None` is the softmax lse placeholder
"""

import torch
import torch.nn.functional as F


def flash_attn_func(q, k, v, *args, **kwargs):
    q = q.permute(0, 2, 1, 3)
    k = k.permute(0, 2, 1, 3)
    v = v.permute(0, 2, 1, 3)

    if q.shape[1] != k.shape[1]:
        repeat_factor = q.shape[1] // k.shape[1]
        k = k.repeat_interleave(repeat_factor, dim=1)
        v = v.repeat_interleave(repeat_factor, dim=1)

    out = F.scaled_dot_product_attention(q, k, v)
    return out.permute(0, 2, 1, 3), None
