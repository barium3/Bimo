from pathlib import Path
import numpy as np
import torch


def spans(start, size):
    return np.arange(size.sum())+np.repeat(start-(size.cumsum()-size), size)


def geometry(xy, pen):
    lo = xy.min(0)
    hi = xy.max(0)
    return np.r_[lo, hi, xy[-1], len(xy)/50, pen.sum()/8]


def context(box, origin, line, run_start, line_start):
    """For each current origin read strictly completed glyphs on the same run."""
    n = len(line)
    idx = np.arange(n)
    # Last glyph, current line, preceding line, multi-line run.
    edges = np.maximum(run_start, line_start-1)
    ranges = [(np.maximum(idx-1, run_start), idx), (line_start, idx),
              (np.maximum(run_start, line_start[edges]), np.maximum(run_start, line_start)),
              (run_start, idx)]
    cumulative = np.vstack([np.zeros((1, 8)), box.cumsum(0, dtype='f8')])
    out = []
    for l, r in ranges:
        length = r-l
        z = (cumulative[r]-cumulative[l])/length.clip(1)[:, None]
        z[:, :6] -= np.tile(origin, (1, 3))
        z[:, :6] = np.arcsinh(z[:, :6])
        z[length == 0] = 0
        out.extend([z, np.log1p(length[:, None])])
    return np.hstack(out).astype('f')


SIZES = (1, 2, 4, 8, 16, 32, 64, 128)
SEED = 80871


