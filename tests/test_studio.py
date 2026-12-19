"""Regression checks for the local text planner, drawing primitives and ink ownership."""
import json,sys,unittest,runpy
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
SCRIPTS=ROOT/"sci-vector/scripts"
sys.path.insert(0,str(SCRIPTS))
import sci_vector
import compose
from ownership import compete,resolve
from molecules import separate_instances
from watercolour import Painter

class Studio(unittest.TestCase):
    def test_brief(self):
        p=compose.plan_from_text("Two membranes with 6 gold Y-shaped antibodies and 6 purple receptors. Some antibodies bind to receptors. Dense free proteins.")
        self.assertEqual((p["membranes"],p["receptors"],p["antibodies"],p["bound"]),(2,6,6,True))
        self.assertEqual(p['receptor_color'],'9652AB')
        self.assertFalse(compose.plan_from_text("Antibodies do not bind to receptors")["bound"])
        self.assertFalse(compose.plan_from_text("Three antibodies and two receptors")["bound"])
        self.assertEqual(compose.plan_from_text("A vesicle with two RNA strands")["rna"],2)
        self.assertEqual(compose.plan_from_text("A vesicle without RNA")["rna"],0)
        self.assertEqual(compose.plan_from_text("Tissue with 3 strata")["strata"],3)
        with self.assertRaises(ValueError):compose.plan_from_text("An unrelated photograph")
        with self.assertRaises(ValueError):compose.validate(compose.plan_from_text("Three membranes"))
    def test_plan_ui(self):
        options=runpy.run_path(str(SCRIPTS/"compose_picker.pyw"))["options"]
        self.assertEqual(options("","Vesicle","12"),dict(idea="Vesicle",seed=12))
        self.assertEqual(options("paper.pdf","Membrane",""),dict(paper="paper.pdf",brief="Membrane"))
        self.assertEqual(options("scene.json","",""),dict(scene="scene.json"))
        with self.assertRaises(ValueError):options("scene.json","conflict","")
        with self.assertRaises(ValueError):options("","","")
    def test_paper_guardrails(self):
        text="Test in 231 external independent patients across three strata. Neither primary state replicated: responder-oriented stratified AUROC was 0.410 for A_1 and 0.551 for A_2."
        facts=compose.research_facts(text)
        self.assertEqual(facts["scores"],[["A_1","0.410"],["A_2","0.551"]])
        self.assertEqual(facts["strata"],3)
        self.assertTrue(all(t in text for t in facts["evidence"]))
        self.assertFalse(compose.research_facts(text.replace("Neither","Each")))
        self.assertFalse(compose.research_facts(text.replace("responder-oriented","opposite")))
        p=compose.plan_from_text("Antibodies bind to two receptors in this study.",paper=True)
        self.assertFalse(p["bound"])
        self.assertNotEqual(p["receptors"],2)
    def test_paper_with_art_direction(self):
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"input.txt"
            quote="The results do not establish a change in receptor abundance."
            path.write_text("Exploratory tissue study\nAbstract\n"+quote+"\nKeywords\nextra omitted",encoding="utf8")
            f=Path(tmp)/"first"
            report=compose.make(f,paper=path,brief="A vesicle with one RNA strand and 3 blue receptors",seed=73)
            self.assertEqual(report["pictures"],0)
            plan=json.loads((f/"scene.json").read_text(encoding="utf8"))
            self.assertEqual(plan['excerpt'],quote)
            self.assertEqual(plan['mode'],"vesicle")
            self.assertEqual(plan["rna"],1)
            self.assertFalse(plan["facts"])
            with ZipFile(f/"Research.pptx") as z:
                xml=z.read("ppt/slides/slide1.xml")
                self.assertNotIn(b"AUROC",xml)
                self.assertNotIn(b"<p:pic",xml)
            labels=json.loads((f/"objects.json").read_text(encoding="utf8"))
            self.assertEqual(sum("Membrane receptor" in o["name"] for o in labels),3)
            with self.assertRaises(FileExistsError):compose.make(f,idea="Membrane")
            other=Path(tmp)/"again"
            self.assertEqual(compose.make(other,scene=f/"scene.json"),report)
            with ZipFile(f/"Artwork.pptx") as one,ZipFile(other/"Artwork.pptx") as two:
                self.assertEqual(one.read("ppt/slides/slide1.xml"),two.read("ppt/slides/slide1.xml"))
    def test_separation(self):
        domain=np.ones((9,35),bool)
        seeds=np.zeros_like(domain,np.uint8)
        seeds[4,1]=1
        seeds[4,32]=2
        ink=np.zeros_like(seeds)
        ink[:,8]=245
        result=compete(domain,seeds,ink)
        self.assertTrue(np.all(result[:,:8]==1))
        self.assertTrue(np.all(result[:,9:]==2))
    def test_ownership(self):
        path=ROOT/"Redraw-Lab/Samples/sars-cov-2-and-neutralizing-antibodies.tif"
        if not path.exists():self.skipTest("Local cover required")
        rgb=np.asarray(Image.open(path).convert("RGB"))
        orig,items=separate_instances(rgb,(800,1036),True)
        new,objects,changes=resolve(rgb,orig,items)
        np.testing.assert_array_equal(orig>0,new>0)
        self.assertEqual(set(np.unique(new))-{0},{o["id"] for o in objects})
        self.assertEqual(sum(i["visible_pixels"] for i in objects),np.count_nonzero(orig))
        self.assertEqual(len(items)+changes['splits']-changes['joins'],len(objects))
        for pair in [(165,171),(287,292),(287,304),(287,306)]:
            self.assertEqual(len(np.unique(new[np.isin(orig,pair)])),1)
        self.assertGreater(len(np.unique(new[orig==930])),1)
        self.assertEqual(len([p for p in objects if p["category"]=="neutralizing"]),8)
        self.assertEqual(len([p for p in objects if p["category"]=="spike"]),7)

if __name__=="__main__":unittest.main()
