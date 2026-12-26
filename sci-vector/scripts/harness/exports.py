"""Compile one set of named curves and live text to SVG, PowerPoint and vector PDF."""

from __future__ import annotations

from functools import lru_cache
from io import BufferedWriter, BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZipFile

from .jobs import checked, checkpoint
from .scene import Box, Scene, coord, d_path, typeface, union

SVG = "http://www.w3.org/2000/svg"
PPT = "http://schemas.openxmlformats.org/presentationml/2006/main"
DML = "http://schemas.openxmlformats.org/drawingml/2006/main"


def svg_text(scene: Scene, *, width_mm: float | None = None) -> str:
    svg = ET.Element(
        "svg",
        xmlns=SVG,
        width=str(scene.w),
        height=str(scene.h),
        viewBox=f"0 0 {scene.w} {scene.h}",
    )
    if width_mm is not None:
        svg.set("width", f"{width_mm:.12g}mm")
        svg.set("height", f"{width_mm * scene.h / scene.w:.12g}mm")
    ET.SubElement(svg, "title").text = scene.title
    for layer in checked(scene.layers):
        g = ET.SubElement(svg, "g", id=layer.id)
        for key, value in [
            ("role", layer.role),
            ("label", layer.label),
            ("owner", layer.owner),
            ("from", layer.source),
            ("to", layer.target),
        ]:
            if value:
                g.set("ph-" + key, value)
        g.set("data-sv-frame", " ".join(coord(v) for v in layer.frame.coords()))
        if layer.plane:
            g.set("data-sv-plane", str(layer.plane))
        for j, m in enumerate(checked(layer.marks, 64)):
            props = {
                "id": f"{layer.id}--{j + 1}",
                "data-sv-part": m.name,
                "fill": ("#" + m.fill) if m.fill else "none",
            }
            if m.opacity < 1:
                props["opacity"] = coord(m.opacity)
            if m.text:
                props.update(
                    {
                        "x": coord(m.box.cx),
                        "y": coord(m.box.cy + m.size * 0.348),
                        "text-anchor": "middle",
                        "font-family": typeface(m.family, m.bold)[1],
                        "font-size": coord(m.size),
                        "font-weight": "700" if m.bold else "400",
                        "ph-owner": layer.id,
                    }
                )
                ET.SubElement(g, "text", props).text = m.text
            else:
                if m.stroke:
                    props.update(
                        {
                            "stroke": "#" + m.stroke,
                            "stroke-width": coord(m.width),
                            "stroke-linecap": "round",
                            "stroke-linejoin": "round",
                        }
                    )
                props["d"] = d_path(m.ops)
                ET.SubElement(g, "path", props)
    ET.indent(svg)
    return ET.tostring(svg, encoding="unicode")


def render_png(svg: str, width: int) -> bytes:
    import resvg_py  # Native code. The browser build draws SVG without it.

    checkpoint()
    png = resvg_py.svg_to_bytes(svg_string=svg, width=width)
    checkpoint()
    return png


def points_size(scene, *, width_mm: float | None = None):
    if width_mm is not None:
        width = width_mm * 72 / 25.4
        return width, width * scene.h / scene.w, width / scene.w
    # Use a 36-inch long edge for print posters, 13 1/3 inches otherwise.
    unit = (2592 if scene.poster else 960) / max(scene.w, scene.h)
    return unit * scene.w, unit * scene.h, unit


def _solid(color, alpha=1):
    if not color:
        return "<a:noFill/>"
    a = f'<a:alpha val="{round(100000 * alpha)}"/>' if alpha < 1 else ""
    return f'<a:solidFill><a:srgbClr val="{color}">{a}</a:srgbClr></a:solidFill>'


def _path(m):
    b = m.box

    def point(p):
        x, y = p
        return f'<a:pt x="{round((x - b.x) * 1000)}" y="{round((y - b.y) * 1000)}"/>'

    steps = []
    for op in checked(m.ops, 4096):
        if op[0] == "Z":
            steps.append("<a:close/>")
        elif op[0] == "C":
            steps.append(
                f"<a:cubicBezTo>{point(op[1])}{point(op[2])}{point(op[3])}</a:cubicBezTo>"
            )
        elif op[0] == "M":
            steps.append(f"<a:moveTo>{point(op[1])}</a:moveTo>")
        elif op[0] == "L":
            steps.append(f"<a:lnTo>{point(op[1])}</a:lnTo>")
        else:
            raise ValueError(f"Unsupported path command {op[0]}")
    w, h = max(1, round(b.w * 1000)), max(1, round(b.h * 1000))
    return (
        '<a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/><a:rect l="l" t="t" r="r" b="b"/>'
        f'<a:pathLst><a:path w="{w}" h="{h}" extrusionOk="0">{"".join(steps)}</a:path></a:pathLst></a:custGeom>'
    )


