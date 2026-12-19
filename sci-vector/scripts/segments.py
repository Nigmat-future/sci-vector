"""Object proposals and an editable indexed partition, independent of PowerPoint."""
from pathlib import Path
from hashlib import sha256
import os
import cv2
import numpy as np
from fetch_models import FILES, HOME


def model_dir():
    return Path(os.environ.get("SCIVECTOR_MODEL", HOME))


def available():
    return all((model_dir()/key).is_file() for key in FILES)


class Segmenter:
    def __init__(self, rgb):
        import onnxruntime as ort
        options=ort.SessionOptions()
        options.intra_op_num_threads=4
        options.inter_op_num_threads=1
        def load(name):
            p=model_dir()/name
            if not p.is_file() or sha256(p.read_bytes()).hexdigest()!=FILES[name]:
                raise ValueError(f"Missing or mismatched {p.name}. Run scripts/fetch_models.py.")
            return ort.InferenceSession(str(p),options,providers=["CPUExecutionProvider"])
        h,w=rgb.shape[:2]
        self.size=(w,h)
        self.scale=1024/max(w,h)
        self.rw,self.rh=round(w*self.scale),round(h*self.scale)
        pixels=np.zeros((1,1024,1024,3),np.float32)
        image=cv2.resize(rgb,(self.rw,self.rh),interpolation=cv2.INTER_LINEAR)
        pixels[0,:self.rh,:self.rw]=(image.astype(np.float32)-[123.675,116.28,103.53])/[58.395,57.12,57.375]
        encoder=load("vision_encoder.onnx")
        self.features=dict(zip([i.name for i in encoder.get_outputs()],
                               encoder.run(None,{"pixel_values":pixels.transpose(0,3,1,2)})))
        self.decoder=load("prompt_encoder_mask_decoder.onnx")

    def predict(self, queries):
        # points are x,y,label. -1 pads a query and 0 marks a negative point.
        xy=np.array(queries,dtype=np.float32)[None]
        scores,masks=self.decoder.run(["iou_scores","pred_masks"],
              dict(self.features,input_points=xy[:,:,:,:2]*self.scale,input_labels=xy[:,:,:,2].astype("int64")))
        for points,conf,candidates in zip(queries,scores[0],masks[0]):
            for score,logits in zip(conf,candidates):
                grid=logits[:round(self.rh/4),:round(self.rw/4)]
                stability=np.sum(grid>0.9)/max(1,np.sum(grid>-.9))
                yield float(score),float(stability),grid,points

    def expand(self,grid):
        return cv2.resize(grid,self.size,interpolation=cv2.INTER_LINEAR)>0

    def automatic(self,detail=False):
        w,h=self.size
        n=13 if detail else 10
        nx,ny=max(4,round(n*w/max(w,h))),max(4,round(n*h/max(w,h)))
        prompts=[[(round((x+.5)*w/nx),round((y+.5)*h/ny),1),(0,0,-1)]
                  for y in range(ny) for x in range(nx)]
        pool=[]
        for k in range(0,len(prompts),8):
            for score,stable,grid,points in self.predict(prompts[k:k+8]):
                if score<.67 or stable<.72:
                    continue
                binary=(grid>0)
                area=binary.mean()
                if not .00035<area<.73:
                    continue
                x,y,_=points[0]
                if not binary[min(len(grid)-1,int(y*self.scale/4)),min(grid.shape[1]-1,int(x*self.scale/4))]:
                    continue
                if sum(np.mean(edge)>.38 for edge in [binary[:3],binary[-3:],binary[:,:3],binary[:,-3:]])>=3:
                    continue
                if area>.35 and sum(float(c.mean())>.45 for c in
                                     (binary[:8,:8],binary[:8,-8:],binary[-8:,:8],binary[-8:,-8:]))>=2:
                    continue
                pool.append((score+.45*stable,grid.copy(),score,stable))
        keep=[]
        for _,grid,score,stable in sorted(pool,key=lambda a:-a[0]):
            mask=grid>0
            for other,*_ in keep:
                old=other>0
                common=np.count_nonzero(mask&old)
                a,b=mask.sum(),old.sum()
                if common>.64*max(a,b) or .35*min(a,b)<common<.87*min(a,b):
                    break
            else:
                keep.append((grid,score,stable))
                if len(keep)>=70:
                    break
        return ((self.expand(g),dict(method="SlimSAM",score=round(s,3),stability=round(t,3)))
                for g,s,t in keep)

    def guided(self,points):
        positives=[(x,y) for x,y,v in points if v==1]
        if not positives or any(v not in (0,1) or not (0<=x<self.size[0] and 0<=y<self.size[1])
                                for x,y,v in points):
            raise ValueError("Use in-canvas [x,y,1] points and optional [x,y,0] exclusions.")
        candidates=[]
        for s,t,g,_ in self.predict([points+[[0,0,-1]]]):
            m=self.expand(g)
            hits=sum(m[int(y),int(x)]==v for x,y,v in points)
            candidates.append((hits,s+.4*t,m))
        hits,_,mask=max(candidates,key=lambda a:a[:2])
        if hits!=len(points):
            raise ValueError("Segmentation did not satisfy all points. Add a polygon or change the points.")
        return mask


