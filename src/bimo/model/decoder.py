import torch
from torch.nn import functional as F
from .layers import positions, D, K


def heads(x):
    return x.unflatten(-1, (-1, 64)).transpose(1, 2)


def stream_step(blk, h, cache, plan=None):
    norm = blk.norm(h)
    q = heads(blk.att.q(norm))
    k, v = map(heads, blk.att.kv(norm).chunk(2, -1))
    if blk in cache:
        old = cache[blk]
        k = torch.cat([old[0], k], 2)
        v = torch.cat([old[1], v], 2)
    cache[blk] = (k, v)
    att = F.scaled_dot_product_attention(q, k, v)
    h = h+blk.att.out(att.transpose(1, 2).flatten(2))
    if plan is not None:
        h = h+blk.read(blk.pre(h), plan)
    return h+blk.ff(h)


def _attention(q, k, v):
    return F.scaled_dot_product_attention(q[:, :, None, :], k, v)[:, :, 0, :].flatten(1)


def _packed(net):
    return [(torch.cat((m.att.q.weight, m.att.kv.weight)),
             torch.cat((m.att.q.bias, m.att.kv.bias))) for m in net.layers]


def _glyph(net, packed, plan, delta, pos, limit):
    """Cache projected plans and self-attention keys/values for live rows only."""
    original = count = len(plan)
    device = plan.device
    heads = D // 64
    p = plan.mean(1)
    projected = torch.stack([m.read.kv(plan).reshape(count, -1, 2, heads, 64)
                             for m in net.layers if hasattr(m, 'read')])
    cross = projected.permute(0, 3, 1, 4, 2, 5).contiguous()
    del projected
    x = plan.new_zeros((count, 5))
    scales = plan.new_tensor([1, 1, 16, 16, 1])
    cap = torch.zeros(count, dtype=torch.bool, device=device)
    trace = plan.new_zeros((count, limit + 1, 3))
    ids = torch.arange(count, device=device)
    active = ids
    ends = torch.full_like(active, limit + 1)
    lengths = ends.clone()
    completed = plan.new_empty((original, D))
    allocated = min(limit+1, 96)
    kv = plan.new_empty((6, 2, count, heads, allocated, 64))
    for t in range(limit + 1):
        if t == allocated:
            nxt = min(limit+1, allocated + 96)
            more = plan.new_empty((6, 2, count, heads, nxt, 64))
            more[..., :allocated, :].copy_(kv)
            kv, allocated = more, nxt
            del more
        h = net.motion(x * scales) + p + pos[t]
        for i, block in enumerate(net.layers):
            if i == 4:
                finish = h
                h = h + delta
            qkv = F.linear(block.norm(h), *packed[i]).view(count, 3, heads, 64)
            kv[i, :, :, :, t].copy_(qkv[:, 1:].transpose(0, 1))
            k, v = kv[i, :, :, :, :t+1].unbind(0)
            h = h + block.att.out(_attention(qkv[:, 0], k, v))
            if i % 2:
                qc = block.read.q(block.pre(h)).view(count, heads, 64)
                kc, vc = cross[i//2].unbind(0)
                h = h + block.read.out(_attention(qc, kc, vc))
            h = h + block.ff(h)
        y = net.head(h)
        if not t:
            x[:, 4] = 1
            trace[:, 0, 2] = 1
            continue
        mode = y[:, :3].argmax(1)
        stopped = mode == 2
        if t == limit:
            cap[active] = (ends > t) & ~stopped
            stopped = torch.ones_like(stopped)
        now = stopped & (ends > t)
        ends.masked_fill_(now, t)
        completed[active] = torch.where(now[:, None], finish, completed[active])
        if t < limit:
            which = ids[:count]
            stroke = mode.clamp_max(1)
            mix = y[:, 3:].view(count, 2, K, 5)[which, stroke]
            d = mix[which, mix[:, :, 0].argmax(1), 1:3]
            d = d * (0.0625 + stroke[:, None] * 0.4375)
            x = torch.cat((x[:, :2] + d, d, stroke[:, None].to(d.dtype)), 1)
            trace[active, t] = x[:, [0, 1, 4]]
        # Shrink every few steps, avoiding repeated full cache copies for sparse ends.
        if t == limit or t % 8 == 0:
            keep = torch.nonzero(ends > t, as_tuple=True)[0]
            remaining = len(keep)
            if t == limit or remaining * 5 <= count * 4:
                lengths[active] = ends
                if not remaining:
                    break
                kv = kv.index_select(2, keep)
                cross = cross.index_select(2, keep)
                x, p, delta, active, ends = (v.index_select(0, keep)
                                             for v in (x, p, delta, active, ends))
                count = remaining
    return trace[:, :limit], lengths, cap, net.completed(completed)


def draw(m, p, limit=550, *, code):
    n = len(p)
    pos = .18*positions(552, 320, 'cpu')
    style = code.expand(n, -1)
    z = (m.memory(p.new_zeros(n, 38))+m.page_style(style)+.12*positions(1, 192, 'cpu'))[:, None, :]
    cache = {}
    for block in m.stream:
        z = stream_step(block, z, cache)
    tr, lens, cap, _ = _glyph(m, _packed(m), p, m.couple(z[:, 0]), pos, limit)
    if not torch.isfinite(tr).all():
        raise ValueError('笔迹数值异常，请减小风格向量的改动')
    return [dict(ink=r[:int(k)].numpy().copy(), cap=bool(b)) for r, k, b in zip(tr, lens, cap)]
