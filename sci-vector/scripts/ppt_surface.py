"""An OOXML drawing surface. Every mark is a regular, named PowerPoint object."""
from contextlib import contextmanager
from dataclasses import dataclass
import math
import io
import re
from zipfile import ZipFile,ZIP_DEFLATED
from xml.sax.saxutils import escape
from pptx import Presentation

NS_A="http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P="http://schemas.openxmlformats.org/presentationml/2006/main"
W,H=1122,1402
U=6520

def em(x):
    return round(x*U)

def esc(s):
    return escape(str(s),{'"':"&quot;"})

def rgb(s):
    return tuple(bytes.fromhex(s.lstrip("#")))

def mix(first,last,q):
    q=max(0,min(1,q))
    return "".join(f"{round(a+(b-a)*q):02X}" for a,b in zip(rgb(first),rgb(last)))

def color(s,a=1):
    tag=f'<a:alpha val="{max(0,min(100000,round(a*100000)))}"/>' if a<1 else ""
    return f'<a:srgbClr val="{s.lstrip("#")}">{tag}</a:srgbClr>'

def solid(s,a=1):
    return '<a:solidFill>'+color(s,a)+'</a:solidFill>'

def gradient(stops,spec):
    parts=[f'<a:gs pos="{round(p*100000)}">{color(*rest)}</a:gs>' for p,*rest in stops]
    return '<a:gradFill rotWithShape="1"><a:gsLst>'+''.join(parts)+'</a:gsLst>'+spec+'</a:gradFill>'

def radial(stops,x=.5,y=.5):
    u,v=round(x*100000),round(y*100000)
    return gradient(stops,f'<a:path path="circle"><a:fillToRect l="{u}" t="{v}" r="{100000-u}" b="{100000-v}"/></a:path><a:tileRect/>')

def linear(stops,deg=90):
    return gradient(stops,f'<a:lin ang="{round(deg*60000)%21600000}" scaled="0"/>')

def luminosity(s,alpha=1):
    # Office measures circular gradient radii up to a box corner.
    return radial([(0,s,alpha),(.12,s,alpha*.89),(.26,s,alpha*.51),(.43,s,alpha*.18),
                   (.58,s,alpha*.033),(.695,s,0),(1,s,0)])

def extent(x,y,w,h,group=False):
    a,b,c,d=em(x),em(y),max(1,em(w)),max(1,em(h))
    size=f'<a:off x="{a}" y="{b}"/><a:ext cx="{c}" cy="{d}"/>'
    if group:
        size+=f'<a:chOff x="{a}" y="{b}"/><a:chExt cx="{c}" cy="{d}"/>'
    return '<a:xfrm>'+size+'</a:xfrm>'

def paint(v):
    if not v:
        return '<a:noFill/>'
    return v if v.startswith("<") else solid(v)

def smooth(points,closed=False,tension=1):
    """Catmull-Rom spline converted to editable cubic Bezier nodes."""
    p=list(points)
    cmds=[("moveTo",p[0])]
    n=len(p)
    for j in range(n if closed else n-1):
        a=p[(j-1)%n] if closed or j else p[0]
        b=p[j]
        c=p[(j+1)%n]
        d=p[(j+2)%n] if closed or j+2<n else p[-1]
        v=tension/6
        x=tuple(i+(k-l)*v for i,k,l in zip(b,c,a))
        y=tuple(i-(k-l)*v for i,k,l in zip(c,d,b))
        cmds.append(("cubicBezTo",x,y,c))
    return cmds

def polygon(points):
    return [("moveTo" if i==0 else "lnTo",p) for i,p in enumerate(points)]


def within_page(commands, inset=0):
    """Keep Bezier handles on the page so artwork stays inside the slide in Edit view."""
    pts=[p for seg in commands for p in seg[1:]]
    x,y=zip(*pts)
    if min(x)>W-inset or max(x)<inset or min(y)>H-inset or max(y)<inset:
        return None
    def clip(p):
        return (min(W-inset,max(inset,p[0])),min(H-inset,max(inset,p[1])))
    return [(key,*[clip(p) for p in points]) for key,*points in commands]

