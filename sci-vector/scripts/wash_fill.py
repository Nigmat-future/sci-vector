"""Optional high resolution pigment fills on editable, irregular PowerPoint freeforms."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.sax.saxutils import quoteattr
from zipfile import ZipFile,ZIP_DEFLATED
import json
import cv2
import numpy as np
from PIL import Image
from relief import Drawing,polygons
from molecule_ppt import backing,original,validate_guide
from rebuild import dump,verify


def paint(folder,guide,proof=False):
    folder=Path(folder).resolve()
    dest=folder/"Watercolor"
    data=json.loads((folder/"report.json").read_text(encoding="utf8"))
    source=original(folder/"Source.png")
    img=original(guide)
    validate_guide(source,img)
    w,h=source.size
    index=np.array(Image.open(folder/"index.png"),np.uint16)
    if index.shape!=(h,w) or set(np.unique(index))-{0}!={p["id"] for p in data["objects"]}:
        raise ValueError("Wrong ownership index.")
    scale=max(1,min(4,round(img.width/w)))
    high=np.asarray(img.resize((w*scale,h*scale),Image.Resampling.LANCZOS))
    dest.mkdir(exist_ok=False)
    art=Drawing(w,h,[])
    # Only interstices are used to interpolate the backing, which is native.
    canvas=backing(np.array(source),index==0)
    base=art.object("0000  Background · Estimated backing",(0,0,w,h),canvas,np.ones((h,w),bool),
                    True,ink=True,tone_limit=53)
    relations=[]
    with TemporaryDirectory() as t, ZipFile(dest/"Redraw.pptx","x",ZIP_DEFLATED,compresslevel=4) as out:
        for p in data["objects"]:
            k=p["id"]
            x,y,r,b=p["box"]
            mask=np.uint8(index[y:b,x:r]==k)
            parts=[loop for unit in polygons(mask,True,True,True) for loop in unit]
            if not parts:
                raise ValueError(f"Empty silhouette {k}")
            name=f'pigment{k}.png'
            rid=f"rIdPigment{k}"
            # Isolate each texture in its own close-fitting crop. Clear all RGB
            # values outside the owner so changing a fill cannot reveal neighbours.
            crop=high[y*scale:b*scale,x*scale:r*scale]
            alpha=cv2.resize(mask,(crop.shape[1],crop.shape[0]),interpolation=cv2.INTER_NEAREST)
            tile=np.dstack((crop*alpha[:,:,None],alpha*255))
            buf=BytesIO()
            Image.fromarray(tile).save(buf,"PNG",compress_level=3)
            out.writestr("ppt/media/"+name,buf.getvalue())
            relations.append(f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/{name}"/>')
            shape=art.freeform(parts,x,y,"ABCDEF")
            shape=shape.replace('name="Color layer ABCDEF"',"name="+quoteattr(p['ppt_name']))
            shape=shape.replace('<a:solidFill><a:srgbClr val="ABCDEF"/></a:solidFill>',
                        f'<a:blipFill rotWithShape="1"><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></a:blipFill>')
            art.xml.append(shape)
            p.update(shapes=1,subcontours=0)
        temp=Path(t)/"shell.pptx"
        note=data["credit"]+"\nEach foreground object is a PowerPoint freeform with a local texture fill."
        art.save(temp,note)
        with ZipFile(temp) as z:
            for key in z.namelist():
                raw=z.read(key)
                if key=="ppt/slides/_rels/slide1.xml.rels":
                    raw=raw.replace(b"</Relationships>",''.join(relations).encode()+b"</Relationships>")
                elif key=="[Content_Types].xml" and b'Extension="png"' not in raw:
                    raw=raw.replace(b'</Types>',b'<Default Extension="png" ContentType="image/png"/></Types>')
                out.writestr(key,raw)
    with ZipFile(dest/"Redraw.pptx") as z:
        xml=z.read("ppt/slides/slide1.xml")
        assert not z.testzip() and not b'<p:pic>' in xml
        assert len([n for n in z.namelist() if n.startswith('ppt/media/')])==len(relations)
        assert xml.count(b'<a:blip r:embed=')==len(relations)
    for key in ("index.png","Source.png","parts.png"):
        (dest/key).write_bytes((folder/key).read_bytes())
    from hashlib import sha256
    result=dict(foreground=len(relations),texture_fills=len(relations),native_background_shapes=base,
                native_shapes=art.shapes,vertices=art.vertices,credit=note,objects=data["objects"],
                pptx_sha256=sha256((dest/"Redraw.pptx").read_bytes()).hexdigest(),
                canvas=[w,h],sampling_scale=scale)
    if proof:
        result['metrics']=verify(dest,source,index)
        if result["metrics"]["top_level_objects"]!=len(relations)+1:
            raise RuntimeError("Unexpected layer count.")
    dump(dest/"report.json",result)
    return {k:v for k,v in result.items() if k not in ("objects","credit")}
