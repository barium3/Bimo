"""Data-only lookup. Extended IDS are optional and consulted last."""
from functools import cached_property

from ..resources import read_json, ResourceError
from ..syntax import parse


class Symbols:
    def __init__(self, assets, vocab):
        self.assets = assets
        folder = assets.require("symbols")
        self.ids = read_json(folder / "ids.json")
        self.strokes = read_json(folder / "strokes.json")
        self.native = "".join(c for c in vocab if 0x4e00 <= ord(c) <= 0x9fff)
        self.indices = [vocab[c] for c in self.native]
        if not isinstance(self.ids, dict) or not isinstance(self.strokes, dict):
            raise ResourceError("Invalid symbol tables")

    @cached_property
    def extended(self):
        if not self.assets.available("extended"):
            return {}
        return read_json(self.assets.require("extended") / "ids.json")

    def spelling(self, char):
        return self.ids.get(char) or self.extended.get(char)

    def trees(self, chars):
        return {c: parse(self.ids[c]) for c in chars if c in self.ids}

    def codes(self, chars):
        return {c: self.strokes[c] for c in chars if c in self.strokes}