def custom(cmds,closed):
    pts=[p for seg in cmds for p in seg[1:]]
    x,y=map(min,zip(*pts))
    r,b=map(max,zip(*pts))
    w,h=max(.02,r-x),max(.02,b-y)
    d=[]
    for tag,*points in cmds:
        q=''.join(f'<a:pt x="{em(i-x)}" y="{em(j-y)}"/>' for i,j in points)
        d.append(f'<a:{tag}>{q}</a:{tag}>')
    if closed:
        d.append("<a:close/>")
    xml=('<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
         '<a:rect l="l" t="t" r="r" b="b"/><a:pathLst>'
         f'<a:path w="{em(w)}" h="{em(h)}">'+''.join(d)+'</a:path></a:pathLst></a:custGeom>')
    return (x,y,w,h),xml

@dataclass
class Mark:
    name:str
    bounds:tuple
    xml:str

class Surface:
    def __init__(self):
        self.layers=[]
        self.current=self.layers
        self.next_id=1
        self.shapes=0
        self.groups=0

    def nv(self,name):
        self.next_id+=1
        return f'<p:cNvPr id="{self.next_id}" name="{esc(name)}"/>'

    @contextmanager
    def group(self,name):
        parent=self.current
        items=self.current=[]
        try:
            yield
        finally:
            self.current=parent
        if not items:
            return
        if len(items)==1:
            item=items[0]
            parent.append(Mark(name,item.bounds,item.xml.replace('name="'+esc(item.name)+'"','name="'+esc(name)+'"',1)))
            return
        x=min(o.bounds[0] for o in items)
        y=min(o.bounds[1] for o in items)
        w=max(o.bounds[0]+o.bounds[2] for o in items)-x
        h=max(o.bounds[1]+o.bounds[3] for o in items)-y
        xml=('<p:grpSp><p:nvGrpSpPr>'+self.nv(name)+'<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
             '<p:grpSpPr>'+extent(x,y,w,h,True)+'</p:grpSpPr>'+''.join(q.xml for q in items)+'</p:grpSp>')
        parent.append(Mark(name,(x,y,w,h),xml))
        self.groups+=1

    def add(self,name,bounds,geom,fill=None,line=None,weight=1,text="",blur=0):
        stroke=(f'<a:ln w="{max(1,em(weight))}" cap="rnd">'+paint(line)+'<a:round/></a:ln>'
                if line else '<a:ln><a:noFill/></a:ln>')
        effects=f'<a:effectLst><a:softEdge rad="{em(blur)}"/></a:effectLst>' if blur else ""
        props='<p:cNvSpPr txBox="1"/>' if text else '<p:cNvSpPr/>'
        mark=('<p:sp><p:nvSpPr>'+self.nv(name)+props+'<p:nvPr/></p:nvSpPr>'
              '<p:spPr>'+extent(*bounds)+geom+paint(fill)+stroke+effects+'</p:spPr>'+text+'</p:sp>')
        self.current.append(Mark(name,bounds,mark))
        self.shapes+=1

    def oval(self,name,x,y,rx,ry,fill,**options):
        if x-rx<0 or y-ry<0 or x+rx>W or y+ry>H:
            if x+rx<=0 or y+ry<=0 or x-rx>=W or y-ry>=H:
                return
            points=[(x+rx*math.cos(i*math.pi/24),y+ry*math.sin(i*math.pi/24)) for i in range(48)]
            self.shape(name,points,fill,tension=0,**options)
            return
        self.add(name,(x-rx,y-ry,2*rx,2*ry),'<a:prstGeom prst="ellipse"><a:avLst/></a:prstGeom>',fill,**options)

    def rect(self,name,x,y,w,h,fill):
        self.add(name,(x,y,w,h),'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>',fill)

    def glow(self,name,x,y,rx,ry,c,alpha):
        self.oval(name,x,y,rx,ry,luminosity(c,alpha))

    def shape(self,name,points,fill,tension=1,**options):
        cmds=within_page(smooth(points,True,tension) if tension else polygon(points))
        if cmds:
            self.add(name,*custom(cmds,True),fill,**options)

    def stroke(self,name,points,width,fill,tension=1,**options):
        cmds=within_page(smooth(points,False,tension) if tension else polygon(points),width/2)
        if cmds:
            self.add(name,*custom(cmds,False),None,fill,width,**options)

    def text(self,name,string,x,y,w,h,size,face,c,tracking=0):
        fmt=(f'<a:rPr lang="en-US" sz="{round(size*U/127)}" spc="{tracking}" b="0" dirty="0">'
             +solid(c)+f'<a:latin typeface="{esc(face)}"/><a:ea typeface="Arial"/></a:rPr>')
        body=('<p:txBody><a:bodyPr anchor="ctr" lIns="0" rIns="0" bIns="0" tIns="0" wrap="none">'
              '<a:noAutofit/></a:bodyPr><a:lstStyle/><a:p><a:pPr algn="ctr"/>'
              f'<a:r>{fmt}<a:t>{esc(string)}</a:t></a:r></a:p></p:txBody>')
        self.add(name,(x,y,w,h),'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>',text=body)

    def write(self,path,hidden=False,size=None,*,title="Vesicle uptake",notes=None):
        deck=Presentation()
        width,height=size or (em(W),em(H))
        deck.slide_width,deck.slide_height=width,height
        deck.core_properties.author="Sci Vector"
        deck.core_properties.title=title
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        if notes:
            slide.notes_slide.notes_text_frame.text=notes
        base=io.BytesIO()
        deck.save(base)
        marks=''.join(item.xml.replace('<p:cNvPr ','<p:cNvPr hidden="1" ',1) if hidden else item.xml
                      for item in self.layers)
        if size:
            # Scale the full coordinate space uniformly. A landscape host gets gutters,
            # not stretched artwork. Leaf geometries stay in their own local units.
            factor=min(width/em(W),height/em(H))
            dx=round((width-em(W)*factor)/2)
            dy=round((height-em(H)*factor)/2)
            def adapt(m):
                tag,a,b=m[1],int(m[2]),int(m[3])
                if tag in ("off","chOff"):
                    return f'<a:{tag} x="{dx+round(a*factor)}" y="{dy+round(b*factor)}"/>'
                return f'<a:{tag} cx="{max(1,round(a*factor))}" cy="{max(1,round(b*factor))}"/>'
            marks=re.sub(r'<a:(off|chOff|ext|chExt) c?x="(-?\d+)" c?y="(-?\d+)"/>',adapt,marks)
            marks=re.sub(r' (sz|spc|rad)="(\d+)"|<a:ln w="(\d+)"',
                lambda m: (' '+m[1]+'="'+str(round(float(m[2])*factor))+'"') if m[1]
                else '<a:ln w="'+str(max(1,round(float(m[3])*factor)))+'"', marks)
            if dx or dy:
                def gutter(no,x,y,w,h):
                    return ('<p:sp><p:nvSpPr><p:cNvPr id="'+str(self.next_id+no)+'" name="Border  '+str(no)+'"/>'
                        '<p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr>'+extent(x/U,y/U,w/U,h/U)+
                        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'+solid("021522")+
                        '<a:ln><a:noFill/></a:ln></p:spPr></p:sp>')
                if dx>0:
                    marks+=gutter(1,0,0,dx,height)+gutter(2,width-dx,0,dx,height)
                else:
                    marks+=gutter(1,0,0,width,dy)+gutter(2,0,height-dy,width,dy)
        with ZipFile(base) as src, ZipFile(path,'x',compression=ZIP_DEFLATED,compresslevel=5) as out:
            for name in src.namelist():
                data=src.read(name)
                if name=="ppt/slides/slide1.xml":
                    data=data.replace(b'</p:spTree>',marks.encode("utf-8")+b'</p:spTree>')
                out.writestr(name,data)
