"""This suite must work with just CPython, without a network or real assets."""
import json
import math
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from xml.etree import ElementTree

from bimo import Bimo, Result, ResourceError, Resources, formula, units, vector
from bimo.cli import main
from bimo.render import svg
from bimo.resources import FAMILY, digest
from bimo.style import StyleSpace


class OfflineTests(unittest.TestCase):
    def test_no_model_import(self):
        subprocess.run([sys.executable, "-B", "-c",
                        "import bimo,sys; assert not {'torch','numpy','safetensors',"
                        "'bimo.model.network','bimo.structure.planner'} & sys.modules.keys()"],
                       check=True)

    def test_no_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ResourceError, "base"):
                Bimo.load(tmp)
            self.assertEqual(StyleSpace(Resources(tmp)).resolve([0]*128), [0]*128)

    def test_vector(self):
        v = [0.1] * 128
        other = vector(v)
        self.assertEqual(len(other), 128)
        self.assertEqual(vector(other), other)
        other[0] = 0
        self.assertEqual(v[0], 0.1)
        for bad in ([1]*127, [1]*129, [v], [False]*128, [math.inf]*128, ["0"]*128,
                    [math.nan]*128, [10**999]*128, "other", {}, None):
            with self.subTest(kind=type(bad)), self.assertRaises(ValueError):
                vector(bad)

    def test_style_pack_and_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "style"
            folder.mkdir()
            point = folder / "default.json"
            point.write_text(json.dumps([0]*128))
            manifest = {"schema": 1, "family": FAMILY, "pack": "style",
                        "requires": {}, "files": {"default.json": digest(point)}}
            (folder / "manifest.json").write_text(json.dumps(manifest))
            store = Resources(tmp)
            self.assertEqual(StyleSpace(store).resolve(), [0]*128)
            point.write_text("[]")
            with self.assertRaisesRegex(ResourceError, "damaged"):
                store.verify()

    def test_ids(self):
        for expr in ("⿰氵木", "氵⿰木", "氵木⿰"):
            self.assertEqual(formula(expr).ids, "⿰氵木")
        self.assertEqual(formula("沐⿰", {"沐": "⿰氵木"}.get).label, "沐")
        self.assertEqual(formula("⿱艹⿰氵木").ids, "⿱艹⿰氵木")
        self.assertEqual(len(units("山[⿰氵木]水")), 3)
        for expr in ("⿰", "木⿳水", "⿰氵", "⿰A氵", "⿰木木木", "⿰木"*10+"木"):
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                formula(expr)
        with self.assertRaises(ValueError):
            units("山[⿰木木")
        with self.assertRaises(ValueError):
            formula("沐⿱", {"沐": "⿰氵木"}.get)

    def test_render(self):
        trace = [dict(char="山", via="native", cap=False, ink=[[0, 0, 1], [2, 1, 0]])]
        trace[0]["query"] = "<tag>&"
        doc = ElementTree.fromstring(svg(trace, replay=True))
        self.assertTrue(doc.findall(".//{*}animate"))
        self.assertFalse(doc.findall(".//{*}tag"))
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "ink.svg"
            record = Path(folder) / "ink.json"
            Result(trace, style=[0]*128, metadata={"text": "山"}).save(record)
            main(["layout", str(record), "--svg", str(dest), "--replay"])
            self.assertTrue(ElementTree.parse(dest).findall(".//{*}animate"))


if __name__ == "__main__":
    unittest.main()
