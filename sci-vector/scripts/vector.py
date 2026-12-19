"""Local tracing and serialization. Keep drawing order even where annotation boxes overlap."""
from itertools import groupby
import re
import xml.etree.ElementTree as ET

import cv2
import numpy as np
import vtracer
from fontTools.pens.boundsPen import BoundsPen
from fontTools.svgLib.path import parse_path

from labels import box, hexcolor

PROFILES = {
    "balanced": dict(filter_speckle=2, color_precision=7, layer_difference=14, simplify=.55),
    "detail": dict(filter_speckle=1, color_precision=8, layer_difference=6, simplify=.28),
    "flat": dict(filter_speckle=3, color_precision=6, layer_difference=24, simplify=.85),
}


def fit_gradients(image):
    """Collapse smooth regions with a strong one-dimensional linear RGB trend."""
    rgb = np.ascontiguousarray(image[:, :, :3])
    span = cv2.morphologyEx(rgb, cv2.MORPH_GRADIENT, np.ones((3,3),np.uint8))
    smooth = (span.max(axis=2) <= 10) & (image[:, :, 3] == 255)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(smooth.astype("uint8"))
    out = image.copy()
    gradients = []
    for k in np.argsort(-stats[:, 4]):
        x, y, w, h, area = map(int, stats[k])
        if area < 1200 or len(gradients) >= 40:
            break
        if k == 0 or min(w, h) < 15:
            continue
        # Limit the sample count even on large white backgrounds.
        stride = max(1, int((area / 5000)**.5))
        sy, sx = np.where(labels[y:y+h:stride, x:x+w:stride] == k)
        sx, sy = x + sx*stride, y + sy*stride
        if len(sx) < 60:
            continue
        colors = rgb[sy, sx].astype(float)
        if np.ptp(colors, axis=0).max() < 24:
            continue
        xy = np.column_stack((sx + .5, sy + .5))
        a = np.column_stack((xy, np.ones(len(xy))))
        coeff = np.linalg.lstsq(a, colors, rcond=None)[0]
        u, s, _ = np.linalg.svd(coeff[:2], full_matrices=False)
        if s[0] < .015 or s[1] > s[0]*.05:
            continue
        direction = u[:, 0]
        points = xy @ direction
        lo, hi = points.min(), points.max()
        if hi-lo < 10:
            continue
        design = np.column_stack((points, np.ones(len(points))))
        fit = np.linalg.lstsq(design, colors, rcond=None)[0]
        if abs(design @ fit - colors).max() > 5 or np.linalg.norm(fit[0])*(hi-lo) < 24:
            continue
        p0 = xy.mean(axis=0) + (lo - points.mean()) * direction
        p1 = p0 + (hi-lo) * direction
        x0,y0 = max(0,x-1),max(0,y-1)
        section = np.s_[y0:y+h+1,x0:x+w+1]
        inside = labels[section] == k
        edge = (cv2.dilate(inside.astype("uint8"), np.ones((3,3),np.uint8)) > 0) & ~inside
        ey, ex = np.nonzero(edge)
        proj = np.column_stack((ex+x0+.5, ey+y0+.5)) @ direction
        predicted = proj[:,None]*fit[0] + fit[1]
        inside[ey,ex] = (abs(rgb[section][ey,ex] - predicted).max(axis=1) <= 5) & (image[section][ey,ex,3] == 255)
        # Use the mean as the fallback color if a tiny region gets merged by clustering.
        mid = np.uint8(np.rint(colors.mean(axis=0)))
        out[section][inside, :3] = mid
        start, end = np.uint8(np.clip(np.rint(np.array([[lo,1],[hi,1]]) @ fit), 0,255))
        gradients.append(dict(bounds=(x,y,x+w,y+h), color=mid, p0=p0, p1=p1,
                              start=hexcolor(start), end=hexcolor(end)))
    return out, gradients


