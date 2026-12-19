"""Build layered native Freeforms from object masks. No image parts, pixel grids or clipboard."""
from heapq import heappop,heappush
from xml.sax.saxutils import quoteattr
from zipfile import ZipFile, ZIP_DEFLATED

import cv2
import numpy as np
from slides import write_pptx


def tones(samples,limit,detail):
    """A binary colour tree with one underpaint per branch. The larger child
    inherits the paint so a shared edge never reveals white slide background."""
    s=samples.astype(np.int32)
    keys=(s[:,0]>>3)*1024+(s[:,1]>>3)*32+(s[:,2]>>3)
    weight=np.bincount(keys,minlength=32768)
    values=np.column_stack([np.bincount(keys,s[:,k],minlength=32768) for k in range(3)])
    values/=np.maximum(weight[:,None],1)
    tree=[]
    queue=[]
    def add(indices):
        n=len(tree)
        w=weight[indices]
        x=values[indices]
        mean=w@x/w.sum()
        scatter=(x-mean)**2
        axis=int((w@scatter).argmax())
        node=dict(indices=indices,rgb=mean.round().astype(np.uint8),size=w.sum())
        tree.append(node)
        if len(indices)>1 and np.ptp(x[:,axis])>(5 if detail else 9):
            heappush(queue,(-float(w@scatter[:,axis]),n,axis,mean[axis]))
        return n
    add(np.flatnonzero(weight))
    while queue and len(tree)<2*limit-1:
        _,n,j,cut=heappop(queue)
        idx=tree[n]["indices"]
        split=values[idx,j]<cut
        left,right=add(idx[split]),add(idx[~split])
        if tree[right]["size"]>tree[left]["size"]:
            left,right=right,left
        tree[n]["children"]=(left,right)
    lookup=np.zeros(32768,np.int32)
    layers=[]
    def visit(n,base):
        start=len(layers)
        entry=[start,0,None]
        if base:
            layers.append(entry)
        node=tree[n]
        if "children" in node:
            left,right=node["children"]
            rgb=visit(left,False)
            visit(right,True)
        else:
            rgb=node["rgb"]
            lookup[node["indices"]]=len(layers)-1
        entry[1:]=[len(layers)-1,bytes(rgb).hex().upper()]
        return rgb
    visit(0,True)
    return lookup[keys],layers


def polygons(binary,detail,base,ink=False):
    # 2x gives isolated thin strokes nonzero width. A half-sample overdraw
    # keeps diagonal shared boundaries opaque in the PowerPoint renderer.
    up=cv2.resize(binary,None,fx=2,fy=2,interpolation=cv2.INTER_NEAREST)
    up=cv2.dilate(cv2.copyMakeBorder(up,1,1,1,1,cv2.BORDER_CONSTANT),np.ones((2,2),np.uint8))
    contours,hier=cv2.findContours(up,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE)
    if hier is None:
        return
    eps=(.88 if detail else 1.24) if not base else .78
    minarea=1 if base else (5 if detail else 7)
    if ink:
        eps=.64 if base else (.66 if detail else 1.14)
        minarea=1 if base else (4 if detail else 7)
    for i,info in enumerate(hier[0]):
        if info[3]>=0 or cv2.contourArea(contours[i])<minarea:
            continue
        paths=[]
        j=i
        while j>=0:
            ctr=contours[j]
            if j==i or cv2.contourArea(ctr)>=minarea:
                c=cv2.approxPolyDP(ctr,eps,True)[:,0]
                if len(c)<3 and (base or detail):
                    c=cv2.approxPolyDP(ctr,.36,True)[:,0]
                if len(c)>=3:
                    paths.append(c-1)
                elif j==i:
                    break
            j=info[2] if j==i else hier[0,j,0]
        if paths:
            yield paths


class DensityError(ValueError):
    pass


