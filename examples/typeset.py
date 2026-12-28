"""Write once, save a record, then arrange the same strokes on different pages."""
from pathlib import Path

from bimo import Bimo, Layout, Result


def main():
    out = Path("layout-demo")
    out.mkdir(exist_ok=True)
    pen = Bimo.load(threads=1)
    first = pen.write("清风徐来", continuous=True)
    source = first.append("水波不兴")
    source.save(out / "source.json")
    source.fit(900, 320, padding=32).to_svg(out / "natural.svg")

    # This section can run independently with only the saved record and Bimo.
    saved = Result.load(out / "source.json")
    columns = Layout(bounds=(0, 0, 390, 640), direction="vertical", font_size=120,
                     letter_spacing=20, line_spacing=40, padding=28, align="center")
    vertical = saved.layout(columns)
    vertical.to_svg(out / "vertical.svg")
    vertical.save(out / "vertical.json")
    horizontal = vertical.layout(bounds=(0, 0, 640, 340), font_size=124, padding=28,
                                 letter_spacing=18, line_spacing=26, align="center")
    horizontal.replay(out / "horizontal.svg")
    assert saved.glyphs == vertical.glyphs == horizontal.glyphs
    print("Page and ink bounds", vertical.frame, vertical.bounds, vertical.warnings)

    # Resuming always takes the original points, even with a layout attached.
    half = vertical.cut(0.5, unit=2)
    resumed = pen.write("清风徐来", prefix=half)
    assert resumed[1]["ink"][:len(half[1]["ink"])] == half[1]["ink"]
    resumed.replay(out / "resumed.svg")


if __name__ == "__main__":
    main()