def _shape(d, bounds):
    """Recognize uncomplicated axis-aligned rectangles and ovals conservatively."""
    x,y,r,b = bounds
    w,h = r-x,b-y
    if d.count("M") != 1 or min(w,h) < 4:
        return "path", dict(d=d)
    # Sample curves rather than relying on control points as extrema.
    from fontTools.pens.recordingPen import RecordingPen
    pen = RecordingPen()
    parse_path(d, pen)
    if len(pen.value) > 36:
        return "path", dict(d=d)
    pts = []
    for op, args in pen.value:
        if op == "moveTo":
            pts.append(args[0])
        elif op == "lineTo":
            a,c = pts[-1],args[0]
            pts.extend([((a[0]+c[0])/2,(a[1]+c[1])/2),c])
        elif op == "curveTo":
            a = pts[-1]
            for t in (.25,.5,.75,1):
                u = 1-t
                pts.append(tuple(u**3*a[j]+3*u*u*t*args[0][j]+3*u*t*t*args[1][j]+t**3*args[2][j] for j in [0,1]))
    if not pts:
        return "path",dict(d=d)
    px, py = np.array(pts).T
    if np.minimum.reduce((abs(px-x),abs(px-r),abs(py-y),abs(py-b))).max() < .18 and all(
            np.hypot(px-i,py-j).min() < .4 for i in (x,r) for j in (y,b)):
        return "rect", dict(x=x, y=y, width=w, height=h)
    cx, cy = (x+r)/2,(y+b)/2
    if len(pts) >= 12 and (abs(np.hypot((px-cx)*2/w, (py-cy)*2/h)-1)*max(w,h)/2).max() < .68:
        return "ellipse", dict(cx=cx,cy=cy,rx=w/2,ry=h/2)
    return "path",dict(d=d)


def isolated_lines(image):
    """Protect thin, solid separators surrounded by the same background on four sides."""
    out = image.copy()
    lines = []
    for transpose in (False, True):
        a = out.transpose(1,0,2) if transpose else out
        mask = np.any(a[1:] != a[:-1], axis=2)
        changes = np.diff(mask.astype("int8"), axis=1, prepend=np.int8(0), append=np.int8(0))
        rows, starts = np.nonzero(changes==1)
        ends = np.nonzero(changes==-1)[1]
        for k in np.flatnonzero(ends-starts>=32):
            y, x, r = int(rows[k]+1),int(starts[k]),int(ends[k])
            if x<1 or r>=a.shape[1]:
                continue
            bg = a[y-1,x].copy()
            color = a[y,x].copy()
            if color[3]!=255 or not np.all(a[y-1,x:r]==bg):
                continue
            for b in range(y+1,min(y+4,a.shape[0])):
                if not np.all(a[b-1,x:r]==color):
                    break
                if np.all(a[b,x:r]==bg) and np.all(a[y:b,[x-1,r]]==bg):
                    l,t,u,v = (y,x,b,r) if transpose else (x,y,r,b)
                    lines.append(ET.Element("path",fill=hexcolor(color),d=f"M{l},{t}H{u}V{v}H{l}Z"))
                    a[y:b,x:r] = bg
                    break
    return out, lines


def spatial_groups(paths, w, h):
    """Group touching bounding boxes, ignoring the canvas and long separators."""
    if len(paths)>1500:
        return []
    clusters=[]
    for p in paths:
        x,y,r,b=p["bounds"]
        if (r-x)*(b-y)>.78*w*h or min(r-x,b-y)<1.5:
            continue
        hits=[]
        for item in clusters:
            i,j,m,k=item[0]
            if x<=m+1 and y<=k+1 and r>=i-1 and b>=j-1:
                hits.append(item)
        members=[p]
        for item in hits:
            i,j,m,k=item[0]
            x,y,r,b=min(x,i),min(y,j),max(r,m),max(b,k)
            members.extend(item[1])
        clusters=[c for c in clusters if all(c is not hit for hit in hits)]
        clusters.append(((x,y,r,b),members))
    groups=[]
    for bounds,batch in sorted(clusters,key=lambda v:v[0]):
        if len(batch)<2:
            continue
        name="Object_%02d"%(len(groups)+1)
        groups.append((name,bounds))
        for obj in batch:
            obj["group"]=name
    return groups


