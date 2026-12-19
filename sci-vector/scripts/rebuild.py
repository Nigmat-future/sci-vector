"""Local PNG/JPEG/TIFF -> object partition -> native PowerPoint -> Office proof."""
from hashlib import sha256
from pathlib import Path
import json
import re
from zipfile import ZipFile
import tempfile

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from labels import detect,recover
from segments import partition
from relief import build,DensityError


def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf-8")


def audit(path,expected):
    # The generated slide is large. Avoid constructing millions of Element objects.
    with ZipFile(path) as z:
        if any(key.startswith(("ppt/media/","ppt/embeddings/")) for key in z.namelist()):
            raise ValueError("Unexpected embedded media")
        if any(b'TargetMode="External"' in z.read(key) for key in z.namelist() if key.endswith(".rels")):
            raise ValueError("External content")
        data=z.read("ppt/slides/slide1.xml")
    ids=re.findall(br'<p:cNvPr id="([0-9]+)"',data)
    if not ids or len(ids)!=len(set(ids)) or re.search(br'<(?:p:pic|a:blip|p:oleObj|p:graphicFrame)\b',data):
        raise ValueError("Duplicate IDs or unexpected content in generated slide.")
    shapes=data.count(b'<p:sp>')
    if shapes!=expected:
        raise ValueError("Unexpected native shape count")
    return dict(native_shapes=shapes,groups=data.count(b'<p:grpSp>'),pictures=0,
                freeforms=data.count(b'<a:custGeom>'))


def keymap(image,index,items,path):
    sheet=np.array(image,dtype=np.float32)
    for obj in items:
        i=obj["id"]
        if not i:
            continue
        mask=index==i
        tint=cv2.cvtColor(np.uint8([[[(i*77)%180,208,235]]]),cv2.COLOR_HSV2RGB)[0,0]
        sheet[mask]=sheet[mask]*.42+tint*.58
        cv2.drawContours(sheet,cv2.findContours(mask.astype(np.uint8),cv2.RETR_EXTERNAL,
                         cv2.CHAIN_APPROX_SIMPLE)[0],-1,(255,255,255),1)
    result=Image.fromarray(sheet.astype(np.uint8))
    draw=ImageDraw.Draw(result)
    radius=max(9,round(max(image.size)/110))
    try:
        font=ImageFont.truetype("arialbd.ttf",round(radius*1.12))
    except OSError:
        font=ImageFont.load_default()
    used=[]
    for obj in items:
        if not obj["id"]:
            continue
        l,t,r,b=obj["box"]
        m=cv2.distanceTransform((index[t:b,l:r]==obj["id"]).astype(np.uint8),cv2.DIST_L2,3)
        for x,y in used:
            if l-radius*2<=x<r+radius*2 and t-radius*2<=y<b+radius*2:
                cv2.circle(m,(x-l,y-t),2*radius+1,0,-1)
        if not m.any():
            continue
        y,x=np.unravel_index(m.argmax(),m.shape)
        x=min(max(l+int(x),radius),image.width-radius)
        y=min(max(t+int(y),radius),image.height-radius)
        used.append((x,y))
        draw.ellipse((x-radius,y-radius,x+radius,y+radius),fill="#0b192b",outline="white")
        draw.text((x,y),str(obj["id"]),font=font,anchor="mm",fill="white")
    result.save(path)


def verify(folder,source,index):
    import win32com.client as win
    app=win.Dispatch("PowerPoint.Application")
    p=app.Presentations.Open(str(folder/"Redraw.pptx"),ReadOnly=True,WithWindow=False)
    w,h=source.size
    try:
        slide=p.Slides(1)
        top=slide.Shapes.Count
        slide.Export(str(folder/"PowerPoint.png"),"PNG",w,h)
    finally:
        p.Close()
    with Image.open(folder/"PowerPoint.png") as im:
        proof=im.convert("RGB")
    if proof.size!=source.size:
        raise ValueError("PowerPoint changed the preview dimensions")
    error=np.abs(np.asarray(source,dtype=np.int16)-np.asarray(proof))
    delta=error.max(axis=-1)
    thumb=min(880/w,960/h,1)
    tw,th=round(w*thumb),round(h*thumb)
    sheet=Image.new("RGB",(tw*2+42,th+60),"#eef1f5")
    pen=ImageDraw.Draw(sheet)
    try:
        font=ImageFont.truetype("arialbd.ttf",18)
    except OSError:
        font=ImageFont.load_default()
    for i,(tile,name) in enumerate(((source,"Source"),(proof,"PowerPoint"))):
        x=14+(tw+14)*i
        pen.text((x,12),name,font=font,fill="#142f48")
        sheet.paste(tile.resize((tw,th),Image.Resampling.LANCZOS),(x,45))
    sheet.save(folder/"comparison.png")
    Image.fromarray(np.uint8(np.minimum(255,delta*3))).save(folder/"error-x3.png")
    return dict(top_level_objects=top,canvas=[w,h],mean_abs_RGB=round(float(error.mean()),3),
                mean_abs_RGB_in_numbered_parts=round(float(error[index>0].mean()),3) if index.any() else None,
                percent_pixels_max_channel_error_gt24=round(float(100*(delta>24).mean()),3))


