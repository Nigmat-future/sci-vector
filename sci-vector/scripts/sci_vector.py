"""Entry point for offline scientific diagram tracing."""
import argparse
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import platform
import sys
import shutil
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
if (ROOT/".deps").is_dir():
    sys.path.insert(0, str(ROOT/".deps"))

def doctor():
    from importlib import import_module
    status = {"python":sys.executable,"system":platform.system()}
    for name in ["certifi","onnxruntime","pyclipper","numpy","scipy","PIL","cv2","vtracer","fontTools","resvg_py","rapidocr_onnxruntime","pptx","pypdf","pydantic","reportlab","lxml","fastapi","uvicorn"]:
        try:
            mod = import_module(name)
            if name == "vtracer" and not hasattr(mod,"Config"):
                raise ValueError("vtracer==1.0.0 required")
            status[name]=getattr(mod,"__version__","ok")
        except Exception as e:
            status[name] = "ERROR: "+str(e)
    if sys.platform == "win32":
        try:
            import winreg, win32com.client
            status["Illustrator.COM"]=winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,"Illustrator.Application\\CLSID")
        except Exception as e:
            status["Illustrator.COM"]="unavailable: "+str(e)
    try:
        from segments import available
        status["SlimSAM"]="present" if available() else "optional: run fetch_models.py"
    except ImportError:
        status["SlimSAM"]="optional: install the base dependencies first"
    status["ffmpeg"]=shutil.which("ffmpeg") or "optional: required for MP4"
    from bootstrap import VERSION
    status["version"] = VERSION
    status["PowerPoint"] = "optional: needed for desktop verification only"
    if sys.platform == "win32":
        try:
            status["PowerPoint"] = winreg.QueryValue(winreg.HKEY_CLASSES_ROOT,"PowerPoint.Application\\CLSID")
        except OSError:
            pass
    missing = {k for k,v in status.items() if v.startswith("ERROR:")}
    tasks = {"spatial": "numpy scipy cv2 pydantic reportlab resvg_py pptx lxml PIL fontTools",
             "OCR": "rapidocr_onnxruntime onnxruntime cv2 numpy",
             "Studio": "fastapi uvicorn pydantic", "trace":"cv2 vtracer pyclipper scipy"}
    status["missing_by_task"] = {k:sorted(missing.intersection(v.split())) for k,v in tasks.items()}
    if missing:
        status["repair"] = "Run scripts/bootstrap.py install from a fresh Skill ZIP or use Install Skill.cmd in Studio. Missing OCR affects text recognition only."
    print(json.dumps(status,ensure_ascii=False,indent=2))
    return int(bool(missing))


def dump(dest, obj):
    dest.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+"\n",encoding="utf8")


def compare(src, svg, folder):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    import resvg_py
    rendered = resvg_py.svg_to_bytes(svg_string=svg, width=src.width, height=src.height)
    (folder/"preview.png").write_bytes(rendered)
    proof = Image.open(BytesIO(rendered)).convert("RGBA")
    def paper(img):
        sheet = Image.new("RGB",img.size,"white")
        sheet.paste(img,mask=img.getchannel("A"))
        return sheet
    original,repro = paper(src),paper(proof)
    err = np.abs(np.array(original,dtype=np.int16)-np.asarray(repro))
    alpha_err = np.abs(np.array(src.getchannel("A"),dtype=np.int16)-np.asarray(proof.getchannel("A")))
    diff = np.maximum(err.max(axis=-1),alpha_err)
    altered = float((diff > 24).mean()*100)
    # A light background keeps the highlighted errors legible in print.
    ramp = np.minimum(1, diff.astype(np.float32)/85)
    heat = Image.fromarray(np.uint8(255 - ramp[:,:,None]*np.array([37,184,200],np.float32)))
    heat.save(folder/"difference.png")
    tw = min(src.width,760, max(80,round(880*src.width/src.height)))
    th = max(1,round(src.height*tw/src.width))
    pad = 18
    cell = max(tw,210)
    board = Image.new("RGB",(3*cell+4*pad,th+76),"#EDF2F6")
    draw = ImageDraw.Draw(board)
    try:
        font = ImageFont.truetype("arialbd.ttf",17)
    except OSError:
        font = ImageFont.load_default()
    for j,(im,name) in enumerate([(original,"01   Source"),(repro,"02   Editable SVG"),(heat,"03   Difference")]):
        x = pad+j*(cell+pad)
        draw.text((x,18),name,font=font,fill="#14334B")
        board.paste(im.resize((tw,th),Image.Resampling.LANCZOS),(x,54))
    board.save(folder/"comparison.png")
    return dict(mean_absolute_RGB_error_on_white=round(float(err.mean()),4),
                percent_pixels_max_channel_error_over_24=round(altered,4),
                mean_absolute_alpha_error=round(float(alpha_err.mean()),4))


