"""Causal page decoding. The stream cache spans glyphs, the motion cache does not."""
import numpy as np
import torch

from ..errors import BimoError
from ..prefix import LIMIT
from .decoder import stream_step
from .layers import D, K, positions


def lookahead(net, code, rows, vocab):
    """Only native next glyphs have a text embedding. Keep style in all cases."""
    native = [j for j, row in enumerate(rows) if j and row["via"] == "native"]
    future = code.new_zeros(1, len(rows), D)
    if native:
        ids = torch.tensor([vocab[rows[j]["char"]] for j in native])
        future[0, [j-1 for j in native]] = net.text(ids)
    return net.future(future) + net.page_style(code[None])[:, None]


def _history(totals, origin, line_start, prev_start):
    # Running sums of the eight training-time geometry features. Read only
    # completed glyphs, in the same four ranges as the page training window.
    j = len(totals) - 1
    out = np.zeros((4, 9), dtype=np.float32)
    for dest, (lo, hi) in zip(out, [(max(0, j-1), j), (line_start, j),
                                     (prev_start, line_start), (0, j)]):
        if hi > lo:
            mean = (totals[hi] - totals[lo]) / (hi-lo)
            mean[:6] = np.arcsinh(mean[:6] - np.tile(origin, 3))
            dest[:8] = mean
            dest[8] = np.log1p(hi-lo)
    return torch.from_numpy(out.ravel())


def _trace(net, plan, delta, pos, origin, ink, fixed):
    """Teacher-force exactly the supplied points, then run greedy decoding."""
    cache = {}
    x = plan.new_zeros(5)
    scales = plan.new_tensor([1, 1, 16, 16, 1])
    mean = plan.mean(1, keepdim=True)
    src = np.asarray(ink, dtype=np.float32)
    trace = []
    cap = False
    for t in range(LIMIT + 1):
        h = net.motion(x.view(1, 1, 5) * scales) + mean + pos[t]
        for i, block in enumerate(net.layers):
            if i == 4:
                last = h
                h = h + delta
            h = stream_step(block, h, cache, plan if i % 2 else None)
        y = net.head(h)[0, 0]
        if t < len(src):
            xy = torch.from_numpy(src[t, :2] - origin)
            x = torch.cat([xy, xy - x[:2], torch.tensor([src[t, 2]])])
        else:
            mode = int(y[:3].argmax()) if t else 1
            if fixed or mode == 2:
                break
            if t == LIMIT:
                cap = True
                break
            mix = y[3:].view(2, K, 5)[mode]
            d = mix[mix[:, 0].argmax(), 1:3] / (2 if mode else 16)
            if not t:
                d = torch.zeros(2)
            x = torch.cat([x[:2] + d, d, x.new_tensor([mode])])
        trace.append(x)
    a = torch.stack(trace).numpy()
    xy = a[:, :2] + origin
    if ink:
        xy[:len(src)] = src[:, :2]
    return xy, a[:, 4], net.completed(last), cap


def draw_page(net, plans, future, rows, prefix, partial, style):
    pos = .18 * positions(LIMIT+2, D, 'cpu')
    page_pos = .12 * positions(len(rows), 192, 'cpu')
    frames = {}
    done = plans.new_zeros(1, 1, 192)
    totals = [np.zeros(8, dtype=np.float64)]
    origin = np.zeros(2, dtype=np.float32)
    previous = origin
    line = line_start = prev_start = 0
    for j, row in enumerate(rows):
        supplied = j < len(prefix)
        ink = prefix[j]["ink"] if supplied else []
        fixed = supplied and not (partial and j == len(prefix)-1)
        if supplied:
            line = prefix[j]["row"]
            origin = np.asarray(ink[0][:2], dtype=np.float32)
        if j and line != rows[j-1]["row"]:
            prev_start, line_start = line_start, j
        if j == line_start:
            line_origin = origin
        memory = _history(totals, origin, line_start, prev_start)
        diff = torch.from_numpy(origin - previous if j else np.zeros(2, dtype=np.float32))
        context = torch.cat([memory, diff.asinh()]).view(1, 1, -1)
        z = net.memory(context) + future[:, j:j+1] + done
        z = z + page_pos[j]
        for block in net.stream:
            z = stream_step(block, z, frames)
        xy, starts, done, cap = _trace(net, plans[j:j+1], net.couple(z), pos, origin, ink, fixed)
        landing = net.place(torch.cat([z, done], 2))[0, 0]
        if not np.isfinite(xy).all() or not torch.isfinite(landing).all():
            raise BimoError("行文数值异常，请检查前缀和风格坐标", code="numeric_error",
                            unit=j+1, token=row["char"])
        geometry = np.r_[xy.min(0), xy.max(0), xy[-1], len(xy)/50, starts.sum()/8]
        totals.append(totals[-1] + geometry)
        points = np.column_stack([xy, starts]).tolist()
        points[:len(ink)] = ink
        row.update(ink=points, given=len(ink), row=line, cap=cap, style=style)
        previous = origin
        if j + 1 >= len(prefix):
            if landing[0] > 0:
                line += 1
                origin = line_origin + landing[3:].numpy()
            else:
                origin = origin + landing[1:3].numpy()
    return rows
