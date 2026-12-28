"""Validate user-supplied absolute pen coordinates before running any model."""
from math import isfinite
from numbers import Real

from .errors import BimoError
from .syntax import Formula

LIMIT = 550


def _array(data):
    if hasattr(data, "detach"):
        data = data.detach().cpu()
    return data.tolist() if hasattr(data, "tolist") else data


def _coordinate(value):
    return (isinstance(value, Real) and not isinstance(value, bool)
            and -3.4028234e38 <= value <= 3.4028234e38 and isfinite(value))


def _validate(row, token, previous):
    if not isinstance(row, dict):
        raise ValueError("多字前缀应为有字界的轨迹列表")
    label = token.label or token.ids if isinstance(token, Formula) else token
    for key in ("char", "character"):
        if key in row and row[key] != label:
            raise ValueError("前缀字名与目标文字不匹配")
    if isinstance(token, Formula) and row.get("ids", token.ids) != token.ids:
        raise ValueError("前缀结构式与目标结构式不匹配")
    line = row.get("row", previous)
    if type(line) is not int or line not in (previous, previous + 1):
        raise ValueError("前缀行号应保持不变或递增一行")
    ink = _array(row.get("ink"))
    if not isinstance(ink, (list, tuple)) or not 1 <= len(ink) <= LIMIT:
        raise ValueError(f"每个前缀字需要 1 至 {LIMIT} 个点")
    points = []
    for i, p in enumerate(ink):
        if (not isinstance(p, (list, tuple)) or len(p) != 3
                or not all(_coordinate(v) for v in p) or p[2] not in (0, 1)):
            raise ValueError(f"第 {i + 1} 个点应为有限的 [x, y, 0 或 1]")
        if not i and p[2] != 1:
            raise ValueError("首点必须为起笔点")
        # Retain original Python numbers, even though the decoder uses float32.
        points.append([v if type(v) in (float, int) else float(v) for v in p])
    return {"row": line, "ink": points}


def prepare(prefix, tokens, continuous, partial, *, independent=False):
    if type(continuous) is not bool or (partial is not None and type(partial) is not bool):
        raise BimoError("continuous 和 partial 应为布尔值")
    if prefix is None:
        if partial:
            raise BimoError("半字续写需要前缀", code="invalid_prefix")
        return [], False
    if not continuous and not independent and len(tokens) != 1:
        raise BimoError("多字续写请指定 continuous=True", code="invalid_prefix")
    prefix = _array(prefix)
    if isinstance(prefix, dict):
        prefix = [prefix]
    if not isinstance(prefix, (list, tuple)) or not prefix:
        raise BimoError("请提供非空笔迹前缀", code="invalid_prefix")
    if not isinstance(prefix[0], dict):
        prefix = [{"ink": prefix}]
    if len(prefix) > len(tokens):
        raise BimoError("前缀超出目标文字长度", code="invalid_prefix")
    rows = []
    for unit, (src, token) in enumerate(zip(prefix, tokens), 1):
        try:
            if isinstance(src, dict) and src.get("space") == "layout":
                raise ValueError("排版坐标不能用于续写，请使用原始记录")
            if (continuous and len(prefix) > 1 and isinstance(src, dict)
                    and "via" in src and "row" not in src):
                raise ValueError("独立字使用局部坐标，不能作为多字行文前缀。请先用 continuous=True 生成")
            row = _validate(src, token, rows[-1]["row"] if rows else 0)
            if not rows and row["row"] != 0:
                raise ValueError("首行行号应为 0")
        except ValueError as exc:
            raw = token.raw if isinstance(token, Formula) else token
            raise BimoError(str(exc), code="invalid_prefix", unit=unit, token=raw) from exc
        rows.append(row)
    return rows, partial is not False