def trace(image, profile, regions, gradient_mode):
    h,w = image.shape[:2]
    zones = []
    for entry in regions:
        name = entry["name"]
        if not isinstance(name, str) or not name.strip() or re.search(r"[\x00-\x1f]", name):
            raise ValueError("A region needs a printable name.")
        zones.append((name, box(entry["box"], w,h)))
    protected,lines = isolated_lines(image)
    source, fits = fit_gradients(protected) if gradient_mode else (protected, [])
    cfg = vtracer.Config(optimize=0, path_precision=2, **PROFILES[profile])
    xml = cfg.convert_pixels(source.tobytes(), w,h)
    paths = []
    for el in [*ET.fromstring(xml), *lines]:
        if el.tag.split("}")[-1] != "path" or "transform" in el.attrib:
            raise ValueError("VTracer produced unsupported geometry")
        d, fill = el.attrib["d"], el.attrib["fill"]
        pen = BoundsPen(None)
        parse_path(d, pen)
        if not pen.bounds:
            continue
        bounds = tuple(map(float,pen.bounds))
        x,y,r,b = bounds
        group = next((n for n,(i,j,m,k) in zones if x>=i-1 and y>=j-1 and r<=m+1 and b<=k+1), "Artwork")
        grad = None
        for f in fits:
            if max(abs(v-u) for v,u in zip(bounds, f["bounds"])) > max(3, .06*min(r-x,b-y)):
                continue
            color = np.array(list(bytes.fromhex(fill[1:])),int)
            if np.max(abs(color - f["color"])) <= 5:
                grad = f
                break
        kind, attrs = _shape(d, bounds)
        paths.append(dict(kind=kind, attrs=attrs, d=d, fill=fill,
                          bounds=bounds, group=group, gradient=grad))
    if not zones:
        zones=spatial_groups(paths,w,h)
    # Collect separated pieces of a named region only across non-overlapping layers.
    # A crossing connector or overlapping panel must stay in its original paint order.
    for name, (i,j,m,k) in zones:
        indexes = [t for t,p in enumerate(paths) if p["group"]==name]
        if len(indexes)<2:
            continue
        start,end = indexes[0],indexes[-1]+1
        part = paths[start:end]
        others = [p for p in part if p["group"]!=name]
        if all(r<i-1 or b<j-1 or x>m+1 or y>k+1 for x,y,r,b in (p["bounds"] for p in others)):
            paths[start:end] = [p for p in part if p["group"]==name] + others
    return paths, len(fits)


def fmt(n):
    return str(round(float(n),3))


def groups(paths):
    for name, batch in groupby(paths,key=lambda p:p["group"]):
        yield name,list(batch)


def make_svg(w,h,paths,texts):
    root = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", version="1.1",
                      width=str(w), height=str(h), viewBox=f"0 0 {w} {h}")
    defs = ET.SubElement(root, "defs")
    idx = 0
    for number,(name,batch) in enumerate(groups(paths),1):
        group = ET.SubElement(root,"g",id="layer_%03d_"%number + re.sub(r"[^\w.-]", "_",name))
        ET.SubElement(group,"title").text=name
        for obj in batch:
            idx += 1
            fill = obj["fill"]
            grad = obj["gradient"]
            if grad is not None:
                key = f"gradient_{idx}"
                a,b = grad["p0"],grad["p1"]
                g = ET.SubElement(defs,"linearGradient", id=key,gradientUnits="userSpaceOnUse",
                                  x1=fmt(a[0]),y1=fmt(a[1]),x2=fmt(b[0]),y2=fmt(b[1]))
                for offset, color in [("0",grad["start"]),("1",grad["end"])]:
                    ET.SubElement(g,"stop",{"offset":offset, "stop-color":color})
                fill = "url(#"+key+")"
            data = {k:(v if k=="d" else fmt(v)) for k,v in obj["attrs"].items()}
            ET.SubElement(group,obj["kind"],data,id=f"shape_{idx}",fill=fill)
    if texts:
        labels = ET.SubElement(root,"g",id="Labels")
        for i,t in enumerate(texts,1):
            attrs = {"font-family":t["font"],"font-size":fmt(t["size"]),
                     "font-weight":"bold" if t["bold"] else "normal",
                     "x":fmt(t["x"]), "y":fmt(t["y"]), "fill":t["fill"],"id":f"label_{i}"}
            ET.SubElement(labels,"text",attrs).text=t["text"]
    ET.indent(root)
    return ET.tostring(root,encoding="unicode")
