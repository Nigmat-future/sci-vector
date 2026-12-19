"""Original, illustrative three-stage schematic using Sci Vector's native exporters."""
from pathlib import Path
import sys, math, json, hashlib
import sci_vector
import numpy as np
from fontTools.pens.boundsPen import BoundsPen
from fontTools.svgLib.path import parse_path
import resvg_py
from vector import make_svg
from slides import write_pptx

width,height=1800,780
paths,texts=[],[]
group="Background"
ink="#15394B"
teal="#247E86"
aqua="#6DC5BB"

def gradient(x1,y1,x2,y2,c1,c2):
    return dict(p0=np.array([x1,y1]),p1=np.array([x2,y2]),start=c1,end=c2)

def shape(kind,fill,bounds,attrs,d=""):
    grad=None
    if isinstance(fill,dict):
        grad,fill=fill,fill["start"]
    paths.append(dict(group=group,kind=kind,fill=fill,gradient=grad,bounds=bounds,attrs=attrs,d=d))

def point(p):
    return "%.2f,%.2f"%tuple(p)

def path(d,c):
    b=BoundsPen(None)
    parse_path(d,b)
    shape("path",c,b.bounds,dict(d=d),d)

def poly(pts,c):
    path("M"+"L".join(map(point,pts))+"Z",c)

def dot(x,y,r,c,ry=None):
    if ry is None: ry=r
    shape("ellipse",c,(x-r,y-ry,x+r,y+ry),dict(cx=x,cy=y,rx=r,ry=ry))

def rect(x,y,w,h,c):
    shape("rect",c,(x,y,x+w,y+h),dict(x=x,y=y,width=w,height=h))

def label(x,y,value,sz=28,color=ink,bold=False):
    texts.append(dict(x=x,y=y,text=value,font="Arial",size=sz,fill=color,bold=bold,
                      box=[x,y-sz,x+sz*len(value)*.60,y+sz*.22]))

def line(a,b,weight,c):
    a,b=np.array(a),np.array(b)
    dx,dy=b-a
    p=np.array([dy,-dx])*weight/(2*math.hypot(dx,dy))
    poly([a+p,b+p,b-p,a-p],c)

def leader(points):
    for a,b in zip(points,points[1:]):
        line(a,b,1.9,"#446170")
    dot(*points[-1],3.6,"#446170")

