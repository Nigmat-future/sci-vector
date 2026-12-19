"""Second-pass ink boundaries, occlusion bridges and conservative ownership of fragments."""
import heapq
from collections import defaultdict
import cv2
import numpy as np
from molecules import kernel,local_components,hull_info,NAMES

def split_regions(rgb,idx,meta):
    rgb=cv2.resize(rgb,(round(idx.shape[1]*2.5),round(idx.shape[0]*2.5)),interpolation=cv2.INTER_AREA)
    factors=(2.5,2.5)
    lab=cv2.cvtColor(cv2.GaussianBlur(rgb,(5,5),1.04),cv2.COLOR_RGB2HSV)
    hue,s,v=cv2.split(lab)
    ink=cv2.morphologyEx(v,cv2.MORPH_BLACKHAT,kernel(5))
    for it in meta:
        kind=it['category'];x,y,r,b=it['box'];owned=idx[y:b,x:r]==it['id']
        area=owned.sum()
        if kind not in ('aggregate','spike','core','green','surface','shadow') or area<460:continue
        if kind=="spike" and area<8000:continue
        if kind=='aggregate' and it["palette"]!="Ochre":continue
        if kind=='green' and (it['solidity']>.86 or area<1740):continue
        u,t,X,Y=(round(q*f) for q,f in zip((x,y,r,b),factors*2))
        h,a,g,d=[p[t:Y,u:X] for p in (hue,s,v,ink)]
        domain=cv2.resize(np.uint8(owned),(X-u,Y-t),interpolation=0)
        if kind in ("spike","surface"):
            h2=cv2.GaussianBlur(h.astype(np.float32),(11,11),2.7)
            cl=(h2>=157.2) | (h2>155.5)&(h>=159)
            mask=(d<27)&(g>=169)&(a>77)
            pairs=[mask&cl,mask&~cl] if kind=='spike' else [mask]
        else:
            light=np.percentile(g[domain>0],69)
            pairs=[(g>light*.76)&(d<15)]
        pieces=[]
        for binary in pairs:
            cleaned=cv2.morphologyEx(domain*np.uint8(binary),cv2.MORPH_OPEN,kernel(3))
            n,cc,stats,_=cv2.connectedComponentsWithStats(cleaned)
            for j in range(1,n):
                if stats[j,4]>max(85 if kind=='core' else 205,area*.036)*6.25:
                    piece=cc==j
                    pieces.append((round(stats[j,4]/6.25),piece,binary is pairs[0]))
        if len(pieces)>=2:
            if kind=="spike":
                # The external head and its stalk belong together even when separated by a pen line.
                if not any(main for _,_,main in pieces):continue
                union=np.logical_or.reduce([p for _,p,main in pieces if main])
                pieces=[(union.sum()/6.25,union,True)]+[(z,p,t) for z,p,t in pieces if not t and z>=335]
            if kind=="aggregate" and len(pieces)>5:continue
            if len(pieces)<2:continue
            seeds=np.zeros_like(domain)
            for j,(_,part,main) in enumerate(pieces,1):seeds[part]=j
            cost=np.float32(d)+np.maximum(0,np.percentile(g[domain>0],67)-g)*.64
            if kind=='spike':cost+=np.abs(cv2.Laplacian(np.float32(h),cv2.CV_32F))*.8
            yield it,owned,cv2.resize(seeds,(r-x,b-y),interpolation=cv2.INTER_NEAREST_EXACT),cv2.resize(np.float32(cost),(r-x,b-y),interpolation=cv2.INTER_AREA)

def compete(domain,seeds,cost):
    """Seeded shortest paths inside a silhouette. Pen lines cost more than homogeneous paint."""
    mask=np.pad(domain,1)
    tags=np.pad(seeds,1)
    tags[~mask]=0
    dist=np.full(tags.shape,np.inf)
    dist[tags>0]=0.
    q=[(0.,y,x) for y,x in zip(*np.where((tags>0)&(cv2.dilate(np.uint8(tags==0),kernel(1))>0)))]
    heapq.heapify(q)
    cost=np.pad(1+np.minimum(cost.astype(float),95)**2/85,1)
    while q:
        val,y,x=heapq.heappop(q)
        if val>dist[y,x]:continue
        for yy,xx in ((y-1,x),(y+1,x),(y,x-1),(y,x+1)):
            if mask[yy,xx] and dist[yy,xx]>val+cost[yy,xx]:
                dist[yy,xx]=val+cost[yy,xx]
                tags[yy,xx]=tags[y,x]
                heapq.heappush(q,(dist[yy,xx],yy,xx))
    tags=tags[1:-1,1:-1]
    tags[domain&(tags==0)]=np.bincount(tags[tags>0]).argmax()
    return tags


