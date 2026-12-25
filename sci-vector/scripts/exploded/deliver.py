"""Write the editable set, the separate parts and the two that open and close."""

from __future__ import annotations

import base64
import io
import json
import math
import re
from html import escape
from itertools import groupby
from pathlib import Path

import numpy as np
from harness import gate
from harness.exports import render_png, svg_text, write_set
from harness.graph import save_scene
from harness.scene import Scene, union
from harness.spec import FigureSpec
from structures.cif import StructureError

from .paint import PAPER
from .stack import build, workers_pool

DECK = "open-close.pptx"


def drawing(scene, layers, *, fit=False):
    """Some groups on a transparent page, cropped to them with `fit`."""
    if not fit:
        return Scene(scene.w, scene.h, scene.title, layers=list(layers))
    box = union(g.bounds for g in layers).grow(12)

    def move(ops):
        return [(op, *((x - box.x, y - box.y) for x, y in pts)) for op, *pts in ops]

    out = Scene(math.ceil(box.w), math.ceil(box.h), scene.title)
    out.at = box.x, box.y
    for g in layers:
        layer = out.layer(g.id, g.role, g.label, plane=g.plane)
        for m in g.marks:
            layer.path(m.name, move(m.ops), m.fill, opacity=m.opacity)
        layer.frame = layer.bounds
    return out


def save_page(page, stem):
    svg = svg_text(page)
    stem.with_suffix(".svg").write_text(svg, encoding="utf8")
    stem.with_suffix(".png").write_bytes(render_png(svg, min(2400, page.w * 3)))


def raster(page, width):
    from PIL import Image

    image = Image.open(io.BytesIO(bytes(render_png(svg_text(page), width))))
    out = io.BytesIO()
    image.save(out, "WEBP", quality=86, method=4)
    return "data:image/webp;base64," + base64.b64encode(out.getvalue()).decode()


def specification(scene):
    """What the delivery gate compares with the files."""
    parts = []
    for g in scene.layers:
        note = g.role == "note"
        # The gate ignores spaces, and a wrapped line has lost some.
        text = "".join("".join(m.text for m in g.marks).split())
        detail = text[len("".join(g.label.split())) :] if note else ""
        if g.id != "ground":
            parts.append(
                dict(
                    id=g.id, label=g.label, ref="idea", print_label=note, detail=detail
                )
            )
    return FigureSpec.model_validate(
        dict(
            title=scene.title,
            print_title=False,
            mode="plate",
            reading_direction="radial",
            aspect_ratio=scene.w / scene.h,
            title_ref="idea",
            components=parts,
        )
    )


def rest(scene, stack):
    """Page height that centres the closed stack on the page of the open one."""
    boxes = [
        (g.bounds.y - scene.levels[t], g.bounds.bottom - scene.levels[t])
        for g in scene.layers
        if (t := scene.tier.get(g.id)) is not None and g.id != "node-floor"
    ]
    return (scene.h - min(a for a, _ in boxes) - max(b for _, b in boxes)) / 2


def runs(scene):
    """Neighbouring groups of one layer, back to front: (layer number, groups)."""
    rows = [(scene.tier.get(g.id), g) for g in scene.layers if g.id != "ground"]
    return [(t, [g for _, g in lot]) for t, lot in groupby(rows, key=lambda r: r[0])]


