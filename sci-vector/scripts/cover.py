"""Create a native drawing package and optionally place it in desktop PowerPoint."""
from pathlib import Path
import json
import time
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from ppt_surface import H,W,em
from vesicle_cover import VesicleArt


def audit(pptx):
    with ZipFile(pptx) as z:
        if z.testzip():
            raise ValueError("Damaged presentation")
        parts=z.namelist()
        media=[n for n in parts if n.startswith(("ppt/media/","ppt/embeddings/"))]
        slide=ET.fromstring(z.read("ppt/slides/slide1.xml"))
        if any(b'TargetMode="External"' in z.read(n) for n in parts if n.endswith(".rels")):
            raise ValueError("External content")
    ids=[n.attrib["id"] for n in slide.findall(".//{*}cNvPr")]
    if len(ids)!=len(set(ids)):
        raise ValueError("Duplicate PowerPoint shape ids")
    def count(tag):
        return len(slide.findall(".//{*}"+tag))
    if media or count("pic") or count("blip") or count("oleObj") or count("graphicFrame"):
        raise ValueError("Unexpected non-vector content")
    return dict(native_shapes=count("sp"), groups=count("grpSp"), custom_paths=count("custGeom"),
                gradients=count("gradFill"), images=0, text=[el.text for el in slide.findall(".//{*}t")])


def insert(drawing,folder,active=False,delay=0,expected=None):
    """Layout intact vector layers through the PowerPoint import API; no clipboard."""
    import win32com.client as win
    import pythoncom
    try:
        app=(win.GetActiveObject if active else win.Dispatch)("PowerPoint.Application")
        if active:
            deck=app.ActivePresentation
            if expected and deck.FullName!=expected:
                raise RuntimeError("PowerPoint switched presentations before insertion.")
            if deck.ReadOnly:
                raise RuntimeError("Read-only presentation")
            size=(round(deck.PageSetup.SlideWidth*12700),round(deck.PageSetup.SlideHeight*12700))
        else:
            size=None
            deck=app.Presentations.Add(True)
            deck.PageSetup.SlideWidth=em(W)/12700
            deck.PageSetup.SlideHeight=em(H)/12700
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"layers.pptx"
            drawing.write(path,hidden=bool(delay),size=size)
            pos=deck.Slides.Count
            if deck.Slides.InsertFromFile(str(path),pos,1,1)!=1:
                raise RuntimeError("PowerPoint did not import the artwork.")
        slide=deck.Slides(pos+1)
        slide.DisplayMasterShapes=0
        window=deck.Windows(1)
        window.Activate()
        window.View.GotoSlide(slide.SlideIndex)
        layers=[slide.Shapes(i) for i in range(1,slide.Shapes.Count+1)]
        pause=delay/1000
        if pause:
            # Repeatedly toggling individual children invalidates the full slide.
            # Reveal only top-level artwork to avoid thousands of COM redraws.
            try:
                for layer in layers:
                    layer.Visible=-1
                    time.sleep(pause)
            except BaseException:
                for layer in layers:
                    layer.Visible=-1
                raise
        if not active:
            deck.SaveAs(str(folder/"PowerPoint-live.pptx"),24)
        w,h=size or (em(W),em(H))
        zoom=2103/max(w,h)
        slide.Export(str(folder/"PowerPoint.png"),"PNG",round(w*zoom),round(h*zoom))
        return dict(added_slide=pos+1,active=active,top_level_shapes=slide.Shapes.Count)
    except pythoncom.com_error as exc:
        raise RuntimeError("PowerPoint could not finish importing the layers. Check the last slide. "+str(exc)) from exc


def build(out,title="Vesicle uptake",section="CELL BIOLOGY",seed=17,live=False,
          active=False,delay=0,expected=None,parts=False):
    if not 0<=delay<=2000:
        raise ValueError("Delay must be 0–2000 ms")
    if any(ord(c)<32 for c in title+section):
        raise ValueError("Use single-line titles")
    folder=Path(out).resolve()
    if folder.exists():
        raise FileExistsError("Choose a new output directory.")
    if active and not expected:
        import win32com.client as win
        expected=win.GetActiveObject("PowerPoint.Application").ActivePresentation.FullName
    drawing=VesicleArt(seed,parts=parts).build(title,section)
    folder.mkdir(parents=True)
    pptx=folder/"Vesicle-native.pptx"
    drawing.write(pptx)
    report=audit(pptx)
    if report["native_shapes"]!=drawing.shapes or report["groups"]!=drawing.groups:
        raise ValueError("PowerPoint drawing count mismatch")
    report["seed"]=seed
    report["layers"]=[item.name for item in drawing.layers]
    def save():
        (folder/"structure.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
    save()
    if live or active:
        report["PowerPoint"]=insert(drawing,folder,active,delay,expected)
        if not active:
            report["PowerPoint"]["saved_structure"]=audit(folder/"PowerPoint-live.pptx")
        save()
    return report
