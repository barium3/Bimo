"""Role-aware features built from a per-instance symbol table."""
from collections import Counter
import numpy as np
import torch
from torch.nn import functional as F
from ..syntax import OPS, flatten


def normalize(x, dim=-1):
    return F.normalize(x, dim=dim, eps=1e-6)*x.size(dim)**.5


def coord(p, m): return (p-m.norm.bias)/m.norm.weight
def apply(h, m): return F.layer_norm(h, (320,), m.norm.weight, m.norm.bias)


def keys(t):
    return [] if t is None else [(t[0], i, flatten(p)) for i, p in enumerate(t[1:])]


def grp(t):
    if t is None:
        return '独体'
    return {'⿰': '左右', '⿱': '上下', '⿲': '三分', '⿳': '三分', '⿻': '交叠'}.get(t[0], '包围')


def inv(x): return x.clamp_min(1.e-5).reciprocal()


class Lexicon:
    """Only structural descriptors of native characters define the feature space."""

    def __init__(self, symbols):
        self.symbols = symbols
        self.native = symbols.native
        self.ts = symbols.trees(self.native)
        self.syms = symbols.codes(self.native)
        self.idx = {c: i for i, c in enumerate(self.native)}
        self.byrole = Counter(k for t in self.ts.values() for k in keys(t))
        self.bypart = Counter(k[2] for t in self.ts.values() for k in keys(t))
        self.layouts = ['']+list(OPS)
        self.groups = {op: [i for i, c in enumerate(self.native) if self.ts.get(c, ('',))[
            0] == op] for op in self.layouts}

    def describe(self, c, t, stroke, training):
        """Joint feature vocabulary. Each group also yields a separate runtime signal."""
        op = t[0] if t else ''
        root = keys(t)
        rows = [Counter() for k in range(6)]
        layout, first, last, transfer, syntax, link = rows
        layout['global'] = 1.
        layout['layout'+op] = .62
        layout['group'+grp(t)] = .23
        support = [max(0, self.byrole[k]-int(training)) for k in root]
        known = [int(k[2] in self.idx) for k in root]
        subseen = [self.bypart[k[2]]-(sum(z[2] == k[2] for z in root) if training else 0) for k in root]
        if self.bypart[c]:
            # The same symbol may occur as a standalone child elsewhere. No
            # vocabulary entry is introduced for a whole query that is not a shared part.
            link['P'+c] = .46

        def visit(child, operator, index, side, outer, weight, level, trail):
            p = flatten(child)
            role = operator+str(index)
            side['R'+role+p] += weight
            transfer['P'+p] += .54*weight
            if level:
                side['A'+outer+p] += .58*weight
            if level == 3 or p in trail:
                return
            tree = child if isinstance(child, tuple) else self.ts.get(p)
            if not tree:
                return
            side['shape'+outer+tree[0]] += .22*weight
            decay = .53 if isinstance(child, tuple) else .36
            for j, z in enumerate(tree[1:]):
                visit(z, tree[0], j, side, outer, decay*weight, level+1, trail+(p,))
        if t:
            for j, z in enumerate(t[1:]):
                visit(z, op, j, first if not j else last, op+str(j), 1., 0, ())
        if stroke:
            # Only the five symbolic stroke categories, never target paths or timings.
            l = len(stroke)
            for j in range(max(1, l-3), l+4):
                syntax['len'+str(j)] = .135*(1-abs(j-l)/4)
                syntax['size'+op+str(j)] = .105*(1-abs(j-l)/4)
            for n, w in ((1, .18), (2, .19), (3, .24), (4, .24), (5, .22)):
                if l >= n:
                    syntax['start'+stroke[:n]] = w
                    syntax['end'+stroke[-n:]] = w
                if 1 < n <= l:
                    for i in range(l-n+1):
                        word = stroke[i:i+n]
                        syntax['s'+word] += w*.36/(l-n+1)**.28
                        if n <= 3:
                            pos = (i+.5*n)*4/l-.5
                            b = int(np.floor(pos))
                            for k in (b, b+1):
                                syntax['loc'+str(k)+word] += w*.50*(1-abs(pos-k))
        group = '同位齐全' if root and min(support) > 0 else ('需跨位' if root and all(
            a or b for a, b in zip(known, subseen)) else '缺部件' if root else '无拆分')
        summary = dict(char=c, ids=flatten(t) if t else '', layout=grp(t),
                       support=support, group=group, strokes=len(stroke))
        z = [float(s == op) for s in self.layouts]+[len(stroke)/16, len(root)/2, float(bool(stroke))]
        for i in range(3):
            z += ([float(support[i] == 0), np.log1p(support[i])*.35, known[i], np.log1p(subseen[i])*.35]
                  if i < len(root) else [0.]*4)
        return rows, z, summary

    def records(self, cs, training=False):
        if training:
            assert cs == self.native
            ts, seq = self.ts, self.syms
        else:
            assert set(cs).isdisjoint(self.native)
            ts, seq = self.symbols.trees(cs), self.symbols.codes(cs)
        rec = [self.describe(c, ts.get(c), seq.get(c, ''), training) for c in cs]
        rows, z, summary = zip(*rec)
        if training:
            freq = Counter()
            for row in rows:
                freq.update(set().union(*(f.keys() for f in row)))
            self.lookup = {k: i for i, k in enumerate(sorted(k for k, n in freq.items() if n > 1))}
        return rows, torch.tensor(z, dtype=torch.float32), list(summary)

    def encode(self, rows, selection):
        mat = np.zeros((len(rows), len(self.lookup)), dtype='f')
        for i, row in enumerate(rows):
            for j in selection:
                for key, val in row[j].items():
                    idx = self.lookup.get(key)
                    if idx is not None:
                        mat[i, idx] += val
        return torch.from_numpy(mat)

    def center(self, h, rows, training):
        means = []
        counts = []
        for op in self.layouts:
            ix = self.groups[op] if len(self.groups[op]) >= 12 else range(len(h))
            counts.append(len(ix))
            means.append(h[ix].mean(0))
        ix = rows[:, :len(self.layouts)].argmax(1)
        ref = torch.stack(means)[ix]
        if training:
            n = torch.tensor(counts)[ix, None, None]
            ref = (ref*n-h)/(n-1)
        return ref
