"""Inference-only PyTorch replacement for vc_reader zscore_nonzero.
Matches the population, zero mask, epsilon and double accumulation contract.
No model parameters are changed.
"""

import torch


class Normalize:
    def __init__(self, mode, nonzero, eps):
        if mode != "zscore" or nonzero is not True:
            raise ValueError("Only WSM v3 nonzero z-score supported")
        self.eps = eps

    def batch(self, x):
        if x.ndim != 5 or x.size(1) != 1:
            raise ValueError(x.shape)
        v = x.double()
        dims = (2, 3, 4)
        nonzero = v != 0
        n = nonzero.sum(dims, keepdim=True).clamp_min(1)
        centered = torch.where(nonzero, v - v.sum(dims, keepdim=True) / n, 0.0)
        sd = (centered.square().sum(dims, keepdim=True) / n).sqrt().clamp_min(self.eps)
        return (centered / sd).float()