def components(rgb,visible):
    h,w=rgb.shape[:2]
    edge=np.concatenate([rgb[0],rgb[-1],rgb[:,0],rgb[:,-1]])
    bg=np.median(edge,axis=0)
    # PowerPoint exports may add a one-pixel transparent frame to an opaque diagram.
    alpha_foreground=visible.mean()<.95 and not np.mean(np.concatenate(
        [visible[0],visible[-1],visible[:,0],visible[:,-1]]))>.2
    flat=(np.max(abs(edge-bg),axis=1)<9).mean()>.82 or alpha_foreground
    if not flat:
        return None,None,[]
    ink=(np.max(abs(rgb.astype(np.int16)-bg.astype(np.int16)),axis=2)>14)&visible
    if alpha_foreground:
        ink=visible
    n,idx,stats,_=cv2.connectedComponentsWithStats(ink.astype('uint8'))
    items=[]
    for i in (1+np.argsort(-stats[1:,4]))[:180]:
        x,y,dx,dy,a=stats[i]
        if a<max(16,w*h//65000) or min(dx,dy)<2 or a>w*h*.85:
            continue
        items.append((int(a),int(i),dict(method="component")))
    return ink,idx,items


def bounds(mask):
    x,y,w,h=cv2.boundingRect(mask.view('uint8'))
    return [x,y,x+w,y+h]


def region(spec, rgb, sam):
    h,w=rgb.shape[:2]
    def coordinate(v,maximum):
        if not 0<=v<=maximum:
            raise ValueError(f"Coordinate out of bounds in {spec}")
        return round(v)
    def point(xy):
        return (coordinate(xy[0],w),coordinate(xy[1],h))
    raw=np.zeros((h,w),np.uint8)
    if "points" in spec:
        raw[:]=sam().guided(spec["points"])
    elif "polygon" in spec:
        if len(spec["polygon"])<3:
            raise ValueError("A polygon needs at least 3 vertices.")
        cv2.fillPoly(raw,[np.array([point(p) for p in spec["polygon"]],np.int32)],1)
    elif "ellipse" in spec:
        x,y,r,b=spec["ellipse"]
        point((x,y)); point((r,b))
        cv2.ellipse(raw,((x+r)//2,(y+b)//2),((r-x)//2,(b-y)//2),0,0,360,1,-1)
    elif "stroke" in spec:
        cv2.polylines(raw,[np.array([point(p) for p in spec["stroke"]],np.int32)],False,1,
                      max(1,round(spec.get("width",3))))
    elif "box" in spec or "hsv" in spec or "color" in spec:
        raw[:]=1
    else:
        raise ValueError("Each part needs points, polygon, ellipse, stroke or box.")
    if "box" in spec:
        x,y,r,b=spec["box"]
        point((x,y)); point((r,b))
        raw[:y]=0; raw[b:]=0; raw[:,:x]=0; raw[:,r:]=0
    if "color" in spec:
        key=bytes.fromhex(spec["color"].lstrip("#"))
        if len(key)!=3:
            raise ValueError("color must be #RRGGBB")
        t=np.array(list(key),np.int16)
        raw[np.max(abs(rgb.astype(np.int16)-t),axis=2)>spec.get("tolerance",32)]=0
    if "hsv" in spec:
        hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
        accepted=np.zeros_like(raw)
        for lo,hi in spec["hsv"]:
            accepted|=cv2.inRange(hsv,tuple(lo),tuple(hi))
        raw &= accepted
    for key,op in (("open",cv2.MORPH_OPEN),("close",cv2.MORPH_CLOSE),("grow",cv2.MORPH_DILATE)):
        if key in spec:
            radius=int(spec[key])
            if not 0<radius<=64:
                raise ValueError(f"Invalid {key} radius")
            kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,)*2)
            raw=cv2.morphologyEx(raw,op,kernel)
    return raw>0


def partition(rgb,visible,layout,root,mode,detail):
    h,w=visible.shape
    labels=np.zeros((h,w),np.uint16)
    objects={0:dict(name="Background",method="base")}
    engine=None
    def sam():
        nonlocal engine
        if engine is None:
            engine=Segmenter(rgb)
        return engine
    notes=[]
    if layout.get("index"):
        # Only round-trip a local sidecar; never follow arbitrary paths from a layout.
        if layout["index"]!="index.png":
            raise ValueError("Expected index.png beside layout.json")
        from PIL import Image
        with Image.open(root/"index.png") as im:
            if im.size!=(w,h) or im.mode not in ("I;16","I","L"):
                raise ValueError("Index must be a matching integer mask.")
            labels=np.array(im,dtype=np.uint16)
        for item in layout["objects"]:
            k=int(item["id"])
            if not 0<=k<=65534:
                raise ValueError("Invalid part ID")
            objects[k]=dict(name=item["name"],method=item.get("method","index"))
        if not set(map(int,np.unique(labels))).issubset(objects):
            raise ValueError("Unlabelled index values")
    elif mode!="manual":
        ink,cc,parts=components(rgb,visible)
        components_by_area={i:area for area,i,_ in parts}
        if mode=="sam" or (mode=="auto" and available()):
            for mask,info in sam().automatic(detail):
                mask &= visible
                if ink is not None:
                    mask &= ink
                    if mask.sum()<24:
                        continue
                    # Connected components have exact edges on uniform backgrounds.
                    area=int(mask.sum())
                    shared=np.bincount(cc[mask])
                    match=int(shared.argmax())
                    if match in components_by_area and shared[match]>.70*max(area,components_by_area[match]):
                        continue
                parts.append((int(mask.sum()),np.packbits(mask),info))
        elif mode=="auto":
            notes.append("SlimSAM unavailable. Only connected components were used.")
        # Smaller foreground objects own the overlap, independently of layer order.
        for i,(_,data,info) in enumerate(sorted(parts,key=lambda t:-t[0]),1):
            m=cc==data if isinstance(data,int) else np.unpackbits(data,count=w*h).reshape(h,w).view(bool)
            labels[m]=i
            objects[i]=dict(name=f"Part {i:02d}",**info)
    for spec in layout.get("parts",[]):
        mask=region(spec,rgb,sam)&visible
        if not mask.any():
            raise ValueError(f"Empty mask for {spec['name']}")
        if spec.get("seeds"):
            # Split touching same-colour instances by nearest reviewed centre.
            seed=np.ones((h,w),np.uint8)
            for x,y in spec["seeds"]:
                if not 0<=x<w or not 0<=y<h:
                    raise ValueError("Seed outside the working canvas")
                seed[y,x]=0
            _,zones=cv2.distanceTransformWithLabels(seed,cv2.DIST_L2,5,labelType=cv2.DIST_LABEL_PIXEL)
            regions=((f'{spec["name"]} {j:02d}',mask&(zones==zones[y,x]))
                     for j,(x,y) in enumerate(spec["seeds"],1))
        elif spec.get("instances"):
            n,cc,stats,centers=cv2.connectedComponentsWithStats(mask.astype("uint8"))
            parts=[i for i in range(1,n) if stats[i,4]>=int(spec.get("min_area",32))]
            if not parts or len(parts)>500:
                raise ValueError("Change min_area to obtain 1 to 500 instances.")
            regions=((f'{spec["name"]} {j:02d}',cc==v) for j,v in enumerate(parts,1))
        else:
            regions=[(spec["name"],mask)]
        for name,component in regions:
            if not component.any():
                raise ValueError(f"No visible pixels at seed {name}")
            i=max(objects)+1
            if i>65534:
                raise ValueError("Too many parts")
            labels[component]=i
            objects[i]=dict(name=name,method="guided")
    for item in layout.get("merge",[]):
        ids=item["ids"]
        if not ids or not set(ids).issubset(objects):
            raise ValueError("Unknown part ID in merge")
        labels[np.isin(labels,ids)]=ids[0]
        objects[ids[0]]=dict(name=item["name"],method="merge")
    labels[~visible]=0
    # Remove tiny residuals left by nested automatic proposals.
    count=np.bincount(labels.ravel())
    for k in list(objects):
        if not isinstance(objects[k]["name"],str) or any(ord(c)<32 for c in objects[k]["name"]):
            raise ValueError("Use a single line of text for each part name.")
        n=int(count[k]) if k<len(count) else 0
        if k and (not n or (objects[k]['method']=="SlimSAM" and n<max(24,h*w*.00015))):
            if n:
                labels[labels==k]=0
            del objects[k]
    return labels,objects,notes
