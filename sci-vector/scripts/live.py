"""Draw into Windows PowerPoint via native COM objects, without clipboard operations."""
import json
import math
from pathlib import Path
from time import sleep
import xml.etree.ElementTree as ET

from fontTools.pens.recordingPen import RecordingPen
from fontTools.svgLib.path import parse_path


def color(s):
    return int.from_bytes(bytes.fromhex(s[1:]), "little")


def selected_picture():
    """Inspect just the current selection, never navigate the user's deck."""
    import win32com.client as win
    import pythoncom
    try:
        app=win.GetActiveObject("PowerPoint.Application")
        window=app.ActiveWindow
        selection=window.Selection
        if selection.Type==2 and selection.ShapeRange.Count==1:
            shape=selection.ShapeRange.Item(1)
            if shape.Type in (11,13):
                return app.ActivePresentation,shape
    except pythoncom.com_error as exc:
        raise RuntimeError("Cannot read the PowerPoint selection."+str(exc)) from exc
    raise RuntimeError("Select a single picture in PowerPoint edit view.")


def capture(deck,shape,path):
    # Scale relative to the slide to keep the selection legible without exporting the whole slide.
    factor=min(3.0,1200/max(shape.Width,shape.Height,1))
    x=max(1,round(deck.PageSetup.SlideWidth*factor))
    y=max(1,round(deck.PageSetup.SlideHeight*factor))
    shape.Export(str(path),2,x,y,1)
    if not path.is_file() or path.stat().st_size==0:
        raise RuntimeError("PowerPoint did not export the selected image.")


def read_scene(folder):
    from scene_check import validate
    raw=(folder/"figure.svg").read_bytes()
    report=json.loads((folder/"report.json").read_text(encoding="utf8"))
    validate(raw,report)
    root=ET.fromstring(raw)
    for e in root.iter():
        e.tag=e.tag.split("}")[-1]
    gradients={e.get("id"):e for e in root.findall("defs/linearGradient")}
    for group in root.findall("g"):
        batch=[]
        for e in group:
            if e.tag=="title":
                continue
            d=dict(e.attrib,kind=e.tag)
            if e.tag=="text":
                d["text"]=e.text
            elif e.tag=="path":
                pen=RecordingPen()
                parse_path(e.get("d"),pen)
                d["commands"]=pen.value
            if e.get("fill","").startswith("url"):
                grad=gradients[e.get("fill")[5:-1]]
                dx=float(grad.get("x2"))-float(grad.get("x1"))
                dy=float(grad.get("y2"))-float(grad.get("y1"))
                d["gradient"]=(grad[0].get("stop-color"),grad[1].get("stop-color"),
                                math.degrees(math.atan2(dy,dx))%360)
            batch.append(d)
        yield group.findtext("title","Labels"),batch


def curve(shapes, commands, xy):
    # A freeform has one start. Traverse the bridge to each hole both ways,
    # closing at exactly the same point, with the stroke disabled.
    builder=None
    for op,points in commands:
        if op=="moveTo":
            if builder is None:
                origin=current=xy(*points[0])
                builder=shapes.BuildFreeform(1,*origin)
            else:
                if current!=origin:
                    builder.AddNodes(0,0,*origin)
                current=xy(*points[0])
                builder.AddNodes(0,0,*current)
        elif op=="lineTo":
            current=xy(*points[0])
            builder.AddNodes(0,0,*current)
        elif op=="curveTo":
            current=xy(*points[-1])
            builder.AddNodes(1,1,*xy(*points[0]),*xy(*points[1]),*current)
        elif op not in ("closePath","endPath"):
            raise ValueError("Unsupported curve segment "+op)
    if current!=origin:
        builder.AddNodes(0,0,*origin)
    return builder.ConvertToShape()


