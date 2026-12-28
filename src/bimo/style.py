"""Independent 128-dimensional style coordinates. No personal presets in source."""
from functools import cached_property
from numbers import Integral, Real
from math import dist, fsum, isfinite
from pathlib import Path
import json
import struct

from .errors import StyleError
from .resources import Resources, read_json

DIM = 128


def vector(value):
    """Validate coordinates without rescaling. Always return a fresh float32 list."""
    if hasattr(value, "detach"):
        value = value.detach().cpu()
    if hasattr(value, "tolist"):
        value = value.tolist()
    if not isinstance(value, (list, tuple)) or len(value) != DIM:
        raise StyleError("风格向量应为 128 个数的一维数组")
    if any(isinstance(x, bool) or not isinstance(x, Real) for x in value):
        raise StyleError("每个风格坐标都应是数字")
    try:
        result = struct.unpack("<128f", struct.pack("<128f", *value))
    except (OverflowError, struct.error) as exc:
        raise StyleError("风格坐标超出 float32 范围") from exc
    if not all(map(isfinite, result)):
        raise StyleError("风格坐标应是有限数值")
    return list(result)


def _scalar(value, name):
    if not isinstance(value, bool) and isinstance(value, Real):
        try:
            number = float(value)
            if isfinite(number):
                return number
        except OverflowError:
            pass
    raise StyleError(f"{name}应为有限数值")


def explore(origin, *, seed, amount):
    """Move from an explicit point along a reproducible unit direction."""
    if isinstance(seed, bool) or not isinstance(seed, Integral) or not 0 <= seed < 2**32:
        raise StyleError("方向编号应为 0 至 4294967295 的整数")
    distance = _scalar(amount, "移动距离")
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("Install numpy for seeded exploration.") from exc
    p = np.array(vector(origin), dtype=np.float64)
    direction = np.random.default_rng(seed).standard_normal(DIM)
    return vector(p + distance * (direction / np.linalg.norm(direction)))


class StyleSpace:
    """The sole default is read from a separate, optional local pack."""

    def __init__(self, resources=None):
        self.resources = resources

    @cached_property
    def _default(self):
        root = (self.resources or Resources()).require("style")
        return tuple(vector(read_json(root / "default.json")))

    def resolve(self, value="default"):
        if isinstance(value, str):
            if value != "default":
                raise StyleError("唯一预设为 default，也可提供 128 维向量")
            return list(self._default)
        return vector(value)

    def name(self, value):
        if "_default" in vars(self) and tuple(value) == self._default:
            return "default"
        return "custom"

    def distance(self, a, b):
        """Euclidean distance in coordinate space, without normalization."""
        return dist(self.resolve(a), self.resolve(b))

    def interpolate(self, a, b, t=0.5):
        t = _scalar(t, "插值比例")
        if not 0 <= t <= 1:
            raise StyleError("插值比例应在 0 至 1 之间")
        return self.mix([a, b], weights=[1 - t, t])

    def mix(self, points, weights=None):
        """Weighted mean, with non-negative weights and a positive total."""
        if not isinstance(points, (list, tuple)) or not points:
            raise StyleError("至少提供一个风格向量")
        if weights is None:
            weights = [1] * len(points)
        if not isinstance(weights, (list, tuple)) or len(weights) != len(points):
            raise StyleError("权重数与风格数应一致")
        weights = [_scalar(w, "权重") for w in weights]
        peak = max(weights)
        if peak <= 0 or min(weights) < 0:
            raise StyleError("权重不能为负或全为零")
        scaled = [w / peak for w in weights]
        total = fsum(scaled)
        coords = [self.resolve(p) for p in points]
        return vector([fsum(x * w for x, w in zip(axis, scaled)) / total
                       for axis in zip(*coords)])

    def save(self, point, path):
        """Save a bare vector compatible with the CLI and preview imports."""
        data = json.dumps(self.resolve(point), allow_nan=False)
        Path(path).write_text(data + "\n", encoding="utf-8")

    @staticmethod
    def load(path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        except (ValueError, RecursionError) as exc:
            raise StyleError("风格文件应为 JSON 向量") from exc
        return vector(data)