def convert(args, folder):
    import numpy as np
    from PIL import Image, ImageOps
    from labels import detect,recover
    from vector import make_svg, trace
    with Image.open(args.input) as im:
        if getattr(im,"n_frames",1) != 1:
            raise ValueError("Choose a single page/frame before tracing.")
        if im.width*im.height > 18000000:
            raise ValueError("Image over 18 MP. Split panels or use a smaller working copy.")
        src=ImageOps.exif_transpose(im).convert("RGBA")
    rgba = np.array(src)
    layout = json.loads(args.layout.read_text(encoding="utf-8-sig")) if args.layout else {}
    if not isinstance(layout,dict) or set(layout)-{"regions","labels"}:
        raise ValueError("Layout must contain labels and/or regions, see references/layout.md")
    regions = layout.get("regions",[])
    rejected, warnings = [],[]
    if "labels" in layout:
        labels = layout["labels"]
        source = "layout"
    elif args.no_ocr:
        labels,source = [],"off"
    else:
        labels,rejected = detect(rgba,args.min_score)
        source = "rapidocr"
    if not isinstance(labels,list) or not isinstance(regions,list):
        raise ValueError("labels and regions must be lists.")
    clean,texts,uncertain = recover(rgba,labels,source=="layout")
    rejected.extend(uncertain)
    if source=="rapidocr":
        warnings.append("Verify every detected and missed label against the source, especially symbols and indices.")
    if not texts:
        warnings.append("No live text. Any visible lettering has been traced as geometry.")
    if rejected:
        warnings.append("Some OCR candidates were skipped. Review rejected entries and source.")
    if np.any((clean[:,:,3]>0)&(clean[:,:,3]<255)):
        warnings.append("Intermediate alpha may be approximated. Check the transparency error.")
    paths, fits = trace(clean,args.profile,regions,not args.no_gradients)
    if not paths and not texts:
        raise ValueError("Nothing visible to trace. Check source and profile.")
    svg = make_svg(src.width,src.height,paths,texts)
    (folder/"figure.svg").write_text(svg,encoding="utf8",newline="\n")
    metrics = compare(src,svg,folder)
    if metrics["percent_pixels_max_channel_error_over_24"] > 5:
        warnings.append("More than 5% of pixels differ by over 24 in one channel. Inspect the preview and retry detail.")
    counts = Counter(obj["kind"] for obj in paths)
    gradients = sum(p["gradient"] is not None for p in paths)
    if gradients < fits:
        warnings.append("Some gradient fits were merged into flat fills. Compare --no-gradients.")
    if args.pptx:
        from slides import write_pptx
        write_pptx(src.width,src.height,paths,texts,folder/"figure.pptx")
    dump(folder/"layout.json",dict(regions=regions,labels=[{k:v for k,v in t.items()
        if k not in ("x","y","font","confidence")} for t in texts]))
    report=dict(source=args.input.name,source_sha256=sha256(args.input.read_bytes()).hexdigest(),
                canvas=list(src.size),profile=args.profile,ocr=source,objects=len(paths),
                kinds=dict(counts),gradients=gradients,live_text=len(texts),labels=texts,
                rejected=rejected,regions=regions,metrics=metrics,warnings=warnings,
                svg_sha256=sha256(svg.encode()).hexdigest())
    dump(folder/"report.json",report)
    return report


def from_selection(out, delay=60, expected=None):
    from live import capture,draw,selected_picture
    deck,shape=selected_picture()
    identity=deck.FullName
    if expected and identity!=expected:
        raise RuntimeError("PowerPoint switched to a different presentation. Drawing stopped.")
    if deck.ReadOnly:
        raise RuntimeError("The presentation is read-only. Switch to an editable copy.")
    with tempfile.TemporaryDirectory() as tmp:
        source=Path(tmp)/"selection.png"
        capture(deck,shape,source)
        execute(argparse.Namespace(cmd="trace",input=source,out=out,layout=None,
                 no_ocr=False,min_score=.85,no_gradients=False,profile="balanced",pptx=False))
        shutil.copyfile(source,out/"selection.png")
    return draw(out,active=True,delay=delay,expected=identity)