def draw_object(shapes, obj, xy, scale):
    kind=obj["kind"]
    n=lambda key:float(obj[key])
    if kind=="text":
        size=scale*n("font-size")
        x,y=xy(n("x"),n("y"))
        shape=shapes.AddTextbox(1,x,y-size*.92,max(size*2,len(obj["text"])*size),size*1.2)
        tf=shape.TextFrame
        tf.AutoSize=0
        tf.WordWrap=0
        tf.VerticalAnchor=3
        tf.MarginTop=tf.MarginBottom=tf.MarginLeft=tf.MarginRight=0
        txt=tf.TextRange
        txt.Text=obj["text"]
        txt.ParagraphFormat.Alignment=1
        font=txt.Font
        font.Name=font.NameFarEast=obj["font-family"]
        font.Size=max(1,size)
        font.Bold=-1 if obj["font-weight"]=="bold" else 0
        font.Color.RGB=color(obj["fill"])
        shape.Width=max(3,txt.BoundWidth+2)
        shape.Line.Visible=0
        shape.Fill.Visible=0
        return shape
    if kind=="rect":
        shape=shapes.AddShape(1,*xy(n("x"),n("y")),scale*n("width"),scale*n("height"))
    elif kind=="ellipse":
        shape=shapes.AddShape(9,*xy(n("cx")-n("rx"),n("cy")-n("ry")),2*scale*n("rx"),2*scale*n("ry"))
    elif kind=="path":
        shape=curve(shapes,obj["commands"],xy)
    else:
        raise ValueError("Unsupported object "+kind)
    shape.Line.Visible=0
    shape.Shadow.Visible=0
    fill=shape.Fill
    fill.Visible=-1
    if "gradient" in obj:
        start,end,angle=obj["gradient"]
        fill.TwoColorGradient(1,1)
        fill.ForeColor.RGB=color(start)
        fill.BackColor.RGB=color(end)
        fill.GradientAngle=float(angle)
    else:
        fill.Solid()
        fill.ForeColor.RGB=color(obj["fill"])
    return shape


def draw(folder,active=False,delay=60,hidden=False,expected=None):
    import win32com.client as win
    import pythoncom
    if (active and hidden) or not 0<=delay<=5000:
        raise ValueError("Use a visible active window and delay between 0 and 5000 ms.")
    folder=Path(folder).resolve()
    proof=folder/("active-slide.png" if active else "powerpoint.png")
    deck_path=folder/"live.pptx"
    if proof.exists() or (not active and deck_path.exists()):
        raise FileExistsError("Drawing already exists. Trace into a fresh folder before drawing again.")
    report=json.loads((folder/"report.json").read_text(encoding="utf8"))
    w,h=report["canvas"]
    batches=list(read_scene(folder))
    if sum(len(batch) for _,batch in batches)!=report["objects"]+report["live_text"]:
        raise ValueError("Invalid object count")
    try:
        app=(win.GetActiveObject if active else win.Dispatch)("PowerPoint.Application")
        if active:
            if not app.Presentations.Count:
                raise RuntimeError("Open a presentation before using --active.")
            deck=app.ActivePresentation
            if expected is not None and deck.FullName!=expected:
                raise RuntimeError("PowerPoint switched to another file. No slide was added.")
            if deck.ReadOnly:
                raise RuntimeError("The current presentation is read-only.")
        else:
            deck=app.Presentations.Add(not hidden)
    except pythoncom.com_error as e:
        raise RuntimeError("Cannot connect to PowerPoint. Open PowerPoint and retry. "+str(e)) from e
    try:
        setup=deck.PageSetup
        if not active:
            ratio=960/max(w,h)
            setup.SlideWidth=max(72,w*ratio)
            setup.SlideHeight=max(72,h*ratio)
        sw,sh=float(setup.SlideWidth),float(setup.SlideHeight)
        scale=min(sw/w,sh/h)
        def xy(x,y):
            return ((sw-w*scale)/2+x*scale,(sh-h*scale)/2+y*scale)
        slide=deck.Slides.Add(deck.Slides.Count+1,12)
        slide.DisplayMasterShapes=0
        if not hidden:
            window=deck.Windows(1)
            window.Activate()
            window.View.GotoSlide(slide.SlideIndex)
        count=0
        for group,batch in batches:
            names=[]
            for obj in batch:
                shp=draw_object(slide.Shapes,obj,xy,scale)
                shp.Name="SV_"+obj["id"]
                names.append(shp.Name)
                count+=1
                if not hidden and delay:
                    sleep(delay/1000)
            if group not in ("Artwork","Labels") and len(names)>1:
                slide.Shapes.Range(tuple(names)).Group().Name=group
        if not active:
            deck.SaveAs(str(deck_path),24)
        # Keep the proof bounded even for extreme aspect ratios.
        pixels=min(1/scale,4000/max(sw,sh))
        slide.Export(str(proof),"PNG",max(1,round(sw*pixels)),max(1,round(sh*pixels)))
        info=dict(mode="active" if active else "new",slide=int(slide.SlideIndex),drawn=count,
                  groups=int(sum(1 for shp in slide.Shapes if shp.Type==6)),saved=not active)
        (folder/("active.json" if active else "powerpoint.json")).write_text(json.dumps(info,indent=2),encoding="utf8")
        return info
    except pythoncom.com_error as e:
        raise RuntimeError("PowerPoint stopped drawing. Inspect the new slide. "+str(e)) from e
    finally:
        if hidden:
            deck.Close()
