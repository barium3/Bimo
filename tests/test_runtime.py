"""Opt-in integration tests with the five private local packs."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError

from bimo import Bimo, ResourceError, Resources
from bimo.web import server


@unittest.skipUnless(os.environ.get("BIMO_TEST_ASSETS"), "set BIMO_TEST_ASSETS for runtime tests")
class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(os.environ["BIMO_TEST_ASSETS"]).resolve()
        cls.pen = Bimo.load(cls.root, threads=1)

    def test_independent_packs(self):
        point = self.pen.get_style()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def add(*keys):
                for key in keys:
                    # Hub blobs may be read-only. Damage tests need writable
                    # private copies, never the cached files or their links.
                    shutil.copytree(self.root / key, root / key, copy_function=shutil.copyfile)
            add("base")
            compact = Bimo.load(root, style=point)
            self.assertEqual(compact.write("山")[0]["ink"], self.pen.write("山")[0]["ink"])
            with self.assertRaisesRegex(ResourceError, "style"):
                Bimo.load(root)
            add("style")
            native = Bimo.load(root)
            self.assertEqual(native.write("山水"), self.pen.write("山水"))
            self.assertNotIn("_structure", vars(native))
            self.assertNotIn("_symbols", vars(native))
            default_file = root / "style/default.json"
            original_file = default_file.read_bytes()
            default_file.write_bytes(b"[]")
            self.assertEqual(Bimo.load(root, style=point).write("山")[0]["ink"],
                             self.pen.write("山")[0]["ink"])
            with self.assertRaises(ResourceError):
                Bimo.load(root)
            default_file.write_bytes(original_file)
            with self.assertRaisesRegex(ResourceError, "symbols"):
                native.write("沐⿰")
            add("symbols")
            with self.assertRaisesRegex(ResourceError, "structure"):
                native.compose("⿰氵木")
            add("structure")
            self.assertEqual(native.write("沐⿰"), self.pen.write("沐⿰"))
            with self.assertRaises(ValueError):
                native.write("枂⿰")
            self.assertTrue(native.compose("⿰木月")["ink"])
            self.assertEqual(native.write("轲")[0]["via"], "structure")
            # Damaged optional assets should not disable unrelated native calls.
            (root / "structure/planner.safetensors").write_bytes(b"damaged test fixture")
            again = Bimo.load(root)
            self.assertEqual(again.write("山"), self.pen.write("山"))
            with self.assertRaisesRegex(ResourceError, "damaged"):
                again.write("沐⿰")

    def test_routes(self):
        pen = self.pen
        self.assertEqual(len(Resources(self.root).verify()), 5)
        self.assertEqual([r["via"] for r in pen.write("山[⿰氵木]轲")],
                         ["native", "compose", "structure"])
        ink = pen.compose("沐⿰")["ink"]
        for expr in ("⿰氵木", "氵⿰木", "氵木⿰"):
            g = pen.compose(expr)
            self.assertFalse(g["root_lookup"])
            self.assertEqual(g["ink"], ink)
        self.assertEqual(pen.compose("枂⿰")["ink"], pen.compose("⿰木月")["ink"])
        self.assertFalse(any(p.requires_grad for net in (pen._net, pen._structure.planner)
                             for p in net.parameters()))

    def test_styles(self):
        pen = self.pen
        z = pen.get_style()
        self.assertEqual(pen.explore(seed=8, amount=0), z)
        v = pen.explore(seed=17, amount=.35)
        self.assertNotEqual(v, z)
        before = pen.compose("沐⿰")
        after = pen.compose("沐⿰", style=v)
        self.assertNotEqual(after["ink"], before["ink"])
        self.assertEqual(pen.get_style(), z)
        self.assertEqual(after, pen.compose("沐⿰", style=json.loads(json.dumps(v))))
        self.assertEqual(pen.compose("沐⿰"), before)
        for bad in ("base", "other", [1]*127, [False]*128):
            with self.assertRaises(ValueError):
                pen.set_style(bad)
        self.assertEqual(pen.get_style(), z)

    def test_text_errors(self):
        for bad in ("山 水", "山\n水", "你好，世界！", "沐⿱", "⿰木"):
            with self.assertRaises(ValueError):
                self.pen.write(bad)
        rows = self.pen.write("你好，世界！", map_punctuation=True)
        self.assertEqual([r["original"] for r in rows if "original" in r], ["，", "！"])
        self.assertEqual("".join(r["char"] for r in rows), "你好,世界!")

    def test_local_http(self):
        with server(self.pen) as srv:
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            def post(payload):
                req = Request(f"http://{srv.expected}/write", data=json.dumps(payload).encode(),
                              headers={"Content-Type": "application/json"})
                with urlopen(req, timeout=30) as resp:
                    return json.load(resp)
            try:
                style = self.pen.explore(seed=17, amount=.35)
                out = post({"text": "山水", "style": style})
                self.assertEqual(out["glyphs"], self.pen.write("山水", style=style))
                self.assertEqual(post({"text": "山水"})["vector"], self.pen.get_style())
                for bad in ({"text": "山"*17}, {"text": "山", "style": None}, {"text": "沐⿱"}):
                    with self.assertRaises(HTTPError) as err:
                        post(bad)
                    self.assertEqual(err.exception.code, 400)
                    err.exception.close()
            finally:
                srv.shutdown()
                t.join()


if __name__ == "__main__":
    unittest.main()
