"""Page memory and partial continuation with generated example inputs only."""
from pathlib import Path
import json

from bimo import Bimo


def main():
    pen = Bimo.load(threads=1)
    dest = Path("page-demo")
    dest.mkdir(exist_ok=False)
    v = pen.explore(seed=8, amount=-0.45)
    text = "山沐[⿰氵木]水"
    page = pen.write(text, continuous=True, style=v)
    page.to_svg(dest / "page.svg")

    # Keep the first glyph and the first half of the next in page coordinates.
    n = len(page[1]["ink"]) // 2
    prefix = [page[0], dict(page[1], ink=page[1]["ink"][:n])]
    resumed = pen.write(text, continuous=True, prefix=prefix, style=v)
    assert resumed[0]["ink"] == page[0]["ink"]
    assert resumed[1]["ink"][:n] == page[1]["ink"][:n]
    resumed.to_json(dest / "resumed.json")
    resumed.replay(dest / "resumed.svg")
    pen.style.save(v, dest / "style.json")
    (dest / "prefix.json").write_text(json.dumps(resumed.prefix, ensure_ascii=False), encoding="utf-8")
    for g in resumed:
        print(g["char"], g["via"], "row", g["row"], "given", g["given"],
              "added", len(g["ink"]) - g["given"], "cap", g["cap"])


if __name__ == "__main__":
    main()
