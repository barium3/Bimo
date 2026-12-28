"""Joint generic and reference-conditioned handwriting from scratch."""
import torch
from torch import nn
from torch.nn import functional as F
from .layers import D, K, Block, positions
from .encoder import Style


class Model(nn.Module):
    def __init__(self, vocab_size):
        super().__init__()
        self.style = Style()
        self.glyph_style = nn.Linear(128, D)
        self.page_style = nn.Linear(128, 192)
        self.text = nn.Sequential(nn.Embedding(vocab_size, D), nn.LayerNorm(D), nn.Linear(D, D))
        self.slots = nn.Parameter(torch.randn(1, 12, D)*.1)
        self.plan_block = Block(D)
        self.norm = nn.LayerNorm(D)
        self.motion = nn.Linear(5, D)
        self.layers = nn.ModuleList(Block(D, i % 2 == 1) for i in range(6))
        self.memory = nn.Sequential(nn.Linear(38, 192), nn.GELU(), nn.Linear(192, 192))
        self.future = nn.Linear(D, 192, bias=False)
        self.completed = nn.Sequential(nn.LayerNorm(D), nn.Linear(D, 192))
        self.stream = nn.ModuleList([Block(192) for _ in range(3)])
        self.couple = nn.Sequential(nn.LayerNorm(192), nn.Linear(192, D))
        self.head = nn.Sequential(nn.LayerNorm(D), nn.Linear(D, 3+10*K))
        self.place = nn.Sequential(nn.LayerNorm(384), nn.Linear(384, 192), nn.GELU(), nn.Linear(192, 5))
        self.horizon = nn.Sequential(nn.LayerNorm(D), nn.Linear(D, 4))

    def condition(self, b):
        if 'ref' not in b:
            return self.style.generic.expand(len(b['labels']), -1), None, None
        real, u = self.style(b['ref'], b['valid'])
        return torch.where(b['styled'][:, None], real, self.style.generic), real, u

    def plan(self, labels, code=None):
        if code is None:
            code = self.style.generic.expand(len(labels), -1)
        c = self.text(labels)
        p = self.norm(self.plan_block(
            self.slots+(c+self.glyph_style(code)[:, None]).flatten(0, 1)[:, None, :]))
        return p, self.future(F.pad(c[:, 1:], (0, 0, 0, 1)))+self.page_style(code)[:, None]

    def forward(self, b, code=None):
        if code is None:
            code = self.condition(b)[0]
        B, G, T, _ = b['hist'].shape
        plan, future = self.plan(b['labels'], code)
        x = b['hist'].flatten(0, 1)
        h = self.motion(x*x.new_tensor([1, 1, 16, 16, 1])) + \
            plan.mean(1, keepdim=True)+.18*positions(T, D, x.device)
        for i, blk in enumerate(self.layers[:4]):
            h = blk(h, plan if i % 2 else None, causal=True)
        # End state has read every point in its own glyph. Shift BEFORE mixing.
        end = h.gather(1, b['n'].reshape(-1, 1, 1).expand(-1, 1, D))
        done = self.completed(end).reshape(B, G, 192)
        past = F.pad(done[:, :-1], (0, 0, 1, 0))
        z = self.memory(torch.cat([b['mem'], torch.asinh(b['previous'])], 2))+future+past
        z = z+.12*positions(G, 192, x.device)
        for blk in self.stream:
            z = blk(z, causal=True)
        h = h+self.couple(z).flatten(0, 1)[:, None]
        for i, blk in enumerate(self.layers[4:]):
            h = blk(h, plan if i % 2 else None, causal=True)
        out = self.head(h).float().reshape(B, G, T, -1)
        landing = self.place(torch.cat([z, done], 2)).float()
        return out, landing, self.horizon(h).float().reshape(B, G, T, 2, 2)

    def loss(self, b, paired=False):
        code, real, features = self.condition(b)
        out, land, look = self(b, code)
        s = b['state']
        ce = F.cross_entropy(out[..., :3].reshape(-1, 3), s.flatten(),
                             ignore_index=3, reduction='none').view_as(s)
        lift = s == 1
        p = torch.where(lift[..., None], out[..., 3+5*K:], out[..., 3:3+5*K]).unflatten(-1, (K, 5))
        target = b['delta']*torch.where(lift, 2., 16.)[..., None]
        ls = p[..., 3:].clamp(-5, 3)
        ll = p[..., 0].log_softmax(-1)-ls.sum(-1)-1.837877-.5 * \
            ((target.unsqueeze(-2)-p[..., 1:3])*torch.exp(-ls)).square().sum(-1)
        off = (b['n']+1).cumsum(1)-b['n']-1
        t = torch.arange(s.shape[-1], device=s.device)
        weight = torch.where((off[..., None]+t) < b['cut'][:, None, None], .35, 1.)
        ink = (s < 2)*weight
        motion = -(ll.logsumexp(-1)*ink).sum()/ink.sum()
        state = (ce*weight).sum()/((s != 3)*weight).sum()
        # Longer-horizon spatial displacements are supervised by the actual recording.
        # No straightness, pen-count preference or font teacher.
        horizon = out.new_zeros(())
        pos = b['delta'].cumsum(2)
        for j, k in enumerate([4, 12]):
            if pos.shape[2] <= k:
                continue
            truth = pos[:, :, k-1:-1]-b['hist'][:, :, :-k, :2]
            mask = ink[:, :, k-1:-1]
            err = F.smooth_l1_loss(look[:, :, :-k, j], truth, beta=.15, reduction='none').mean(-1)
            horizon = horizon+(err*mask).sum()/mask.sum().clamp_min(1)
        if s.shape[1] > 1:
            br = b['br'][:, :-1].bool()
            v = land[:, :-1]
            wrap = F.binary_cross_entropy_with_logits(v[..., 0], br.float())
            pred = torch.where(br[..., None], v[..., 3:], v[..., 1:3])
            place = F.smooth_l1_loss(pred, b['jump'][:, :-1], beta=.25)
            # Penalize buildup of landing errors over several predicted advances
            # within the same line. No straightening a writer's natural baseline.
            err = pred-b['jump'][:, :-1]
            cum = F.pad(err.cumsum(1), (0, 0, 1, 0))
            count = F.pad(br.float().cumsum(1), (1, 0))
            drift = out.new_zeros(())
            for k in [4, 12]:
                if s.shape[1] <= k:
                    continue
                same = (count[:, k:] == count[:, :-k]).float()
                dev = (cum[:, k:]-cum[:, :-k])/(k**.5)
                u = F.smooth_l1_loss(dev, torch.zeros_like(dev), beta=.25, reduction='none').mean(2)
                drift = drift+(same*u).sum()/same.sum().clamp_min(1)
        else:
            place = wrap = drift = land.sum()*0
        total = motion+2*state+.5*place+.20*wrap+.15*horizon+.12*drift
        contrast = rank = smooth = total.new_zeros(())
        if self.training and features is not None:
            contrast = self.style.contrast(features, b['group'])
            if paired and len(real) > 1:
                # Compare the same content under correct, wrong and interpolated references.
                k = min(len(real), max(2, 16//s.shape[1]))
                sub = {key: v[:k] for key, v in b.items()}
                a = real[:k]
                z = a.roll(1, 0)
                usable = (b['group'][:k] != b['group'][:k].roll(1)).float()
                truth = self(sub, a)[0]
                wrong = self(sub, z)[0]
                middle = self(sub, (a+z)*.5)[0]
                mask = ink[:k]

                def nll(v):
                    mix = torch.where(lift[:k, ..., None], v[..., 3+5*K:],
                                      v[..., 3:3+5*K]).unflatten(-1, (K, 5))
                    sd = mix[..., 3:].clamp(-5, 3)
                    l = mix[..., 0].log_softmax(-1)-sd.sum(-1)-.5*((target[:k].unsqueeze(-2) -
                                                                    mix[..., 1:3])*torch.exp(-sd)).square().sum(-1)
                    logp = l.logsumexp(-1)+v[..., :3].log_softmax(-1).gather(-1,
                                                                             s[:k].clamp_max(2)[..., None]).squeeze(-1)
                    return -(logp*mask).sum((1, 2))/mask.sum((1, 2)).clamp_min(1)
                rank = ((nll(truth)-nll(wrong)+.025).relu()*usable).sum()/usable.sum().clamp_min(1)

                def stats(v):
                    mix = v[..., 3:].unflatten(-1, (2, K, 5))
                    mean = (mix[..., 0].softmax(-1).unsqueeze(-1)*mix[..., 1:3].tanh()).sum(-2)
                    return torch.cat([v[..., :3].softmax(-1), mean.flatten(-2)], -1)
                dist = (stats(middle)-.5*(stats(truth.detach())+stats(wrong.detach()))).square().mean(-1)
                smooth = (dist*mask).sum()/mask.sum().clamp_min(1)
            total = total+.025*contrast+.25*rank+.1*smooth
        return total, torch.stack([total, motion, state, place, wrap, horizon, drift, contrast, rank, smooth]).detach()