def bilayer(points,depth,spacing,tone,head,light,loop=False):
    # Parallel offsets along a densely sampled membrane midline.
    tang=np.gradient(points,axis=0)
    norm=np.column_stack((-tang[:,1],tang[:,0]))
    norm/=np.linalg.norm(norm,axis=1)[:,None]
    a,b=points+norm*depth,points-norm*depth
    poly(np.vstack((a,b[::-1])),light)
    ds=np.r_[0,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
    marks=np.linspace(0,ds[-1],round(ds[-1]/spacing),endpoint=not loop)
    for sign in [-1,1]:
        p=points+norm*depth*sign
        poly(np.vstack((p+norm*1.4,(p-norm*1.4)[::-1])),tone)
        for d in marks:
            j=min(np.searchsorted(ds,d),len(p)-1)
            dot(*p[j],spacing*.353,head)
    # Paired tails form a single compound-free strip at each site.
    for d in marks:
        j=min(np.searchsorted(ds,d),len(points)-1)
        x,y=points[j]
        nx,ny=norm[j]
        v=np.array([-ny,nx])
        def at(q,s):
            return points[j]+norm[j]*q+v*s
        k=depth-2
        poly([at(k,-1.7),at(0,-2.5),at(-k,-1.7),at(-k,1.7),at(0,.2),at(k,1.7)],tone)

def loop(x,y,r):
    t=np.linspace(0,2*math.pi,240)
    return np.column_stack((x+np.cos(t)*r,y+np.sin(t)*r))

def cargo(x,y):
    global group
    group="Vesicle lumen"
    dot(x,y,80,gradient(x-36,y-80,x+25,y+80,"#FFF9EC","#F8CEA2"))
    group="Vesicle membrane"
    bilayer(loop(x,y,81),7.2,12,"#D77C4B","#B95435","#F6B883",True)
    group="Vesicle cargo"
    for dx,dy,r in [(-29,-28,13),(18,-26,10),(38,3,8),(-31,26,9),(9,33,13)]:
        dot(x+dx,y+dy,r,"#C24C38")
        dot(x+dx-r*.2,y+dy-r*.25,r*.70,"#E47751")
    p=np.array([x,y])
    pts=np.array([[s,8*math.sin(s*.16)+1-.28*s] for s in np.linspace(-43,42,70)])
    poly(np.vstack((pts+[0,-2.6],pts[::-1]+[0,2.6]))+p,"#7A4473")
    for s in range(-40,41,9):
        sy=8*math.sin(s*.16)+1-.28*s
        line((x+s,y+sy),(x+s+3,y+sy+7),2.3,"#7A4473")

def bez(a,b,c,d,n=60):
    u=np.linspace(0,1,n)[:,None]
    return (1-u)**3*a+3*u*(1-u)**2*b+3*u*u*(1-u)*c+u**3*d

def membrane(x,k):
    global group
    if k==1:
        left=np.vstack([bez(np.array([-255,306]),np.array([-196,306]),np.array([-165,300]),np.array([-139,329])),
                        bez(np.array([-139,329]),np.array([-100,370]),np.array([-160,550]),np.array([0,550]))[1:]])
        pts=np.vstack((left,left[-2::-1]*[-1,1]))+[x,0]
    else:
        xx=np.linspace(-255,255,160)
        y=368+18*np.exp(-(xx/89)**2) if k==0 else 287-13*np.exp(-(xx/75)**2)
        pts=np.column_stack((x+xx,y))
    group="Cytosol "+str(k+1)
    poly([*pts,[x+255,730],[x-255,730]],gradient(x,300,x,730,"#DAF2EE","#F6FBFA"))
    group="Cell membrane "+str(k+1)
    bilayer(pts,10,15,"#59AFA9","#157781","#A9DBCF")

def build(folder):
    global group
    folder.mkdir(parents=True,exist_ok=False)
    rect(0,0,width,height,"#FFFFFF")
    for x in [600,1200]:
        rect(x,44,1.6,686,"#D4DFE3")
    for k,(x,title) in enumerate([(300,"Docking"),(900,"Invagination"),(1500,"Internalization")]):
        label(x-255,83,"abc"[k],46,ink,True)
        label(x-198,82,title,39,ink,True)
        membrane(x,k)
        if k==2:
            group="Endocytic compartment"
            dot(x,465,132,"#FBFEFF")
            bilayer(loop(x,465,132),9.5,15,"#59AFA9","#157781","#A9DBCF",True)
        cargo(x,[282,408,465][k])
    group="Annotation lines"
    label(61,148,"Extracellular vesicle",27)
    leader([[279,155],[302,177],[302,192]])
    label(433,248,"Cargo",26)
    leader([[423,241],[389,241],[321,256]])
    label(66,523,"Plasma membrane",27)
    leader([[156,489],[156,427],[188,372]])
    label(66,689,"Cytosol",28,teal)
    label(673,173,"Extracellular space",27)
    leader([[916,182],[916,207],[940,263]])
    label(674,684,"Membrane curvature",27)
    leader([[791,650],[791,589],[831,531]])
    label(1266,183,"Plasma membrane",27)
    leader([[1427,197],[1427,238],[1461,277]])
    label(1305,691,"Endocytic vesicle",27)
    leader([[1440,656],[1440,630],[1468,601]])
    svg=make_svg(width,height,paths,texts)
    (folder/"figure.svg").write_text(svg,encoding="utf8",newline="\n")
    png=resvg_py.svg_to_bytes(svg_string=svg,width=width*2,height=height*2)
    (folder/"proof.png").write_bytes(png)
    (folder/"preview.png").write_bytes(resvg_py.svg_to_bytes(svg_string=svg,width=width,height=height))
    write_pptx(width,height,paths,texts,folder/"figure.pptx")
    (folder/"report.json").write_text(json.dumps(dict(source="Original illustrative model, not experimental data",
        canvas=[width,height],svg_sha256=hashlib.sha256(svg.encode()).hexdigest(),
        objects=len(paths),live_text=len(texts)),indent=2),encoding="utf8")
    print(len(paths),"shapes",len(texts),"labels")

if __name__=="__main__":
    build(Path(sys.argv[1]))
