"""Public contract checks. All test output is temporary."""
from contextlib import closing, redirect_stderr, redirect_stdout
from http.client import HTTPConnection
import io
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from xml.etree import ElementTree

from bimo import Bimo, BimoError, Result, StyleError, StyleSpace, __version__, units
from bimo.cli import main
from bimo.web import server


class ContractTests(unittest.TestCase):
    def test_result_offline(self):
        glyphs = [dict(char="山", via="native", cap=False,
                       ink=[[47, 8, 1], [47, 83, 0], [1, 0, 1], [2, 2, 0], [3, 1, 0], [4, 2, 1], [5, 0, 0]])]
        result = Result(glyphs, style=[0]*128, metadata={"text": "山"})
        self.assertIsInstance(result, list)
        self.assertEqual(result[0], glyphs[0])
        self.assertEqual(result[:], result.glyphs)
        self.assertEqual(json.loads(json.dumps(result)), glyphs)
        self.assertEqual([len(s) for s in result.strokes[0]], [2, 3, 2])
        self.assertEqual(result.strokes[0][0], [[47, 8], [47, 83]])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for fn, name in [(result.to_json, "full.json"), (result.to_svg, "ink.svg"),
                             (result.replay, "replay.svg")]:
                data = fn(root / name)
                self.assertEqual(data, (root / name).read_text(encoding="utf-8"))
            self.assertEqual(json.loads(result.to_json()), result.to_dict())
            self.assertFalse(ElementTree.fromstring(result.to_svg()).findall(".//{*}animate"))
            self.assertTrue(ElementTree.fromstring(result.replay()).findall(".//{*}animate"))

    def test_style_math(self):
        space = StyleSpace()
        a, b = [0]*128, [2]*128
        self.assertEqual(space.interpolate(a, b, 0), a)
        self.assertEqual(space.interpolate(a, b, 1), b)
        self.assertEqual(space.interpolate(a, b), space.mix([a, b]))
        self.assertEqual(space.mix([a, b], [3, 1]), [.5]*128)
        self.assertEqual(space.mix([a, b], [1e308, 1e308]), [1]*128)
        self.assertAlmostEqual(space.distance(a, b), math.sqrt(512))
        for weights in ([], [1], [0, 0], [-1, 1], [1, math.nan], [True, 0], "ab"):
            with self.subTest(weights=weights), self.assertRaises(StyleError):
                space.mix([a, b], weights)
        for t in (-.1, 1.1, False, "0", math.inf, 10**999):
            with self.assertRaises(StyleError):
                space.interpolate(a, b, t)
        with self.assertRaises(StyleError):
            space.mix([])

    def test_style_files_cli(self):
        space = StyleSpace()
        with TemporaryDirectory() as tmp:
            a, b, c = [str(Path(tmp) / (name + ".json")) for name in "abc"]
            space.save([0]*128, a)
            space.save([2]*128, b)
            main(["interpolate", a, b, "--t", ".25", "--out", c])
            self.assertEqual(space.load(c), [.5]*128)
            main(["mix", a, b, "--weights", "1", "3", "--out", c])
            self.assertEqual(space.load(c), [1.5]*128)
            with redirect_stdout(io.StringIO()) as out:
                main(["distance", a, b])
            self.assertAlmostEqual(float(out.getvalue()), math.sqrt(512))
            Path(c).write_text("{}", encoding="utf-8")
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as failure:
                main(["--json-errors", "distance", a, c])
            self.assertEqual(failure.exception.code, 2)
            self.assertEqual(json.loads(err.getvalue())["code"], "invalid_style")

    def test_formula_positions(self):
        for text, code, unit in [
            ("", "empty_text", None), ("  ", "empty_text", None),
            (None, "invalid_text", None), ("\ud800", "invalid_text", None),
            ("山水[⿰木]", "invalid_formula", 3), ("山[⿰木水][⿱木]", "invalid_formula", 3),
            ("山[⿰木", "invalid_formula", 2),
        ]:
            with self.subTest(text=text), self.assertRaises(BimoError) as error:
                units(text)
            self.assertEqual((error.exception.code, error.exception.unit), (code, unit))


