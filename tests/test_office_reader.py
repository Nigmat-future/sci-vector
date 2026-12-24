"""The reader is independent of Office, ZIP order, and the original page index."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.exports import render_png, svg_text
from office_reader import read_slide

P = "http://schemas.openxmlformats.org/presentationml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = f'xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"'
PART = "ppt/parts/my slide.xml"
RED = '<a:solidFill><a:srgbClr val="CE1234"/></a:solidFill>'
RECT = '<a:prstGeom prst="rect"/>'


def rels(*items):
    return (
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        + "".join(
            f'<Relationship Id="{rid}" Type="{R}/{kind}" Target="{target}" {attrs}/>'
            for rid, kind, target, attrs in items
        )
        + "</Relationships>"
    )


def xfrm(x=0, y=0, w=100000, h=100000, attrs="", kids=""):
    return f'<a:xfrm {attrs}><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/>{kids}</a:xfrm>'


def shape(num=2, name="Test", *, geom=RECT, fill=RED, xf=None, body="", hidden=0):
    return (
        f'<p:sp><p:nvSpPr><p:cNvPr id="{num}" name="{name}" hidden="{hidden}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        f"<p:spPr>{xfrm() if xf is None else xf}{geom}{fill}</p:spPr>{body}</p:sp>"
    )


def group(num, name, xf, items):
    return f'<p:grpSp><p:nvGrpSpPr><p:cNvPr id="{num}" name="{name}"/></p:nvGrpSpPr><p:grpSpPr>{xf}</p:grpSpPr>{items}</p:grpSp>'


def page(items="", bg="", tail=""):
    return f'<p:sld {NS}><p:cSld name="Slide title">{bg}<p:spTree><p:nvGrpSpPr/><p:grpSpPr/>{items}</p:spTree></p:cSld>{tail}</p:sld>'


def png(color):
    stream = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(stream, format="PNG")
    return stream.getvalue()


class ReaderTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "fixture.pptx"

    def deck(self, items="", *, bg="", tail="", parts=None):
        # The first slide in p:sldIdLst has neither the lowest ID nor a
        # conventional filename. The archive's slide1.xml entry comes first.
        content = {
            "_rels/.rels": rels(
                ("office", "officeDocument", "/ppt/presentation.xml", "")
            ),
            "ppt/presentation.xml": f'<p:presentation {NS}><p:sldIdLst><p:sldId id="312" r:id="B"/><p:sldId id="257" r:id="A"/></p:sldIdLst><p:sldSz cx="1000000" cy="500000"/></p:presentation>',
            "ppt/_rels/presentation.xml.rels": rels(
                ("A", "slide", "slides/slide1.xml", ""),
                ("B", "slide", "parts/my%20slide.xml", ""),
            ),
            "ppt/slides/slide1.xml": page(shape(77, "Second slide")),
            PART: page(items, bg, tail),
        }
        with ZipFile(self.path, "w", ZIP_DEFLATED) as archive:
            for key, value in (content | (parts or {})).items():
                archive.writestr(key, value)
        return self.path

    def test_order_native_ids_hidden_shapes_and_page(self):
        path = self.deck(
            shape(42, "node-cell  ·  Main cell")
            + shape(91, "node-cell · Repeat")
            + shape(99, "0736  Membrane receptor")
            + shape(103, "Hidden", hidden=1)
            + shape(104, "edge-2")
            + shape(105, "Nothing", fill="<a:noFill/>"),
            bg=f"<p:bg><p:bgPr>{RED}</p:bgPr></p:bg>",
        )
        before = path.read_bytes()
        result = read_slide(path, width=832)
        self.assertEqual(result.part, PART)
        self.assertEqual(result.count, 2)
        self.assertEqual(result.page_emu, (1000000, 500000))
        self.assertEqual((result.scene.w, result.scene.h), (832, 416))
        self.assertEqual(result.scene.title, "Slide title")
        self.assertEqual(
            result.shape_ids,
            {"node-cell": 42, "node-cell-2": 91, "ppt-99": 99, "edge-2": 104},
        )
        self.assertEqual(result.scene.layers[0].marks[0].fill, "CE1234")
        self.assertEqual(result.scene.get("node-cell").label, "Main cell")
        self.assertEqual(result.scene.get("ppt-99").label, "0736  Membrane receptor")
        second = read_slide(path, 2)
        self.assertEqual(second.part, "ppt/slides/slide1.xml")
        self.assertEqual(second.scene.w, 1600)
        self.assertEqual(second.shape_ids, {"ppt-77": 77})
        self.assertEqual(path.read_bytes(), before)
        for index in (0, -2, True, 1.2, 3):
            with self.subTest(index=index), self.assertRaises(ValueError):
                read_slide(path, index)
        for width in (0, -1, True, 2.5, 40000, 20000):
            with self.subTest(width=width), self.assertRaises(ValueError):
                read_slide(path, width=width)

    def test_nested_group_nonzero_child_origin_flips_and_rotation(self):
        top = xfrm(
            100000,
            100000,
            400000,
            200000,
            'rot="5400000" flipH="1"',
            '<a:chOff x="10000" y="20000"/><a:chExt cx="200000" cy="100000"/>',
        )
        inner = xfrm(
            30000,
            30000,
            80000,
            40000,
            'flipV="true"',
            '<a:chOff x="0" y="0"/><a:chExt cx="80000" cy="40000"/>',
        )
        item = shape(77, "Inside", xf=xfrm(10000, 5000, 30000, 20000))
        result = read_slide(
            self.deck(
                group(510, "node-main · Outer", top, group(511, "Inner", inner, item))
            ),
            width=1000,
        )
        self.assertEqual(result.shape_ids, {"node-main": 510})
        layer = result.scene.get("node-main")
        self.assertEqual(layer.frame.coords(), [200, 0, 200, 400])
        self.assertEqual(layer.marks[0].name, "Inside")
        self.assertEqual(layer.marks[0].box.coords(), [310, 280, 40, 60])
        for op, expected in zip(
            layer.marks[0].ops, [(310, 340), (310, 280), (350, 280), (350, 340)]
        ):
            for a, b in zip(op[1], expected):
                self.assertAlmostEqual(a, b)

    def test_curves_guides_and_different_alphas(self):
        geom = """
        <a:custGeom><a:gdLst><a:gd name="end" fmla="val 90"/></a:gdLst>
        <a:pathLst><a:path w="100" h="100">
          <a:moveTo><a:pt x="0" y="0"/></a:moveTo>
          <a:quadBezTo><a:pt x="0" y="90"/><a:pt x="end" y="90"/></a:quadBezTo>
          <a:arcTo wR="10" hR="10" stAng="5400000" swAng="5400000"/><a:close/>
        </a:path><a:path w="100" h="100" stroke="0">
          <a:moveTo><a:pt x="0" y="0"/></a:moveTo>
          <a:cubicBezTo><a:pt x="1" y="2"/><a:pt x="3" y="4"/><a:pt x="5" y="6"/></a:cubicBezTo>
        </a:path></a:pathLst></a:custGeom>"""
        paint = """
        <a:solidFill><a:srgbClr val="789ABC"><a:alpha val="80000"/><a:alphaMod val="50000"/></a:srgbClr></a:solidFill>
        <a:ln w="3000"><a:solidFill><a:srgbClr val="DEDEDE"><a:alpha val="75000"/></a:srgbClr></a:solidFill></a:ln>"""
        result = read_slide(self.deck(shape(6, geom=geom, fill=paint)), width=1000)
        fill, stroke, curve = result.scene.get("ppt-6").marks
        self.assertEqual((fill.fill, fill.stroke, fill.opacity), ("789ABC", None, 0.4))
        self.assertEqual(
            (stroke.stroke, stroke.width, stroke.opacity), ("DEDEDE", 3, 0.75)
        )
        self.assertEqual(fill.ops[1], ("C", (0, 60), (30, 90), (90, 90)))
        self.assertEqual(fill.ops[2][0], "C")
        self.assertAlmostEqual(fill.ops[2][-1][0], 80)
        self.assertAlmostEqual(fill.ops[2][-1][1], 80)
        self.assertEqual(curve.ops[1], ("C", (1, 2), (3, 4), (5, 6)))
        self.assertFalse(result.warnings)

    def test_runs_line_breaks_and_escaped_text_stay_editable(self):
        body = """
        <p:txBody><a:bodyPr wrap="none" anchor="ctr" lIns="0" rIns="0" tIns="0" bIns="0"/><a:p>
          <a:pPr algn="ctr"><a:defRPr sz="1200"/></a:pPr>
          <a:r><a:rPr b="1"><a:solidFill><a:srgbClr val="0044EE"/></a:solidFill><a:latin typeface="Georgia"/></a:rPr><a:t>A &amp; B</a:t></a:r>
          <a:br/><a:r><a:rPr sz="900" baseline="25000"/><a:t>&lt;edit&gt;</a:t></a:r>
        </a:p></p:txBody>"""
        result = read_slide(
            self.deck(
                shape(
                    5,
                    "TextBox 1",
                    xf=xfrm(w=800000, h=400000),
                    fill="<a:noFill/>",
                    body=body,
                )
            ),
            width=1000,
        )
        layer = result.scene.get("ppt-5")
        self.assertEqual(layer.label, "A & B <edit>")
        first, second = layer.marks
        self.assertEqual(
            (first.text, first.bold, first.family, first.fill),
            ("A & B", True, "serif", "0044EE"),
        )
        self.assertEqual(first.owner, layer.id)
        self.assertAlmostEqual(first.box.cx, 400)
        self.assertAlmostEqual(first.size, 152.4)
        self.assertLess(first.box.cy, second.box.cy)
        self.assertLess(second.size, first.size)
        self.assertIn("&lt;edit&gt;", svg_text(result.scene))

    def test_connector_anchors_and_arrowheads(self):
        connector = f"""
        <p:cxnSp><p:nvCxnSpPr><p:cNvPr id="8" name="Connector"/>
          <p:cNvCxnSpPr><a:stCxn id="2" idx="0"/><a:endCxn id="4" idx="2"/></p:cNvCxnSpPr>
        </p:nvCxnSpPr><p:spPr>{xfrm(100000, 50000, 300000, 0, 'flipH="1"')}
        <a:prstGeom prst="straightConnector1"/><a:ln w="4000">{RED}<a:headEnd type="oval"/><a:tailEnd type="triangle"/></a:ln></p:spPr></p:cxnSp>"""
        result = read_slide(
            self.deck(shape(2) + connector + shape(4, xf=xfrm(x=400000))), width=1000
        )
        layer = result.scene.get("ppt-8")
        self.assertEqual(
            (layer.role, layer.source, layer.target), ("edge", "ppt-2", "ppt-4")
        )
        self.assertEqual(len(layer.marks), 3)
        self.assertEqual(layer.marks[0].ops, [("M", (400, 50)), ("L", (100, 50))])
        self.assertEqual(layer.marks[2].fill, "CE1234")

    def test_template_background_theme_and_placeholders(self):
        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[0])
        slide.shapes.title.text = "A real placeholder"
        box = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(2), Inches(4), Inches(3), Inches(1)
        )
        box.text = "Live run"
        connector = slide.shapes.add_connector(
            MSO_CONNECTOR.STRAIGHT, Inches(4), Inches(6), Inches(5), Inches(6)
        )
        connector.line.width = Pt(2)
        deck.save(self.path)
        result = read_slide(self.path)
        marks = [m for layer in result.scene.layers for m in layer.marks]
        self.assertEqual(
            {m.text for m in marks if m.text}, {"A real placeholder", "Live run"}
        )
        self.assertGreater(
            next(m.box.cx for m in marks if m.text == "A real placeholder"), 400
        )
        rect = result.scene.get(f"ppt-{box.shape_id}")
        self.assertTrue(
            any(m.fill and any(op[0] == "C" for op in m.ops) for m in rect.marks)
        )
        self.assertTrue(result.scene.get(f"ppt-{connector.shape_id}").marks[0].stroke)
        self.assertEqual(result.scene.layers[0].marks[0].fill, "FFFFFF")

    def test_mask_picture_chart_and_unsupported_geometry_are_explicit(self):
        mask = '<a:blipFill><a:blip r:embed="img"/></a:blipFill>'
        linked = '<a:blipFill><a:blip r:embed="ext"/></a:blipFill>'
        pic = f'<p:pic><p:nvPicPr><p:cNvPr id="4" name="My picture"/></p:nvPicPr><p:spPr>{xfrm()}</p:spPr></p:pic>'
        chart = f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="5" name="Chart"/></p:nvGraphicFramePr>{xfrm().replace("a:xfrm", "p:xfrm")}</p:graphicFrame>'
        parts = {
            "ppt/parts/_rels/my slide.xml.rels": rels(
                ("img", "image", "../media/color.png", ""),
                ("ext", "image", "file:///C:/never.png", 'TargetMode="External"'),
            ),
            "ppt/media/color.png": png("#2288EE"),
        }
        items = (
            shape(2, fill=mask)
            + shape(3, fill=linked)
            + pic
            + chart
            + shape(6, geom='<a:prstGeom prst="novel"/>')
        )
        result = read_slide(self.deck(items, parts=parts))
        self.assertEqual(result.scene.get("ppt-2").marks[0].fill, "2288EE")
        self.assertEqual(result.scene.get("ppt-3").marks[0].fill, "BBC6D3")
        self.assertEqual(
            [len(result.scene.get(f"ppt-{k}").marks) for k in (4, 5, 6)], [2, 2, 2]
        )
        self.assertEqual(len(result.warnings), 5)

    def test_malformed_or_external_slide_never_resolves(self):
        for target, attrs in (
            ("https://invalid.example/slide.xml", 'TargetMode="External"'),
            ("../../slide.xml", ""),
            ("//share/slide.xml", ""),
            ("C:/slide.xml", ""),
            ("missing.xml", ""),
        ):
            with self.subTest(target=target), self.assertRaises(ValueError):
                read_slide(
                    self.deck(
                        parts={
                            "ppt/_rels/presentation.xml.rels": rels(
                                ("B", "slide", target, attrs)
                            )
                        }
                    )
                )
        self.path.write_bytes(b"bogus")
        with self.assertRaisesRegex(ValueError, "ZIP"):
            read_slide(self.path)

    def test_slide_colour_override_and_part_local_image_ids(self):
        image = '<a:blipFill><a:blip r:embed="img"/></a:blipFill>'
        theme = '<a:solidFill><a:schemeClr val="accent1"><a:alpha val="50000"/></a:schemeClr></a:solidFill>'
        layout = f"<p:sldLayout {NS}><p:cSld><p:bg><p:bgPr>{image}</p:bgPr></p:bg><p:spTree/></p:cSld></p:sldLayout>"
        parts = {
            "ppt/parts/_rels/my slide.xml.rels": rels(
                ("layout", "slideLayout", "../layouts/l.xml", ""),
                ("img", "image", "../media/one.png", ""),
            ),
            "ppt/layouts/l.xml": layout,
            "ppt/layouts/_rels/l.xml.rels": rels(
                ("img", "image", "../media/two.png", "")
            ),
            "ppt/media/one.png": png("#2266EE"),
            "ppt/media/two.png": png("#BB4488"),
        }
        tail = '<p:clrMapOvr><a:overrideClrMapping accent1="accent2"/></p:clrMapOvr>'
        result = read_slide(
            self.deck(
                shape(2, fill=image) + shape(3, fill=theme), tail=tail, parts=parts
            )
        )
        self.assertEqual(result.scene.layers[0].marks[0].fill, "BB4488")
        self.assertEqual(result.scene.get("ppt-2").marks[0].fill, "2266EE")
        colour = result.scene.get("ppt-3").marks[0]
        self.assertEqual((colour.fill, colour.opacity), ("C0504D", 0.5))
        self.assertEqual(result.shape_ids, {"ppt-2": 2, "ppt-3": 3})

    def test_gradient_bands_and_transformed_primitives(self):
        stops = '<a:gsLst><a:gs pos="0"><a:srgbClr val="000000"/></a:gs><a:gs pos="100000"><a:srgbClr val="FFFFFF"/></a:gs></a:gsLst>'
        linear = f'<a:gradFill>{stops}<a:lin ang="0" scaled="0"/></a:gradFill>'
        radial = f'<a:gradFill>{stops}<a:path path="circle"><a:fillToRect l="50000" t="50000"/></a:path></a:gradFill>'
        primitives = [
            "ellipse",
            "roundRect",
            "triangle",
            "diamond",
            "star5",
            "rightArrow",
            "leftRightArrow",
            "chevron",
            "hexagon",
            "donut",
            "arc",
            "pie",
            "chord",
        ]
        content = shape(2, fill=linear, xf=xfrm(w=1000000, h=500000))
        for n, kind in enumerate(primitives, 3):
            content += shape(
                n,
                geom=f'<a:prstGeom prst="{kind}"/>',
                fill=radial if kind == "ellipse" else RED,
                xf=xfrm(100000, 100000, 300000, 300000, 'rot="1200000"'),
            )
        result = read_slide(self.deck(content), width=1000)
        self.assertEqual(len(result.shape_ids), len(primitives) + 1)
        self.assertEqual(len(result.scene.layers), len(result.shape_ids))
        self.assertEqual(len(result.warnings), 1)
        self.assertGreater(len(result.scene.get("ppt-3").marks), 1)
        with Image.open(io.BytesIO(render_png(svg_text(result.scene), 1000))) as image:
            self.assertLess(image.getpixel((20, 450))[0], 32)
            self.assertGreater(image.getpixel((960, 450))[0], 220)

    def test_alternate_content_uses_one_representation(self):
        mc = "http://schemas.openxmlformats.org/markup-compatibility/2006"
        item = f'<mc:AlternateContent xmlns:mc="{mc}"><mc:Choice Requires="foo">{shape(7)}</mc:Choice><mc:Fallback>{shape(8)}</mc:Fallback></mc:AlternateContent>'
        result = read_slide(self.deck(item))
        self.assertEqual(result.shape_ids, {"ppt-8": 8})
        self.assertIn("AlternateContent", result.warnings[0])

    def test_strict_namespace_and_invalid_id_collisions(self):
        strict = page(
            shape(4, "edge-A · title")
            + shape(4, "edge-A · another")
            + shape(9, "99 bad:id · Label")
        )
        strict = strict.replace(
            P, "http://purl.oclc.org/ooxml/presentationml/main"
        ).replace(A, "http://purl.oclc.org/ooxml/drawingml/main")
        result = read_slide(self.deck(parts={PART: strict}))
        self.assertEqual(result.shape_ids, {"edge-A": 4, "edge-A-2": 4, "ppt-9": 9})
        self.assertIn("Duplicate", result.warnings[0])
        self.assertEqual(result.scene.get("ppt-9").label, "99 bad:id · Label")

    def test_xml_limits_and_unsafe_entities(self):
        dtd = '<!DOCTYPE p:sld [<!ENTITY a SYSTEM "file:///never-read">]>'
        for raw in (
            dtd + page(),
            (dtd + page()).encode("utf-16"),
            "<p:sld " + NS + ">" + "<x>" * 96 + "</x>" * 96 + "</p:sld>",
            page("<broken>"),
        ):
            with self.subTest(kind=type(raw)), self.assertRaises(ValueError):
                read_slide(self.deck(parts={PART: raw}))
        with self.assertRaisesRegex(ValueError, "size budget"):
            read_slide(
                self.deck(parts={"ppt/presentation.xml": b" " * (2 * 1024 * 1024 + 1)})
            )

    def test_image_budgets_and_bad_image_content(self):
        mask = '<a:blipFill><a:blip r:embed="texture"/></a:blipFill>'
        parts = {
            "ppt/parts/_rels/my slide.xml.rels": rels(
                ("texture", "image", "../media/x.png", "")
            )
        }
        huge_dimensions = bytearray(png("red"))
        huge_dimensions[16:20] = (999999).to_bytes(4, "big")
        for data in (b"invalid", bytes(huge_dimensions), b"0" * (4 * 1024 * 1024 + 1)):
            with self.subTest(size=len(data)):
                parts["ppt/media/x.png"] = data
                result = read_slide(self.deck(shape(2, fill=mask), parts=parts))
                self.assertEqual(result.scene.get("ppt-2").marks[0].fill, "BBC6D3")
                self.assertIn("placeholder", result.warnings[0])

    def test_other_slide_is_not_parsed_and_duplicate_zip_entries_are_rejected(self):
        path = self.deck(shape(7), parts={"ppt/slides/slide1.xml": b"not XML"})
        self.assertEqual(read_slide(path, 1).shape_ids, {"ppt-7": 7})
        with self.assertRaisesRegex(ValueError, "Invalid PPTX XML"):
            read_slide(path, 2)
        with self.assertWarns(UserWarning), ZipFile(path, "a") as archive:
            archive.writestr(PART, page(shape(15)))
        with self.assertRaisesRegex(ValueError, "Duplicate PPTX ZIP"):
            read_slide(path)

    def test_real_harness_ids_and_render(self):
        expected = {
            "cell-states": "node-tissue",
            "poster": "node-vesicle",
            "retrieval": "edge-5",
            "recognition": "node-igg",
        }
        for filename, ident in expected.items():
            with self.subTest(filename=filename):
                result = read_slide(ROOT / "docs/harness" / (filename + ".pptx"))
                self.assertEqual(
                    [l.id for l in result.scene.layers], list(result.shape_ids)
                )
                self.assertIn(ident, result.shape_ids)
                self.assertEqual(result.shape_ids["ground"], 2)
                self.assertFalse(result.warnings)
                self.assertEqual(max(result.scene.w, result.scene.h), 1600)
                self.assertTrue(any(m.text for m in result.scene.get("heading").marks))
                if filename == "retrieval":
                    svg = svg_text(result.scene)
                    self.assertEqual(len(ET.fromstring(svg).findall("{*}g")), 16)
                    with Image.open(io.BytesIO(render_png(svg, 400))) as image:
                        self.assertEqual(image.width, 400)
                        self.assertGreater(len(image.getcolors(1000000)), 100)


if __name__ == "__main__":
    unittest.main()
