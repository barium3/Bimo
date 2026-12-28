"""Offline composition invariants and opt-in Bimo endpoint tests."""
from contextlib import redirect_stdout
import io
import json
import math
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.request import urlopen, Request
from xml.etree import ElementTree

from bimo import Bimo, BimoError, Layout, Result
from bimo.cli import main
from bimo.web import server


def fixture(n=5):
    return Result([dict(char="木", via="native", cap=False, ink=[[0, 0, 1], [1, 2, 0], [2, 1, 1]])
                   for _ in range(n)], style=[0]*128, metadata={"text": "木"*n})


class LayoutTests(unittest.TestCase):
    def test_horizontal(self):
        src = fixture()
        r = src.layout(bounds=(10, 20, 240, 360), font_size=100, letter_spacing=20,
                       line_spacing=15, padding=10)
        self.assertEqual([g["center"] for g in r.placed],
                         [[70, 80], [190, 80], [70, 195], [190, 195], [70, 310]])
        self.assertEqual([g["line"] for g in r.placed], [0, 0, 1, 1, 2])
        self.assertEqual(r.frame, (10, 20, 240, 360))
        self.assertEqual(src, r)
        self.assertEqual(src, fixture())
        self.assertEqual(r.warnings, [])
        self.assertEqual(r.size, r.bounds[2:])

    def test_vertical(self):
        for direction, xs in (("vertical", [150,150,50]), ("vertical-lr", [50,50,150])):
            spec = Layout(direction=direction, bounds=(0, 0, 200, 210), font_size=100, letter_spacing=10)
            r = spec.place(fixture(3))
            self.assertEqual([g["center"][0] for g in r.glyphs], xs)
            self.assertEqual([g["center"][1] for g in r.glyphs], [50,160,50])
            for g in r.glyphs:
                a, b, c = g["ink"]
                self.assertAlmostEqual(b[0]-a[0], (b[1]-a[1])/2)
                self.assertGreater(c[0], b[0])
                self.assertEqual([p[2] for p in g["ink"]], [1,0,1])

    def test_alignment_and_overflow(self):
        r = fixture(2)
        for align, x in (("start",25), ("center",75), ("end",125)):
            self.assertEqual(r.layout(bounds=(0,0,200,100),font_size=50,
                                      align=align).placed[0]["center"][0], x)
        over = r.layout(bounds=(0,0,80,80),font_size=80,wrap=False)
        self.assertEqual(over.warnings, [{"code": "layout_shrunk", "factor": .5}])
        self.assertEqual(len(over.placed), 2)
        self.assertTrue(over.completed)
        with self.assertRaises(BimoError) as e:
            r.layout(bounds=(0,0,80,80),font_size=80,overflow="error")
        self.assertEqual(e.exception.code, "layout_overflow")

    def test_geometry(self):
        r = fixture(2).layout(font_size=100)
        moved = r.move(x=11,y=-17)
        self.assertEqual(moved.bounds, (r.bounds[0]+11,r.bounds[1]-17,*r.size))
        self.assertEqual(moved.placed[0]["center"], [61,33])
        for a,b in zip(r.rotate(90).size,r.size[::-1]):
            self.assertAlmostEqual(a,b)
        for a,b in zip(r.scale(2).size,r.size):
            self.assertAlmostEqual(a,2*b)
        page = r.fit(300,200,padding=10)
        self.assertEqual(page.frame,(0,0,300,200))
        for g in page.placed:
            for x,y,_ in g["ink"]:
                self.assertTrue(10 < x < 290 and 10 < y < 190)
        doc = ElementTree.fromstring(r.to_svg(width=1200,height=800,padding=80,align="center"))
        self.assertEqual(doc.get("viewBox"), "0 0 1200 800")
        self.assertTrue(ElementTree.fromstring(r.replay()).findall(".//{*}animate"))

    def test_offline_record_cli(self):
        r = fixture().layout(bounds=(12,32,300,400),direction="vertical").rotate(12).move(20,10)
        with TemporaryDirectory() as temp:
            file = Path(temp)/"source.json"
            r.save(file)
            self.assertEqual(Result.load(file).to_dict(),r.to_dict())
            original = r.to_dict()
            original["placed"] = []
            self.assertEqual(Result.from_dict(original).placed,r.placed)
            output = Path(temp)/"out.svg"
            main(["layout",str(file),"--bounds","0","0","500","200","--svg",str(output)])
            self.assertEqual(ElementTree.parse(output).getroot().get("viewBox"),"0 0 500 200")
            with redirect_stdout(io.StringIO()) as buf:
                main(["layout",str(file)])
            self.assertEqual(json.loads(buf.getvalue()),r.placed)

    def test_status_and_invalid_data(self):
        r=fixture(1)
        self.assertTrue(r.completed)
        self.assertFalse(r.truncated)
        self.assertFalse(r.cut(.5).completed)
        self.assertTrue(r.cut(.5).warnings)
        r[0]["cap"]=True
        self.assertTrue(r.truncated)
        self.assertFalse(r.completed)
        self.assertEqual(r.warnings[0]["code"],"point_limit")
        n=Result([dict(fixture(1)[0],given=3)],style=r.style,
                 metadata={"partial":True,"prefix_units":1})
        self.assertFalse(n.completed)
        self.assertEqual(n.warnings[0]["code"],"no_new_motion")
        for opts in [dict(bounds=[0,0,1]),dict(bounds=[0,0,0,2]),dict(font_size=True),
                     dict(direction="left"),dict(letter_spacing=-2),dict(wrap=0),
                     dict(bounds=[0,0,20,20],padding=12), dict(line_spacing=math.nan)]:
            with self.subTest(opts=opts),self.assertRaises(BimoError):
                r.layout(**opts)
        for invalid in [{}, [], dict(r.to_dict(),glyphs=[]),dict(r.to_dict(),schema_version=8),
                        dict(r.to_dict(),transforms=[{"op":"unknown"}]),
                        dict(r.to_dict(),transforms=[{"op":"scale","value":1e12}]*30)]:
            with self.assertRaises(BimoError):
                Result.from_dict(invalid)


