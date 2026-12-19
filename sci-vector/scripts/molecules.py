"""Palette and contour instance segmentation for outlined molecular watercolours.

All spatial proposals are inferred from the image. No scene boxes, object counts,
fixed centroids or instance masks are used. Colour semantics require the matching
illustration legend; other watercolours can use the neutral palette.
"""
import cv2
import numpy as np

CREDIT=("SARS-CoV-2 and Neutralizing Antibodies (2020)\n"
        "David S. Goodsell, RCSB Protein Data Bank and Springer Nature\n"
        "https://doi.org/10.2210/rcsb_pdb/goodsell-gallery-025\n"
        "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/\n"
        "PowerPoint adaptation. Automatically separated colour contours and approximate backing. "
        "The source identifies bright yellow neutralizing antibodies. Other names are visual candidates. "
        "No affiliation or endorsement.")
NAMES={
    "neutralizing":"Neutralizing antibody", "y_like":"Y-shaped antibody candidate", "spike":"Spike candidate",
    "surface":"Surface protein candidate", "envelope":"Membrane segment", "strand":"Cyan strand",
    "core":"Blue protein candidate", "green":"Plasma protein candidate", "plasma":"Plasma contour",
    "shadow":"Dark fragment", "magenta":"Magenta shape", "aggregate":"Complex candidate",
    "thread":"Elongated candidate", "peach":"Peach contour", "unassigned":"Unassigned"}
PALETTE={1:"Green",2:"Brown",3:"Ochre",4:"Bright yellow",5:"Magenta",6:"Pink",7:"Pale pink",8:"Blue",9:"Cyan",10:"Peach"}


def kernel(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*r+1,)*2)


def cores(image):
    h,w=image.shape[:2]
    k=max(h,w)/1036
    c=cv2.GaussianBlur(image,(0,0),.49*k)
    hsv=cv2.cvtColor(c,cv2.COLOR_RGB2HSV)
    hue,sat,v=[i.astype(np.int16) for i in cv2.split(hsv)]
    R,G,B=[i.astype(np.int16) for i in cv2.split(c)]
    # Local dark valleys identify ink seams. Weak lines inside a shared silhouette
    # should not split an antibody into individual lobes.
    bh=cv2.morphologyEx(v,cv2.MORPH_BLACKHAT,kernel(round(k*1.85)))
    m=np.zeros((h,w),np.uint8)
    warm=(hue<68)&(sat>77)
    m[warm&(v>61)&(bh<20)]=2
    m[warm&(hue>=32)&(v>72)&(bh<18)]=1
    m[warm&(hue<32)&(v>114)&(bh<42)&((hue>=24)|(v>124))]=3
    m[warm&(hue<16)&(v>118)&(bh<25)]=10
    m[(hue>=17)&(hue<=32)&(sat>140)&(v>190)]=4
    pink=(hue>135)&(hue<178)
    m[pink&(v>=123)&(bh<21)]=5
    m[pink&(sat<161)&(v>=162)&(bh<40)]=6
    m[pink&(sat<73)&(v>=171)]=7
    blue=(hue>=78)&(hue<124)
    m[blue&(v>121)&(bh<20)]=8
    m[blue&(G-R>25)&(B-G<22)&(v>153)&(bh<18)]=9
    idx=np.zeros_like(m,np.uint16)
    codes=[0]
    radii=[0,1.25,1.33,.8,.8,.84,1.04,.95,.74,.8,1]
    limits=[0,83,90,78,110,61,62,43,37,39,57]
    for code in PALETTE:
        binary=np.uint8(m==code)
        opened=cv2.morphologyEx(binary,cv2.MORPH_OPEN,kernel(round(radii[code]*k)))
        n,lab,stats,_=cv2.connectedComponentsWithStats(opened)
        lookup=np.zeros(n,np.uint16)
        for i,(_,_,_,_,size) in enumerate(stats[1:],1):
            if size<limits[code]*k*k:
                continue
            if len(codes)>=4000:
                raise ValueError("Too many contours. Process a single panel.")
            lookup[i]=len(codes)
            codes.append(code)
        owned=lookup[lab]
        idx[owned>0]=owned[owned>0]
    return idx,np.array(codes,np.uint8),m


