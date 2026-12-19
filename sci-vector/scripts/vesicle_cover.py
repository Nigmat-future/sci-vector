"""Parametric, layered vesicle cover for native PowerPoint. No reference pixels are used."""
from __future__ import annotations
import json
import random
from contextlib import nullcontext
import math
from math import sin,cos,pi,hypot,exp,tau
from pathlib import Path
import numpy as np

from ppt_surface import H,W,Surface,linear,radial,solid,mix

def interp(a,b,k):
    return a*(1-k)+b*k

def curve(coords,n):
    """Even arc-length samples along a cubic spline."""
    p=np.array(coords,dtype=float)
    p=np.vstack([p[0],p,p[-1]])
    ts=np.linspace(0,1,64,endpoint=False)[:,None]
    pieces=[]
    for a,b,c,d in zip(p,p[1:],p[2:],p[3:]):
        pieces.append(b+.5*ts*((c-a)+ts*((2*a-5*b+4*c-d)+ts*(-a+3*b-3*c+d))))
    line=np.vstack([*pieces,p[-1]])
    along=np.r_[0,np.linalg.norm(np.diff(line,axis=0),axis=1).cumsum()]
    return np.column_stack([np.interp(np.linspace(0,along[-1],n),along,r) for r in line.T])

def orb(x,y,rx,ry,t,angle=-.55):
    i,j=rx*cos(t),ry*sin(t)
    return np.array((x+cos(angle)*i-sin(angle)*j,y+sin(angle)*i+cos(angle)*j))

def ring(x,y,rx,ry,n,angle=-.55):
    return [orb(x,y,rx,ry,i*tau/n,angle) for i in range(n)]

def norm(v):
    return v/max(.000001,np.linalg.norm(v))

def tint(palette,light):
    return [mix(c, "FFE1A0" if light>0 else "010D1B",abs(light)) for c in palette]

TEAL=["073A4B","0E7585","49BDC0","ACE3DB","06222F"]
HEAT=["923821","E87639","FFB45B","FFE6A5","511F17"]
ROSE=["7B2D37","C05B4F","EE9871","FFD8AE","4E1E2A"]
GOLD=["97602D","D89349","F6BA71","FFE9BC","582B17"]
PURPLE=["552134","AD5160","D88988","FFCFB4","351525"]

