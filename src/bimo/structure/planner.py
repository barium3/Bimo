"""Shared planner. The regression matrix is reconstructed in memory."""
import torch
from torch import nn
from torch.nn import functional as F
from ..syntax import OPS
from .features import Lexicon, coord, normalize


def teachers(m, indices, code):
    with torch.no_grad():
        h = torch.cat([m.plan(ids[:, None], code.expand(len(ids), -1))[0]
                       for ids in indices.split(256)])
        return coord(h, m)


RIDGE = .48


class Bank:
    """Reconstructable native support index. Only the neural combiner is shipped."""

    def __init__(self, m, symbols, code, training=False):
        self.h = h = teachers(m, torch.tensor(symbols.indices), code)
        self.lex = lex = Lexicon(symbols)
        rows, z, metadata = lex.records(symbols.native, True)
        X = lex.encode(rows, range(6))
        xd = X.double()
        K = xd@xd.T
        K.diagonal().add_(RIDGE)
        A = torch.cholesky_inverse(torch.linalg.cholesky(K))
        U = A@h.flatten(1).double()
        self.coef = (xd.T@U).float()
        if training:
            # Exact deletion of the query's own teacher plan from each signal,
            # via the rank-one update of the joint regularized normal equation.
            self.ax = (A@xd).float()
            self.err = (U/A.diagonal()[:, None]).float()
            self.records = (rows, z, metadata)
            # Direct row exclusion check using the dual system on one native label.
            j = min(147, len(X) - 1)
            sub = torch.arange(len(X)) != j
            k = K[sub][:, sub]
            independent = K[j,
                            sub]@torch.cholesky_solve(h[sub].flatten(1).double(), torch.linalg.cholesky(k))
            our = h[j].flatten()-self.err[j]
            self.check = (independent-our).abs().max().item()
            assert self.check < 2.e-5

    def inputs(self, cs, training=False):
        if training:
            assert cs == self.lex.native
            rows, z, metadata = self.records
        else:
            rows, z, metadata = self.lex.records(cs)
        return self.project(rows, z, metadata, training)

    def project(self, rows, z, metadata, training=False):
        signals = []
        ref = self.lex.center(self.h, z, training)
        for i in range(6):
            f = self.lex.encode(rows, [i])
            ids = torch.where(f.abs().sum(0) > 0)[0]
            u = f[:, ids]
            out = u@self.coef[ids]
            if training:
                delta = (u*self.ax[:, ids]).sum(1, keepdim=True)
                out -= delta*self.err
            signals.append(out.view(len(rows), 12, 320))
        if training:
            err = (sum(signals).flatten(1)-(self.h.flatten(1)-self.err)).abs().max().item()
            assert err < 3.e-5, err
        signals[0] -= ref
        return (torch.stack([ref, *signals], 1), z), metadata


class Planner(nn.Module):
    """A shared role-sensitive planner over native evidence, with independent mean/local heads."""

    def __init__(self):
        super().__init__()
        features = len(OPS)+1+3+12+12+3
        self.gate = nn.Sequential(nn.Linear(features, 96), nn.SiLU(), nn.Linear(96, 80),
                                  nn.SiLU(), nn.Linear(80, 12*8+8))
        nn.init.zeros_(self.gate[-1].weight)
        nn.init.zeros_(self.gate[-1].bias)
        self.up = nn.Linear(320, 64, bias=False)
        self.down = nn.Linear(64, 320, bias=False)
        nn.init.zeros_(self.down.weight)
        self.role = nn.Linear(96, 64, bias=False)
        self.source = nn.Linear(320, 48, bias=False)
        self.target = nn.Linear(48, 320, bias=False)
        nn.init.zeros_(self.target.weight)
        self.register_buffer('pref', torch.tensor(
            [.05, 0, .12, .32, .05, .25, 0, -.17, .1, -.13, -.42, 0])[None, :, None])

    def forward(self, inputs, z):
        ref, t = inputs[:, 0], inputs[:, 1:]
        sigma = (1.-ref.square().mean(-1, keepdim=True)).clamp_min(.025).sqrt()
        u = t/sigma[:, None]
        mu = u.mean(2)
        rms = u.square().mean((2, 3)).clamp_min(1e-8).sqrt()
        norms = mu.square().mean(2).clamp_min(1e-8).sqrt()
        cos = F.normalize(mu, dim=2)
        sim = torch.stack([(cos[:, a]*cos[:, b]).sum(1) for a, b in ((1, 2), (1, 4), (2, 4))], 1)
        obs = torch.cat([z, rms, norms, sim], 1)
        hidden = self.gate[:2](obs)
        logits = self.gate[2:](hidden).view(len(z), 13, 8)
        g = torch.exp(.86*torch.tanh(logits[:, :12, :6]))
        mean = torch.exp(.78*torch.tanh(logits[:, 12:, :6]))
        a, b, c, d, e, f = u.unbind(1)
        v = [a, b*(1+.65*self.pref), c*(1-.65*self.pref), d, e, f]
        y = sum(v[j]*g[:, :, j:j+1] for j in range(6))
        own = mu.transpose(1, 2)*mean
        avg = own.sum(-1)[:, None]
        # Cross-layout transfer in the mean trajectory; retain distinct slot details.
        corr = self.down(self.up(avg)*torch.tanh(self.role(hidden[:, None])))
        y = y+(.5+.25*torch.tanh(logits[:, 12:, 6:7]))*(avg-y.mean(1, keepdim=True))+corr
        y = y+self.target(self.source(y-y.mean(1, keepdim=True)))*.5
        mag = .90+.34*torch.tanh(logits[:, :12, 6:7]+logits[:, 12:, 7:8])
        delta = normalize(y)*mag*sigma
        core = delta.mean(1, keepdim=True)
        return F.layer_norm(ref+core+(delta-core)*(1+.30*torch.tanh(logits[:, :12, 7:8])), (320,))
