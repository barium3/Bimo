import torch
from torch import nn
from torch.nn import functional as F


class Style(nn.Module):
    """Pool every observed pen point. IDs never enter the generative path."""

    def __init__(self):
        super().__init__()
        self.inp = nn.Linear(7, 48)
        self.conv = nn.Sequential(nn.Conv1d(48, 64, 5, padding=2), nn.GELU(),
                                  nn.Conv1d(64, 96, 5, padding=2, dilation=1), nn.GELU())
        self.project = nn.Sequential(nn.LayerNorm(192), nn.Linear(192, 192),
                                     nn.GELU(), nn.Linear(192, 128))
        self.norm = nn.LayerNorm(128)
        self.generic = nn.Parameter(torch.randn(128)*.05)

    def forward(self, x, valid):
        b, r, t, _ = x.shape
        mask = valid.flatten(0, 1)[..., None]
        x = x.flatten(0, 1)
        pos = torch.arange(t, device=x.device).view(1, t, 1)
        y = torch.cat([x*x.new_tensor([1., 1., 8., 8., 1.]), x[:, :, 4:].cumsum(1)/16,
                       pos.expand(len(x), -1, -1)/128], -1)
        h = self.conv(F.pad((self.inp(y)*mask).transpose(1, 2), (0, 2)))[:, :, :t].transpose(1, 2)
        mean = (h*mask).sum(1)/mask.sum(1).clamp_min(1)
        peak = h.masked_fill(~mask, -1e4).amax(1)
        u = self.project(torch.cat([mean, peak], 1)).view(b, r, 128)
        return self.norm(u.mean(1)), u

    def contrast(self, u, group):
        # Symmetric cross-reference retrieval. Repeated writers are positives.
        a, b = F.normalize(self.norm(u.reshape(len(u), 2, -1, 128).mean(2)).float(), dim=-1).unbind(1)
        sim = (a@b.T)/.09
        pos = group[:, None] == group[None, :]

        def loss(t):
            return (torch.logsumexp(t, 1)-torch.logsumexp(t.masked_fill(~pos, -1e4), 1)).mean()
        return (loss(sim)+loss(sim.T))*.5