def execute(args):
    if hasattr(args,"handler"):
        return args.handler(args)
    if args.cmd=="harness":
        from harness.cli import run
        return run(args)
    if args.cmd=="compose":
        from compose import make
        print(json.dumps(make(args.out,idea=args.idea,paper=args.paper,scene=args.scene,
          seed=args.seed,brief=args.brief,verify_ppt=args.verify,live=args.live),ensure_ascii=False,indent=2))
        return 0
    if args.cmd=="molecules":
        from molecule_ppt import build
        result=build(args.input,args.out,guide=args.guide,legend=args.legend,verify_ppt=args.verify,resolve=args.resolve,
                     live=args.live,compact=args.compact,credit=args.credit)
        if args.watercolor:
            from wash_fill import paint
            result["watercolor"]=paint(args.out,args.guide or args.input,args.verify)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    if args.cmd=="rebuild":
        from rebuild import run
        if (args.input is None)==(not args.selection):
            raise ValueError("Supply an image path or --selection.")
        result=run(args.out,args.input,active=args.active,live=args.live,
                   layout_path=args.layout,mode=args.mode,detail=args.detail,ocr=not args.no_ocr,
                   min_score=args.min_score,verify_ppt=args.verify,backfill=not args.no_backfill,
                   limit=args.limit,credit=args.credit)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0
    if args.cmd=="cover":
        from cover import build
        report=build(args.out, args.title, args.section, args.seed, args.live, args.active, args.delay,parts=args.parts)
        print(json.dumps(report,ensure_ascii=False,indent=2))
        return 0
    if args.cmd=="selection":
        print(json.dumps(from_selection(args.out,args.delay),indent=2))
        return 0
    if args.cmd=="doctor":
        return doctor()
    if args.cmd=="draw":
        from live import draw
        print(json.dumps(draw(args.folder,args.active,args.delay),indent=2))
        return 0
    if args.cmd=="illustrator":
        from illustrator import export
        print(export(args.folder.resolve(),args.launch))
        return 0
    if not 0 <= args.min_score <= 1:
        raise ValueError("--min-score must be between 0 and 1.")
    target = args.out.absolute()
    if target.exists():
        raise ValueError(f"Choose a new output directory. Already exists: {target}")
    target.parent.mkdir(exist_ok=True,parents=True)
    # Inherit the output parent's Windows ACL. TemporaryDirectory may otherwise
    # restrict delivered files to the sandbox account after the folder rename.
    stage = target.parent / (".sci-vector-" + uuid4().hex)
    stage.mkdir()
    try:
        result=convert(args,stage)
        if target.exists():
            raise FileExistsError(str(target))
        stage.rename(target)
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise
    if sys.stdout is not None:
        print(json.dumps({"output":str(target),**{k:result[k] for k in
              ("objects","live_text","gradients","metrics","warnings")}},ensure_ascii=False,indent=2))
    return 0


