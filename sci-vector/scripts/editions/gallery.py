"""Offline comparison view and native slide compilation for generated studies."""

import json
from html import escape
from io import BytesIO
from math import ceil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from harness.scene import typeface
from PIL import Image, ImageDraw, ImageFont


def compile_deck(stage, rows, title):
    """Read our own shape-only exports. A slide with media would need new relationships."""
    from pypdf import PdfWriter

    with ZipFile(stage / "editions.pptx", "w", ZIP_DEFLATED) as deck:
        _slides(deck, stage, rows, title)
    pdf = PdfWriter()
    for row in rows:
        pdf.append(stage / row["path"] / "figure.pdf", outline_item=row["label"])
    pdf.write(str(stage / "editions.pdf"))
    pdf.close()


def _slides(deck, stage, rows, title):
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    book = Presentation()
    book.core_properties.title = title
    book.core_properties.author = "Sci Vector"
    supported = (
        MSO_SHAPE_TYPE.AUTO_SHAPE,
        MSO_SHAPE_TYPE.FREEFORM,
        MSO_SHAPE_TYPE.GROUP,
        MSO_SHAPE_TYPE.TEXT_BOX,
    )
    for i, row in enumerate(rows):
        folder = stage / row["path"]
        source = Presentation(folder / "figure.pptx")
        if not i:
            book.slide_width, book.slide_height = (
                source.slide_width,
                source.slide_height,
            )
        if (source.slide_width, source.slide_height) != (
            book.slide_width,
            book.slide_height,
        ):
            raise ValueError("The slides must have matching page sizes.")
        slide = book.slides.add_slide(book.slide_layouts[6])
        src = source.slides[0]
        if any(shape.shape_type not in supported for shape in src.shapes):
            raise ValueError("Only native Sci Vector paths and text are supported.")
        # Each figure uses the same blank layout. Write its native slide directly
        # so lxml never has to adopt large path trees into another document.
        src.name = row["label"]
        deck.writestr(slide.part.partname.lstrip("/"), src.part.blob)
        src.element.spTree.clear()  # Release paths even if the package has cycles.
        slide.notes_slide.notes_text_frame.text = (
            title
            + " | "
            + row["label"]
            + "\nSchematic illustration. Geometry and colours are illustrative."
            + (
                "\nHidden or small: " + ", ".join(row["issues"])
                if row["issues"]
                else ""
            )
        )
    # Keep python-pptx's relationships, notes, dimensions and slide order.
    shell = BytesIO()
    book.save(shell)
    slides = set(deck.namelist())
    with ZipFile(shell) as template:
        for name in template.namelist():
            if name not in slides:
                deck.writestr(name, template.read(name))


def _font(family, size, bold=False):
    try:
        return ImageFont.truetype(str(typeface(family, bold)[0]), size)
    except (OSError, ValueError):
        return ImageFont.load_default()