def _text(m, scale):
    font = quoteattr(typeface(m.family, m.bold)[1])
    prop = (
        f'<a:rPr lang="en-US" sz="{max(100, round(100 * m.size * scale))}" b="{int(m.bold)}">'
        f"{_solid(m.fill, m.opacity)}<a:latin typeface={font}/><a:ea typeface={font}/><a:cs typeface={font}/></a:rPr>"
    )
    return (
        '<p:txBody><a:bodyPr lIns="0" rIns="0" tIns="0" bIns="0" wrap="none" anchor="ctr">'
        '<a:noAutofit/></a:bodyPr><a:lstStyle/><a:p><a:pPr algn="ctr">'
        '<a:spcBef><a:spcPts val="0"/></a:spcBef><a:spcAft><a:spcPts val="0"/></a:spcAft>'
        f"</a:pPr><a:r>{prop}<a:t>{escape(m.text)}</a:t></a:r></a:p></p:txBody>"
    )


@lru_cache(maxsize=4)
def _template(width, height, title):
    """Share only the immutable blank package, never live PowerPoint objects."""
    from pptx import Presentation

    ppt = Presentation()
    ppt.slide_width, ppt.slide_height = width, height
    ppt.core_properties.author = "Sci Vector"
    ppt.core_properties.title = title
    ppt.core_properties.last_modified_by = "Sci Vector"
    ppt.slides.add_slide(ppt.slide_layouts[6])
    shell = BytesIO()
    ppt.save(shell)
    return shell.getvalue()


def write_powerpoint(scene: Scene, path: Path, *, width_mm: float | None = None):
    checkpoint()
    from pptx.util import Emu, Pt

    w, h, scale = points_size(scene, width_mm=width_mm)
    if width_mm is None:
        width, height = Pt(w), Pt(h)
    else:
        width, height = Emu(round(w * 12700)), Emu(round(h * 12700))
    shell = BytesIO(_template(width, height, scene.title[:220]))
    index = 1

    def nv(name):
        nonlocal index
        index += 1
        return f'<p:cNvPr id="{index}" name={quoteattr(name)}/>'

    def transform(b, group=False):
        x, y, w, h = [round(value * scale * 12700) for value in (b.x, b.y, b.w, b.h)]
        off = f'x="{x}" y="{y}"'
        ext = f'cx="{max(w, 1)}" cy="{max(h, 1)}"'
        child = f"<a:chOff {off}/><a:chExt {ext}/>" if group else ""
        return f"<a:xfrm><a:off {off}/><a:ext {ext}/>{child}</a:xfrm>"

    def output_box(m):
        if m.text:
            extra = min(8, m.size * 0.18)
            return Box(
                m.box.x - extra,
                m.box.cy - 0.67 * m.size,
                m.box.w + 2 * extra,
                1.34 * m.size,
            )
        return m.box

    def shape(m, name):
        if m.text:
            payload = _text(m, scale)
            geom = '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            fill = "<a:noFill/>"
            textbox = ' txBox="1"'
        else:
            payload = ""
            geom = _path(m)
            fill = _solid(m.fill, m.opacity)
            textbox = ""
        ln = (
            f'<a:ln w="{max(1, round(m.width * scale * 12700))}" cap="rnd">'
            f"{_solid(m.stroke, m.opacity)}<a:round/></a:ln>"
            if m.stroke
            else "<a:ln><a:noFill/></a:ln>"
        )
        return (
            f"<p:sp><p:nvSpPr>{nv(name)}<p:cNvSpPr{textbox}/><p:nvPr/></p:nvSpPr>"
            f"<p:spPr>{transform(output_box(m))}{geom}{fill}{ln}</p:spPr>{payload}</p:sp>"
        )

    def shapes():
        for obj in checked(scene.layers):
            # The separator preserves the authored ID even without a label.
            name = obj.id + "  ·  " + obj.label[:112]
            if len(obj.marks) == 1:
                yield shape(obj.marks[0], name)
            elif obj.marks:
                b = union(output_box(m) for m in obj.marks)
                yield f"<p:grpSp><p:nvGrpSpPr>{nv(name)}<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>"
                yield f"<p:grpSpPr>{transform(b, True)}</p:grpSpPr>"
                for m in checked(obj.marks, 64):
                    yield shape(m, m.name)
                yield "</p:grpSp>"

    with (
        ZipFile(shell) as base,
        ZipFile(path, "w", ZIP_DEFLATED, compresslevel=4) as target,
    ):
        for name in base.namelist():
            data = base.read(name)
            if name != "ppt/slides/slide1.xml":
                target.writestr(name, data)
                continue
            head, end, tail = data.partition(b"</p:spTree>")
            if not end or end in tail:
                raise ValueError("Unknown PowerPoint template")
            # Compress incrementally. Large compound paths need only one shape in memory.
            with BufferedWriter(target.open(name, "w"), 128 * 1024) as stream:
                stream.write(head)
                for fragment in shapes():
                    stream.write(fragment.encode())
                stream.write(end + tail)


