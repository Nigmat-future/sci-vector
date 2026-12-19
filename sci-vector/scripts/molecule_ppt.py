"""Fit molecular silhouettes to editable, individually named Office groups."""
from pathlib import Path
from hashlib import sha256
from collections import Counter
import csv

import cv2
import numpy as np
from PIL import Image,ImageOps

from molecules import separate_instances,kernel,CREDIT
from segments import bounds
from relief import Drawing
from rebuild import audit,verify,dump


def original(path):
    with Image.open(path) as src:
        if src.width*src.height>50000000 or getattr(src,"n_frames",1)!=1:
            raise ValueError("Choose a single illustration under 50 MP.")
        if max(src.size)>min(src.size)*5 or min(src.size)<100:
            raise ValueError("Expected a molecular illustration, not a strip or thumbnail.")
        return ImageOps.exif_transpose(src).convert("RGB")


def validate_guide(img,guide):
    if abs((img.width/img.height)/(guide.width/guide.height)-1)>.005:
        raise ValueError("Guide aspect ratio differs from the source.")
    def reduced(im):
        return np.asarray(im.resize((120,120),Image.Resampling.LANCZOS),np.int16)
    error=np.abs(reduced(img)-reduced(guide))
    if float(error.mean())>6 or float(np.percentile(error,98))>28:
        raise ValueError("Guide is not an aligned version of this artwork.")


def children(crop,owned,kind):
    """Retain the union for editing. Offer subcontours under selected complex parents."""
    if kind not in ("spike","aggregate","core") or (kind=="core" and owned.sum()<1250):
        return None
    value=cv2.GaussianBlur(crop,(3,3),.62).max(axis=2)
    ridge=cv2.morphologyEx(value,cv2.MORPH_BLACKHAT,kernel(3))
    threshold=np.percentile(value[owned],64)*.74
    seeds=(value>threshold)&(ridge<19)&owned
    seeds=cv2.morphologyEx(seeds.astype("uint8"),cv2.MORPH_OPEN,kernel(1 if kind=="core" else 2))
    n,cc,stats,_=cv2.connectedComponentsWithStats(seeds)
    keep=[j for j in range(1,n) if stats[j,4]>max(100,owned.sum()*.029)]
    if not 2<=len(keep)<=16:
        return None
    # Interpret the valleys as optional edit boundaries, not a biological count.
    seeds=np.isin(cc,keep)
    _,split=cv2.distanceTransformWithLabels(np.uint8(~seeds),cv2.DIST_L2,5,
                                           labelType=cv2.DIST_LABEL_CCOMP)
    split[~owned]=0
    return split


