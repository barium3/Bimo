"""Offline rendering of independent glyphs and shared page coordinates."""
from html import escape
from math import isfinite


def sample():
    """A hand-authored geometric example, independent of any handwriting corpus."""
    return [{"char": "山", "via": "example", "cap": False,
             "ink": [[47, 8, 1], [47, 83, 0], [9, 32, 1],
                     [9, 84, 0], [90, 84, 0], [90, 32, 1], [90, 90, 0]]}]


def path(ink):
    if not ink or ink[0][2] != 1:
        raise ValueError("A trace must start with a pen lift")
    for x, y, lift in ink:
        if not (isfinite(x) and isfinite(y) and lift in (0, 1)):
            raise ValueError("Invalid ink coordinate")
    xs, ys, _ = zip(*ink)
    left, top = min(xs), min(ys)
    width, height = max(xs) - left, max(ys) - top
    scale = 828 / max(width, height, 1e-5)
    result = []
    for x, y, lift in ink:
        px = 500 + (x - left - width / 2) * scale
        py = 500 + (y - top - height / 2) * scale
        result.append(f"{'M' if lift else 'L'}{px:.2f} {py:.2f}")
    return "".join(result)


def svg(rows, *, replay=False):
    if not rows:
        raise ValueError("Nothing to render")
    if "row" in rows[0]:
        return _page_svg(rows, replay)
    cols = min(len(rows), 8)
    height = ((len(rows) + cols - 1) // cols) * 1160
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {1000 * cols} {height}">',
             '<rect width="100%" height="100%" fill="#faf9f3"/>']
    for i, row in enumerate(rows):
        title = escape(row.get("query") or row["char"])
        marker = " · 截断" if row.get("cap") else ""
        color = "#b04a35" if marker else "#183c36"
        motion = ""
        attrs = ""
        if replay:
            attrs = ' pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"'
            motion = (f'<animate attributeName="stroke-dashoffset" from="1" to="0" '
                      f'begin="{i * 1.2:.1f}s" dur="1.2s" fill="freeze"/>')
        parts.append(
            f'<g transform="translate({i % cols * 1000} {i // cols * 1160})">'
            f'<path d="{path(row["ink"])}" stroke="{color}" stroke-width="16" '
            f'stroke-linejoin="round" stroke-linecap="round" fill="none"{attrs}>{motion}</path>'
            f'<text x="500" y="1085" text-anchor="middle" font-size="78" '
            f'fill="{color}">{title}{marker}</text></g>')
    return "\n".join(parts) + "\n</svg>\n"


def page_svg(page, replay=False):
    return _page_svg(page.glyphs, replay, page)


def _page_svg(rows, replay, page=None):
    """Fit the page once. Do not recenter glyphs or join successive pen lifts."""
    points = [p for row in rows for p in row["ink"]]
    if not points or any(not isfinite(x) or not isfinite(y) or l not in (0, 1)
                         for x, y, l in points):
        raise ValueError("Invalid page coordinates")
    xs, ys, _ = zip(*points)
    left, top = min(xs), min(ys)
    scale, pad = 256, 40
    width = (max(xs)-left)*scale + 2*pad
    height = (max(ys)-top)*scale + 2*pad
    x = y = 0.
    weight = 9.6
    dims = ""
    if page is not None:
        x, y, width, height = page.frame
        weight = page.stroke
        scale, pad, left, top = 1, 0, 0, 0
        dims = f' width="{width:g}" height="{height:g}"'
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg"{dims} viewBox="{x:.12g} {y:.12g} {width:.12g} {height:.12g}">',
             f'<rect x="{x:.12g}" y="{y:.12g}" width="100%" height="100%" fill="#faf9f3"/>']
    clock = 0
    for row in rows:
        strokes = []
        for x, y, lift in row["ink"]:
            if lift:
                strokes.append([])
            if not strokes:
                raise ValueError("Expected a pen lift at the start of a glyph")
            strokes[-1].append(f"{(x-left)*scale+pad:.4f} {(y-top)*scale+pad:.4f}")
        color = "#b04a35" if row.get("cap") else "#183c36"
        parts.append(f'<g data-row="{int(row.get("line", row.get("row", 0)))}" stroke="{color}" fill="none" '
                     f'stroke-width="{weight:.12g}" stroke-linejoin="round" stroke-linecap="round">'
                     f'<title>{escape(row["char"])}</title>')
        for stroke in strokes:
            commands = "M" + "L".join(stroke)
            dot = stroke.count(stroke[0]) == len(stroke)
            if dot:
                commands += "l0 0"
            attrs, animation = "", ""
            if replay:
                duration = max(45, 18 * len(stroke))
                if dot:
                    attrs = ' opacity="0"'
                    animation = f'<set attributeName="opacity" to="1" begin="{clock}ms" fill="freeze"/>'
                else:
                    attrs = ' pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"'
                    animation = (f'<animate attributeName="stroke-dashoffset" from="1" to="0" '
                                 f'begin="{clock}ms" dur="{duration}ms" fill="freeze"/>')
                clock += duration + 32
            parts.append(f'<path d="{commands}"{attrs}>{animation}</path>')
        parts.append("</g>")
        clock += 80
    return "\n".join(parts) + "\n</svg>\n"