@lru_cache(maxsize=12)
def _pdf_font(family, bold):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFError, TTFont

    file, _, _ = typeface(family, bold)
    key = "SV-" + family + ("-Bold" if bold else "")
    try:
        pdfmetrics.registerFont(TTFont(key, file, subfontIndex=0))
        return key
    except (TTFError, ValueError):
        if family != "cjk":
            raise
        # Some system CJK collections are CFF. Use a standard CID font for PDF.
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont

        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        return "STSong-Light"


def write_pdf(scene: Scene, path: Path, *, width_mm: float | None = None):
    checkpoint()
    from reportlab.lib.colors import HexColor
    from reportlab.pdfbase.pdfdoc import PDFZCompress
    from reportlab.pdfgen.canvas import Canvas

    width, height, unit = points_size(scene, width_mm=width_mm)
    # Use binary Flate directly. ReportLab's page preset also wraps compressed
    # data in ASCII85. Keep the choice local to this document for parallel runs.
    c = Canvas(str(path), pagesize=(width, height), pageCompression=0, invariant=1)
    c._doc.defaultStreamFilters = [PDFZCompress]
    c.setTitle(scene.title)
    c.setAuthor("Sci Vector")
    c.setLineCap(1)
    c.setLineJoin(1)
    for layer in checked(scene.layers):
        for m in checked(layer.marks, 64):
            if m.fill:
                c.setFillColor(HexColor("#" + m.fill))
                c.setFillAlpha(m.opacity)
            if m.stroke:
                c.setStrokeColor(HexColor("#" + m.stroke))
                c.setStrokeAlpha(m.opacity)
                c.setLineWidth(unit * m.width)
            if m.text:
                c.setFont(_pdf_font(m.family, m.bold), m.size * unit)
                c.drawCentredString(
                    m.box.cx * unit, height - (m.box.cy + 0.348 * m.size) * unit, m.text
                )
            else:
                p = c.beginPath()
                for op in checked(m.ops, 4096):
                    if op[0] == "C":
                        _, (x, y), (u, v), (a, b) = op
                        p.curveTo(
                            x * unit,
                            height - y * unit,
                            u * unit,
                            height - v * unit,
                            a * unit,
                            height - b * unit,
                        )
                    elif op[0] == "Z":
                        p.close()
                    elif op[0] in ("M", "L"):
                        x, y = op[1]
                        move = p.moveTo if op[0] == "M" else p.lineTo
                        move(x * unit, height - y * unit)
                    else:
                        raise ValueError(f"Unsupported path command {op[0]}")
                c.drawPath(
                    p, stroke=int(bool(m.stroke)), fill=int(bool(m.fill)), fillMode=1
                )
    checkpoint()
    c.showPage()
    c.save()


def write_set(scene: Scene, folder: Path, *, svg: str | None = None):
    checkpoint()
    folder.mkdir(exist_ok=True, parents=True)
    if svg is None:
        svg = svg_text(scene)
    (folder / "figure.svg").write_text(svg, encoding="utf8")
    (folder / "figure.png").write_bytes(render_png(svg, scene.w))
    write_powerpoint(scene, folder / "figure.pptx")
    write_pdf(scene, folder / "figure.pdf")
    checkpoint()
