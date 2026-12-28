"""Reference planner training using precomputed or regenerated native trajectories."""
import argparse
import json
from pathlib import Path
import time

import numpy as np
import torch
from torch.nn import functional as F
from safetensors.torch import save_file

from bimo.resources import Resources
from bimo.model.decoder import draw, positions, stream_step
from bimo.model.weights import backbone
from bimo.structure.features import apply
from bimo.structure.planner import Bank, Planner
from bimo.structure.symbols import Symbols


@torch.no_grad()
def teacher_traces(m, vocab, symbols, cache=None):
    # Use the learned training-time condition for distillation. This is separate
    # from the single default coordinate supplied to the public API at inference.
    if cache is not None:
        with np.load(cache, allow_pickle=False) as v:
            if list(vocab) != v["chars"].tolist():
                raise ValueError("Unexpected vocabulary")
            x, off, cap = v["ink"], v["off"], v["cap"]
            seq = [torch.from_numpy(x[off[i]:off[i+1]].copy()) for i in symbols.indices]
            valid = [j for j, i in enumerate(symbols.indices) if not cap[i]]
    else:
        samples = []
        for ids in torch.arange(len(vocab)).split(240):
            code = m.style.generic
            plans = m.plan(ids[:, None])[0]
            samples.extend(draw(m, plans, code=code))
        seq = [torch.from_numpy(samples[i]["ink"]) for i in symbols.indices]
        valid = [j for j, i in enumerate(symbols.indices) if not samples[i]["cap"]]
    return valid, seq


def history(items):
    length = torch.tensor([len(q) for q in items])
    b = len(items)
    t = length.max().item()+1
    hist = torch.zeros(b, t, 5)
    for j, q in enumerate(items):
        hist[j, 1:1+len(q), :2] = q[:, :2]
        hist[j, 1:1+len(q), 4] = q[:, 2]
    hist[:, 1:, 2:4] = torch.diff(hist[:, :, :2], dim=1)*16
    state = hist[:, :, 4].long().roll(-1, 1)
    state[torch.arange(b), length] = 2
    ok = (torch.arange(t)[None] <= length[:, None]) & (torch.arange(t)[None] > 0)
    target = hist[:, :, 2:4].roll(-1, 1)/torch.where(state[:, :, None] == 1, 8., 1.)
    return hist, ok, state, target


def decode_teacher(m, p, h, delta):
    x = m.motion(h)+p.mean(1, keepdim=True)+.18*positions(h.size(1), 320, 'cpu')
    for i, block in enumerate(m.layers):
        if i == 4:
            x = x+delta
        x = block(x, p if i % 2 else None, causal=True)
    return m.head(x)


def motion_loss(m, p, data, delta):
    h, mask, labels, t = data
    out = decode_teacher(m, apply(p, m), h, delta)
    move = (labels < 2) & mask
    state = F.cross_entropy(out[:, :, :3][mask], labels[mask], reduction='none')
    weights = torch.where(labels[mask] > 0, 2., 1.)
    joint = out[..., 3:][move].view(-1, 2, 24, 5)
    q = joint[torch.arange(len(joint)), labels[move]]
    amp = q[:, :, 3:].clamp(-5, 3)
    ll = F.log_softmax(q[:, :, 0], -1)-amp.sum(-1)-1.837877-.5 * \
        ((t[move][:, None, :]-q[:, :, 1:3])*torch.exp(-amp)).square().sum(-1)
    err = -torch.logsumexp(ll, -1)
    # Robustify large displacements at the start of strokes.
    return (state*weights).mean()+.38*(8*torch.tanh(err/8)).mean()


