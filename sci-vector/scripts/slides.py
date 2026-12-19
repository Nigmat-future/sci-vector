"""Write editable PowerPoint paths in the original canvas coordinate system."""
import math
from fontTools.pens.recordingPen import RecordingPen
from fontTools.svgLib.path import parse_path
from pptx import Presentation
from pptx.util import Inches, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.oxml.ns import qn
from vector import groups


def node(parent, tag, **attrs):
    e = OxmlElement("a:"+tag)
    e.attrib.update({k:str(v) for k,v in attrs.items()})
    parent.append(e)
    return e


def geometry(shape,obj):
    x,y,r,b=obj["bounds"]
    geom=OxmlElement("a:custGeom")
    for name in ("avLst","gdLst","ahLst","cxnLst"):
        node(geom,name)
    node(geom,"rect",l="l",t="t",r="r",b="b")
    path=node(node(geom,"pathLst"),"path",w=max(1,round((r-x)*1000)),
              h=max(1,round((b-y)*1000)),stroke="0",extrusionOk="0")
    pen=RecordingPen()
    parse_path(obj["d"],pen)
    for key,args in pen.value:
        op = node(path,{"moveTo":"moveTo","lineTo":"lnTo","curveTo":"cubicBezTo",
                        "closePath":"close","endPath":"close"}[key])
        for px,py in args:
            node(op,"pt",x=round((px-x)*1000),y=round((py-y)*1000))
    props=shape._element.spPr
    props.replace(props.find(qn("a:prstGeom")),geom)


def paint(shape,obj):
    shape.line.fill.background()
    grad=obj["gradient"]
    if grad is None:
        shape.fill.solid()
        shape.fill.fore_color.rgb=RGBColor.from_string(obj["fill"][1:])
        return
    shape.fill.gradient()
    fill=shape._element.spPr.find(qn("a:gradFill"))
    for e in list(fill):
        fill.remove(e)
    stops=node(fill,"gsLst")
    for pos,key in [(0,"start"),(100000,"end")]:
        node(node(stops,"gs",pos=pos),"srgbClr",val=grad[key][1:])
    dx,dy=grad["p1"]-grad["p0"]
    node(fill,"lin",ang=round((math.degrees(math.atan2(dy,dx))%360)*60000)%21600000,scaled="0")


def write_pptx(w,h,paths,texts,output,notes=None):
    deck=Presentation()
    scale=Inches(13.3333)/max(w,h)
    def emu(n):
        return Emu(round(n*scale))
    if min(emu(w),emu(h))<Inches(1):
        raise ValueError("Extreme aspect ratio. Split into panels for PPTX.")
    deck.slide_width,deck.slide_height=emu(w),emu(h)
    slide=deck.slides.add_slide(deck.slide_layouts[6])
    shapes=slide.shapes
    if notes:
        slide.notes_slide.notes_text_frame.text=notes
    shapes.turbo_add_enabled=True
    index=0
    for name, batch in groups(paths):
        # Add to slide, then group once so changing dimensions cannot rescale siblings.
        created=[]
        for obj in batch:
            x,y,r,b=obj["bounds"]
            kind=MSO_SHAPE.OVAL if obj["kind"]=="ellipse" else MSO_SHAPE.RECTANGLE
            shape=shapes.add_shape(kind,emu(x),emu(y),max(1,emu(r-x)),max(1,emu(b-y)))
            index+=1
            shape.name=f"{name} {index}"
            style=shape._element.find(qn("p:style"))
            if style is not None:
                shape._element.remove(style)
            if obj["kind"]=="path":
                geometry(shape,obj)
            paint(shape,obj)
            created.append(shape)
        if name!="Artwork" and len(created)>1:
            shapes.add_group_shape(created).name=name
            # add_group_shape uses the shape tree's max id independently of the turbo cache.
            shapes.turbo_add_enabled=True
    for label in texts:
        x,y,r,b=label["box"]
        size=label["size"]
        width=max(r-x, size*1.5)
        tb=shapes.add_textbox(emu(label["x"]),emu(label["y"]-size*.92),
                              emu(width),emu(size*1.2))
        tb.name=label["text"]
        tf=tb.text_frame
        tf.auto_size=MSO_AUTO_SIZE.NONE
        tf.word_wrap=False
        tf.vertical_anchor=MSO_ANCHOR.MIDDLE
        tf.margin_bottom=tf.margin_left=tf.margin_right=tf.margin_top=0
        p=tf.paragraphs[0]
        p.alignment=PP_ALIGN.LEFT
        run=p.add_run()
        run.text=label["text"]
        font=run.font
        font.name=label["font"]
        font.size=Emu(max(12700,emu(size)))
        font.bold=label["bold"]
        font.color.rgb=RGBColor.from_string(label["fill"][1:])
        node(run._r.get_or_add_rPr(),"ea",typeface=label["font"])
    ids=[el.get("id") for el in slide._element.iter(qn("p:cNvPr"))]
    if len(ids)!=len(set(ids)):
        raise ValueError("Duplicate shape ids in slide")
    deck.save(str(output))