class VesicleArt:
    def __init__(self,seed=17,parts=False):
        self.s=Surface()
        self.parts=parts
        self.r=random.Random(seed)
        self.u=self.r.uniform

    def bead(self,name,x,y,r,palette,k=1,detail=1,light=0):
        s=self.s
        dark,main,bright,reflect,shadow=tint(palette,light)
        shine=self.u(.23,.42)
        # A continuous specular lobe and a grazing-light return along the lower rim.
        stops=[(0,reflect),(.052,bright),(.19,main),(.41,mix(main,dark,.72)),
               (.59,dark),(.705,shadow),(.78,mix(main,bright,.55)),(.84,bright),(1,dark)]
        if detail==0:
            stops[0]=(0, "FFEDB4" if light>-.3 and palette is HEAT else reflect)
            stops.insert(1,(.026,mix(bright,reflect,.47)))
            s.oval(name,x,y,r,r*k,radial(stops,shine,.29))
            return
        with s.group(name):
            s.oval("Sphere · Gradient",x,y,r,r*k,radial(stops,shine,.29))
            if detail>1:
                pts=[(x+cos(v)*r*.92,y+sin(v)*r*k*.92) for v in np.linspace(.40,1.86,6)]
                s.stroke("Rim reflection",pts,r*.075,linear([(0,reflect,0),(.58,bright,.94),(1,reflect,.07)],10))
            s.oval("Highlight",x+(shine*2-1)*r,y-r*k*.44,r*.13,r*.087,solid("FFF9D6",self.u(.54,.98)))
            if detail>1:
                s.oval("Secondary highlight",x+.39*r,y-.62*r*k,r*.078,r*.082,solid("FFF2CE",.64))

    def background(self):
        s,u=self.s,self.u
        with s.group("01  Marine blue  |  Aqueous phase"):
            s.rect("Base",0,0,W,H,linear([(0,"00101C"),(.25,"001928"),(.48,"0B3A44"),
                     (.71,"062235"),(.87,"100F29"),(1,"072337")]))
            s.glow("Teal wash",521,616,510,474,"397780",.32)
            s.glow("Amber backlight",535,762,491,454,"DB7540",.24)
            for x,y,r,c in [(223,1068,395,"423D64"),(880,1138,414,"603B67"),(500,1066,425,"10142D")]:
                s.glow("Cytoplasm scatter",x,y,r,r*.91,c,.45)
        with s.group("02  Distance  |  Membrane folds"):
            for i in range(12):
                x=u(-140,1020)
                y=u(871,1420)
                r=u(125,260)
                pts=[(x+r*t,y+r*(-.54*sin(t*3.5+i)+.23*sin(t*8))) for t in np.linspace(0,1.9,17)]
                s.stroke("Soft contour %02d"%i,pts,u(20,70),linear([(0,"5E437F",.11),(.39,"58709A",.48),(1,"562B5F",.09)],32),blur=16)
            for j,(x,y,r,c) in enumerate([(105,409,34,"216591"),(1017,540,35,"80659C"),(75,958,23,"9E6543"),
                    (105,1250,54,"B36A6F"),(957,951,42,"C76775"),(786,1285,28,"693C79"),(685,1220,32,"D09559")]):
                with s.group(f"Distant protein {j+1}"):
                    for _ in range(11):
                        a,l=u(0,tau),u(0,.9)*r
                        q=u(.3,.65)*r
                        s.oval("Subunit",x+l*cos(a),y+l*sin(a),q,q*1.06,radial([(0,mix(c,"FFDDC9",.65),.84),(.23,c,.74),(.62,"0B1428",.48),(.8,"0A1922",0)],.33,.35),blur=4)
        with s.group("03  Suspended particles  |  Background"):
            for j in range(280):
                x,y=u(12,W-10),u(332,1325)
                r=u(1,6.4)
                c=self.r.choice(["FFB46B","5DBACA","7792AE","A4D4D8"])
                if j%9==0:
                    s.oval("Defocused particles",x,y,r*1.7,r*1.7,radial([(0,c,.06),(.37,c,.13),(.53,c,.27),(.70,c,0)]))
                else:
                    s.glow("Particle",x,y,r,r,c,u(.13,.68))
            for i,(x,y,r) in enumerate([(232,504,8),(355,470,5),(780,497,6),(892,600,5),(266,702,4),(510,1239,7),(136,577,3),(932,897,5)]):
                self.bead("Sphere %02d"%i,x,y,r,["1A3046","26465B","86BCCF","EDFAFF","B57356"],1,1)
        with s.group("04  Foreground  |  Soft membrane"):
            for i in range(44):
                x=492+22*i
                y=1440-183*math.tanh((x-722)/372)+u(-26,31)
                r=u(47,109)
                c=mix("22747F","463458",u(0,.67))
                s.oval("Speckles %02d"%i,x,y,r,r*.96,radial([(0,"51B2B0",.75),(.23,c,.98),(.64,"0E1D36",.97),(.8,"061123",0)],.29,.25),blur=25)

    def tail(self,root,tip,width,hot,rich=True):
        s,u=self.s,self.u
        delta=tip-root
        t=norm(np.array([-delta[1],delta[0]]))
        steps=np.linspace(0,1,6)
        pts=[root+delta*q+t*u(-.85,.85)*width for q in steps]
        low,body,light=hot
        a=math.degrees(math.atan2(delta[1],delta[0]))
        s.stroke("Hydrophobic chain",pts,width,linear([(0,low),(.22,body),(.56,mix(body,light,.29)),(.9,body),(1,low)],a+90))
        if rich:
            s.stroke("Tail reflection",[p+t*width*.19 for p in pts],width*.21,linear([(0,light,.04),(.30,light,.79),(.72,light,.40),(1,body,.09)],a))

    def host(self):
        s,u=self.s,self.u
        outer=[(-36,649),(77,631),(140,642),(190,697),(221,815),(285,909),(427,986),
               (574,1021),(689,1012),(784,950),(843,823),(880,708),(965,656),(1051,633),(1160,634)]
        inner=[(-36,759),(66,743),(107,765),(154,846),(176,947),(253,1063),(418,1126),
               (565,1141),(696,1135),(803,1094),(895,993),(936,891),(968,804),(1044,747),(1160,740)]
        # Match along cross sections so the bilayer does not shear at the shoulders.
        count=57
        top=curve(outer,count)
        bottom=curve(inner,count)
        def row(base,off,k=1):
            pts=[]
            for x,y in base:
                cf=1-abs(x-560)/630
                pts.append(np.array([x+(x-560)*.04*k,y+off*(.65+.5*cf)+8*sin(x*.018)]))
            return pts
        with s.group("05  Cell membrane  |  Rear arc and thickness"):
            low=row(bottom,62)
            s.shape("Rear face",list(bottom)+low[::-1],linear([(0,"061426"),(.5,"0B3743"),(1,"04111D")],24),blur=16)
            for i in [3,2,1]:
                with s.group(f"Rear grains {i}"):
                    for j,(x,y) in enumerate(row(bottom,16*i,i*.46)):
                        self.bead(f"Rear face {i}.{j}",x+u(-7,7),y+u(-4,4),u(13,20),TEAL,1.03,0,-.76+i*.035)
            rear=row(top,-36,-.66)
            s.shape("Membrane rear edge",rear+list(bottom)[::-1],linear([(0,"041D24"),(.24,"104147"),(.65,"173D42"),(1,"174850")],12))
            for i in [3,2,1]:
                with s.group(f"Outer row {i}"):
                    for j,(x,y) in enumerate(row(top,-9*i,-.32*i)):
                        self.bead(f"Far row {i}.{j}",x+u(-8,8),y+u(-4,4),u(10,17),TEAL,u(.95,1.25),0,u(-.53,-.15))
        with s.group("06  Cell membrane  |  Hydrophobic core"):
            s.shape("Section shadow",list(top)+list(bottom)[::-1],linear([(0,"0A414C"),(.12,"051A25"),(.38,"164544"),(.52,"0F2629"),(.63,"75441C"),(.80,"0B353D"),(1,"063641")],0))
            for j,(a,b) in enumerate(zip(top,bottom)):
                heat=exp(-((a[0]-658)/94)**2)*.84+exp(-((a[0]-308)/81)**2)*.37
                with s.group("Section %02d"%(j+1)):
                    v=norm(np.array([b[1]-a[1],a[0]-b[0]]))
                    for side in [-1,1]:
                        for q in [-.46,-.27,-.06,.13,.31,.49]:
                            root=(a if side==1 else b)+v*26*q
                            tip=interp(a,b,u(.41,.63))+v*(26*q+u(-3,3))
                            k=u(-.47,.05)
                            tones=[mix(x,y,heat) for x,y in zip(["040F20","1A4E52","53A8AC"],["391F16","B27939","FFE796"])]
                            self.tail(root,tip,u(2.6,5.0),tint(tones,k),True)
        for i,(name,arr) in enumerate([("07  Cell membrane  |  Cytoplasmic heads",bottom),("08  Cell membrane  |  External heads",top)]):
            with s.group(name):
                for j,(x,y) in enumerate(arr):
                    heat=.62*exp(-((x-647)/102)**2)+.32*exp(-((x-297)/79)**2)
                    pal=[mix(c,g,heat*.76) for c,g in zip(TEAL,GOLD)]
                    self.bead(f"Phospholipid head {j+1:02d}",x+u(-3,3),y+u(-4,4),u(14.6,18),pal,u(.92,1.18),2,u(-.2,.09))
        with s.group("09  Contact zone  |  Warm reflections"):
            for x,y,r in [(287,892,110),(401,961,51),(640,994,148),(709,983,84),(833,838,59)]:
                s.glow("Light spill",x,y,r,r*.76,"FF9128",.59)
                s.glow("Gold caustic",x,y,r*.49,r*.34,"FFE27F",.64)
                s.stroke("Arc reflection",[(x-r*.43,y+u(-14,6)),(x-10,y+u(-6,8)),(x+4,y-2),(x+r*.45,y+u(-20,9))],1.65,
                         linear([(0,"FFAE42",0),(.56,"FFFFE1"),(1,"F8AF57",0)],1))
                for j in range(13):
                    xx,yy=x+u(-r*.42,r*.42),y+u(-r*.15,r*.21)
                    s.glow("Warm highlight",xx,yy,u(2,13),u(2,9),"FFFFD3",.9)
            for j in range(90):
                x,y=top[self.r.randrange(1,count-1)]
                s.glow("Scatter",x+u(-12,12),y+u(-34,28),u(4,22),u(5,21),"89D4CC",u(.12,.45))


    def shell(self):
        s,u=self.s,self.u
        with s.group("Vesicle  |  Rear face and wall"):
            s.glow("Halo",562,743,381,313,"FC5613",.38)
            s.shape("Shadow side",ring(537,692,260,220,42),
                radial([(0,"F79C38"),(.33,"CA5520"),(.62,"6A2211"),(.76,"FF883A"),(1,"8A3621")],.55,.38))
            for row in range(5):
                with s.group(f"Rear head · Row  {row+1}  "):
                    n=74-2*row
                    for j in range(n):
                        t=(j+(row%2)*.52)*tau/n
                        x,y=orb(529+row*8,692,255-row*8.5,219-row*8.0,t)
                        intensity=-.14+.14*sin(t+.33)+.08*cos(t*2+1.8)
                        v=u(9.7,13.6)
                        self.bead(f"Lipid {j+1:02d}",x+u(-3,3),y+u(-3,3),v,HEAT,u(.91,1.21),
                                  1 if (row<2 and j%2==0) else 0,intensity+u(-.17,.12))
        with s.group("Vesicle  |  Bilayer section"):
            outline=ring(557,691,227,177,60)
            s.shape("Section base",outline,linear([(0,"622414"),(.3,"BD591E"),(.59,"72300F"),
                   (.74,"571F0D"),(1,"C88740")],54))
            n=67
            with s.group("Lipid tails"):
                for j in range(n):
                    t=j*tau/n
                    a=orb(557,691,222,174,t)
                    b=orb(557,691,188,138,t)
                    v=norm(orb(557,691,222,174,t+.01)-a)
                    with s.group(f"Tail bundle {j+1:02d}"):
                        for k in (-.31,-.05,.21,.4):
                            root=a+v*17*k
                            tip=b+v*(14*k+u(-2,2))
                            self.tail(root,tip,u(1.8,3.6),tint(["803011","F89F49","FFD8A2"],u(-.49,.12)),True)
            for row in (0,1):
                with s.group("Outer head" if row==0 else "Inner head"):
                    for j in range(n):
                        t=j*tau/n
                        x,y=orb(557,691,222-row*34,174-row*36,t)
                        warmth=.075+.105*sin(t*2+2)+.09*cos(t*3-2)
                        self.bead(f"Head {j+1:02d}",x+u(-1.9,1.9),y+u(-1.8,1.8),u(9.2,12.5) if row==0 else u(7.1,9.5),
                                  HEAT,u(.87,1.14),1 if row==0 else 0,warmth+u(-.18,.07))
            for t in (.31,.75,1.25,2.4,3.87,5.3):
                x,y=orb(557,691,211,163,t)
                s.glow("Reflection",x,y,39,38,"FF9327",.53)
                s.glow("Highlight",x,y,13,13,"FFE194",.92)
        with s.group("Lumen  |  Amber fluid"):
            s.shape("Lumen",ring(557,691,181,130,55),radial([(0,"BC6D3F"),(.23,"874322"),(.49,"4F2319"),
                    (.58,"5C271D"),(.70,"A54A18"),(.80,"C7702B"),(1,"793214")],.42,.57))
            s.glow("Ambient light",570,687,178,134,"223347",.65)
            s.glow("Focus",502,768,106,72,"FFA12A",.36)
            with s.group("Translucency  |  Caustic texture"):
                for j in range(49):
                    t=u(0,tau)
                    x,y=orb(557,691,150,104,t)
                    k=u(.11,.99)
                    x,y=557+(x-557)*k,691+(y-691)*k
                    r=u(16,45)
                    s.glow(f"Inner light {j+1}",x,y,r*1.25,r,self.r.choice(["FFAE53","FFF6DC","FF7017","7A91AC"]),u(.12,.37))
                    for n in range(self.r.randint(2,4)):
                        angle=n*tau/3+u(-1,1)
                        direction=np.array([cos(angle),sin(angle)])
                        p0=np.array([x,y])
                        p1=p0+direction*r
                        pts=[p0,interp(p0,p1,.53)+u(-.21,.21)*r*direction[::-1],p1]
                        c=self.r.choice(["FFB845","FFEDC1","FF7025"])
                        s.stroke("Caustic beam",pts,u(.55,2.45),linear([(0,c,0),(.46,c,u(.21,.62)),(1,c,0)],angle*180/pi))
                    s.glow("Flare",x,y,7,7,"FFD78D",u(.4,.86))
            with s.group("Lumen particles"):
                for j in range(56):
                    t=u(0,tau)
                    k=math.sqrt(u(0,.97))
                    x,y=orb(557,691,175*k,118*k,t)
                    if j%6:
                        s.oval(f"Grains {j+1}",x,y,u(.7,2),u(.7,2),solid("FFDAA5",u(.22,.7)))
                    else:
                        r=u(3,7)
                        s.oval("Bubble",x,y,r,r,radial([(0,"FFFCC2",.82),(.22,"F69A4D",.12),
                            (.53,"52241B",.45),(.7,"FFD198",.7),(.9,"FF6712",0)],.38,.33))
            pts=[orb(557,691,181,131,t) for t in np.linspace(.43,2.7,16)]
            s.stroke("Refractive edge",pts,3,linear([(0,"FFB45F",0),(.55,"FFCE8B",.82),(1,"FF913F",0)],10))
            s.glow("Transmitted light",557,809,95,40,"FFD387",.45)
            for i,t in enumerate([.26,.59,1,1.37,1.93,2.4,2.82,3.76,4.04,4.28,5.24,5.49,5.9]):
                arcs=[orb(557,691,180,129,q) for q in np.linspace(t,t+.19,5)]
                s.stroke(f"Inner reflection {i+1}",arcs,1.3,linear([(0,"FF993F",0),(.48,"FFCE7B",.72),(1,"FF8E44",0)],24))

    def strand(self,name,coords):
        s,u=self.s,self.u
        with s.group(name):
            p=curve(coords,26)
            s.stroke("Shadow",p+[1.6,3],6,solid("40231D",.66))
            with s.group("Branch"):
                for j,(a,b) in enumerate(zip(p[2:-2],p[3:-1])):
                    v=norm(b-a)
                    normal=np.array([-v[1],v[0]])*sin(.24*j+1)
                    end=a+normal*u(6,11)
                    s.stroke(f"Branch {j+1}",[a,end],2.2,linear([(0,"B44B12"),(.44,"FCB04F"),(1,"FFD989")],45))
                    s.oval("Tip",*end,1.48,1.43,"FFD896")
            s.stroke("Backbone",coords,4.2,linear([(0,"DF6923"),(.25,"FFB854"),(.44,"ED8133"),
                     (.57,"FFF49A"),(.78,"F48F31"),(1,"FFC35D")],17))
            s.stroke("Backbone highlight",np.array(coords)+[0,-1.1],1.08,solid("FFF0B0",.91))

    def cluster(self,name,x,y,r):
        s,u=self.s,self.u
        with s.group(name):
            s.glow("Shadow",x+4,y+12,r*1.48,r*1.33,"2F0E0A",.85)
            for i in range(3):
                n=[12,8,4][i]
                for j in range(n):
                    a=tau*j/n+u(-.32,.32)
                    v=(.76-.26*i)*r
                    cx=x+v*cos(a)
                    cy=y+v*sin(a)
                    rr=r*u(.18,.34)
                    self.bead("Globular subunit %d-%d"%(i+1,j+1),cx,cy,rr,ROSE,u(.94,1.3),1,
                              -.21+.13*i-.12*sin(a)+u(-.12,.07))

    def protein(self,name,x,y,rot,scale,palette):
        s,u=self.s,self.u
        a=math.radians(rot)
        matrix=np.array([[cos(a),-sin(a)],[sin(a),cos(a)]])*scale
        def tr(i,j):
            return np.array([x,y])+matrix@np.array([i,j])
        with s.group(name):
            s.glow("Contact shadow",x+2,y+15,91*scale,87*scale,"250D10",.92)
            for k in range(3):
                shade,base,mid,light,deep=tint(palette,u(-.13,.07))
                cx=(k-1)*25
                dy=[3,-9,5][k]
                with s.group("Fold "+str(k+1)):
                    outline=[(-10,-57),(3,-60),(14,-53),(16,-38),(21,-24),(18,-8),(13,6),
                             (17,26),(13,43),(4,53),(-7,48),(-10,29),(-17,17),(-21,4),
                             (-17,-11),(-20,-26),(-14,-40)]
                    pts=[tr(cx+i+u(-3,3),j+dy+u(-3,3)) for i,j in outline]
                    s.shape("Protein body",pts,linear([(0,deep),(.17,shade),(.33,mid),(.49,base),
                         (.67,shade),(.87,deep),(1,shade)],rot+1))
                    s.shape("Surface light",pts,linear([(0,light,.88),(.05,mid,.48),(.20,mid,.02),
                           (.47,deep,.33),(.69,deep,.04),(.88,deep,.64),(1,base,.4)],rot+90))
                    for j in range(3):
                        px,py=tr(cx+u(-6,6),dy+j*29-37)
                        s.glow("Curved reflection",px,py,17*scale,20*scale,light,.29)
                    ridge=[tr(cx+i,dy+j) for i,j in [(-13,-28),(-8,-46),(-3,-49),(3,-44),(6,-36)]]
                    s.stroke("Bright rim",ridge,1.85*scale,linear([(0,mid,0),(.46,"FFFBDD",.93),(1,light,0)],rot))
                    s.oval("Specular",*tr(cx-6,dy-45),2.08*scale,1.65*scale,solid("FFF5E3",.88))
                    ridge=[tr(cx+i,dy+j) for i,j in [(-12,-14),(-12,0),(-6,14),(-3,26)]]
                    s.stroke("Second rim",ridge,2.15*scale,linear([(0,mid,0),(.43,light,.6),(1,base,0)],rot+90))
                    for j in range(18):
                        px,py=tr(cx+u(-12,11),dy+u(-40,31))
                        s.oval("Texture",px,py,u(.6,1.6),u(.5,1.3),solid(light,u(.085,.44)))
    def vesicle(self):
        with (nullcontext() if self.parts else self.s.group("10  Vesicle  |  Expandable")):
            self.shell()
            self.strand("Nucleic acid  A",[(439,711),(452,706),(460,681),(477,671),(500,677),(518,662),(525,638),(543,631),(563,636),(579,616)])
            self.strand("Nucleic acid  B",[(517,751),(537,736),(555,733),(573,747),(590,765),(609,776),(634,762),(651,762)])
            self.cluster("Lumen protein  A",626,668,34)
            self.cluster("Lumen protein  B",466,760,19)
            self.protein("Membrane protein  A  |  Red",443,529,-32,1.28,["822321","B43C29","F0724A","FFE0C2","531421"])
            self.protein("Membrane protein  B  |  Gold",760,633,67,.84,GOLD)
            self.protein("Membrane protein  C  |  Purple",474,850,24,1.0,PURPLE)
            with self.s.group("Vesicle  |  Rim light"):
                for i,t in enumerate([.42,.57,.68,1.44,1.9,2,2.71,3.18,3.7,4.2,4.81,5.18,5.32,5.6,5.8]):
                    x,y=orb(531,690,248,210,t)
                    self.s.glow(f"Scatter outline {i+1}",x,y,54,52,"EF662C",.37)
                    self.s.glow(f"Scatter center {i+1}",x,y,16,15,"FFBE71",.64)
                    self.s.glow(f"Highlight core {i+1}",x,y,6,6,"FFFDD3",.9)
                for j in range(85):
                    t=self.u(0,tau)
                    x,y=orb(533,692,252,213,t)
                    q=self.u(1.4,4.9)
                    self.s.glow("Orange glow",x+self.u(-13,13),y+self.u(-15,15),q,q,"FFFBD2",.78)
                for x,y,r in [(405,786,36),(524,908,38),(680,848,43),(548,482,25),(762,743,24)]:
                    self.s.glow("Glint",x,y,r,r,"FF912C",.55)
                    self.s.glow("Core",x,y,r*.38,r*.26,"FFE9A6",.78)

    def build(self,title="Vesicle uptake",section="CELL BIOLOGY"):
        self.background()
        with (nullcontext() if self.parts else self.s.group("05  Cell membrane  |  Bilayer and light")):
            self.host()
        self.vesicle()
        with self.s.group("11  Title  |  Optional"):
            if section:
                self.s.text("Section",section,60,83,1002,51,min(20,530/max(1,len(section))),"Arial","99DBD3",287)
            if title:
                units=sum(1.1 if ord(c)>255 or c in 'MW' else .58 for c in title)
                self.s.text("Headline",title,22,137,1078,164,min(109,950/max(units,1)),"Georgia","FFF4DC")
        return self.s