def extend(idx,codes,m):
    # Give each outline to one instance. Growth stops in the unpainted interstices.
    k=max(idx.shape)/1036
    if len(codes)==1:
        raise ValueError("No compatible outlined molecular structures found.")
    distances,nearest=cv2.distanceTransformWithLabels(np.uint8(idx==0),
                                cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
    mapping=np.zeros(nearest.max()+1,np.uint16)
    owned=idx!=0
    mapping[nearest[owned]]=idx[owned]
    candidate=mapping[nearest]
    colour=codes[candidate]
    radius=np.array([0,1.25,.76,1.04,1.05,1,.92,.75,.84,.72,1.1],np.float32)[colour]
    inside=(m==colour)
    claim=(distances<=k*radius)|((distances<=k*2.3)&inside)
    return np.where(claim,candidate,0).astype(np.uint16)


def local_components(index,n):
    # Work in the local bounding box rather than scanning the canvas per shape.
    h,w=index.shape
    ys,xs=np.nonzero(index)
    ids=index[ys,xs]
    x0=np.full(n,w); y0=np.full(n,h); x1=np.zeros(n,int); y1=np.zeros(n,int)
    np.minimum.at(x0,ids,xs)
    np.minimum.at(y0,ids,ys)
    np.maximum.at(x1,ids,xs)
    np.maximum.at(y1,ids,ys)
    for i in range(1,n):
        if x1[i]<x0[i]:
            continue
        roi=np.s_[y0[i]:y1[i]+1,x0[i]:x1[i]+1]
        yield i,roi,index[roi]==i


def hull_info(mask):
    binary=np.uint8(mask)
    contours=cv2.findContours(binary,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)[0]
    c=max(contours,key=cv2.contourArea)
    hull_area=cv2.contourArea(cv2.convexHull(c))
    solidity=cv2.contourArea(c)/max(1,hull_area)
    # Three thick terminal lobes around a narrow hub distinguish Y-shapes.
    cv2.drawContours(binary,[c],-1,1,-1)
    field=cv2.distanceTransform(np.pad(binary,1),cv2.DIST_L2,5)
    counts=[]
    for fraction in (.38,.46,.52):
        peaks=np.uint8(field>max(1,field.max()*fraction))
        stats=cv2.connectedComponentsWithStats(peaks)[2]
        counts.append(int(np.count_nonzero(stats[1:,4]>max(3,binary.sum()*.012))))
    return float(solidity),sorted(counts)[1]


def arc(index,codes):
    """Estimate the light membrane arc without assuming a centre or crop."""
    y,x=np.nonzero(codes[index]==7)
    if len(x)<120:
        return None
    xy=np.column_stack((x,y)).astype(float)
    for _ in range(3):
        pts=np.column_stack((xy,np.ones(len(xy))))
        u,v,c=np.linalg.lstsq(pts,(xy*xy).sum(1),rcond=None)[0]
        centre=np.array([u,v])/2
        d=np.linalg.norm(xy-centre,axis=1)
        r=np.median(d)
        xy=xy[np.abs(d-r)<max(6,r*.10)]
        if len(xy)<len(x)*.55 or r<max(index.shape)*.09:
            return None
    return centre,r


def describe(code,mask,edge,legend,area,reach):
    solid,lobes=hull_info(mask)
    primary={1:"green",2:"shadow",3:"plasma",4:"unassigned",5:"magenta",6:"surface",
             7:"envelope",8:"core",9:"strand",10:"peach"}[code]
    evidence="visible_fragment"
    if code==4 and (lobes==3 or (edge and lobes>=1)) and area>650 and solid<.88:
        primary="neutralizing"
        evidence="source_palette_and_shape"
    elif code==3 and lobes==3 and .38<solid<.79 and 1500<area<6250:
        primary="y_like"
        evidence="shape_candidate"
    elif code==6 and area>3900 and solid<.84 and reach is not None and reach>.23:
        primary="spike"
        evidence="shape_candidate"
    elif code in (1,2,3) and area>5400:
        primary="thread" if solid<.37 else "aggregate"
        evidence="shape_candidate"
    elif code in (1,8,6) and area>=(270 if code!=8 else 115):
        evidence="colour_candidate"
    if not legend:
        primary="unassigned"
        evidence="visible_fragment"
    return primary,evidence,lobes,round(solid,3)


def separate_instances(rgb,size,legend=True):
    """Use a scale-normalized analysis plane, then assign single-owner pixels."""
    h,w=rgb.shape[:2]
    factor=2590/max(w,h)
    work=cv2.resize(rgb,(round(w*factor),round(h*factor)),
                    interpolation=cv2.INTER_AREA if factor<1 else cv2.INTER_CUBIC)
    seeds,codes,palette=cores(work)
    ownership=extend(seeds,codes,palette)
    small=cv2.resize(ownership,size,interpolation=cv2.INTER_NEAREST_EXACT)
    # Include the last anti-aliased edge of a painted shape. Resolve collisions
    # once here, so there is never a second copy left behind on the slide.
    distance,nearest=cv2.distanceTransformWithLabels(np.uint8(small==0),cv2.DIST_L2,5,
                                                     labelType=cv2.DIST_LABEL_PIXEL)
    table=np.zeros(nearest.max()+1,np.uint16)
    table[nearest[small>0]]=small[small>0]
    fringe=(distance>0)&(distance<1.2)
    small[fringe]=table[nearest[fringe]]
    membrane=arc(small,codes) if legend else None
    instances=[]
    for key,roi,part in local_components(small,len(codes)):
        y,x=roi
        area=int(part.sum())
        if area<6:
            small[roi][part]=0
            continue
        edge=(x.start==0 or y.start==0 or x.stop==size[0] or y.stop==size[1])
        code=int(codes[key])
        reach=None
        if code==6 and membrane is not None:
            centre,radius=membrane
            yy,xx=np.nonzero(part)
            distances=np.hypot(xx+x.start-centre[0],yy+y.start-centre[1])
            reach=round(float(np.percentile(distances,96)/radius-1),3)
        kind,evidence,lobes,solid=describe(code,part,edge,legend,area*(1036/max(size))**2,reach)
        name=NAMES[kind] if legend else PALETTE[code]+"Outline"
        instances.append(dict(key=key,name=name,category=kind,evidence=evidence,palette=PALETTE[code],
                     edge=bool(edge),lobes=lobes,solidity=solid,radial_extension=reach,
                     box=list(map(int,[x.start,y.start,x.stop,y.stop])),visible_pixels=area))
    # Make frequently edited objects easiest to find at the top of the selection pane.
    priority=["shadow","magenta","plasma","peach","unassigned","green","core","strand",
              "envelope","surface","aggregate","thread","y_like","spike","neutralizing"]
    instances.sort(key=lambda d:(priority.index(d["category"]),d["box"][1],d["box"][0]))
    lookup=np.zeros(len(codes),np.uint16)
    for i,item in enumerate(instances,1):
        lookup[item.pop("key")]=i
        item["id"]=i
        item["ppt_name"]=f'{i:04d}  {item["name"]}'+(" · Cropped" if item["edge"] else "")
    return lookup[small],instances
