"""Repeat, without Office, the edits measured in PowerPoint 16 and WPS 12.

Scaling a group leaves type size and line width alone. Inserting a slide into a
larger deck scales positions and type, but not line width. WPS rounds positions
to about 0.01 mm. Saving renames tag parts and rebuilds relationship IDs.
"""

import copy
import re
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

TAGS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/tags"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"


class Deck:
    def __init__(self, source: Path):
        self.file = Presentation(source)
        self.slide = self.file.slides[0]

    # Every drawn shape in slide order, inside groups or not.
    def shapes(self):
        return [
            e
            for e in self.slide.shapes._spTree.iter(qn("p:sp"))
            if e.find(".//" + qn("p:custDataLst")) is not None
        ]

    def part(self, n, mark=0):
        found = [
            e
            for e in self.slide.shapes._spTree.iter(qn("p:cNvPr"))
            if (e.get("name") or "").startswith(f"part-{n}  ")
        ]
        node = found[0].getparent().getparent()
        return node if node.tag == qn("p:sp") else node.findall(qn("p:sp"))[mark]

    def texts(self):
        return {
            "".join(t.text or "" for t in e.iter(qn("a:t"))): e for e in self.shapes()
        }

    def write(self, shape, text):
        first, *rest = shape.findall(".//" + qn("a:r"))
        first.find(qn("a:t")).text = text
        for run in rest:
            run.getparent().remove(run)

    def move(self, shape, dx=0, dy=0):
        off = shape.find(qn("p:spPr")).find(qn("a:xfrm")).find(qn("a:off"))
        off.set("x", str(int(off.get("x")) + round(dx)))
        off.set("y", str(int(off.get("y")) + round(dy)))

    def size(self, shape, kx=1, ky=1, fixed=True):
        xfrm = shape.find(qn("p:spPr")).find(qn("a:xfrm"))
        off, ext = xfrm.find(qn("a:off")), xfrm.find(qn("a:ext"))
        for axis, side, k in (("x", "cx", kx), ("y", "cy", ky)):
            old = int(ext.get(side))
            ext.set(side, str(round(old * k)))
            if not fixed:
                off.set(axis, str(round(int(off.get(axis)) - old * (k - 1) / 2)))

    def fill(self, shape, rgb=None, scheme=None, mods=()):
        fill = shape.find(qn("p:spPr")).find(qn("a:solidFill"))
        if fill is None:
            fill = shape.find(".//" + qn("a:rPr")).find(qn("a:solidFill"))
        for child in list(fill):
            fill.remove(child)
        node = etree.SubElement(
            fill, qn("a:schemeClr" if scheme else "a:srgbClr"), val=scheme or rgb
        )
        for name, value in mods:
            etree.SubElement(node, qn("a:" + name), val=str(value))

    def run(self, shape, **values):
        for node in shape.iter(qn("a:rPr")):
            for key, value in values.items():
                node.set(key, str(value))

    def line(self, shape, k):
        node = shape.find(qn("p:spPr")).find(qn("a:ln"))
        node.set("w", str(round(int(node.get("w")) * k)))

    def remove(self, shape):
        shape.getparent().remove(shape)

    def duplicate(self, shape, dx=150000, dy=150000):
        twin = copy.deepcopy(shape)
        shape.addnext(twin)
        self.move(twin, dx, dy)
        return twin

    def note(self, text, x, y):
        box = self.slide.shapes.add_textbox(
            Emu(round(x)), Emu(round(y)), Pt(120), Pt(20)
        )
        box.text_frame.text = text
        box.text_frame.paragraphs[0].runs[0].font.size = Pt(10)
        box.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(192, 0, 0)
        return box

    def box(self, shapes):
        boxes = []
        for e in shapes:
            x = e.find(qn("p:spPr") if e.tag == qn("p:sp") else qn("p:grpSpPr"))
            x = x.find(qn("a:xfrm"))
            off, ext = x.find(qn("a:off")), x.find(qn("a:ext"))
            left, top = int(off.get("x")), int(off.get("y"))
            boxes.append(
                (left, top, left + int(ext.get("cx")), top + int(ext.get("cy")))
            )
        x, y = min(b[0] for b in boxes), min(b[1] for b in boxes)
        return x, y, max(b[2] for b in boxes) - x, max(b[3] for b in boxes) - y

    def group(self, shapes, k=1, dx=0, dy=0, ky=None, rot=0):
        """Group top-level items, then drag or resize the group as a whole."""
        x, y, w, h = self.box(shapes)
        tree = self.slide.shapes._spTree
        node = etree.SubElement(tree, qn("p:grpSp"))
        node.append(
            etree.fromstring(
                f'<p:nvGrpSpPr xmlns:p="{P}"><p:cNvPr id="{9000 + len(tree)}" name="Group"/>'
                "<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>"
            )
        )
        node.append(
            etree.fromstring(
                f'<p:grpSpPr xmlns:p="{P}" xmlns:a="{A}"><a:xfrm rot="{round(rot * 60000)}">'
                f'<a:off x="{round(x + dx)}" y="{round(y + dy)}"/>'
                f'<a:ext cx="{round(w * k)}" cy="{round(h * (ky or k))}"/>'
                f'<a:chOff x="{x}" y="{y}"/><a:chExt cx="{w}" cy="{h}"/></a:xfrm></p:grpSpPr>'
            )
        )
        for shape in shapes:
            node.append(shape)
        return node

    def top(self, first=1, last=10**6):
        """Whole layers of the figure, by part number."""
        found = []
        for e in self.slide.shapes._spTree:
            name = e.find(".//" + qn("p:cNvPr"))
            match = re.match(r"part-(\d+)  ", name.get("name") if name is not None else "")
            if match and first <= int(match[1]) <= last:
                found.append(e)
        return found

    def ungroup(self, node):
        """Bake the group transform into its members, as Office does. No rotation."""
        xfrm = node.find(qn("p:grpSpPr")).find(qn("a:xfrm"))
        off, ext, start, span = (
            xfrm.find(qn("a:" + n)) for n in ("off", "ext", "chOff", "chExt")
        )
        k = [
            int(ext.get(s)) / max(1, int(span.get(s))) for s in ("cx", "cy")
        ]
        for child in list(node)[2:]:
            for x in child.iter(qn("a:xfrm")):
                for tag in ("off", "chOff"):
                    p = x.find(qn("a:" + tag))
                    if p is not None:
                        for i, axis in enumerate("xy"):
                            v = int(off.get(axis)) + k[i] * (
                                int(p.get(axis)) - int(start.get(axis))
                            )
                            p.set(axis, str(round(v)))
                for tag in ("ext", "chExt"):
                    p = x.find(qn("a:" + tag))
                    if p is not None:
                        for i, side in enumerate(("cx", "cy")):
                            p.set(side, str(round(int(p.get(side)) * k[i])))
            node.addprevious(child)
        node.getparent().remove(node)

    def insert(self, slides=2, k=None):
        """Insert this slide into a 16:9 deck that already has other slides."""
        deck = Presentation()
        deck.slide_width, deck.slide_height = Pt(960), Pt(540)
        blank = deck.slide_layouts[6]
        for i in range(slides):
            page = deck.slides.add_slide(blank)
            page.shapes.add_textbox(Pt(40), Pt(20), Pt(400), Pt(40)).text_frame.text = (
                f"Group meeting {i + 1}"
            )
        target = deck.slides.add_slide(blank)
        k = k or min(
            deck.slide_width / self.file.slide_width,
            deck.slide_height / self.file.slide_height,
        )
        dx = (deck.slide_width - k * self.file.slide_width) / 2
        dy = (deck.slide_height - k * self.file.slide_height) / 2
        for shape in list(self.slide.shapes._spTree)[2:]:
            shape = copy.deepcopy(shape)
            for x in shape.iter(qn("a:off"), qn("a:chOff")):
                x.set("x", str(round(int(x.get("x")) * k + dx)))
                x.set("y", str(round(int(x.get("y")) * k + dy)))
            for x in shape.iter(qn("a:ext"), qn("a:chExt")):
                if x.get("cx"):
                    x.set("cx", str(max(1, round(int(x.get("cx")) * k))))
                    x.set("cy", str(max(1, round(int(x.get("cy")) * k))))
            for x in shape.iter(qn("a:rPr")):
                if x.get("sz"):
                    x.set("sz", str(round(int(x.get("sz")) * k)))
            for tag in shape.iter(qn("p:tags")):
                part = self.slide.part.related_part(tag.get(qn("r:id")))
                tag.set(qn("r:id"), target.part.relate_to(part, TAGS))
            target.shapes._spTree.append(shape)
        self.file, self.slide = deck, target
        return self

    def wps(self):
        """Round every coordinate to 0.01 mm like WPS."""
        for x in self.slide.shapes._spTree.iter(qn("a:off"), qn("a:ext")):
            for key, v in x.attrib.items():
                x.set(key, str(round(int(v) / 360) * 360))
        for x in self.slide.shapes._spTree.iter(qn("a:rPr")):
            if x.get("sz"):
                x.set("sz", str(round(int(x.get("sz")) / 5) * 5))
        return self

    def save(self, path: Path) -> Path:
        self.file.save(path)
        return path