@unittest.skipUnless(os.environ.get("BIMO_TEST_ASSETS"), "set BIMO_TEST_ASSETS for runtime tests")
class InstalledContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = os.environ["BIMO_TEST_ASSETS"]
        cls.pen = Bimo.load(cls.root, threads=1)

    def test_result_snapshot_and_reproduction(self):
        pen = self.pen
        default = pen.get_style()
        custom = pen.style.interpolate("default", pen.explore(seed=17, amount=.35))
        result = pen.write("山水", style=custom)
        self.assertIsInstance(result, Result)
        self.assertEqual(pen.get_style(), default)
        self.assertEqual(result.metadata["version"], __version__)
        self.assertIsNone(result.metadata["planner_revision"])
        self.assertEqual(result.metadata["base_revision"], pen.assets.revision("base"))
        custom[0] += 1
        result.style[0] += 2
        result.metadata["text"] = "更改"
        pen.set_style(custom)
        try:
            saved = json.loads(result.to_json())
            self.assertEqual(saved["metadata"]["text"], "山水")
            self.assertEqual(saved["schema_version"], 1)
            self.assertNotEqual(saved["vector"], custom)
            self.assertEqual(saved["vector"], result.style)
            same = pen.write(saved["metadata"]["text"], style=saved["vector"])
            self.assertEqual(same.to_dict(), saved)
        finally:
            pen.set_style()
        self.assertEqual(pen.get_style(), default)
        for glyph, strokes in zip(result, result.strokes, strict=True):
            self.assertEqual(glyph["ink"], [[x, y, int(i == 0)] for s in strokes
                                            for i, (x, y) in enumerate(s)])

    def test_composition_and_routes(self):
        pen = self.pen
        result = pen.write("山[沐⿰]轲")
        self.assertEqual([g["via"] for g in result], ["native", "compose", "structure"])
        self.assertEqual(result.metadata["planner_revision"], pen.assets.revision("structure"))
        self.assertEqual(result[1]["ink"], pen.compose("⿰氵木")["ink"])
        self.assertIsInstance(pen.compose("沐⿰"), dict)
        self.assertEqual(result[-1], result.glyphs[-1])

    def test_request_errors(self):
        for text, opts, code, index in [
            ("", {}, "empty_text", None), ("山 水", {}, "unsupported_space", 2),
            ("山[⿰氵木]🙂", {}, "unsupported_character", 3),
            ("山🙂", {}, "unsupported_character", 2),
            ("山[沐⿱]", {}, "invalid_formula", 2),
            ("山[沐⿰]，", {}, "unsupported_punctuation", 3),
            ("山", {"style": [1]*127}, "invalid_style", None),
            ("山", {"map_punctuation": 1}, "invalid_request", None),
            ("山", {"max_glyphs": True}, "invalid_request", None),
            ("山水", {"max_glyphs": 1}, "too_many_units", None),
        ]:
            with self.subTest(text=text, code=code), self.assertRaises(BimoError) as error:
                self.pen.write(text, **opts)
            self.assertEqual((error.exception.code, error.exception.unit), (code, index))

    def test_cli_contract(self):
        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "result.json"
            g = Path(tmp) / "ink.json"
            main(["--assets", self.root, "write", "山，水", "--map-punctuation",
                  "--record", str(f), "--json", str(g)])
            out = self.pen.write("山，水", map_punctuation=True)
            self.assertEqual(json.loads(f.read_text(encoding="utf-8")), out.to_dict())
            self.assertEqual(json.loads(g.read_text(encoding="utf-8")), out.glyphs)
        for text in ("山[⿰氵木]🙂", ""):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                main(["--assets", self.root, "--json-errors", "write", text])
            with self.assertRaises(BimoError) as exc:
                self.pen.write(text)
            self.assertEqual(json.loads(err.getvalue()), exc.exception.as_dict())

    def test_http_contract(self):
        pen = self.pen
        with server(pen) as srv:
            thread = Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            def post(path, body, status=200):
                conn = HTTPConnection("127.0.0.1", srv.server_port, timeout=30)
                try:
                    conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
                    r = conn.getresponse()
                    payload = json.load(r)
                    self.assertEqual(r.status, status, payload.get("error"))
                    return payload
                finally:
                    conn.close()
            try:
                with closing(HTTPConnection("127.0.0.1", srv.server_port, timeout=10)) as conn:
                    conn.request("GET", "/")
                    response = conn.getresponse()
                    self.assertEqual(response.status, 404)
                    self.assertEqual(json.load(response)["code"], "not_found")
                v = pen.explore(seed=17, amount=.35)
                out = post("/write", {"text": "山，水", "style": v, "map_punctuation": True})
                self.assertEqual(out, pen.write("山，水", style=v, map_punctuation=True).to_dict())
                self.assertEqual(out["glyphs"][1]["original"], "，")
                for text in ("山[⿰氵木]🙂", "", "山[沐⿱]", "山，水"):
                    with self.assertRaises(BimoError) as exc:
                        pen.write(text)
                    self.assertEqual(post("/write", {"text": text}, 400), exc.exception.as_dict())
                self.assertEqual(post("/write", {"text": "山", "map_punctuation": "yes"}, 400)
                                 ["code"], "invalid_request")
                blend = post("/style", {"operation": "mix", "points": ["default", v], "weights": [1, 3]})
                between = post("/style", {"operation": "interpolate", "a": "default", "b": v, "t": .75})
                self.assertEqual(blend, between)
                self.assertEqual(between["vector"], pen.style.interpolate("default", v, .75))
                distance = post("/style", {"operation": "distance", "a": v, "b": "default"})
                self.assertAlmostEqual(distance["distance"], .35, places=6)
                self.assertEqual(post("/style", {"operation": "mix", "points": []}, 400)["code"],
                                 "invalid_style")
                self.assertEqual(post("/unknown", {}, 404)["code"], "not_found")
            finally:
                srv.shutdown()
                thread.join()