class Drawing:
    def __init__(self,w,h,texts):
        self.size=w,h
        self.unit=round(13.3333*914400)/max(w,h)
        self.seq=2+len(texts)
        self.texts=texts
        self.xml=[]
        self.vertices=self.shapes=0

    def node(self,name,box,group=False):
        x,y,r,b=[round(i*self.unit/2) for i in box]
        off=f'<a:off x="{x}" y="{y}"/><a:ext cx="{max(r-x,1)}" cy="{max(b-y,1)}"/>'
        kind='GrpSp' if group else 'Sp'
        attrs=f'<p:nv{kind}Pr><p:cNvPr id="{self.seq}" name={quoteattr(name)}/><p:cNv{kind}Pr/><p:nvPr/></p:nv{kind}Pr>'
        self.seq+=1
        if group:
            off+=off.replace('a:off','a:chOff').replace('a:ext','a:chExt')
        return attrs+f'<p:{kind[0].lower()+kind[1:]}Pr><a:xfrm>{off}</a:xfrm>'

    def freeform(self,paths,x,y,fill):
        pts=np.concatenate(paths)
        l,t=pts.min(axis=0).tolist()
        r,b=pts.max(axis=0).tolist()
        shape=f'<p:sp>{self.node("Color layer "+fill,[2*x+l,2*y+t,2*x+r,2*y+b])}'
        geom=(f'<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
              f'<a:rect l="l" t="t" r="r" b="b"/><a:pathLst><a:path w="{r-l}" h="{b-t}" stroke="0" extrusionOk="0">')
        data=[]
        for p in paths:
            xy=p.tolist()
            a,c=xy[0]
            data.append(f'<a:moveTo><a:pt x="{a-l}" y="{c-t}"/></a:moveTo>')
            data.extend(f'<a:lnTo><a:pt x="{a-l}" y="{c-t}"/></a:lnTo>' for a,c in xy[1:])
            data.append('<a:close/>')
        self.vertices+=len(pts)
        self.shapes+=1
        if self.vertices>1450000:
            raise DensityError("Very dense figure. Reduce --limit or process a single panel.")
        return (shape+geom+''.join(data)+'</a:path></a:pathLst></a:custGeom>'
                f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr></p:sp>')

    def object(self,name,box,image,mask,detail,*,ink=False,tone_limit=None):
        x,y,r,b=box
        total=mask.sum()
        if not total:
            return 0
        budget=min(230 if detail else 120,round(7+(340 if detail else 178)*np.sqrt(total/np.prod(self.size))))
        if tone_limit:
            budget=min(budget,tone_limit)
        codes,layers=tones(image[mask],budget,detail)
        field=np.full(mask.shape,-1,np.int16)
        field[mask]=codes
        shapes=[]
        for idx,(lo,hi,color) in enumerate(layers):
            layer=cv2.inRange(field,lo,hi)
            dx,dy,w,h=cv2.boundingRect(layer)
            if w*h==0:
                continue
            group=[]
            vertices=0
            for island in polygons(layer[dy:dy+h,dx:dx+w],detail,idx==0,ink):
                n=sum(map(len,island))
                if group and vertices+n>2800:
                    shapes.append(self.freeform(group,x+dx,y+dy,color))
                    group=[]
                    vertices=0
                vertices+=n
                group.extend(island)
            if group:
                shapes.append(self.freeform(group,x+dx,y+dy,color))
        if len(shapes)==1:
            end=shapes[0].split(' name="',1)
            self.xml.append(end[0]+" name="+quoteattr(name)+end[1].split('"',1)[1])
        elif shapes:
            group=self.node(name,[x*2,y*2,r*2,b*2],True)
            self.xml.append('<p:grpSp>'+group+'</p:grpSpPr>'+''.join(shapes)+'</p:grpSp>')
        return len(shapes)

    def save(self,dest,notes=None):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as t:
            src=Path(t)/"base.pptx"
            write_pptx(*self.size,[],self.texts,src,notes)
            with ZipFile(src) as inp,ZipFile(dest,"x",ZIP_DEFLATED,compresslevel=4) as out:
                for key in inp.namelist():
                    data=inp.read(key)
                    if key=="ppt/slides/slide1.xml":
                        marker=b'<p:grpSpPr/>'
                        if data.count(marker)!=1:
                            raise ValueError("Unknown PowerPoint slide template.")
                        data=data.replace(marker,marker+''.join(self.xml).encode("utf-8"),1)
                    out.writestr(key,data)


def underlay(rgb,mask):
    """Fill missing pixels by successive scale reduction and expansion. The visible
    samples are never overwritten. Only for illustrative backdrops, not raw data."""
    if mask.all() or not mask.any():
        return rgb
    h,w=mask.shape
    if min(h,w)==1 or max(h,w)<6:
        return np.where(mask[:,:,None],rgb,rgb[mask].mean(axis=0)).astype(np.uint8)
    small=(max(1,w//2),max(1,h//2))
    known=cv2.resize(mask.astype(np.float32),small,interpolation=cv2.INTER_AREA)
    data=cv2.resize(rgb*mask[:,:,None],small,interpolation=cv2.INTER_AREA)
    values=np.clip(data/np.maximum(known[:,:,None],.001),0,255).astype(np.uint8)
    low=underlay(values,known>.38)
    result=cv2.resize(low,(w,h),interpolation=cv2.INTER_LINEAR)
    result[mask]=rgb[mask]
    return result


def build(rgb,visible,index,objects,texts,dest,detail,backfill,notes=None):
    from segments import bounds
    h,w=visible.shape
    drawing=Drawing(w,h,texts)
    records=[]
    for k,props in objects.items():
        owned=(index==k)&visible
        if not owned.any():
            continue
        x,y,r,b=box=bounds(owned)
        if k==0 and backfill and visible.all():
            x,y,r,b=box=[0,0,w,h]
        mask=owned[y:b,x:r]
        crop=rgb[y:b,x:r]
        support=mask
        if backfill and visible.all():
            if k==0:
                support=np.ones_like(mask)
            else:
                # Only fill interior holes owned by parts above this one.
                holes=np.pad((~mask).astype(np.uint8),1,constant_values=1)
                cv2.floodFill(holes,None,(0,0),2)
                support=mask|((holes[1:-1,1:-1]==1)&(index[y:b,x:r]>k))
            if (support&~mask).any():
                crop=underlay(crop,mask)
        name=f'{k:03d}  {props["name"]}'
        count=drawing.object(name,box,crop,support,detail)
        records.append(dict(id=k,**props,box=box,visible_pixels=int(mask.sum()),
                            inferred_backing_pixels=int(support.sum()-mask.sum()),shapes=count))
    drawing.save(dest,notes)
    return records,drawing.shapes,drawing.vertices
