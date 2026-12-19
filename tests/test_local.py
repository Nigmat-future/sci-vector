"""Offline regression tests on synthetic diagrams. No Office process is required."""
import json
import sys
from argparse import Namespace
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile
from PIL import Image, ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"sci-vector"/"scripts"))
import sci_vector
from make_example import example
from live import read_scene
from scene_check import validate

class Regression(unittest.TestCase):
    def setUp(self):
        self.work=tempfile.TemporaryDirectory()
        self.root=Path(self.work.name)
        self.addCleanup(self.work.cleanup)
    def build(self,src,folder="out",**options):
        opts=dict(cmd="trace",input=self.root/src,out=self.root/folder,no_ocr=True,
                  min_score=.85,no_gradients=False,layout=None,profile="balanced",pptx=False)
        opts.update(options)
        sci_vector.execute(Namespace(**opts))
        return json.loads((self.root/folder/"report.json").read_text(encoding="utf8"))
    def test_ocr_groups_gradient_roundtrip(self):
        example(self.root)
        r=self.build("source.png",no_ocr=False,pptx=True)
        self.assertEqual([l["text"] for l in r["labels"]],
                         ["Vesicle uptake","Free vesicle","Binding","Internalization"])
        self.assertEqual(r["gradients"],1)
        self.assertLess(r["metrics"]["percent_pixels_max_channel_error_over_24"],3)
        out=self.root/"out"
        batches=list(read_scene(out))
        self.assertEqual(len([n for n,b in batches if n.startswith("Object_")]),3)
        self.assertEqual(sum(len(b) for n,b in batches),r["objects"]+4)
        with zipfile.ZipFile(out/"figure.pptx") as z:
            xml=ET.fromstring(z.read("ppt/slides/slide1.xml"))
            ids=[p.get("id") for p in xml.iter() if p.tag.endswith("}cNvPr")]
            self.assertEqual(len(ids),len(set(ids)))
            self.assertEqual(len(xml.findall(".//{*}grpSp")),3)
            self.assertFalse(xml.findall(".//{*}pic"))
            self.assertEqual(len(xml.findall(".//{*}t")),4)
        layout=json.loads((out/"layout.json").read_text(encoding="utf8"))
        layout["labels"][1]["text"]="A & B < C"
        (self.root/"fixed.json").write_text(json.dumps(layout))
        self.build("source.png","fixed",layout=self.root/"fixed.json")
        labels=dict(read_scene(self.root/"fixed"))["Labels"]
        self.assertEqual(labels[1]["text"],"A & B < C")
        with self.assertRaises(ValueError):
            self.build("source.png")
        with self.assertRaises(ValueError):
            validate((out/"figure.svg").read_bytes()+b"\n",r)

    def test_alpha_and_thin_rules(self):
        image=Image.new("RGBA",(300,180),(0,0,0,0))
        p=ImageDraw.Draw(image)
        p.rectangle((30,30,210,30),fill="#107498")
        p.rectangle((250,25,251,160),fill="#220AA1")
        p.ellipse((40,50,160,170),fill="#7C4495")
        image.save(self.root/"sample.png")
        self.build("sample.png",profile="detail")
        with Image.open(self.root/"out"/"preview.png") as img:
            self.assertEqual(img.getpixel((7,7))[3],0)
            self.assertEqual(img.getpixel((120,30))[3],255)
            self.assertEqual(img.getpixel((251,72))[3],255)
            self.assertEqual(img.getpixel((100,110))[3],255)
        layout=self.root/"invalid.json"
        layout.write_text('{"regions":[{"name":"bad","box":[-2,3,8,11]}]}')
        with self.assertRaises(ValueError):
            self.build("sample.png","invalid",layout=layout)
        self.assertFalse((self.root/"invalid").exists())
    @unittest.skipUnless(sys.platform=="win32","Requires Microsoft YaHei")
    def test_chinese_text(self):
        import resvg_py
        svg='<svg width="500" height="100" xmlns="http://www.w3.org/2000/svg"><rect width="500" height="100" fill="white"/><text x="35" y="65" font-family="Microsoft YaHei" font-size="42">\u7ec6\u80de\u819c</text></svg>'
        (self.root/"zh.png").write_bytes(resvg_py.svg_to_bytes(svg_string=svg))
        layout=self.root/"zh.json"
        layout.write_text(json.dumps(dict(labels=[dict(text="\u7ec6\u80de\u819c",box=[15,12,190,80])])))
        result=self.build("zh.png",layout=layout,pptx=True)
        self.assertEqual(result["live_text"],1)
        self.assertLess(result["metrics"]["mean_absolute_RGB_error_on_white"],12)
        ocr=self.build("zh.png","detected",no_ocr=False)
        self.assertEqual([v["text"] for v in ocr["labels"]],["\u7ec6\u80de\u819c"])

if __name__=="__main__":
    unittest.main()