@unittest.skipUnless(os.environ.get("BIMO_TEST_ASSETS"), "set BIMO_TEST_ASSETS for runtime tests")
class WriterLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=os.environ["BIMO_TEST_ASSETS"]
        cls.pen=Bimo.load(cls.root,threads=1)

    def test_inherit_and_append(self):
        pen=self.pen
        v=pen.explore(seed=8,amount=-.45)
        a=pen.write("山水",continuous=True,style=v,bounds=(0,0,400,200),font_size=80)
        b=a.append("林")
        self.assertEqual(b.style,v)
        self.assertTrue(b.metadata["continuous"])
        self.assertFalse(b.metadata["partial"])
        self.assertEqual(b.frame,a.frame)
        self.assertEqual([g["ink"] for g in b[:2]],[g["ink"] for g in a])
        self.assertEqual(len(a),2)
        self.assertEqual(b.to_dict(),pen.write("山水林",prefix=a.to_dict()).to_dict())
        self.assertEqual(pen.write("山水林",prefix=a,style="default").style,pen.get_style())
        self.assertEqual(pen.write("山水",prefix=a[:1]).style,v)
        with TemporaryDirectory() as tmp:
            rec=Path(tmp)/"record.json"
            a.save(rec)
            self.assertEqual(Result.load(rec,pen=pen).append("林").to_dict(),b.to_dict())

    def test_cut_and_independent(self):
        pen=self.pen
        a=pen.write("清风",style=pen.explore(seed=17,amount=.35))
        with self.assertRaises(BimoError) as exc:
            pen.write("清风徐",prefix=a,continuous=True)
        self.assertEqual(exc.exception.code,"invalid_prefix")
        with self.assertRaises(BimoError):
            pen.write("清风",continuous=True,prefix=a.placed)
        b=a.append("徐来")
        self.assertFalse(b.metadata["continuous"])
        self.assertEqual(b[1]["ink"],a[1]["ink"])
        self.assertEqual(len(b),4)
        cut=a.cut(.5,unit=1)
        self.assertEqual(len(cut),1)
        c=pen.write("清",prefix=cut)
        self.assertEqual(c.style,a.style)
        self.assertEqual(c[0]["ink"][:c[0]["given"]],cut[0]["ink"])
        self.assertGreater(len(c[0]["ink"]),c[0]["given"])

    def test_reflow_and_spacing(self):
        pen=self.pen
        opts=dict(bounds=(0,0,500,500),font_size=80)
        r=pen.write("山 [⿰氵木]\n水",continuous=True,**opts)
        self.assertEqual([g["cell"] for g in r.placed],[0,2,0])
        self.assertEqual([g["line"] for g in r.placed],[0,0,1])
        self.assertEqual(r.glyphs,pen.write("山[⿰氵木]水",continuous=True).glyphs)
        self.assertEqual(pen.write("山 水",layout=Layout()).placed[1]["cell"],2)
        with self.assertRaises(BimoError) as err:
            pen.write("山 [⿰氵木] 水")
        self.assertEqual(err.exception.code,"unsupported_space")
        p=r.layout(direction="vertical",**opts).cut(.5,unit=2)
        nxt=pen.write("山 [⿰氵木]\n水",prefix=p)
        self.assertEqual(nxt[1]["ink"][:len(p[1]["ink"])],p[1]["ink"])
        self.assertEqual(nxt[1]["via"],"compose")
        self.assertEqual(nxt[0]["ink"],r[0]["ink"])
        self.assertEqual(nxt.to_dict()["layout"]["direction"],"vertical")
        extra=pen.write("沐⿰",continuous=True).append("林")
        self.assertEqual([g["via"] for g in extra],["compose","native"])

    def test_http_reflow(self):
        pen=self.pen
        with server(pen) as srv:
            thread = Thread(target=srv.serve_forever, daemon=True)
            thread.start()
            def post(path, body):
                req=Request("http://"+srv.expected+path,data=json.dumps(body).encode(),
                            headers={"Content-Type":"application/json"})
                with urlopen(req,timeout=30) as resp:
                    return json.load(resp)
            try:
                spec=dict(bounds=[10,20,200,300],direction="vertical",font_size=55)
                base=pen.write("山水",continuous=True,style=pen.explore(seed=3,amount=.45))
                placed=post("/layout",dict(record=base.to_dict(),layout=spec))
                self.assertEqual(placed,base.layout(**spec).to_dict())
                b=post("/write",dict(text="山水林",prefix=placed))
                self.assertEqual(b,base.layout(**spec).append("林").to_dict())
            finally:
                srv.shutdown()
                thread.join()