def main():
    if sys.platform=="win32":
        for stream in (sys.stdout,sys.stderr):
            if hasattr(stream,"reconfigure") and not stream.isatty():
                stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    from bootstrap import VERSION
    parser.add_argument("--version",action="version",version=VERSION)
    command = sys.argv[1] if len(sys.argv)>1 else ""
    if command in ("doctor","--version"):
        sub.add_parser("doctor",help="Check dependencies without opening Illustrator")
        parser.parse_args()
        return doctor()
    import quick
    quick.register(sub)
    modules = {"update":"updates","studio":"studio","reconstruct":"reconstruction","narratives":"narratives",
               "publish":"publication","animate":"motion","structures":"structures",
               "scene":"composition","explode":"exploded","sculpt":"sculpt",
               "orbit":"spatial_motion","atlas":"structure_atlas","editions":"editions"}
    commands = {name: package + ".cli" for name, package in modules.items()}
    commands.update({
        "axial": "exploded.recipes.axial",
        "colour-proof": "figure_tools.colour_proof",
        "journal-sheet": "figure_tools.journal_sheet",
        "layer-explorer": "figure_tools.layer_explorer",
        "swarm": "figure_tools.swarm",
    })
    try:
        from importlib import import_module
        if command not in (*commands,"quick"):
            from harness.cli import register
            register(sub)
        for name,path in commands.items():
            if command not in (name,"","--help","-h"):
                continue
            module = import_module(path)
            module.register(sub)
            sub.choices[name].set_defaults(handler=module.run)
    except ImportError as error:
        print(f"{error}. Run doctor for a task-specific diagnosis.",file=sys.stderr)
        return 2
    sub.add_parser("doctor",help="Check dependencies without opening Illustrator")
    comp=sub.add_parser("compose",help="Create original editable art from a paper, idea or scene plan")
    feed=comp.add_mutually_exclusive_group(required=True)
    feed.add_argument("--paper",type=Path,help="Local DOCX, searchable PDF, TXT or Markdown")
    feed.add_argument("--idea",help="English scene description")
    feed.add_argument("--scene",type=Path,help="Re-render or customize a saved scene.json")
    comp.add_argument("--brief",help="Optional art direction for --paper, kept separate from the evidence")
    comp.add_argument("-o","--out",type=Path,required=True)
    comp.add_argument("--seed",type=int)
    comp.add_argument("--verify",action="store_true")
    comp.add_argument("--live",action="store_true")
    mol=sub.add_parser("molecules",help="Separate outlined molecular watercolours into native PowerPoint groups")
    mol.add_argument("input",type=Path)
    mol.add_argument("-o","--out",required=True,type=Path)
    mol.add_argument("--guide",type=Path,help="Optional higher resolution copy of the same painting")
    mol.add_argument("--legend",choices=["neutral","goodsell-025"],default="neutral",
                     help="Only use goodsell-025 on the named 2020 RCSB cover illustration")
    mol.add_argument("--credit",help="Additional credit for the slide notes")
    mol.add_argument("--compact",action="store_true",help="Use fewer tones")
    mol.add_argument("--resolve",action="store_true",help="Use ink seams and aligned endpoints to separate and regroup 025")
    mol.add_argument("--watercolor",action="store_true",help="Also export individual freeforms with local pigment fills")
    mol.add_argument("--verify",action="store_true",help="Compare with an actual desktop PowerPoint export")
    mol.add_argument("--live",action="store_true",help="Open the independent presentation")
    rb=sub.add_parser("rebuild",help="Separate objects and redraw a complex figure with native PowerPoint paths")
    rb.add_argument("input",type=Path,nargs="?")
    rb.add_argument("--selection",action="store_true",help="Capture the current PowerPoint picture and append a slide")
    rb.add_argument("-o","--out",required=True,type=Path)
    rb.add_argument("--layout",type=Path,help="Reviewed labels and/or named part definitions")
    rb.add_argument("--mode",choices=["auto","components","sam","manual"],default="auto")
    rb.add_argument("--limit",type=int,help="Maximum long edge for processing, 128..2600")
    rb.add_argument("--no-ocr",action="store_true")
    rb.add_argument("--min-score",type=float,default=.85)
    rb.add_argument("--no-backfill",action="store_true",help="Keep only visible portions of each object")
    rb.add_argument("--detail",action="store_true",help="More tones and finer paths, heavier deck")
    rb.add_argument("--credit",help="Source attribution and modifications, placed in slide notes")
    rb.add_argument("--verify",action="store_true",help="Render and compare in Windows PowerPoint")
    dest=rb.add_mutually_exclusive_group()
    dest.add_argument("--live",action="store_true",help="Open the independent output file")
    dest.add_argument("--active",action="store_true",help="Append to the current deck without saving it")
    co=sub.add_parser("cover",help="Build an editable 3D-style vesicle cover from PowerPoint shapes")
    co.add_argument("-o","--out",required=True,type=Path,help="New output directory")
    co.add_argument("--title",default="Vesicle uptake")
    co.add_argument("--section",default="CELL BIOLOGY")
    co.add_argument("--seed",type=int,default=17)
    co.add_argument("--parts",action="store_true",help="Expose proteins and cargo as top-level groups")
    co.add_argument("--live",action="store_true",help="Display native layers in a new PowerPoint document")
    co.add_argument("--active",action="store_true",help="Insert into a new slide of the active PowerPoint document")
    co.add_argument("--delay",type=int,default=0,help="Optional pause per layer in milliseconds")
    tr=sub.add_parser("trace",help="Trace one local raster diagram")
    tr.add_argument("input",type=Path)
    tr.add_argument("-o","--out",required=True,type=Path,help="New output folder")
    tr.add_argument("--layout",type=Path,help="JSON with regions and/or verified labels")
    tr.add_argument("--no-ocr",action="store_true")
    tr.add_argument("--min-score",type=float,default=.85)
    tr.add_argument("--no-gradients",action="store_true")
    tr.add_argument("--profile",choices=["balanced","detail","flat"],default="balanced")
    tr.add_argument("--pptx",action="store_true",help="Export editable PowerPoint objects too")
    pp=sub.add_parser("draw",help="Draw a traced folder directly into Windows PowerPoint")
    pp.add_argument("folder",type=Path)
    pp.add_argument("--active",action="store_true",help="Append a new slide to the active deck without saving it")
    pp.add_argument("--delay",type=int,default=60,help="Milliseconds per object, 0 to 5000")
    sel=sub.add_parser("selection",help="Redraw the picture selected in PowerPoint on a new slide")
    sel.add_argument("-o","--out",required=True,type=Path,help="New local result folder")
    sel.add_argument("--delay",type=int,default=60,help="Milliseconds per object")
    ai=sub.add_parser("illustrator",help="Open a generated SVG in a separate document and save a new AI")
    ai.add_argument("folder",type=Path)
    ai.add_argument("--launch",action="store_true",help="Start Illustrator if needed")
    args=parser.parse_args()
    try:
        return execute(args)
    except (ImportError,OSError,ValueError,RuntimeError,TypeError,KeyError) as e:
        print(f"sci-vector: {e}",file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())
