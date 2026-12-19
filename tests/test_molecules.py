"""Checks with generated silhouettes and an independent visual reference on the cover."""
from pathlib import Path
import sys,unittest
from PIL import Image
import numpy as np
import cv2
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"sci-vector"/"scripts"))
import sci_vector
from molecules import separate_instances,extend
from molecule_ppt import backing,validate_guide

SOURCE=Path(__file__).resolve().parents[1]/"Redraw-Lab/Samples/sars-cov-2-and-neutralizing-antibodies.png"

class Molecules(unittest.TestCase):
    def test_sparse_backing(self):
        img=np.full((250,250,3),[75,115,160],np.uint8)
        shown=np.zeros((250,250),bool)
        shown[::31,::23]=True
        x=backing(img,shown)
        img[~shown]=[227,144,5]
        self.assertTrue(np.array_equal(x,backing(img,shown)))
        self.assertLessEqual(abs(x.astype(int)-[75,115,160]).max(),1)
    def test_wrong_guide(self):
        with self.assertRaises(ValueError):
            validate_guide(Image.new("RGB",(180,240),"blue"),Image.new("RGB",(360,480),"red"))
    def test_unlabelled_palette(self):
        picture=np.zeros((550,500,3),np.uint8)
        for x in (60,161,260,350):
            cv2.ellipse(picture,(x,109),(26,22),0,0,360,(230,197,21),-1)
        idx,parts=separate_instances(picture,(500,550),False)
        self.assertEqual(len(parts),4)
        self.assertEqual(len(set(idx[109,[60,161,260,350]])),4)
        self.assertTrue(all(s['category']=='unassigned' for s in parts))
    @unittest.skipUnless(SOURCE.exists(),"Requires the local cover sample")
    def test_independent_cover(self):
        # One visual landmark per bright antibody and pink protrusion. Never
        # provided to the detector. A match is not proof of perfect boundaries.
        gold=[(489,48),(560,235),(758,272),(283,412),(64,540),(174,581),(132,814),(190,990)]
        pink=[(570,368),(756,370),(364,467),(282,584),(249,669),(248,867),(340,1012)]
        for p in (SOURCE,SOURCE.with_suffix(".tif")):
            if not p.exists():
                continue
            rgb=np.asarray(Image.open(p).convert("RGB"))
            idx,parts=separate_instances(rgb,(800,1036))
            for key,points in (('neutralizing',gold),('spike',pink)):
                hits=set(int(idx[y,x]) for x,y in points)
                self.assertEqual(len(points),len(hits))
                self.assertEqual(hits,{i["id"] for i in parts if i["category"]==key})
            self.assertGreater(len({i['id'] for i in parts if i['category']=='strand'}),30)
            self.assertEqual(int(np.sum(idx>0)),sum(i['visible_pixels'] for i in parts))
            self.assertEqual(len(parts),len({i["ppt_name"] for i in parts}))

if __name__=="__main__":
    unittest.main()
