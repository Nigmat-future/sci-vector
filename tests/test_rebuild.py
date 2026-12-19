"""Regression tests for local partitioning, round trip and native PowerPoint markup."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET
from zipfile import ZipFile
import numpy as np
from PIL import Image,ImageDraw

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"sci-vector"/"scripts"))
import sci_vector
from rebuild import run,dump
from segments import partition,available
from relief import tones

class RebuildTest(unittest.TestCase):
    def setUp(self):
        work=tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root=Path(work.name)
        self.src=self.root/"test.png"
        image=Image.new("RGBA",(400,200),"white")
        d=ImageDraw.Draw(image)
        d.ellipse([20,25,100,105],fill="#D52C38")
        d.rectangle([45,50,70,80],fill="white")
        d.ellipse([120,25,196,105],fill="#D52C38")
        d.line([220,60,370,60],width=3,fill="#144071")
        d.rectangle([0,0,399,199],outline=(255,255,255,0),width=1)
        image.save(self.src)
    def test_components_and_identity(self):
        dest=self.root/"one"
        result=run(dest,self.src,mode="components",ocr=False)
        self.assertEqual(result["parts"],3)
        self.assertEqual(result["pictures"],0)
        self.assertFalse(result["live_text"])
        idx=np.asarray(Image.open(dest/"index.png"))
        self.assertEqual(idx[65,55],0)
        self.assertNotEqual(idx[65,30],idx[65,150])
        with ZipFile(dest/"Redraw.pptx") as z:
            tree=ET.fromstring(z.read("ppt/slides/slide1.xml"))
            self.assertFalse(tree.findall(".//{*}pic"))
            self.assertGreaterEqual(len(tree.findall(".//{*}moveTo")),5)
        with self.assertRaises(FileExistsError):
            run(dest,self.src,mode="components")
        config=dest/"layout.json"
        entry=json.loads(config.read_text(encoding="utf8"))
        entry["objects"][1]["name"]='Outline & "B"'
        dump(config,entry)
        out=self.root/"two"
        run(out,self.src,layout_path=config,detail=True)
        with ZipFile(out/"Redraw.pptx") as z:
            xml=ET.fromstring(z.read("ppt/slides/slide1.xml"))
            self.assertTrue(any('Outline & "B"' in n.attrib["name"] for n in xml.findall(".//{*}cNvPr")))
        self.assertTrue(np.array_equal(idx,np.asarray(Image.open(out/"index.png"))))
        entry["source_sha256"]="wrong"
        dump(config,entry)
        with self.assertRaises(ValueError):
            run(self.root/"bad",self.src,layout_path=config)
    def test_instances_and_refinement(self):
        cfg=self.root/"regions.json"
        dump(cfg,dict(labels=[],parts=[dict(name="Red",color="#D52C38",instances=True),
             dict(name="Rule",stroke=[[220,60],[370,60]],width=3)],credit="Source reference"))
        dest=self.root/"three"
        result=run(dest,self.src,layout_path=cfg,mode="manual")
        self.assertEqual(result["parts"],3)
        with ZipFile(dest/"Redraw.pptx") as z:
            self.assertIn(b"Source reference",z.read("ppt/notesSlides/notesSlide1.xml"))
        layout=dest/"layout.json"
        data=json.loads(layout.read_text(encoding="utf8"))
        data["merge"]=[dict(name="Union",ids=[1,2])]
        dump(layout,data)
        result=run(self.root/"merge",self.src,layout_path=layout)
        self.assertEqual(result["parts"],2)
    def test_occlusion_and_seeds(self):
        rgb=np.zeros((120,160,3),np.uint8)
        visible=np.ones((120,160),bool)
        spec=dict(parts=[dict(name="Base",box=[0,0,160,120]),dict(name="Cluster",ellipse=[22,22,142,98],
                  seeds=[[32,60],[128,60]])])
        idx,_,_=partition(rgb,visible,spec,self.root,"manual",False)
        self.assertEqual([idx[0,0],idx[60,40],idx[60,110]],[1,2,3])
    def test_palette_paths(self):
        rng=np.random.default_rng(44)
        pixels=rng.integers(0,256,size=(4000,3),dtype=np.uint8)
        codes,tree=tones(pixels,80,False)
        result=np.zeros_like(pixels)
        for lo,hi,color in tree:
            result[(codes>=lo)&(codes<=hi)]=list(bytes.fromhex(color))
        self.assertLess(abs(result.astype(np.int16)-pixels).mean(),18)
        self.assertEqual(len(tree),80)
    @unittest.skipUnless(available() and (Path(__file__).resolve().parents[1]/"demo/cover.png").is_file(),"Optional SAM weights unavailable")
    def test_model(self):
        path=Path(__file__).resolve().parents[1]/"demo/cover.png"
        image=np.array(Image.open(path).convert('RGB'))
        labels,objects,_=partition(image,np.ones(image.shape[:2],bool),
              dict(parts=[dict(name="Center",points=[[583,690,1],[50,75,0]])]),self.root,"manual",False)
        self.assertEqual(labels[690,583],1)
        self.assertEqual(labels[75,50],0)

if __name__=="__main__":
    unittest.main()