def loss(p, q, ref):
    u, v = p-ref, q-ref
    a = u.mean(1, keepdim=True)
    b = v.mean(1, keepdim=True)
    def compare(x, y): return 1.-F.cosine_similarity(x.flatten(1), y.flatten(1)).mean()
    identity = compare(a, b)
    residual = compare(u-a, v-b)
    cost = (p-q).square().mean()/v.square().mean().clamp_min(.015)
    special = compare(u[:, [7, 9, 10]], v[:, [7, 9, 10]])
    simil = F.normalize(a[:, 0], dim=-1)@F.normalize(b[:, 0], dim=-1).T
    distinguish = F.cross_entropy(simil*14., torch.arange(len(p)))
    return .34*identity+.23*residual+.30*cost+.13*special+.027*distinguish


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets", required=True, type=Path)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--teacher-cache", type=Path)
    args = parser.parse_args()
    args.run.mkdir(parents=True, exist_ok=False)
    assets = Resources(args.assets)
    torch.set_num_threads(1)
    torch.manual_seed(387601)
    begin = time.monotonic()
    m, vocab = backbone(assets)
    symbols = Symbols(assets, vocab)
    native = symbols.native
    b = Bank(m, symbols, m.style.generic, training=True)
    print('features', len(b.lex.lookup), 'direct deletion error',
          b.check, 'elapsed', round(time.monotonic()-begin, 1))
    (signals, z), info = b.inputs(native, True)
    y = b.h
    net = Planner()
    optimizer = torch.optim.AdamW(net.parameters(), lr=.002, weight_decay=.045)
    assert set(map(id, net.parameters())).isdisjoint(map(id, m.parameters()))
    count = sum(w.numel() for w in net.parameters())
    assert set(b.lex.ts).issubset(native) and set(b.lex.syms).issubset(native)
    print('native labels', len(info), 'fit', signals.shape, 'learned', count)
    logs = []

    def epoch(batches, lr, mode):
        for g in optimizer.param_groups:
            g['lr'] = lr
        totals = np.zeros(3)
        net.train()
        for ids in batches:
            optimizer.zero_grad(set_to_none=True)
            x = signals[ids]
            pred = net(x, z[ids])
            base = loss(pred, y[ids], x[:, 0])
            if mode:
                h = history([seq[i] for i in ids])
                behavior = motion_loss(m, pred, h, delta)
                objective = base+.34*behavior
            else:
                behavior = base.new_zeros(())
                objective = base
            assert torch.isfinite(objective)
            objective.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), .60, error_if_nonfinite=True)
            optimizer.step()
            totals += np.array([base.item()*len(ids), behavior.item()*len(ids), len(ids)])
        n = int(totals[2])
        record = dict(epoch=len(logs)+1, lr=lr, mode='motion' if mode else 'plan', n=n,
                      objective=totals[0]/n, behavior=totals[1]/n, elapsed=round(time.monotonic()-begin, 1))
        logs.append(record)
        print(json.dumps(record), flush=True)
    # Fixed recipe. No selection on generated OOVs.
    for i in range(24):
        epoch(torch.randperm(len(y)).split(128), .00023+.0019*(1+np.cos(i*np.pi/24))/2, False)
    valid, seq = teacher_traces(m, vocab, symbols, args.teacher_cache)
    with torch.no_grad():
        v = (m.memory(torch.zeros(1, 38))+m.page_style(m.style.generic)+.12 *
             positions(1, 192, 'cpu'))[:, None, :]
        cache = {}
        for layer in m.stream:
            v = stream_step(layer, v, cache)
        delta = m.couple(v)
    print('distilling native Bimo pen states and movement', len(valid), 'no capped teachers')
    for i in range(2):
        order = sorted(valid, key=lambda j: len(seq[j]))
        batches = torch.tensor(order).split(32)
        epoch([batches[j] for j in torch.randperm(len(batches))], (.00048, .00017)[i], True)
    assert all(not p.requires_grad and p.grad is None for p in m.parameters())
    save_file(net.state_dict(), args.run/"planner.safetensors")
    stats = dict(epochs=logs, native=len(native), motion=len(valid), parameters=count,
                 leave_one_out_error=b.check, seed=387601)
    (args.run/"training.json").write_text(json.dumps(stats, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