def contact_sheet(stage, rows, title, columns):
    n = min(len(rows), columns)
    w, h, pad = 450, 358, 30
    width = n * w + 2 * pad
    height = ceil(len(rows) / n) * h + 146
    proof = Image.new("RGB", (width, height), "#f9f8f3")
    draw = ImageDraw.Draw(proof)
    ink = "#192e32"
    small = _font("sans", 16, True)
    draw.text(
        (pad, 18), "SCI VECTOR    /    MATERIAL STUDIES", font=small, fill="#32675C"
    )
    family = "cjk" if any(ord(c) > 255 for c in title) else "serif"
    label = title
    font = _font(family, 38)
    while len(label) > 1 and draw.textlength(label, font=font) > width - 2 * pad - 36:
        label = label[:-1]
    draw.text(
        (pad, 47), label + ("…" if len(label) < len(title) else ""), font=font, fill=ink
    )
    for i, row in enumerate(rows):
        x = pad + i % n * w
        y = 110 + i // n * h
        with Image.open(stage / row["path"] / "figure.png") as src:
            src.thumbnail((w - 12, h - 54), Image.Resampling.LANCZOS)
            thumb = src.convert("RGBA")
            proof.paste(
                thumb,
                (x + (w - 12 - thumb.width) // 2, y + (h - 54 - thumb.height) // 2),
                thumb,
            )
        draw.line((x, y + h - 52, x + w - 12, y + h - 52), fill="#bec9c4")
        draw.text(
            (x, y + h - 43), f"{i + 1:02}    " + row["label"], fill=ink, font=small
        )
        if row["issues"]:
            draw.text((x + w - 95, y + h - 43), "Review", fill="#9F4335", font=small)
    draw.text(
        (pad, height - 31),
        "Schematic geometry  /  Editable paths",
        fill="#405851",
        font=small,
    )
    proof.save(stage / "contact.png")


def gallery(stage: Path, rows, title, *, draft=False):
    data = json.dumps(rows, ensure_ascii=True).replace("<", r"\u003c")
    html = (
        TEMPLATE.replace("%%ROWS%%", data)
        .replace("%%PASS%%", "Draft" if draft else "Full detail")
        .replace("%%TITLE%%", escape(title))
    )
    (stage / "index.html").write_text(html, encoding="utf8")


TEMPLATE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>%%TITLE%% · Sci Vector</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f8f7f3;color:#193233;font:15px/1.5 system-ui,sans-serif}main{max-width:1540px;margin:auto;padding:30px 4vw 48px}
header,nav,.bar,footer{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
header{border-bottom:1px solid #c4ccc5;padding-bottom:20px}h1{font:normal clamp(28px,3.8vw,58px)/1.13 Georgia,serif;letter-spacing:-.035em;margin:8px 0 0}
small{font:600 12px/1.5 system-ui;letter-spacing:.13em;color:#22695e;text-transform:uppercase}a,button{font:inherit;color:inherit;cursor:pointer;border:0;text-decoration:none;background:none}
a:hover,button:hover{color:#ac4e31;text-decoration:underline}nav a:first-child,#pin{background:#184d46;color:white;padding:9px 16px;border-radius:6px}
section{display:grid;grid-template-columns:minmax(0,1fr) minmax(240px,25%);gap:28px;margin:24px 0}
#viewer{position:relative;width:100%;height:clamp(310px,56vh,740px);background:white;overflow:hidden}
#viewer img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff}
#divider{position:absolute;top:0;bottom:0;left:50%;border-left:2px solid #162d31;pointer-events:none}
#slide{width:100%;accent-color:#17665b;cursor:ew-resize;margin:14px 0}
#list{overflow-y:auto;max-height:70vh}#list button{display:flex;align-items:center;width:100%;text-align:left;gap:13px;padding:8px;border-bottom:1px solid #cdd6ce}
#list img{width:37%;max-width:145px;aspect-ratio:4/3;object-fit:contain}#list [aria-pressed=true]{background:#d8e7e0;box-shadow:inset 3px 0 #145749}
.bar{padding:10px 0}#facts{color:#526562;overflow-wrap:anywhere}footer{border-top:1px solid #c4ccc5;padding-top:15px;font-size:14px}select{background:white;border:1px solid #8faaa3;padding:8px;font:inherit}
@media(max-width:780px){section{display:flex;flex-direction:column}#list{display:grid;grid-template-columns:1fr 1fr;max-height:none}#list button{flex-direction:column;font-size:13px}#list img{width:100%}#viewer{height:49vh}main{padding:20px 4vw}}
</style>
<main><header><div><small>Sci Vector &nbsp; / &nbsp; Editions &nbsp; · &nbsp; %%PASS%%</small><h1>%%TITLE%%</h1></div>
<nav><a href="editions.pptx">All slides ↓</a><a href="editions.pdf">PDF</a><a href="contact.png">Overview</a></nav></header>
<section><div><div class="bar"><label>Left &nbsp;<select id="reference" aria-label="Left reference"></select></label>
<strong id="right"></strong></div><div id="viewer"><img id="b" alt="Selected variant"><img id="a" alt="Left reference"><div id="divider"></div></div>
<input id="slide" type="range" min="0" max="100" value="50" aria-label="Image split">
<div class="bar"><button id="pin">Set as reference</button><nav id="files"></nav></div>
<div id="facts" aria-live="polite"></div></div><aside><small>Choose the right side</small><div id="list"></div></aside></section>
<footer><span>Drag the slider to compare. Use ← and → to change the right side.</span><span>Schematic geometry · Review colours and visibility before reuse.</span></footer></main>
<script>
const rows=%%ROWS%%,el=id=>document.getElementById(id),ref=el('reference'),slider=el('slide'),list=el('list');
let index=Math.min(1,rows.length-1);
function update(){el('a').src=rows[ref.selectedIndex].path+'/figure.png';el('a').style.clipPath='inset(0 '+(100-slider.value)+'% 0 0)';el('divider').style.left=slider.value+'%'}
function choose(n){
 index=(n+rows.length)%rows.length;const r=rows[index];
 el('right').textContent='Right  /  '+r.label;el('b').src=r.path+'/figure.png';
 for(const [i,b] of [...list.children].entries())b.setAttribute('aria-pressed',String(i===index));
 el('files').replaceChildren();
 for(const [label,file] of Object.entries({PPTX:'figure.pptx',SVG:'figure.svg',PDF:'figure.pdf',Recipe:'scene.json',Graph:'graph.json'})){
 const a=document.createElement('a');a.href=r.path+'/'+file;a.textContent=label;el('files').append(a)}
 const review=r.colour_review, notes=[r.layers+' projected layers',r.issues.length?'Check visibility of '+r.issues.join(', '):'No visibility flags'];
 if(review?.cycled)notes.push('Base palette repeats after eight colours');
 if(review?.affected.length)notes.push('Check merged category colours on '+review.affected.join(', '));
 el('facts').textContent=notes.join(' · ');update()
}
rows.forEach((r,i)=>{ref.add(new Option(r.label,i));const b=document.createElement('button'),img=new Image();img.alt='';img.src=r.path+'/figure.png';b.append(img,document.createTextNode(r.label));b.onclick=()=>choose(i);list.append(b)});
ref.onchange=update;slider.oninput=update;el('pin').onclick=()=>{ref.selectedIndex=index;update()};
document.addEventListener('keydown',e=>{if(e.target.matches('input,select')||e.altKey||e.ctrlKey||e.metaKey)return;
if(e.key==='ArrowRight'||e.key==='ArrowLeft'){e.preventDefault();choose(index+(e.key==='ArrowRight'?1:-1));list.children[index].scrollIntoView({block:'nearest'})}});
choose(index);
</script></html>"""
