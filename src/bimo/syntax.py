"""Pure-Python IDS grammar. Full expressions never need a character lookup."""
import re
from dataclasses import dataclass

from .errors import BimoError

OPS = '⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿻\u2ffc\u2ffd'


def flatten(t):
    return t if isinstance(t, str) else ''.join(map(flatten, t))


def parse(expr):
    tok = iter(re.findall(r'&[^;]+;|\{\d+\}|.', expr))

    def take():
        x = next(tok)
        if x in OPS:
            return tuple([x]+[take() for _ in range(3 if x in '⿲⿳' else 2)])
        if not (x.startswith(('&', '{')) or ord(x) >= 0x2e80 and x not in '？〾〓⿾⿿㇯'):
            raise ValueError
        return x
    try:
        tree = take()
        if isinstance(tree, tuple) and next(tok, None) is None:
            return tree
    except (ValueError, StopIteration):
        pass
    return None


def arity(op): return 3 if op in '⿲⿳' else 2


def leaf(c):
    if len(c) != 1:
        return False
    x = ord(c)
    return (0x2e80 <= x < 0x2fe0 or 0x31c0 <= x <= 0x31ef or 0x3400 <= x <= 0x4dbf
            or 0x4e00 <= x <= 0x9fff or 0xf900 <= x <= 0xfaff or 0x20000 <= x <= 0x323af
            or 0x323b0 <= x <= 0x3347f or x == 0x3007)


@dataclass(frozen=True)
class Formula:
    raw: str
    tree: tuple
    label: str = ''

    @property
    def ids(self): return flatten(self.tree)


def formula(raw, spelling=None):
    """One IDS expression, or a layout-checked shorthand like 沐⿰."""
    _check_text(raw)
    try:
        return _formula(raw, spelling)
    except BimoError as exc:
        raise exc.at(1, raw) from exc
    except ValueError as exc:
        raise BimoError(str(exc), code="invalid_formula", unit=1, token=raw) from exc


def _formula(raw, spelling):
    s = ''.join(raw.split())
    if not s or len(s) > 96:
        raise ValueError('每个结构式请控制在 1 至 96 个符号内')
    if len(s) == 2 and s[1] in OPS and leaf(s[0]):
        expr = spelling(s[0]) if spelling else None
        if not expr:
            raise ValueError('查不到“'+s[0]+'”的拆分，请直接输入部件，例如 ⿰氵木')
        if expr[0] != s[1]:
            raise ValueError('“'+s[0]+'”的已知拆分是 '+expr+'。要改变布局，请直接写出部件。')
        t = parse(expr)
        if not t:
            raise ValueError('该字的拆分无法解析，请直接写出部件')
        return Formula(raw, t, s[0])
    # No name lookup, reverse IDS lookup or whole-character stroke code on this path.
    if s[0] in OPS:
        ids = s
    elif len(s) >= 3 and s[1] in OPS and s.count(s[1]) == 1 and len(s) == arity(s[1])+1:
        ids = s[1]+s[0]+s[2:]
    elif len(s) >= 3 and s[-1] in OPS and len(s) == arity(s[-1])+1:
        ids = s[-1]+s[:-1]
    else:
        raise ValueError('请写 沐⿰、⿰氵木 或 氵⿰木。混合文本请将结构式放进 [ ]。')
    if not all(c in OPS or leaf(c) for c in ids):
        raise ValueError('部件请使用汉字、偏旁或笔画符号')
    t = parse(ids)
    if not t:
        raise ValueError('结构式的部件数量不对。⿰ 和 ⿱ 需要两个部件，⿲ 和 ⿳ 需要三个。')
    if depth(t) > 8:
        raise ValueError('结构嵌套过深，最多 8 层')
    return Formula(raw, t)


def depth(t):
    return 0 if isinstance(t, str) else 1+max(map(depth, t[1:]))


def _check_text(text):
    if not isinstance(text, str):
        raise BimoError("输入应为文字", code="invalid_text")
    if not text.strip():
        raise BimoError("请先输入一个字或结构式", code="empty_text")
    try:
        text.encode("utf-8")
    except UnicodeError as exc:
        raise BimoError("文字编码无效", code="invalid_text") from exc


def units(text, spelling=None, *, keep_whitespace=False):
    """Spaces separate independent inputs. Brackets disambiguate inline formulas."""
    _check_text(text)
    if not any(c in OPS for c in text):
        return list(text)
    chunks = re.findall(r'\[[^\[\]]*\]|[^\s\[\]]+|[\[\]]|\s+', text)
    out = []
    for s in chunks:
        if s.isspace() and not keep_whitespace:
            continue
        if s in ('[', ']'):
            raise BimoError('请补全结构式两端的 [ ]', code="invalid_formula",
                            unit=len(out) + 1, token=s)
        if s[0] == '[' or any(c in OPS for c in s):
            raw = s[1:-1] if s[0] == '[' else s
            try:
                out.append(formula(raw, spelling))
            except BimoError as exc:
                raise exc.at(len(out) + 1, raw) from exc
        else:
            out.extend(s)
    return out
