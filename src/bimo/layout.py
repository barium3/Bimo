"""Offline composition of glyphs. This module never imports the inference runtime."""
from dataclasses import asdict, dataclass, replace
from math import cos, isfinite, radians, sin

from .errors import BimoError


def invalid(message):
    return BimoError(message, code="invalid_layout")


def number(x, field, *, positive=False):
    if (type(x) not in (int, float) or abs(x) > 1e12 or not isfinite(x)
            or (positive and x <= 0)):
        raise invalid(f"{field} 参数超出范围")
    return float(x)


def _box(bounds):
    if not isinstance(bounds, (list, tuple)) or len(bounds) != 4:
        raise invalid("bounds 应为 [x, y, width, height]")
    return tuple(number(v, "bounds", positive=i >= 2) for i, v in enumerate(bounds))


def _extent(points):
    xs, ys, _ = zip(*points)
    x, y = min(xs), min(ys)
    return x, y, max(xs)-x, max(ys)-y


def _ink(row, fn):
    out = dict(row, ink=[[*fn(x, y), lift] for x, y, lift in row["ink"]], space="layout")
    if "center" in row:
        out["center"] = list(fn(*row["center"]))
    return out


def _align(name):
    if name not in ("start", "center", "end"):
        raise invalid("align 应为 start、center 或 end")
    return {"start": 0., "center": .5, "end": 1.}[name]


@dataclass
class Page:
    """Placed coordinates and the output viewport in the same user units."""
    glyphs: list
    frame: tuple
    stroke: float
    factor: float = 1.

    def __post_init__(self):
        if (not all(isfinite(v) for v in (*self.frame, self.stroke, self.factor))
                or min(*self.frame[2:], self.stroke, self.factor) <= 0):
            raise invalid("画布或缩放比例超出可表示范围")

    @property
    def bounds(self):
        return _extent(p for g in self.glyphs for p in g["ink"])

    @classmethod
    def natural(cls, rows):
        # A raw page already has shared coordinates. Independent glyphs need
        # separate cells before any whole-page transform makes sense.
        if not all("row" in g for g in rows):
            return Layout().place(rows)
        x, y, w, h = _extent(p for g in rows for p in g["ink"])
        return cls(list(rows), (x-.15625, y-.15625, w+.3125, h+.3125), .0375)

    def fit(self, width, height, *, padding=0, align="center", x=0, y=0):
        frame = _box((x, y, width, height))
        pad = number(padding, "padding")
        if pad < 0 or 2*pad >= min(width, height):
            raise invalid("画布留白超出可用范围")
        left, top, w, h = self.bounds
        # Include the full stroke so paths never get clipped by the viewport.
        scale = min((width-2*pad)/(w+self.stroke), (height-2*pad)/(h+self.stroke))
        a = _align(align)
        dx = x+pad+(width-2*pad-(w+self.stroke)*scale)*a+self.stroke*scale/2
        dy = y+pad+(height-2*pad-(h+self.stroke)*scale)*a+self.stroke*scale/2
        def fn(u, v):
            return dx+(u-left)*scale, dy+(v-top)*scale
        return Page([_ink(g, fn) for g in self.glyphs], frame, self.stroke*scale, self.factor)

    def transform(self, operation):
        if not isinstance(operation, dict):
            raise invalid("无效的几何变换")
        op = operation.get("op")
        args = {k: v for k, v in operation.items() if k != "op"}
        if op == "fit":
            try:
                return self.fit(**args)
            except TypeError as exc:
                raise invalid("fit 需要有效的画布参数") from exc
        if op == "move" and set(args) == {"x", "y"}:
            dx, dy = number(args["x"], "x"), number(args["y"], "y")
            x, y, w, h = self.frame
            rows = [_ink(g, lambda u, v: (u+dx, v+dy)) for g in self.glyphs]
            return replace(self, glyphs=rows, frame=(x+dx, y+dy, w, h))
        if op not in ("scale", "rotate") or set(args) != {"value"}:
            raise invalid("无效的几何变换")
        value = number(args["value"], op, positive=op == "scale")
        f = value if op == "scale" else 1.
        a = radians(value) if op == "rotate" else 0.
        c, s = f*cos(a), f*sin(a)
        x, y, w, h = self.frame
        cx, cy = x+w/2, y+h/2
        def fn(u, v):
            return cx+(u-cx)*c-(v-cy)*s, cy+(u-cx)*s+(v-cy)*c
        w, h = abs(w*c)+abs(h*s), abs(w*s)+abs(h*c)
        return Page([_ink(g, fn) for g in self.glyphs],
                    (cx-w/2, cy-h/2, w, h), self.stroke*f, self.factor)


