import math
import torch
from torch import nn
from torch.nn import functional as F

D = 320
K = 24


def positions(t, d, device):
    f = torch.arange(0, d, 2, device=device).float()
    x = torch.arange(t, device=device)[:, None]*torch.exp(-math.log(10000)*f/d)
    return torch.cat((x.sin(), x.cos()), -1)


class Attention(nn.Module):
    def __init__(self, d):
        super().__init__()
        self.d = d
        self.q = nn.Linear(d, d)
        self.kv = nn.Linear(d, 2*d)
        self.out = nn.Linear(d, d)

    def forward(self, x, context=None, mask=None, causal=False):
        if context is None:
            context = x

        def split(u):
            return u.unflatten(-1, (self.d//64, 64)).transpose(1, 2)
        q = split(self.q(x))
        k, v = self.kv(context).chunk(2, -1)
        y = F.scaled_dot_product_attention(q, split(k), split(v), attn_mask=mask, is_causal=causal)
        return self.out(y.transpose(1, 2).flatten(2))


class Block(nn.Module):
    def __init__(self, d, cross=False):
        super().__init__()
        self.norm = nn.LayerNorm(d)
        self.att = Attention(d)
        if cross:
            self.read = Attention(d)
            self.pre = nn.LayerNorm(d)
        self.ff = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, 4*d), nn.GELU(), nn.Linear(4*d, d))

    def forward(self, x, context=None, mask=None, causal=False):
        x = x+self.att(self.norm(x), mask=mask, causal=causal)
        if context is not None:
            x = x+self.read(self.pre(x), context)
        return x+self.ff(x)