class Corpus:
    def __init__(self, split, data):
        data = Path(data)
        self.split = split
        z = np.load(data/f'{split}_style.npz')
        self.group = z['group']
        self.ref_label = z['label']
        self.ref_n = z['length'].astype('i8')
        self.ref_off = self.ref_n.cumsum()-self.ref_n
        self.ref_xy = np.load(data/f'{split}_ref.npy', mmap_mode='r')
        assert len(self.ref_xy) == self.ref_n.sum() and self.ref_xy[self.ref_off, 2].all()
        self.meta = np.load(data/f'{split}_meta.npy', mmap_mode='r')
        self.ink = np.load(data/f'{split}_ink.npy', mmap_mode='r')
        r, l, c, n = self.meta.T
        self.off = np.r_[0, n.cumsum()]
        a = self.n = int((r > 0).sum())
        assert self.off[-1] == len(self.ink) and np.all(self.ink[self.off[:-1], 2] == 1)
        assert (r[a:] == -1).all() and np.all(n > 0)
        self.run = np.r_[0, np.flatnonzero(np.diff(r[:a]))+1, a]
        p = self.off[:a]
        xy = self.ink[:self.off[a], :2]
        self.origin = xy[p].astype('f')/128
        box = np.column_stack([np.minimum.reduceat(xy, p, 0)/128, np.maximum.reduceat(xy, p, 0)/128,
                              xy[self.off[1:a+1]-1]/128, n[:a]/50,
                               np.add.reduceat(self.ink[:self.off[a], 2], p, dtype='i8')/8])
        self.first = np.maximum.accumulate(np.where(np.r_[True, np.diff(l[:a]) != 0], np.arange(a), 0))
        start = np.maximum.accumulate(np.where(np.r_[True, np.diff(r[:a]) != 0], np.arange(a), 0))
        self.mem = context(box, self.origin, l[:a], start, self.first)

    def schedule(self, epoch, budget):
        # Complete passes. Partition each real run at different boundaries each epoch.
        rng = np.random.default_rng(SEED+epoch)
        groups = {g: [] for g in SIZES}
        picks = rng.choice([4, 8, 16, 32, 64, 128], size=self.n, p=[.08, .16, .20, .20, .20, .16])
        k = 0
        for a, end in zip(self.run[:-1], self.run[1:]):
            while a < end:
                g = min(int(picks[k]), 1 << (int(end-a).bit_length()-1))
                k += 1
                while g > 1 and g*(int(self.meta[a:a+g, 3].max())+1) > budget:
                    g //= 2
                groups[g].append(a)
                a += g
        batches = []
        for g, ls in groups.items():
            ids = np.asarray(ls, 'i8')
            if g == 1:
                ids = np.r_[ids, np.arange(self.n, len(self.meta))]
            if not len(ids):
                continue
            width = (self.meta[ids[:, None]+np.arange(g), 3].max(1)+1)
            # Bucket by local length. Preserve entire trajectories including the longest.
            buckets = (width+7)//8
            order = np.argsort(buckets, kind='stable')
            for part in np.split(order, np.flatnonzero(np.diff(buckets[order]))+1):
                size = max(1, min(256//g, budget//(g*int(width[part].max()))))
                pool = rng.permutation(ids[part])
                batches.extend((g, pool[i:i+size]) for i in range(0, len(pool), size))
        rng.shuffle(batches)
        assert sum(len(x)*g for g, x in batches) == len(self.meta)
        return batches

    def sample(self, rng, g, cross, batch, stress=False):
        r, l, _, n = self.meta.T
        if g == 1:
            pool = np.arange(self.n, len(n))
        else:
            j = np.arange(self.n-g+1)
            eligible = (r[j] == r[j+g-1]) & ((l[j] != l[j+g-1]) == cross)
            pool = j[eligible]
        if stress:
            ids = pool[np.argsort(self.off[pool+g]-self.off[pool])[-batch:]]
            if g == 1:
                ids[0] = n.argmax()
        else:
            ids = rng.choice(pool, batch, replace=len(pool) < batch)
        return self.batch(g, ids)

    def batch(self, g, starts, seed=None):
        ids = starts[:, None]+np.arange(g)
        batch = len(ids)
        r, l, c, n = self.meta[ids].transpose(2, 0, 1)
        assert np.all(r == r[:, :1]) and (g == 1 or (r > 0).all())
        lengths = n.ravel().astype('i8')
        raw = spans(self.off[ids].ravel(), lengths)
        i = np.repeat(np.arange(ids.size), lengths)
        j = raw-self.off[ids.ravel()[i]]
        t = int(n.max())+1
        f = np.zeros((ids.size, t, 5), 'f')
        v = self.ink[raw]
        f[i, j, :2] = (v[:, :2].astype('f')-self.ink[self.off[ids.ravel()[i]], :2])/128
        f[i, j, 4] = v[:, 2]
        f[:, 1:, 2:4] = np.diff(f[:, :, :2], axis=1)
        f[np.arange(ids.size), lengths] = 0
        x = f.reshape(batch, g, t, 5)
        pad = np.arange(t)
        state = np.where(pad < n[..., None], x[..., 4], np.where(pad == n[..., None], 2, 3)).astype('i8')
        hist = np.zeros_like(x)
        hist[:, :, 1:] = x[:, :, :-1]
        mem = np.zeros((batch, g, 36), 'f') if g == 1 else self.mem[ids].copy()
        jump = np.zeros((batch, g, 2), 'f')
        br = np.zeros((batch, g), 'i8')
        previous = np.zeros_like(jump)
        if g > 1:
            org = self.origin[ids]
            br[:, :-1] = np.diff(l, axis=1) != 0
            jump[:, :-1] = org[:, 1:]-np.where(br[:, :-1, None] > 0,
                                               self.origin[self.first[ids[:, :-1]]], org[:, :-1])
            previous[:, 1:] = org[:, 1:]-org[:, :-1]
        cut = np.zeros(batch, 'i8')
        if seed is not None:
            rng = np.random.default_rng(seed)
            # Random whole-glyph or partial-glyph prefixes. No future ink in the input.
            use = rng.random(batch) < .45
            before = rng.integers(0, g, size=batch)
            left = np.cumsum(n+1, axis=1)-n-1
            inside = rng.random(batch) < .6
            cut = use*(left[np.arange(batch), before]+np.floor(rng.random(batch)
                       * n[np.arange(batch), before]).astype(int)*inside)
            if g > 1:
                # Occasionally mask remote memory or perturb history summaries to tolerate drift.
                mem[rng.random(batch) < .12, :, 18:] = 0
                noisy = rng.random(batch) < .20
                mem[noisy] += rng.normal(0, .025, mem[noisy].shape)*(mem[noisy] != 0)
        data = dict(ids=ids, labels=c.astype('i8'), hist=hist, state=state, delta=x[..., 2:4], n=n.astype('i8'),
                    mem=mem, jump=jump, br=br, previous=previous, cut=cut)
        return {k: torch.from_numpy(np.ascontiguousarray(v)) for k, v in data.items()}

    def refs(self, ix):
        n = self.ref_n[ix]
        length = n.ravel()
        coords = spans(self.ref_off[ix].ravel(), length)
        x = self.ref_xy[coords]
        i = np.repeat(np.arange(len(length)), length)
        j = coords-self.ref_off[ix.ravel()[i]]
        t = int(length.max())
        f = np.zeros((len(length), t, 5), 'f')
        f[i, j, :2] = (x[:, :2].astype('f')-self.ref_xy[self.ref_off[ix.ravel()[i]], :2])/128
        f[i, j, 4] = x[:, 2]
        f[:, 1:, 2:4] = np.diff(f[:, :, :2], axis=1)
        return torch.from_numpy(f.reshape(*ix.shape, t, 5)), torch.from_numpy(np.arange(t) < n[..., None])

    def condition(self, b, seed, mode='mix'):
        rng = np.random.default_rng(seed+73210)
        ids = b['ids'].numpy()
        groups = self.group[ids[:, 0]].astype('i8')
        assert np.all(self.group[ids] == groups[:, None])
        if mode == 'none':
            return b
        take = rng.random(len(ids)) < .5 if mode == 'mix' else np.ones(len(ids), bool)
        pool = groups[:, None]*256+np.arange(256)
        labels = self.ref_label[pool]
        bad = (labels[:, :, None] == b['labels'].numpy()[:, None, :]).any(2)
        ranks = rng.random(pool.shape)
        ranks[bad] = 2
        ii = np.argpartition(ranks, 7, axis=1)[:, :8]
        chosen = np.take_along_axis(pool, ii, axis=1)
        assert not np.take_along_axis(bad, ii, axis=1).any()
        b['ref'], b['valid'] = self.refs(chosen)
        b['group'] = torch.from_numpy(groups)
        b['styled'] = torch.from_numpy(take)
        return b
