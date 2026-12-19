# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later

import torch


def compute_psnr(x, y, data_range: float = 2, eps: float = 1e-7):

    mse = torch.mean((x - y) ** 2)
    psnr = 10 * torch.log10(data_range / (mse + eps))

    return psnr

