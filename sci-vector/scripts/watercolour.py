"""Seeded, original PowerPoint watercolour drawing primitives. No raster assets."""
from math import cos,sin,pi,hypot,atan,atan2,tau
from random import Random
import cv2
import numpy as np
from ppt_surface import W,H,Surface,solid,mix,linear,radial

PAPER="FFF6DE"
DARK="1C2437"


def at(origin,dx,dy,a=0):
    return (origin[0]+dx*cos(a)-dy*sin(a),origin[1]+dx*sin(a)+dy*cos(a))


def ink(c):
    return mix(c,"17142B",.69)


def colour(c):
    return linear([(0,mix(c,"FFF5DD",.30)),(.43,c),(.84,mix(c,DARK,.10)),(1,mix(c,DARK,.26))],67)


class Painter:
    def __init__(self,seed):
        self.r=Random(seed)
        self.sheet=Surface()
        self.record=[]

    def item(self,label,xy,size):
        num=len(self.record)+1
        title=f"{num:04d}  {label}"
        self.record.append(dict(name=title,centre=[round(z,2) for z in xy],radius=round(size,2)))
        return self.sheet.group(title)

    def contour(self,p,x,y=None,a=0,noise=.065,order=3,strength=0,n=28):
        if y is None:y=x
        phi=self.r.uniform(0,tau)
        psi=self.r.uniform(0,tau)
        poly=[]
        for j in range(n):
            t=tau*j/n
            d=1+noise*(sin(2*t+phi)+.59*cos(5*t+psi)+self.r.uniform(-.35,.35))+strength*cos(order*t)
            poly.append(at(p,x*d*cos(t),y*d*sin(t),a))
        return poly

    def stipple(self,poly,count,shade,alpha,radius=1.7):
        """Compound ink specks clipped inside one object. They move with its group."""
        if count<3:return
        contour=np.float32(poly)
        x,y,w,h=cv2.boundingRect(contour)
        x1,y1=max(0,x),max(0,y)
        x2,y2=min(W,x+w),min(H,y+h)
        if x2-x1<2 or y2-y1<2:return
        bits=[]
        for i in range(min(6500,int(count*1.85))):
            px=self.r.uniform(x1,x2);py=self.r.uniform(y1,y2)
            z=radius*self.r.uniform(.33,1.48)
            if cv2.pointPolygonTest(contour,(px,py),True)<z or min(px,py,W-px,H-py)<z:continue
            u,v=round((px-x1)*20),round((py-y1)*20)
            d=max(3,round(20*z));e=max(3,round(d*self.r.uniform(.35,1.1)))
            bits.append(f'<a:moveTo><a:pt x="{u-d}" y="{v}"/></a:moveTo><a:lnTo><a:pt x="{u}" y="{v-e}"/></a:lnTo>'
                        f'<a:lnTo><a:pt x="{u+d}" y="{v}"/></a:lnTo><a:lnTo><a:pt x="{u}" y="{v+e}"/></a:lnTo><a:close/>')
            if len(bits)>=count:break
        if not bits:return
        spec=('<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="l" t="t" r="r" b="b"/>'
              f'<a:pathLst><a:path w="{(x2-x1)*20}" h="{(y2-y1)*20}">'+''.join(bits)+'</a:path></a:pathLst></a:custGeom>')
        self.sheet.add("Watercolor · Grains",(x1,y1,x2-x1,y2-y1),spec,solid(shade,alpha))

    def paint(self,poly,c,border=1.8,texture=0,shade=None):
        art=self.sheet
        dark=shade or ink(c)
        art.shape("Outline",poly,colour(c),line=solid(dark,.96),weight=border)
        cx=sum(x for x,y in poly)/len(poly);cy=sum(y for x,y in poly)/len(poly)
        if texture>0:
            inset=[(cx+(x-cx)*self.r.uniform(.87,.97),cy+(y-cy)*self.r.uniform(.87,.97)) for x,y in poly]
            art.shape("Wash",inset,solid(PAPER,.055),line=solid(dark,.23),weight=border*.66)
            # Concentric pigment pooling and irregular, translucent stains.
            cts=np.asarray(poly,dtype=np.float32)
            if texture>44:
                start=self.r.randrange(len(poly))
                run=(poly+poly)[start:start+len(poly)//2]
                rim=[(cx+(x-cx)*.96,cy+(y-cy)*.96) for x,y in run]
                rim+=[(cx+(x-cx)*self.r.uniform(.68,.89),cy+(y-cy)*self.r.uniform(.68,.89)) for x,y in run[::-1]]
                art.shape("Pigment pool",rim,solid(dark,.14),tension=.55)
                for _ in range(min(17,int(texture**.5))):
                    px,py=self.r.choice(poly)
                    f=self.r.uniform(.04,.94)
                    u,v=cx+(px-cx)*f,cy+(py-cy)*f
                    rad=min(cv2.pointPolygonTest(cts,(u,v),True)*.72,texture**.5*.58)
                    if rad<2:continue
                    cloud=self.contour((u,v),rad,rad*self.r.uniform(.5,1.16),self.r.random()*tau,.19,4,.12,15)
                    pigment=self.r.choice([PAPER,dark,c])
                    art.shape("Wet paint · Bloom",cloud,solid(pigment,self.r.uniform(.045,.14)),line=solid(pigment,.064),weight=1.1)
            self.stipple(poly,texture,DARK,.142,1.15)
            self.stipple(poly,round(texture*.67),PAPER,.202,1.18)

    def small(self,p,r,c,a,label="Free protein"):
        with self.item(label,p,r):
            lobes=self.r.choice([2,3,3,4])
            poly=self.contour(p,r*.97,r*self.r.uniform(.65,.92),a,.085,lobes,self.r.uniform(.12,.27),n=26)
            self.paint(poly,c,min(2.1,r*.085),int(r*r/12) if r>11 else 0)
            if r>17:
                self.sheet.stroke("Crease",[at(p,r*x,r*y,a) for x,y in [(-.64,-.18),(-.24,.02),(.03,-.14),(.15,-.38)]],
                                  1.42,solid(ink(c),.70))

    def antibody(self,p,r,a,c="F8C339"):
        """Two articulated Fab arms and a paired Fc, grouped at the hinge."""
        sheet=self.sheet
        with self.item("Antibody · Y-shaped",p,r):
            for j,theta in enumerate((a+.76,a-.76,a+pi)):
                reach=r*(.91 if j==2 else 1.05)
                def pos(t,q=0):
                    return at(p,r*q,-reach*t,theta)
                line=[pos(-.02),pos(.17,.025),pos(.38)]
                sheet.stroke("Hinge outline",line,r*.176,ink(c))
                sheet.stroke("Hinge",line,r*.13,c)
                for side in (-1,1):
                    for row in (0,1):
                        length=.211 if j!=2 else .24
                        center=pos(.40+row*.385,side*(.092+row*.022))
                        base=mix(c,"F97933",.14 if j==2 else .04) if side<0 else mix(c,PAPER,.18)
                        poly=self.contour(center,.124*r,length*r,theta+side*.063,.048,3,.021,n=21)
                        self.paint(poly,base,1.58,int(r*r*.0052))
            sheet.stroke("Hinge joint",[at(p,-.095*r,0,a),at(p,.075*r,-.02*r,a)],1.7,ink(c))

    def pack(self,allow,colors,ranges,n,label,blocked=None):
        if n<=0:return
        circles=list(blocked or [])
        for lo,hi,attempts in ranges:
            for _ in range(attempts):
                x=self.r.uniform(3,W-3);y=self.r.uniform(3,H-3)
                r=self.r.uniform(lo,hi)
                if not allow(x,y,r):continue
                if any((x-u)**2+(y-v)**2 < ((r+t)*.865)**2 for u,v,t in circles):continue
                circles.append((x,y,r))
                self.small((x,y),r,self.r.choice(colors),self.r.random()*tau,label)
                n-=1
                if n<=0:return

    def bilayer(self,fn,theme,name):
        s=self.sheet
        centers=[]
        x=-14
        while x<W+27:
            a=atan((fn(x+1)-fn(x-1))/2)
            centers.append(((x,fn(x)),a))
            x+=17.65*cos(a)
        with self.item(name+" · Hydrophobic core",(W/2,fn(W/2)),W/2):
            wall=[at(p,0,-34,a) for p,a in centers]
            wall+=[at(p,0,34,a) for p,a in reversed(centers)]
            s.shape("Interior",wall,solid(mix(theme,DARK,.45)))
        self.lipids(centers,theme,name)

    def lipids(self,centers,theme,name,sides=(-1,1)):
        s=self.sheet
        for side in sides:
            for p,a in centers:
                h=at(p,0,side*35,a)
                with self.item(name+" · Phospholipid",h,10):
                    for off in (-3.6,3.6):
                        z=self.r.uniform(-3,3)
                        pts=[at(p,off+u,side*t,a) for t,u in [(32,0),(21,z),(14,z*.2),(9,z+1),(0,z)]]
                        s.stroke("Hydrophobic tail",pts,5,solid(ink(theme),.93))
                        s.stroke("Tail highlight",pts,3.1,solid(mix(theme,PAPER,.55),.94))
                    self.paint(self.contour(h,9.8,9,a,.04,n=14),mix(theme,PAPER,self.r.uniform(.1,.37)),1.45)
                    s.oval("Head wash",h[0]-2,h[1]-3,4,2.4,solid(PAPER,.38))

    def vesicle(self,plan):
        s=self.sheet
        c=(W*.48,H*.52)
        phase=self.r.uniform(0,tau)
        def radius(t):
            return 399+31*sin(2*t+phase)+14*cos(3*t-.3)+8*sin(5*t+phase)
        def edge(t):
            return at(c,radius(t),0,t)
        def tangent(t):
            x,y=edge(t-.002)
            u,v=edge(t+.002)
            return atan2(v-y,u-x)
        def gap(x,y):
            return hypot(x-c[0],y-c[1])-radius(atan2(y-c[1],x-c[0]))
        s.rect("Exterior",0,0,W,H,linear([(0,"1B354F"),(.55,"14586B"),(1,"1D2645")],42))
        shell=[(edge(i*tau/164),tangent(i*tau/164)) for i in range(164)]
        with self.item("Vesicle · Lumen",c,400):
            s.shape("Lumen color",[p for p,_ in shell],
                    radial([(0,"AD624E"),(.45,"A44C42"),(1,"512B48")],.42,.38))
        wall="70C7B8"
        with self.item("Vesicle membrane · Hydrophobic core",c,435):
            # A closed stroke leaves the lumen selectable.
            s.stroke("Hydrophobic core",[p for p,_ in shell]+[shell[0][0]],69,solid(mix(wall,DARK,.55)))
        for side,n in [(-1,156),(1,130)]:
            t=[tau*j/n for j in range(n)]
            self.lipids([(edge(a),tangent(a)) for a in t],wall,"Vesicle membrane",[side])
        rec=[]
        for j in range(plan["receptors"]):
            a=-1.63+tau*j/plan["receptors"]
            rec.append((edge(a),tangent(a)))
        blocked=[(*at(p,0,-95,a),63) for p,a in rec]
        paths=[]
        for j in range(plan["rna"]):
            chain=[]
            for i in range(221):
                t=i/220
                v=-220+440*(j+t)/plan["rna"]
                theta=t*tau*(2.25 if plan["rna"]==1 else 1.37)+j*pi
                x=212*sin(theta)+12*sin(3*theta+.6)
                y=v+22*cos(theta)-12*sin(theta*2+.7)
                chain.append(at(c,x,y,-.50))
            paths.append(chain)
        obstacles=[(*q,21) for line in paths for q in line[::2]]
        self.pack(lambda x,y,r:gap(x,y)<-r-43,["CA714C","CE6447","BB4C56","E79058","D27A65"],
                  [(29,46,1100),(14,30,1750),(8,14,3300)],174,"Luminal protein",obstacles)
        self.pack(lambda x,y,r:gap(x,y)>r+48,["397B8D","449C9A","3F698B","4FAEA2","8290AC","467F99"],
                  [(35,62,1210),(20,34,1900),(9,19,2600)],plan["density"],"External protein",blocked)
        for p,a in rec:self.receptor(p,a,False,plan["receptor_color"])
        for chain in paths:
            with self.item("RNA · Schematic strand",chain[len(chain)//2],230):
                s.stroke("RNA outline",chain,19,"5D2433")
                s.stroke("RNA backbone",chain,14,"FFC05B")
                s.stroke("Backbone highlight",chain,6,solid("FFF6A8",.52))
                distance=np.r_[0,np.cumsum(np.linalg.norm(np.diff(chain,axis=0),axis=1))]
                for d in np.arange(11,distance[-1]-5,18):
                    p=tuple(np.interp(d,distance,col) for col in zip(*chain))
                    u,v=chain[np.searchsorted(distance,d)]
                    a=atan2(v-p[1],u-p[0])
                    q=at(p,0,self.r.uniform(-20,-16),a)
                    s.stroke("Nucleoside link",[p,q],5.5,"FFD56F")
                    self.paint(self.contour(q,5.6,10,a,.06,n=12),self.r.choice(["FFE68B","FDC55A","F6A94E"]),1.3)

    def receptor(self,p,a,down,c):
        s=self.sheet
        direction=a+(pi if down else 0)
        with self.item("Membrane receptor",p,105):
            def q(x,y):return at(p,x,y,direction)
            for side in (-1,1):
                path=[q(12*side,78),q(5*side,38),q(8*side,12),q(5*side,-52),q(15*side,-86)]
                s.stroke("Backbone edge",path,17,ink(c))
                s.stroke("Backbone",path,13,mix(c,PAPER,.08))
                for x,y,rx,ry in [(11,68,13,21),(12,-75,16,30),(19,-110,19,30)]:
                    self.paint(self.contour(q(x*side,y),rx,ry,direction+side*.15,.084,3,.07),mix(c,PAPER,.10 if side<0 else 0),1.8,43)

    def membranes(self,plan):
        s=self.sheet
        phase=self.r.uniform(-.5,.5)
        wave=lambda x:97*sin(x/238+phase)+43*cos(x/127+phase)
        lower=lambda x:991+wave(x)
        upper=lambda x:354+wave(x-90)
        paired=plan["membranes"]==2
        s.rect("Extracellular space",0,0,W,H,linear([(0,"553F36"),(.52,"876436"),(1,"432F38")],60))
        for is_top,fn,base,palette in [(True,upper,"333566",["7970AC","968AC6","64548F","AE84B2"]),
                                     (False,lower,"103D4E",["398D91","31828A","62B3A6","1F6675","59ACAC"])]:
            if is_top and not paired:continue
            y=0 if is_top else H
            poly=[(0,y),(W,y)]+[(x,fn(x)) for x in range(W,-16,-14)]
            s.shape("Cytoplasm",poly,linear([(0,base),(1,mix(base,"88C0AD",.26))]),tension=0)
            sign=-1 if is_top else 1
            self.pack(lambda x,y,r:sign*(y-fn(x))>r+34,palette,
                      [(34,57,1020),(19,32,1710),(10,18,2300)],244,"Intracellular protein")
        sites=[]
        if paired:sites.append((upper,True,"8484BD"))
        sites.append((lower,False,"289392"))
        for fn,top,theme in sites:
            self.bilayer(fn,theme,"Upper membrane" if top else "Lower membrane")
        # Positions are a design choice, not quantitative data.
        num=plan["antibodies"]
        bound=min(num,plan["receptors"],4) if plan["bound"] else 0
        receptors=[]
        for j in range(plan['receptors']):
            top=paired and j%2==1
            fn=upper if top else lower
            count=(plan["receptors"]+int(not top))//2 if paired else plan['receptors']
            pos=j//2 if paired else j
            x=W*(pos+(.65 if top else .41))/count
            a=atan((fn(x+1)-fn(x-1))*.5)
            receptors.append(((x,fn(x)),a,top))
        objects=[]
        for j,(p,a,top) in enumerate(receptors):
            turn=a+(pi if top else 0)
            objects.append((*at(p,0,-84,turn),69))
        abspec=[]
        for j in range(bound):
            p,a,top=receptors[j]
            turn=a+(pi if top else 0)
            r=100
            hinge=at(p,19,-137-r,turn)
            abspec.append((hinge,r,turn+pi-.76))
            objects.append((*hinge,r*1.03))
        for j in range(num-bound):
            for _ in range(800):
                x=self.r.uniform(91,W-91)
                y=self.r.uniform(upper(x)+151 if paired else 110,lower(x)-148)
                r=self.r.uniform(68,91)
                if all(hypot(x-a,y-b)>r+rad+7 for a,b,rad in objects):
                    abspec.append(((x,y),r,self.r.random()*tau))
                    objects.append((x,y,r))
                    break
            else:
                raise ValueError("Too many free antibodies for this layout. Reduce the count.")
        palette=["AD7A41","D0A450","B66A49","AAA851","B49441","927B39"]
        self.pack(lambda x,y,r:(not paired or y>upper(x)+r+44) and y<lower(x)-r-44,
                  palette,[(26,45,1400),(13,24,2050),(7,13,2500)],plan['density'],"Interstitial protein",objects)
        for p,a,top in receptors:self.receptor(p,a,top,plan["receptor_color"])
        for p,r,a in abspec:self.antibody(p,r,a,plan["antibody_color"])

    def cell(self,center,r,c,angle):
        s=self.sheet
        with self.item("Cell · Schematic",center,r):
            poly=self.contour(center,r*1.13,r*.93,angle,.095,3,.075,42)
            self.paint(poly,c,2.4,int(r*r/7.5))
            nuc=at(center,-r*.14,.035*r,angle)
            for j in range(4):
                phi=self.r.random()*tau
                path=[at(center,.76*r*cos(phi+t*.17),.706*r*sin(phi+t*.17),angle) for t in range(4)]
                s.stroke("Cytoplasm texture",path,r*.036,solid(ink(c),.44))
            nc=mix(c,"291B51",.63)
            self.paint(self.contour(nuc,r*.59,r*.49,angle+.42,.086,3,.06),nc,1.9,int(r*r/26))
            for j in range(self.r.choice([1,2,2,3])):
                p=at(nuc,r*(.185 if j else -.19),r*(-.09 if j else .1),angle)
                self.paint(self.contour(p,r*self.r.uniform(.09,.15),r*.105,angle,.08,n=14),mix(nc,PAPER,.32),1.05)
            for j in range(12):
                th=self.r.random()*tau
                p=at(nuc,cos(th)*.36*r,sin(th)*.26*r,angle)
                s.oval("Chromatin",*p,self.r.uniform(1,4),self.r.uniform(1,4),solid(DARK,.43))
            for j in range(self.r.choice([1,2,3,3,4])):
                a=angle+(j-1)*.99+self.r.uniform(-.24,.24)
                p=at(center,r*.65,0,a)
                poly=self.contour(p,.17*r,.074*r,a+1.52,.075,3,.04,n=14)
                self.paint(poly,mix("F7AB5D",c,.25),1.1)
                s.stroke("Crista",[at(p,r*.026*(-1)**q,r*(q-2)*.046,a) for q in range(5)],1.1,solid(ink(c),.78))

    def tissues(self,plan):
        s=self.sheet
        colors=[["DB9577","EBAD84","E27960","EC9A72","C27568"],
                ["509591","57BDB0","318493","8ACAAF","62AAA0"],
                ["938AC2","9997D2","7170AD","B387B2","94799C"]]
        order=self.r.sample(colors,len(colors))
        n=plan["strata"]
        phase=self.r.uniform(-.52,.52)
        def field(x,y):return y-.37*(x-W/2)+94*cos(x/209+phase)+53*sin((x+y*.27)/137)
        step=H/n
        s.rect("Paper",0,0,W,H,linear([(0,"F4CC99"),(.6,"FFEBC2"),(1,"DEAB78")],50))
        def edge(x,i):
            y=i*step
            for _ in range(8):y+=i*step-field(x,y)
            return y
        for k in range(n):
            c=order[k%3][2]
            a=[(x,edge(x,k)+30 if k else 0) for x in range(0,W+40,24)]
            b=[(x,edge(x,k+1)-30 if k<n-1 else H) for x in range(0,W+40,24)]
            s.shape("Stratum  "+str(k+1),a+b[::-1],solid(mix(c,DARK,.6)),tension=0)
        # Flowing bands separate conceptual strata; icon counts have no data meaning.
        for k in range(1,n):
            with self.item("Boundary  "+str(k),(W/2,edge(W/2,k)),W/2):
                for j in range(36):
                    offset=self.r.uniform(-29,29)
                    points=[(x,edge(x,k)+offset+9*sin(x/97+j)+2.4*sin(x/41-j)) for x in range(-12,W+25,25)]
                    s.stroke("Fibers",points,self.r.uniform(.75,3.3),
                          solid(self.r.choice(["B27857","FBDA9C","EEAB64","FDF4D7","A24F47"]),.54))
        cloud=[]
        for lo,hi,tries in [(81,119,490),(54,80,512),(29,46,850),(14,28,2100),(8,14,2300)]:
            for _ in range(tries):
                x=self.r.uniform(0,W);y=self.r.uniform(0,H)
                d=field(x,y)
                zone=max(0,min(n-1,int(d//step)))
                if any(abs(d-j*step)<1.07*hi+25 for j in range(1,n)):continue
                r=self.r.uniform(lo,hi)
                if any(hypot(x-u,y-v)<(r+t)*1.01 for u,v,t in cloud):continue
                cloud.append((x,y,r))
                c=self.r.choice(order[zone%3])
                a=self.r.random()*tau
                if r>29:self.cell((x,y),r,c,a)
                else:self.small((x,y),r,mix(c,"FFE1AA",.29),a,"Tissue detail")