def split_ink(img,idx,meta):
    new=idx.astype(np.uint16).copy()
    parents={p["id"]:p for p in meta}
    next_key=max(parents)+1
    for item,domain,seeds,cost in split_regions(img,idx,meta):
        x,y,r,b=item["box"]
        z=compete(domain,seeds,cost)
        key=item['id']
        sizes=np.bincount(z.ravel())[1:]
        anchor=1 if item["category"]=="spike" else int(sizes.argmax())+1
        for j,size in enumerate(sizes,1):
            if j==anchor or size<90:continue
            m=z==j
            seam=m&(cv2.dilate(np.uint8(domain&~m),kernel(1))>0)
            # Require original image evidence at every proposed cut.
            if not seam.any() or (np.percentile(cost[seam],60)<16 and item["category"]!="spike"):continue
            new[y:b,x:r][m]=next_key
            parents[next_key]=item
            next_key+=1
    return new,parents

def relationships(index,rgb,parents):
    # Graph edges retain measured contact length and the contrast of the join.
    n=max(parents)+1
    blurred=cv2.GaussianBlur(rgb,(3,3),.7)
    values=blurred.max(2)
    stats={}
    for i,roi,m in local_components(index,n):
        color=blurred[roi][m]
        c=np.median(color[color.max(axis=1)>=np.percentile(color.max(axis=1),46)],axis=0)
        y,x=roi
        stats[i]=(int(m.sum()),c,tuple(map(int,[x.start,y.start,x.stop,y.stop])))
    pairs=defaultdict(list)
    for axis in (0,1):
        other=np.roll(index,1,axis=axis)
        join=(index!=other)&(index>0)&(other>0)
        if axis==0:join[0]=False
        else:join[:,0]=False
        sy,sx=np.nonzero(join)
        vals=np.minimum(values,np.roll(values,1,axis=axis))[sy,sx]
        for i,j,v in zip(index[sy,sx].tolist(),other[sy,sx].tolist(),vals.tolist()):
            if parents[i]['palette']==parents[j]['palette'] and parents[i]['id']!=parents[j]['id']:
                pairs[(min(i,j),max(i,j))].append(v)
    for (i,j),pixels in pairs.items():
        a,c,p=stats[i]
        b,d,q=stats[j]
        if a>b:
            a,b,c,d,p,q,i,j=b,a,d,c,q,p,j,i
        near=np.linalg.norm(c-d)
        ink=float(min(c.max(),d.max())-np.percentile(pixels,75))
        yield dict(a=i,b=j,small=a,large=b,contact=len(pixels),gap=round(near,1),ink=round(ink,1),
                   kind=parents[j]['category'],fraction=round(len(pixels)/np.sqrt(a),2))

def join_rule(rel):
    a,b=rel["small"],rel["large"]
    f,l,g,k=rel["fraction"],rel["contact"],rel["gap"],rel["ink"]
    kind=rel["kind"]
    if kind=="spike" and a<800 and f>=1.5 and g<30 and k<42:
        return "head detail"
    if kind=="green" and f>4 and g<28 and k<48:
        return "enclosed ring"
    if kind in ("green","aggregate","plasma") and f>1.65 and g<7 and k<47:
        return "continuous paint"
    if kind=="plasma" and 2200<b<3500 and 1050<a<1550 and g<16 and 13<=l<=31 and k<46:
        return "branch junction"
    if kind in ("core","strand","surface","magenta","shadow","green") and (
         a<450 and f>1.0 and g<18 and k<29 and a+b<2900):
        return "weak seam"
    return None