@dataclass(frozen=True)
class Layout:
    """Square em cells. Vertical text stays upright, columns advance right to left."""
    bounds: tuple | None = None
    font_size: float = 64
    letter_spacing: float = 0
    line_spacing: float = 0
    direction: str = "horizontal"
    wrap: bool = True
    padding: float = 0
    align: str = "start"
    overflow: str = "shrink"

    def __post_init__(self):
        if self.bounds is not None:
            object.__setattr__(self, "bounds", _box(self.bounds))
        number(self.font_size, "font_size", positive=True)
        for key in ("letter_spacing", "line_spacing", "padding"):
            if number(getattr(self, key), key) < 0:
                raise invalid(f"{key} 不能为负")
        if self.bounds and min(self.bounds[2:]) <= 2*self.padding:
            raise invalid("留白不能占满画布")
        if self.direction not in ("horizontal", "vertical", "vertical-lr"):
            raise invalid("direction 应为 horizontal、vertical 或 vertical-lr")
        if type(self.wrap) is not bool or self.overflow not in ("shrink", "error"):
            raise invalid("wrap 应为布尔值，overflow 应为 shrink 或 error")
        _align(self.align)

    @classmethod
    def parse(cls, value=None, **changes):
        if value is None and not changes:
            return None
        if isinstance(value, cls):
            value = asdict(value)
        if value is not None and not isinstance(value, dict):
            raise invalid("layout 应为 Layout 或排版参数字典")
        try:
            return cls(**{**(value or {}), **changes})
        except TypeError as exc:
            raise invalid("存在未知排版选项") from exc

    def place(self, glyphs, flow=None):
        if not glyphs:
            raise invalid("没有可排版的字")
        flow = "g"*len(glyphs) if flow is None else flow
        if (not isinstance(flow, str) or flow.count("g") != len(glyphs)
                or any(ch not in "g \n" for ch in flow)):
            raise invalid("排版单元与轨迹数量不匹配")
        vertical = self.direction != "horizontal"
        f, pad = self.font_size, self.padding
        advance, step = f+self.letter_spacing, f+self.line_spacing
        limit = self.bounds[3 if vertical else 2]-2*pad if self.bounds else float("inf")
        lines = [0]
        cells = []
        for token in flow:
            if token == "\n":
                lines.append(0)
                continue
            if self.wrap and lines[-1] and lines[-1]*advance+f > limit+1e-9:
                lines.append(0)
            if token == "g":
                cells.append((len(lines)-1, lines[-1]))
            lines[-1] += 1
        lengths = [max(0, n*advance-self.letter_spacing) for n in lines]
        run, cross = max(lengths), (len(lines)-1)*step+f
        w, h = (cross, run) if vertical else (run, cross)
        box = self.bounds or (0., 0., w+2*pad, h+2*pad)
        x, y, width, height = box
        factor = min(1., (width-2*pad)/w, (height-2*pad)/h)
        if factor < 1.-1e-10 and self.overflow == "error":
            raise BimoError("文字超出边界，请增大画布或减小字号", code="layout_overflow")
        slack = (width if vertical else height) - 2*pad - cross*factor
        base = (x if vertical else y) + pad
        align = _align(self.align)
        result = []
        for row, (line, offset) in zip(glyphs, cells, strict=True):
            room = (height if vertical else width) - 2*pad - lengths[line]*factor
            along = (y if vertical else x) + pad + room*align + (offset*advance+f/2)*factor
            across = base + (line*step+f/2)*factor
            if self.direction == "vertical":
                across = x + width - pad - (line*step+f/2)*factor - slack*align
            else:
                across += slack*align
            cx, cy = (across, along) if vertical else (along, across)
            left, top, gw, gh = _extent(row["ink"])
            # Reserve a small inset for stroke thickness. Punctuation keeps
            # its smaller optical size rather than filling an entire cell.
            mark = len(row["char"]) == 1 and row["char"] in "，。；：、！？,.!?:;"
            ratio = (.35 if mark else .88)*f*factor / max(gw, gh, 1e-9)
            if mark and not vertical:
                cy += .22*f*factor
            def fn(u, v):
                return cx+(u-left-gw/2)*ratio, cy+(v-top-gh/2)*ratio
            placed = _ink(row, fn)
            placed.update(line=line, cell=offset, center=[cx, cy], space="layout")
            result.append(placed)
        return Page(result, box, f*factor*.022, factor)