def append(folder,expected,source):
    """Scale the drawing's top-level transforms and preserve nested group coordinates."""
    import win32com.client as win
    app=win.GetActiveObject("PowerPoint.Application")
    deck=app.ActivePresentation
    if deck.FullName!=expected or deck.ReadOnly:
        raise RuntimeError("Target presentation changed or became read-only. The separate output is intact.")
    # Fit before native import so the destination theme cannot distort the aspect ratio.
    from lxml import etree as et
    from zipfile import ZIP_DEFLATED
    w,h=source
    sw,sh=[round(v*12700) for v in (deck.PageSetup.SlideWidth,deck.PageSetup.SlideHeight)]
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"scaled.pptx"
        with ZipFile(folder/"Redraw.pptx") as inp,ZipFile(path,"x",ZIP_DEFLATED) as out:
            for key in inp.namelist():
                data=inp.read(key)
                if key=="ppt/presentation.xml":
                    xml=et.fromstring(data)
                    size=xml.find("{*}sldSz")
                    size.attrib.update(dict(cx=str(sw),cy=str(sh),type="custom"))
                    data=et.tostring(xml,encoding="UTF-8",xml_declaration=True)
                if key=="ppt/slides/slide1.xml":
                    xml=et.fromstring(data,et.XMLParser(huge_tree=True))
                    xml.set("showMasterSp","0")
                    ratio=min(sw/w,sh/h)
                    scale=ratio*max(w,h)/round(13.3333*914400)
                    for part in xml.find(".//{*}spTree"):
                        if et.QName(part).localname not in ("sp","grpSp"):
                            continue
                        xf=part.find("./*/{*}xfrm")
                        for item in xf:
                            if et.QName(item).localname=="off":
                                for dim,d in (("x",(sw-w*ratio)/2),("y",(sh-h*ratio)/2)):
                                    item.set(dim,str(round(float(item.get(dim))*scale+d)))
                            if et.QName(item).localname=="ext":
                                for dim in ("cx","cy"):
                                    item.set(dim,str(max(1,round(float(item.get(dim))*scale))))
                        if et.QName(part).localname=="sp":
                            for font in part.iterfind(".//{*}rPr"):
                                if font.get("sz"):
                                    font.set("sz",str(max(100,round(float(font.get("sz"))*scale))))
                    data=et.tostring(xml,encoding="UTF-8",xml_declaration=True)
                out.writestr(key,data)
        if app.ActivePresentation.FullName!=expected or deck.ReadOnly:
            raise RuntimeError("PowerPoint changed documents. No slide was added.")
        last=deck.Slides.Count
        if deck.Slides.InsertFromFile(str(path),last,1,1)!=1:
            raise RuntimeError("Could not append to the document")
    deck.Windows(1).View.GotoSlide(last+1)
    return last+1


