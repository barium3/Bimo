"""Reusable handwriting records. Rendering and geometry work without model weights."""
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path

from .errors import BimoError
from .layout import Layout, Page, number
from .prefix import _validate
from .render import svg, page_svg
from .style import vector


def _export(content, path):
    if path is not None:
        Path(path).write_text(content, encoding="utf-8")
    return content


def _record_error():
    return BimoError("书写记录无效，请提供完整记录 JSON", code="invalid_record")


def text_for(rows, flow):
    """Bracket formulas so concatenating another unit cannot change their parse."""
    items = iter(rows)
    chunks = []
    for token in flow:
        if token != "g":
            chunks.append(token)
            continue
        g = next(items)
        chunks.append("["+g["query"]+"]" if g.get("query") else g.get("original", g["char"]))
    return "".join(chunks)


class Result(list):
    """Iteration always reads model coordinates. The placed view is separate."""

    def __init__(self, glyphs, *, style, metadata, pen=None, layout=None, transforms=()):
        super().__init__(glyphs)
        self._style = tuple(vector(style))
        self._metadata = dict(metadata)
        self._pen = pen
        self._layout = Layout.parse(layout)
        self._transforms = tuple(deepcopy(transforms))
        if len(self._transforms) > 64:
            raise BimoError("整幅变换最多 64 次，重新排版后可继续", code="invalid_layout")
        if self._layout or self._transforms:
            self._page()  # validate overflow before returning, including on load

    def __getitem__(self, key):
        items = super().__getitem__(key)
        if isinstance(key, slice) and items and key.indices(len(self))[::2] == (0, 1):
            # Leading slices remain reusable, including style and coordinate space.
            return self.cut(1, unit=len(items))
        return items

    @property
    def glyphs(self):
        return list(self)

    @property
    def style(self):
        return list(self._style)

    @property
    def metadata(self):
        return dict(self._metadata)

    @property
    def prefix(self):
        return [{"char": row["char"], "row": row.get("row", 0),
                 "ink": [list(p) for p in row["ink"][:row["given"]]]}
                for row in self if row.get("given")] or None

    @property
    def strokes(self):
        groups = []
        for glyph in self:
            strokes = []
            for x, y, start in glyph["ink"]:
                if start:
                    strokes.append([])
                strokes[-1].append([x, y])
            groups.append(strokes)
        return groups

    @property
    def truncated(self):
        return any(g.get("cap") for g in self)

    def _issues(self):
        for i, g in enumerate(self, 1):
            if g.get("cap"):
                yield {"code": "point_limit", "unit": i}
            if self._metadata.get("partial") and self._metadata.get("prefix_units") == i:
                n = g.get("given", 0)
                if n and not any(not p[2] and p[:2] != g["ink"][j-1][:2]
                                 for j, p in enumerate(g["ink"][n:], n)):
                    yield {"code": "no_new_motion", "unit": i}
        if self._metadata.get("unfinished"):
            yield {"code": "unfinished", "unit": len(self)}

    @property
    def completed(self):
        return bool(self) and not any(self._issues())

    @property
    def warnings(self):
        issues = list(self._issues())
        if self._layout:
            factor = self._page().factor
            if factor < 1.-1e-10:
                issues.append({"code": "layout_shrunk", "factor": factor})
        return issues

    @property
    def _flow(self):
        return self._metadata.get("flow", "g"*len(self))

    def _page(self):
        page = self._layout.place(self, self._flow) if self._layout else Page.natural(self)
        for step in self._transforms:
            page = page.transform(step)
        return page

    @property
    def placed(self):
        return deepcopy(self._page().glyphs)

    @property
    def bounds(self):
        return self._page().bounds

    @property
    def size(self):
        return self.bounds[2:]

    @property
    def frame(self):
        return self._page().frame

    def layout(self, spec=None, **options):
        """Reflow the original ink. Existing global transforms are reset."""
        return Result(deepcopy(list(self)), style=self.style, metadata=self.metadata, pen=self._pen,
                      layout=Layout.parse(spec, **options) or Layout())

    def _transform(self, op, **options):
        return Result(deepcopy(list(self)), style=self.style, metadata=self.metadata, pen=self._pen,
                      layout=self._layout, transforms=(*self._transforms, dict(op=op, **options)))

    def fit(self, width, height, *, padding=0, align="center", x=0, y=0):
        return self._transform("fit", width=width, height=height, padding=padding, align=align, x=x, y=y)

    def move(self, x=0, y=0):
        return self._transform("move", x=x, y=y)

    def scale(self, factor):
        return self._transform("scale", value=factor)

    def rotate(self, degrees):
        return self._transform("rotate", value=degrees)

    def cut(self, fraction, *, unit=None):
        """Keep the first fraction of the unit's points. Units count from one."""
        if not 0 < number(fraction, "fraction") <= 1:
            raise BimoError("fraction 应在 0 到 1 之间且大于 0")
        unit = len(self) if unit is None else unit
        if type(unit) is not int or not 1 <= unit <= len(self):
            raise BimoError("unit 超出书写单元范围")
        rows = deepcopy(list(self)[:unit])
        last = rows[-1]
        n = max(1, int(len(last["ink"])*fraction))
        partial = n < len(last["ink"])
        if partial:
            last.update(ink=last["ink"][:n], cap=False)
            if "given" in last:
                last["given"] = min(last["given"], n)
        flow = self._flow
        end = [i for i, c in enumerate(flow) if c == "g"][unit-1]+1
        meta = dict(self.metadata, text=text_for(rows, flow[:end]), flow=flow[:end],
                    unfinished=partial or (unit == len(self) and self._metadata.get("unfinished", False)),
                    partial=False, prefix_units=sum(bool(g.get("given")) for g in rows))
        return Result(rows, style=self.style, metadata=meta, pen=self._pen, layout=self._layout,
                      transforms=self._transforms)

    def append(self, text, *, pen=None, **options):
        """Write more text without mutating this result. Preserve list.append for dicts."""
        if isinstance(text, dict):
            return super().append(text)
        if not isinstance(text, str) or not text.strip():
            raise BimoError("请提供要追加的文字", code="empty_text")
        writer = pen or self._pen
        if writer is None:
            from .api import Bimo
            writer = Bimo.load(style=self.style)
        return writer.write(text_for(self, self._flow)+text, prefix=self, **options)

    def to_dict(self):
        record = {"schema_version": 1, "glyphs": self.glyphs,
                  "vector": self.style, "metadata": self.metadata,
                  "completed": self.completed, "truncated": self.truncated, "warnings": self.warnings}
        if self._layout or self._transforms:
            page = self._page()
            record.update(layout=asdict(self._layout) if self._layout else None,
                          transforms=deepcopy(list(self._transforms)), bounds=list(page.bounds),
                          frame=list(page.frame), stroke_width=page.stroke, placed=page.glyphs)
            if self._layout and self._layout.bounds:
                record["layout"]["bounds"] = list(self._layout.bounds)
        return record

    def to_json(self, path=None):
        return _export(json.dumps(self.to_dict(), ensure_ascii=False, allow_nan=False), path)

    def save(self, path):
        self.to_json(path)

    @classmethod
    def load(cls, path, *, pen=None):
        try:
            return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8-sig")), pen=pen)
        except BimoError:
            raise
        except (ValueError, RecursionError) as exc:
            raise _record_error() from exc

    @classmethod
    def from_dict(cls, data, *, pen=None):
        """Validate raw coordinates. Always rebuild, never trust cached placement."""
        if not isinstance(data, dict) or data.get("schema_version") != 1:
            raise _record_error()
        rows, meta, steps = data.get("glyphs"), data.get("metadata"), data.get("transforms", [])
        if (not isinstance(rows, list) or not rows or not isinstance(meta, dict)
                or not isinstance(steps, list) or len(steps) > 64):
            raise _record_error()
        if any(type(meta[k]) is not bool for k in ("continuous","partial","map_punctuation","unfinished")
               if k in meta):
            raise _record_error()
        previous = 0
        for index, r in enumerate(rows):
            if (not isinstance(r, dict) or not isinstance(r.get("char"), str)
                    or type(r.get("cap", False)) is not bool or r.get("space") == "layout"
                    or any(not isinstance(r[k], str) for k in ("query", "original") if k in r)):
                raise _record_error()
            try:
                checked = _validate(r, r["char"], previous)
            except ValueError as exc:
                raise _record_error() from exc
            if (type(r.get("given", 0)) is not int or not 0 <= r.get("given", 0) <= len(checked["ink"])
                    or (index == 0 and checked["row"] != 0)):
                raise _record_error()
            previous = checked["row"]
        flow = meta.get("flow", "g"*len(rows))
        if not isinstance(flow, str) or flow.count("g") != len(rows) or set(flow)-set("g \n"):
            raise _record_error()
        return cls(deepcopy(rows), style=data.get("vector"), metadata=meta, pen=pen,
                   layout=data.get("layout"), transforms=steps)

    def _svg(self, replay, width=None, height=None, padding=0, align="center"):
        if width is not None or height is not None:
            return page_svg(self._page().fit(width, height, padding=padding, align=align), replay)
        if padding or align != "center":
            raise BimoError("指定导出留白或对齐时请同时提供 width、height", code="invalid_layout")
        if self._layout or self._transforms:
            return page_svg(self._page(), replay)
        return svg(self, replay=replay)

    def to_svg(self, path=None, **canvas):
        return _export(self._svg(False, **canvas), path)

    def replay(self, path=None, **canvas):
        return _export(self._svg(True, **canvas), path)