def backing(rgb,visible):
    """Fill occluded areas using only the colours between the visible instances.

    Normalize at multiple scales. Sparse interstices must not disappear when
    reducing the support mask, or a moved object reveals a black silhouette.
    """
    h,w=visible.shape
    if not visible.any():
        return np.broadcast_to(np.median(rgb.reshape(-1,3),axis=0).astype(np.uint8),rgb.shape).copy()
    weights=visible.astype(np.float32)
    dim=(max(2,w//5),max(2,h//5))
    sums=cv2.resize(rgb*weights[:,:,None],dim,interpolation=cv2.INTER_AREA)
    mass=cv2.resize(weights,dim,interpolation=cv2.INTER_AREA)
    fill=np.broadcast_to(rgb[visible].mean(axis=0),sums.shape).copy()
    for sigma in (18.,5.,1.7):
        a=cv2.GaussianBlur(sums,(0,0),sigma)
        b=cv2.GaussianBlur(mass,(0,0),sigma)[:,:,None]
        k=np.clip(b/.045,0,1)
        fill=fill*(1-k)+k*a/np.maximum(b,1e-6)
    canvas=cv2.resize(np.uint8(np.clip(fill,0,255)),(w,h))
    canvas[visible]=rgb[visible]
    return canvas


def render(rgb,index,items,dest,notes,compact):
    h,w=index.shape
    smooth=cv2.bilateralFilter(rgb,5,33,1.2)
    image=cv2.addWeighted(smooth,1.28,cv2.GaussianBlur(smooth,(3,3),.7),-.28,0)
    sheet=Drawing(w,h,[])
    cover=backing(image,index==0)
    base=sheet.object("0000  Background · Estimated backing",(0,0,w,h),cover,np.ones_like(index,bool),
                      False,ink=True,tone_limit=24 if compact else 36)
    for part in items:
        i=part["id"]
        x,y,right,bottom=box=part["box"]
        name=part["ppt_name"]
        crop=image[y:bottom,x:right]
        mask=index[y:bottom,x:right]==i
        start=sheet.shapes
        split=children(crop,mask,part["category"])
        options=dict(ink=not compact,tone_limit=8 if compact else 12)
        if split is None:
            sheet.object(name,box,crop,mask,not compact,**options)
        else:
            sheet.xml.append('<p:grpSp>'+sheet.node(name,[2*a for a in box],True)+'</p:grpSpPr>')
            for j in range(1,int(split.max())+1):
                piece=split==j
                l,t,r,b=bounds(piece)
                label=f"{i:04d}.{j:02d}  Subpath"
                sheet.object(label,[x+l,y+t,x+r,y+b],crop[t:b,l:r],piece[t:b,l:r],not compact,**options)
            sheet.xml.append('</p:grpSp>')
        part["subcontours"]=int(split.max()) if split is not None else 0
        part["shapes"]=sheet.shapes-start
        if not part["shapes"]:
            raise ValueError(f"Empty PowerPoint object {i}.")
    sheet.save(dest,notes)
    return dict(vertices=sheet.vertices,background_shapes=base,**audit(dest,sheet.shapes))


def atlas(image,index,items,folder):
    # Integer atlas is the authoritative pick map. The colour proof is for inspection.
    Image.fromarray(index).save(folder/"index.png")
    rgb=np.asarray(image,dtype=np.float32)
    colors=np.array([[(i*71)%180,153+(i%3)*28,230] for i in range(int(index.max())+1)],np.uint8)
    colors=cv2.cvtColor(colors[:,None,:],cv2.COLOR_HSV2RGB)[:,0]
    colors[0]=[12,21,29]
    view=np.uint8(colors[index]*.8+rgb*.2)
    contours=np.zeros(index.shape,bool)
    contours[:,1:]|=index[:,1:]!=index[:,:-1]
    contours[1:]|=index[1:]!=index[:-1]
    view[contours]=[28,35,45]
    Image.fromarray(view).save(folder/"parts.png")
    with (folder/"objects.csv").open("w",encoding="utf-8-sig",newline="") as stream:
        writer=csv.writer(stream)
        writer.writerow(["ID","PowerPoint name","Evidence","Color","Left","Top","Right","Bottom","Visible area px","Subpaths","Native shapes"])
        for p in items:
            writer.writerow([p["id"],p["ppt_name"],EVIDENCE[p["evidence"]],p["palette"],
                             *p["box"],p["visible_pixels"],p["subcontours"],p["shapes"]])


EVIDENCE={"source_palette_and_shape":"Palette and shape","shape_candidate":"Shape candidate",
          "colour_candidate":"Color candidate","visible_fragment":"Visible fragment"}


def build(src,out,*,guide=None,legend="neutral",verify_ppt=False,compact=False,live=False,credit=None,resolve=False):
    src=Path(src).resolve()
    folder=Path(out).resolve()
    source=original(src)
    guide=Path(guide).resolve() if guide else src
    full=original(guide) if guide!=src else source
    if guide!=src:
        validate_guide(source,full)
    source.thumbnail((1036,1036),Image.Resampling.LANCZOS)
    named=legend=="goodsell-025"
    if not named and legend!="neutral":
        raise ValueError("Unknown palette legend.")
    index,items=separate_instances(np.asarray(full),source.size,named)
    if resolve:
        if not named:
            raise ValueError("The boundary model requires --legend goodsell-025.")
        from ownership import resolve as resolve_groups
        index,items,changes=resolve_groups(np.asarray(full),index,items)
    counts=Counter(i["category"] for i in items)
    if named and not counts.get("neutralizing"):
        raise ValueError("No matching antibody silhouettes. Recheck legend or use neutral.")
    notes=((CREDIT+"\n") if named else "")+(credit or "")+(
        "\nEach ID denotes a visible object. Overlaps may cause grouping errors. "
        "Contours and hidden background colors are estimates. Names describe visual candidates.")
    folder.mkdir(parents=True,exist_ok=False)
    if resolve:
        dump(folder/"ownership.json",changes)
    from relief import DensityError
    try:
        data=render(np.asarray(source),index,items,folder/"Redraw.pptx",notes,compact)
    except DensityError:
        if compact:
            raise
        compact=True
        data=render(np.asarray(source),index,items,folder/"Redraw.pptx",notes,True)
    atlas(source,index,items,folder)
    source.save(folder/"Source.png")
    report=dict(source=src.name,guide=guide.name,source_sha256=sha256(src.read_bytes()).hexdigest(),
                guide_sha256=sha256(guide.read_bytes()).hexdigest(),legend=legend,canvas=list(source.size),
                segmentation_source_size=list(full.size),compact=compact,foreground=len(items),
                foreground_area_fraction=round(float((index>0).mean()),6),
                categories=dict(counts),evidence=dict(Counter(i["evidence"] for i in items)),
                subcontours=sum(i["subcontours"] for i in items),objects=items,credit=notes,
                pptx_sha256=sha256((folder/"Redraw.pptx").read_bytes()).hexdigest(),**data)
    dump(folder/"report.json",report)
    if verify_ppt:
        report["metrics"]=verify(folder,source,index)
        if report["metrics"]["top_level_objects"]!=len(items)+1:
            raise RuntimeError("PowerPoint layer count differs from the object index.")
        dump(folder/"report.json",report)
    if live:
        import win32com.client as win
        win.Dispatch("PowerPoint.Application").Presentations.Open(str(folder/"Redraw.pptx"))
    return {k:v for k,v in report.items() if k in ("foreground","categories","metrics","native_shapes",
            "pictures","compact","subcontours","foreground_area_fraction")}