def separate(src,folder,layout_path=None,mode="auto",detail=False,ocr=True,min_score=.85,
             verify_ppt=False,backfill=True,limit=None,credit=None):
    with Image.open(src) as raw:
        if getattr(raw,"n_frames",1)!=1 or raw.width*raw.height>50000000:
            raise ValueError("Choose one frame or panel smaller than 50 MP.")
        original=ImageOps.exif_transpose(raw).convert("RGBA")
    size=original.size
    layout=json.loads(layout_path.read_text(encoding="utf-8-sig")) if layout_path else {}
    if not isinstance(layout,dict):
        raise ValueError("Layout must be a JSON object.")
    if limit is None and layout.get("canvas"):
        limit=max(128,max(layout["canvas"]))
    limit=limit or (2100 if detail else 1650)
    if not 128<=limit<=2600 or not 0<=min_score<=1:
        raise ValueError("Use --limit 128 to 2600 and --min-score 0 to 1.")
    if min(size)<8 or max(size)>13.3*min(size):
        raise ValueError("Extreme aspect ratio or tiny image. Choose a single panel.")
    original.thumbnail((limit,limit),Image.Resampling.LANCZOS)
    w,h=original.size
    rgba=np.array(original)
    source=Image.new("RGB",(w,h),"white")
    source.paste(original,mask=original.getchannel("A"))
    allowed={"canvas","source_sha256","index","objects","parts","labels","merge","credit"}
    if not isinstance(layout,dict) or set(layout)-allowed:
        raise ValueError("Unknown layout fields. See references/rebuild.md.")
    checksum=sha256(src.read_bytes()).hexdigest()
    if layout.get("canvas",[w,h])!=[w,h] or layout.get("source_sha256",checksum)!=checksum:
        raise ValueError("Layout belongs to a different image or working resolution.")
    credit=credit or layout.get("credit")
    if "labels" in layout:
        labels,skipped=layout["labels"],[]
    elif ocr:
        labels,skipped=detect(rgba,min_score)
    else:
        labels,skipped=[],[]
    clean,texts,rejected=recover(rgba,labels,"labels" in layout)
    skipped+=rejected
    visible=clean[:,:,3]>=16
    if not visible.any() and not texts:
        raise ValueError("No visible content.")
    alpha=clean[:,:,3:4].astype(np.float32)/255
    rgb=np.uint8(np.round(clean[:,:,:3]*alpha+255*(1-alpha)))
    index,objects,warnings=partition(rgb,visible,layout,layout_path.parent if layout_path else folder,mode,detail)
    if size!=(w,h):
        warnings.append("Input downsampled. All coordinates and proof metrics use the working canvas.")
    if (rgba[:,:,3]!=255).any():
        warnings.append("Transparent pixels are omitted. Partial alpha is composited on white.")
    if skipped:
        warnings.append("Check rejected OCR candidates. Unrecovered lettering remains geometry.")
    warnings.append("Verify masks, text and fine detail. Repeated tones within a part can share one path.")
    if backfill and visible.all():
        warnings.append("Backing under moved objects is inferred from visible colours. It is not measured content.")
    if len(objects)<=1:
        warnings.append("No independent foreground found. Supply named parts before claiming separation.")
    if not verify_ppt:
        warnings.append("No PowerPoint render verified.")
    Image.fromarray(index).save(folder/"index.png")
    # Keep the original for OCR, masks and proof. Suppress scan grain only when
    # drawing very dense illustrations, so texture does not swamp the geometry.
    for attempt in range(3):
        if attempt==0:
            render=rgb
        elif attempt==1:
            render=cv2.bilateralFilter(rgb,7,39,2.2)
        else:
            render=cv2.GaussianBlur(rgb,(5,5),1.05)
        try:
            records,shapes,vertices=build(render,visible,index,objects,texts,folder/"Redraw.pptx",
                                         detail and attempt!=2,backfill,credit)
            break
        except DensityError:
            if attempt==2:
                raise
    if attempt:
        warnings.append("Very dense input. Applied "+("edge-preserving smoothing." if attempt==1 else
                        "smoothing and balanced contours.")+" Inspect fine strokes.")
    keymap(source,index,records,folder/"parts.png")
    config=dict(canvas=[w,h],source_sha256=checksum,index="index.png",objects=[
        dict(id=k,**{kw:v[kw] for kw in ("name","method")}) for k,v in objects.items()],
        labels=[{k:v for k,v in t.items() if k not in ("x","y","font","confidence")} for t in texts],
        parts=[],merge=[],credit=credit)
    dump(folder/"layout.json",config)
    report=dict(source=src.name,source_sha256=checksum,original_size=list(size),canvas=[w,h],
                quality="detail" if detail and attempt!=2 else "balanced",mode=mode,credit=credit,vertices=vertices,
                texture_filter=["none","bilateral","gaussian"][attempt],
                objects=records,live_text=len(texts),labels=texts,rejected=skipped,warnings=warnings,
                **audit(folder/"Redraw.pptx",shapes+len(texts)))
    dump(folder/"report.json",report)
    if verify_ppt:
        report["metrics"]=verify(folder,source,index)
        dump(folder/"report.json",report)
    return report


def run(out,src=None,*,active=False,live=False,expected=None,**options):
    folder=Path(out).resolve()
    if live and active:
        raise ValueError("Choose --live or --active")
    selection=src is None
    if selection:
        from live import selected_picture,capture
        deck,picture=selected_picture()
        if expected and expected!=deck.FullName:
            raise RuntimeError("PowerPoint changed presentations.")
        active=not live
        expected=deck.FullName
    if active:
        import win32com.client as win
        deck=win.GetActiveObject("PowerPoint.Application").ActivePresentation
        if deck.ReadOnly or (expected and deck.FullName!=expected):
            raise RuntimeError("PowerPoint target changed or is read-only.")
        expected=deck.FullName
    folder.mkdir(parents=True,exist_ok=False)
    if selection:
        src=folder/"selection.png"
        capture(deck,picture,src)
    report=separate(Path(src),folder,**options)
    if active:
        report["appended_slide"]=append(folder,expected,report["canvas"])
        dump(folder/"report.json",report)
    elif live:
        import win32com.client as win
        win.Dispatch("PowerPoint.Application").Presentations.Open(str(folder/"Redraw.pptx"))
    return dict(output=str(folder),parts=sum(bool(i["id"]) for i in report["objects"]),
                **{k:report[k] for k in ("native_shapes","live_text","pictures","metrics","appended_slide","warnings") if k in report})
