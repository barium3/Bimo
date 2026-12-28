"""Recover constituent stroke evidence without looking up a named root."""
from collections import Counter, defaultdict
import torch
from ..syntax import flatten, parse


class Components:
    def __init__(self, lex):
        self.lex = lex
        # Infer the symbolic stroke prefix/suffix of recurring parts using the
        # OTHER side's known stroke spelling in native examples. No gradient updates.
        votes = defaultdict(Counter)
        for c, t in lex.ts.items():
            if t[0] not in '⿰⿱' or c not in lex.syms:
                continue
            word = lex.syms[c]
            for j in (0, 1):
                part = flatten(t[1+j])
                other = lex.syms.get(flatten(t[2-j]))
                if not other or len(word) <= len(other):
                    continue
                if j == 0 and word.endswith(other):
                    votes[t[0], j, part][word[:-len(other)]] += 1
                if j == 1 and word.startswith(other):
                    votes[t[0], j, part][word[len(other):]] += 1
        self.role_codes = {}
        for key, tally in votes.items():
            s, n = tally.most_common(1)[0]
            if n >= 2 and n >= .8*sum(tally.values()):
                self.role_codes[key] = s

    def strokes(self, t, role=None):
        if isinstance(t, str):
            return self.role_codes.get(role) or self.lex.symbols.strokes.get(t, '')
        # Only concatenate for structures whose child order is informative.
        if t[0] not in '⿰⿱⿲⿳':
            return ''
        seq = [self.strokes(k, (t[0], j, flatten(k))) for j, k in enumerate(t[1:])]
        return ''.join(seq) if all(seq) else ''

    def expand(self, t):
        """For a new, unsupported child only, try a bounded symbolic expansion."""
        def visit(child, d, seen):
            if d >= 3:
                return child
            if isinstance(child, tuple):
                return tuple([child[0]]+[visit(z, d+1, seen) for z in child[1:]])
            if child in seen or child in self.lex.idx or child in self.lex.bypart or len(child) != 1:
                return child
            e = self.lex.symbols.spelling(child)
            branch = parse(e) if e else None
            return visit(branch, d, seen | {child}) if branch else child
        return visit(t, 0, set())

    def describe(self, request):
        t = request.tree
        effective = self.expand(t)
        stroke = self.strokes(t) or self.strokes(effective)
        # The root always remains anonymous, including a character+operator shorthand.
        # This also disables lookup of a known root as a standalone symbol.
        feats, attrs, meta = self.lex.describe('', effective, stroke, False)
        missing = []
        for child in effective[1:]:
            def seen(v):
                if isinstance(v, str):
                    return bool(self.lex.bypart[v] or v in self.lex.idx or v in self.lex.symbols.strokes)
                return any(seen(k) for k in v[1:])
            if not seen(child) and not self.lex.bypart[flatten(child)]:
                missing.append(flatten(child))
        if missing and not stroke:
            raise ValueError('以下部件缺少可用特征，请继续拆分后再试　'+'、'.join(missing))
        if not stroke and not any(key in self.lex.lookup and key[0] in 'RPA'
                                  for group in feats[1:4] for key in group):
            raise ValueError('没有可用的部件特征，请改用更小的部件')
        meta.update(char=request.label or request.ids, query=request.raw, ids=request.ids,
                    effective=flatten(effective), stroke_code=stroke, via='compose',
                    named=bool(request.label), root_lookup=False)
        return feats, attrs, meta

    def make(self, requests, bank):
        records = [self.describe(q) for q in requests]
        rows, meta, details = zip(*records)
        return bank.project(rows, torch.tensor(meta, dtype=torch.float32), list(details))
