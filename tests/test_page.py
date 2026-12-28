"""Page coordinates and the boundary between supplied and generated points."""
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from bimo import Bimo, BimoError, Result
from bimo.cli import main
from bimo.prefix import prepare
from bimo.render import svg
from bimo.web import server


class PrefixTests(unittest.TestCase):
    def test_validation(self):
        for bad in ([], {}, [1], [[1, 2]], [[0, 0, 0]], [[0, 0, 2]],
                    [[0, True, 1]], [[1e100, 0, 1]], [[math.nan, 0, 1]],
                    [[0, math.inf, 1]], [[0, 0, 1]]*551,
                    [{"ink": [[0, 0, 1]], "row": 1}], {"ink": [[0, 0, 1]], "char": "水"}):
            with self.subTest(bad=str(bad)[:30]), self.assertRaises(BimoError) as exc:
                prepare(bad, ["山"], False, None)
            self.assertEqual(exc.exception.code, "invalid_prefix")
        with self.assertRaises(BimoError):
            prepare(None, ["山"], False, True)
        with self.assertRaises(BimoError):
            prepare([[0, 0, 1]], ["山", "水"], False, None)

    def test_global_svg(self):
        glyphs = [dict(char="山", ink=[[0, 0, 1], [1, 0, 0]], row=0),
                  dict(char="水", ink=[[2, 3, 1], [3, 4, 0]], row=1)]
        root = ElementTree.fromstring(svg(glyphs, replay=True))
        paths = root.findall(".//{*}path")
        self.assertEqual(len(paths), 2)
        self.assertNotEqual(paths[0].get("d").split("L")[0], paths[1].get("d").split("L")[0])
        self.assertEqual([g.get("data-row") for g in root.findall(".//{*}g")], ["0", "1"])
        self.assertEqual(len(root.findall(".//{*}animate")), 2)


@unittest.skipUnless(os.environ.get("BIMO_TEST_ASSETS"), "set BIMO_TEST_ASSETS for runtime tests")
class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = os.environ["BIMO_TEST_ASSETS"]
        cls.pen = Bimo.load(cls.root, threads=1)

    def test_native_memory_and_reset(self):
        pen = self.pen
        before = pen.write("山水")
        self.assertNotIn("row", before[0])
        page = pen.write("山水", continuous=True)
        self.assertIsInstance(page, Result)
        self.assertTrue(page.metadata["continuous"])
        self.assertNotEqual(page[0]["ink"][0][:2], page[1]["ink"][0][:2])
        self.assertIsNone(page.prefix)
        self.assertEqual(before, pen.write("山水"))
        self.assertEqual(page.to_dict(), pen.write("山水", continuous=True).to_dict())

    def test_single_prefix(self):
        src = [[1.234567890123, -2.25, 1], [1.235, -2.21, 0]]
        pen = self.pen
        r = pen.write("清", prefix=src)
        self.assertTrue(r.metadata["partial"])
        self.assertEqual(r[0]["given"], 2)
        self.assertEqual(r[0]["ink"][:2], src)
        self.assertGreater(len(r[0]["ink"]), 2)
        self.assertEqual(pen.write("清", prefix=r.prefix), r)
        self.assertEqual(pen.write("清", prefix=src, partial=False)[0]["ink"], src)
        src[0][0] = 33
        r.prefix[0]["ink"][0][0] = 88
        self.assertEqual(r[0]["ink"][0][0], 1.234567890123)

    def test_mixed_and_custom(self):
        pen = self.pen
        text = "山沐[⿰氵木]水"
        default = pen.get_style()
        v = pen.explore(seed=17, amount=.35)
        a = pen.write(text, continuous=True, style=v)
        self.assertEqual([g["via"] for g in a], ["native", "structure", "compose", "native"])
        self.assertFalse(a[2]["root_lookup"])
        self.assertNotEqual(a[1]["ink"], pen.write(text, continuous=True)[1]["ink"])
        self.assertEqual(default, pen.get_style())
        for j in (1, 2):
            n = len(a[j]["ink"]) // 2
            src = a[:j] + [dict(a[j], ink=a[j]["ink"][:n])]
            r = pen.write(text, continuous=True, prefix=src, style=v)
            self.assertEqual([g["given"] for g in r], [len(g["ink"]) for g in src]+[0]*(3-j))
            for g, original in zip(r, src):
                self.assertEqual(g["ink"][:g["given"]], original["ink"])
                self.assertEqual(g["row"], original["row"])
            self.assertGreater(len(r[j]["ink"]), n)
            self.assertEqual(r.to_dict(), pen.write(text, continuous=True,
                                                   prefix=r.prefix, style=r.style).to_dict())
        self.assertFalse(any(p.requires_grad or p.grad is not None
                             for m in (pen._net, pen._structure.planner) for p in m.parameters()))

    def test_rows_and_fixed_input(self):
        p = [{"char": "山", "row": 0, "ink": [[5, 6, 1], [5, 7, 0]]},
             {"char": "水", "row": 1, "ink": [[4, 8, 1], [4, 9, 0]]}]
        a = self.pen.write("山水林", continuous=True, prefix=p, partial=False)
        self.assertEqual(a.prefix, p)
        self.assertEqual([r["ink"] for r in a[:2]], [r["ink"] for r in p])
        self.assertIn(a[2]["row"], (1, 2))
        for bad in (dict(p[1], row=2), dict(p[1], char="山"), dict(p[1], row=True)):
            with self.assertRaises(BimoError) as err:
                self.pen.write("山水", prefix=[p[0], bad], continuous=True)
            self.assertEqual((err.exception.code, err.exception.unit), ("invalid_prefix", 2))
        for opts in ({"continuous": 1}, {"partial": 1}, {"prefix": p, "continuous": True}):
            with self.assertRaises(BimoError):
                self.pen.write("山", **opts)

    def test_cli_and_http(self):
        prefix = [[0, 0, 1], [.04, .08, 0]]
        desired = self.pen.write("山水", prefix=prefix, continuous=True)
        with TemporaryDirectory() as tmp:
            src = Path(tmp)/"p.json"
            dst = Path(tmp)/"r.json"
            src.write_text(json.dumps(prefix), encoding="utf-8")
            main(["--assets", self.root, "write", "山水", "--continuous", "--prefix", str(src),
                  "--record", str(dst)])
            self.assertEqual(json.loads(dst.read_text(encoding="utf-8")), desired.to_dict())
        with server(self.pen) as srv:
            thread = Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            def send(points):
                payload = {"continuous": True, "text": "山水", "prefix": points}
                req = Request(f"http://{srv.expected}/write", data=json.dumps(payload).encode(),
                              headers={"Content-Type": "application/json"})
                with urlopen(req, timeout=30) as response:
                    return json.load(response)
            try:
                self.assertEqual(send(prefix), desired.to_dict())
                with self.assertRaises(HTTPError) as exc:
                    send([[0, 0, 0]])
                with exc.exception as response:
                    self.assertEqual(response.code, 400)
                    self.assertEqual(json.load(response)["code"], "invalid_prefix")
            finally:
                srv.shutdown()
                thread.join()