def bridges(index,rgb,parents):
    # Require two facing endpoints, matching paint and a different object in the gap.
    links=[]
    from scipy.spatial import cKDTree
    info={}
    for i,roi,m in local_components(index,len(parents)+1):
        if parents[i]['category'] not in ("strand","core","shadow","green"):continue
        y,x=roi
        yy,xx=np.nonzero(m)
        pts=np.column_stack((xx+x.start,yy+y.start)).astype(float)
        avg=pts.mean(0)
        info[i]=(avg,pts,cKDTree(pts),np.percentile(rgb[roi][m],66,axis=0))
    for i,(a,pts,tree,c) in info.items():
        for j,(b,other,_,d) in info.items():
            if i<=j or parents[i]['category']!=parents[j]['category'] or parents[i]['id']==parents[j]['id']:continue
            if np.max(abs(a-b))>75 or np.linalg.norm(c-d)>19:continue
            if len(pts)+len(other)>2450:continue
            dist,which=tree.query(other)
            v=dist.argmin()
            if not 3<=dist[v]<=16:continue
            start,end=pts[which[v]],other[v]
            xy=np.linspace(start,end,max(4,round(dist[v])+1)).round().astype(int)
            mid=index[xy[:,1],xy[:,0]]
            block=[l for l in mid if l and l not in (i,j) and parents[l]['palette']!=parents[i]['palette']]
            if len(block)<.4*len(xy):continue
            heading=(end-start)/dist[v]
            def alignment(p,cloud,vec):
                sub=cloud[np.linalg.norm(cloud-p,axis=1)<14]
                u=p-sub.mean(0)
                if len(sub)<16 or np.linalg.norm(u)<3:return 0
                return float(vec@u/np.linalg.norm(u))
            score=min(alignment(start,pts,heading),alignment(end,other,-heading))
            typ=parents[i]['category']
            if typ in ("shadow","green") and (dist[v]>8 or np.linalg.norm(c-d)>10):
                continue
            if score>.968 and dist[v]<=13:
                links.append((score,i,j))
    used=set()
    for score,i,j in sorted(links,reverse=True):
        if i in used or j in used:continue
        used.update([i,j])
        yield i,j,score


def resolve(rgb,index,items):
    """Return a disjoint ownership map and a reversible audit of split/merge decisions."""
    original=index.copy()
    index,parents=split_ink(rgb,index,items)
    ref=cv2.resize(rgb,index.shape[::-1],interpolation=cv2.INTER_AREA)
    # Measure seam contrast on the common working canvas.
    links=[]
    reps={i:i for i in parents}
    def head(i):
        while i!=reps[i]:i=reps[i]
        return i
    def combine(i,j,reason):
        a,b=head(i),head(j)
        if a==b:return
        left={parents[k]["id"] for k in parents if head(k)==a}
        if any(parents[k]["id"] in left for k in parents if head(k)==b):return
        reps[a]=b
        links.append(dict(first=int(i),second=int(j),reason=reason))
    for rel in sorted(relationships(index,ref,parents),key=lambda r:-r["fraction"]):
        reason=join_rule(rel)
        if reason:combine(rel['a'],rel['b'],reason)
    linked=set()
    for i,j,score in bridges(index,ref,parents):
        if head(i) not in linked and head(j) not in linked:
            combine(i,j,"occluded continuation")
            linked.update([head(i),head(j)])
    mapping=np.zeros(max(parents)+1,np.uint16)
    for k in parents:mapping[k]=head(k)
    current=mapping[index]
    rows=[]
    for key,roi,local in local_components(current,len(mapping)):
        y,x=roi
        row=parents[key].copy()
        parts=sorted(int(i) for i in np.unique(index[roi][local]))
        old=sorted({parents[i]['id'] for i in parts})
        if key!=row['id']:
            if row['category']=="spike":
                row.update(name=NAMES['surface'],category='surface',evidence="shape_candidate")
            if row['category']=="aggregate":
                row.update(name=NAMES['plasma'],category='plasma',evidence="visible_fragment")
        if len(old)>1 and row['category']=="plasma" and 3300<local.sum()<5300:
            if hull_info(local)[1]==3:
                row.update(name=NAMES["y_like"],category="y_like",evidence="shape_candidate")
        box=list(map(int,[x.start,y.start,x.stop,y.stop]))
        row.update(id=key,source_ids=old,fragments=parts,visible_pixels=int(local.sum()),box=box,
                   edge=bool(x.start==0 or y.start==0 or x.stop==index.shape[1] or y.stop==index.shape[0]))
        row["ppt_name"]=f'{key:04d}  {row["name"]}'+(" · Cropped" if row["edge"] else "")
        rows.append(row)
    rows.sort(key=lambda p: (p["category"] in ("spike","neutralizing"),p["id"]))
    assert np.array_equal(current>0,original>0)
    return current,rows,dict(initial=len(items),splits=len(parents)-len(items),joins=len(links),
        final=len(rows),links=links,new_owner_sources={str(k):p['id'] for k,p in parents.items() if k!=p['id']})