# ---------------------------------------------------------------- slider

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>@title</title><style>
:root{color-scheme:light}
body{margin:0;background:#@paper;color:#2B3A42;font:15px/1.5 system-ui,sans-serif}
main{max-width:min(94vw,calc(88vh*@w/@h));margin:0 auto;padding:16px 0 28px}
label{display:flex;align-items:center;gap:14px;padding:0 4px 8px}
input{flex:1;min-width:0;height:28px;accent-color:#BD5030;cursor:ew-resize}
.sheet{position:relative;aspect-ratio:@w/@h;overflow:hidden;container-type:size}
.sheet img{position:absolute;left:0;top:0;width:100%}
</style></head><body><main>
<label><span>Closed</span><input id="t" type="range" min="0" max="100" value="100"
 aria-label="Open or close the layers"><span>Open</span></label>
<div class="sheet" role="img" aria-label="@alt">@images</div>
</main><script>
const t=document.getElementById('t'),all=[...document.querySelectorAll('.sheet img')];
function draw(){const k=1-t.value/100,ease=k*k*(3-2*k),end=Math.max(0,(k-.94)/.06);
for(const e of all){const d=e.dataset;
if(d.y)e.style.transform=`translateY(${d.y*ease}cqh)`;
e.style.opacity=d.end?end:d.y?1-Math.max(0,(end-.5)*2):Math.max(0,1-k*6)}}
t.addEventListener('input',draw);if(location.hash)t.value=location.hash.slice(1);draw();
</script></body></html>
"""


def slider(scene, closed, level, path, pool):
    """A page with one slider. It holds the picture and needs no network."""
    lots = runs(scene)
    # Every layer is cropped, since a hundred full pages would fill the memory.
    pages = [drawing(scene, g, fit=t is not None) for t, g in lots]
    pages.append(drawing(closed, [g for g in closed.layers if g.id in closed.tier]))
    found = list(pool.map(raster, pages, [round(p.w * 1.5) for p in pages]))
    images = []
    for (t, _), page, src in zip(lots, pages, found):
        place = ""
        if t is not None:
            x, y, w = page.at[0] / scene.w, page.at[1] / scene.h, page.w / scene.w
            place = f' style="left:{x:.3%};top:{y:.3%};width:{w:.3%}"'
            place += f' data-y="{(level - scene.levels[t]) / scene.h * 100:.3f}"'
        images.append(f'<img alt=""{place} src="{src}">')
    images.append(f'<img alt="" data-end="1" src="{found[-1]}">')
    names = ", ".join(escape(t) for t in scene.names)
    text = PAGE
    for key, value in (
        ("@title", escape(scene.title)),
        ("@paper", PAPER),
        ("@w", str(scene.w)),
        ("@h", str(scene.h)),
        ("@alt", f"Exploded view. From top to bottom: {names}"),
        ("@images", "".join(images)),
    ):
        text = text.replace(key, value)
    path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- slides

MORPH = (
    '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility'
    '/2006"><mc:Choice xmlns:p159="http://schemas.microsoft.com/office/powerpoint/2015/09'
    '/main" Requires="p159"><p:transition spd="slow" xmlns:p14="http://schemas.microsoft.'
    'com/office/powerpoint/2010/main" p14:dur="2500"><p159:morph option="byObject"/>'
    '</p:transition></mc:Choice><mc:Fallback><p:transition spd="slow"><p:fade/>'
    "</p:transition></mc:Fallback></mc:AlternateContent>"
)


def deck(scene, level, figure, path):
    """Two slides. Every layer is one group, and Morph slides it along the axis."""
    from lxml import etree
    from pptx import Presentation

    show = Presentation(figure)
    first = show.slides[0]
    p, a = (f"{{{first._element.nsmap[k]}}}" for k in "pa")
    unit = show.slide_height / scene.h
    lots, items = runs(scene), {}
    for item in first.shapes._spTree.iterchildren(p + "grpSp", p + "sp"):
        name = item.find(f".//{p}cNvPr").get("name")
        items[name.split("  ·  ")[0]] = item
    second = show.slides.add_slide(first.slide_layout)
    for shape in list(second.shapes):
        shape._element.getparent().remove(shape._element)
    count = 9000
    for slide, shut in ((first, False), (second, True)):
        tree = slide.shapes._spTree
        part = {}
        for t, groups in lots:
            if shut and t is None:
                groups = [g for g in groups if g.id == "node-scale"]
            chosen = [items[g.id] for g in groups if g.id in items]
            if not chosen:
                continue
            if shut:
                chosen = [etree.fromstring(etree.tostring(e)) for e in chosen]
            if t is None:
                for e in chosen:
                    tree.append(e)
                continue
            box = union(g.bounds for g in groups)
            x, y, w, h = (round(v * unit) for v in (box.x, box.y, box.w, box.h))
            shift = round((level - scene.levels[t]) * unit) if shut else 0
            part[t] = part.get(t, 0) + 1
            count += 1
            name = f"!!{scene.names[t]}" + (f" {part[t]}" if part[t] > 1 else "")
            group = etree.SubElement(tree, p + "grpSp")
            head = etree.SubElement(group, p + "nvGrpSpPr")
            etree.SubElement(head, p + "cNvPr", id=str(count), name=name)
            etree.SubElement(head, p + "cNvGrpSpPr")
            etree.SubElement(head, p + "nvPr")
            place = etree.SubElement(etree.SubElement(group, p + "grpSpPr"), a + "xfrm")
            for tag, u, v in (("off", x, y + shift), ("chOff", x, y)):
                etree.SubElement(place, a + tag, x=str(u), y=str(v))
            for tag in ("ext", "chExt"):
                etree.SubElement(place, a + tag, cx=str(w), cy=str(h))
            # The schema wants off, ext, chOff, chExt.
            place.insert(1, place[2])
            for e in chosen:
                group.append(e)
        if shut:
            ground = etree.fromstring(etree.tostring(items["ground"]))
            tree.insert(2, ground)
    # Morph works in both directions, so the slides can also run backwards.
    for slide in (first, second):
        turn = etree.fromstring(
            MORPH.replace("<p:transition ", f'<p:transition xmlns:p="{p[1:-1]}" ')
        )
        root = slide._element
        after = root.find(p + "clrMapOvr")
        after.addnext(turn) if after is not None else root.append(turn)
    show.save(path)


# ---------------------------------------------------------------- all


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "part"


def write(stack, folder, *, scale=2.0, workers=4, verify=False, say=lambda text: None):
    """Draw the stack open and closed and write every file of the set."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    say("Drawing the open view")
    scene = build(stack, k=scale, workers=workers)
    scene.names = [t.label for t in stack.tiers]
    level = rest(scene, stack)
    say("Drawing the closed view")
    closed = build(
        stack,
        spread=0.0,
        k=scale,
        workers=workers,
        labels=False,
        frame=(scene.sheet, level, scene.lifts),
    )
    closed.w = scene.w
    say("Writing the files")
    write_set(scene, folder)
    save_scene(scene, folder / "graph.json")
    report = gate.inspect(scene, specification(scene), folder)
    if report["errors"]:
        raise StructureError(
            "The drawing failed its checks. " + " ".join(report["errors"][:6])
        )
    if verify:
        report["office"] = gate.verify_office(scene, folder)
    art = [g for g in scene.layers if g.id in scene.tier]
    pages = {"art": drawing(scene, art)}
    pages["closed"] = drawing(
        closed, [g for g in closed.layers if g.id in closed.tier], fit=True
    )
    (folder / "parts").mkdir(exist_ok=True)
    for t, tier in enumerate(stack.tiers):
        own = [g for g in art if scene.tier[g.id] == t and g.id != "node-floor"]
        pages[f"parts/{t + 1}-{slug(tier.label)}"] = drawing(scene, own, fit=True)
    with workers_pool(min(3, workers)) as pool:
        list(pool.map(save_page, pages.values(), [folder / name for name in pages]))
        slider(scene, closed, level, folder / "open-close.html", pool)
    deck(scene, level, folder / "figure.pptx", folder / DECK)
    record = dict(
        sources=stack.sources,
        drawn=stack.drawn,
        layers=[
            dict(name=t.label, lift_in_angstroms=round(float(v), 1))
            for t, v in zip(stack.tiers, scene.lifts)
        ],
        view=dict(elevation=scene.sheet.elevation, azimuth=scene.sheet.azimuth),
        checks=stack.checks,
    )
    (folder / "source.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2, default=plain) + "\n",
        encoding="utf-8",
    )
    return report


def plain(value):
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError(type(value).__name__)
