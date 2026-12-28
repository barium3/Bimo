"""Use local packs specified by BIMO_HOME. Write results to a fresh directory."""
from pathlib import Path
import json
from bimo import Bimo


def main():
    pen = Bimo.load(threads=1)
    point = pen.explore(seed=17, amount=0.35)
    result = pen.write("山[⿰氵木]水", style=point)
    dest = Path("outputs")
    dest.mkdir(exist_ok=False)
    for glyph in result:
        print(glyph["char"], glyph["via"], len(glyph["ink"]))
    pen.style.save(result.style, dest / "style.json")
    (dest / "ink.json").write_text(json.dumps(result.glyphs, ensure_ascii=False), encoding="utf-8")
    result.to_json(dest / "record.json")
    result.to_svg(dest / "ink.svg")
    result.replay(dest / "replay.svg")
    print(dest.resolve())


if __name__ == "__main__":
    main()
