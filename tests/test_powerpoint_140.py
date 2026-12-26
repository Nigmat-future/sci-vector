"""A full native return must retain protected slide content and reject a foreign base."""

from io import BytesIO
from zipfile import ZipFile

import test_workbench
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches

local = test_workbench.local
RAW = {"content-type": "application/octet-stream"}


def authored():
    from harness.exports import render_png

    ppt = Presentation()
    slide = ppt.slides.add_slide(ppt.slide_layouts[6])
    dims = [Inches(v) for v in (1, 1, 2, 1)]
    box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, *dims)
    box.name = "target"
    box.fill.solid()
    box.fill.fore_color.rgb = RGBColor(0x44, 0x77, 0x99)
    text = slide.shapes.add_textbox(Inches(4), Inches(1), Inches(3), Inches(1))
    text.name = "caption"
    text.text = "Original caption"
    tilted = slide.shapes.add_textbox(Inches(4), Inches(2), Inches(2), Inches(1))
    tilted.name = "tilted"
    tilted.text = "Side note"
    tilted.rotation = 37
    shadow = OxmlElement("a:effectLst")
    shadow.append(OxmlElement("a:softEdge"))
    shadow[0].set("rad", "15000")
    tilted._element.spPr.append(shadow)
    art = render_png(
        '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12"><circle cx="6" cy="6" r="4" fill="red"/></svg>',
        120,
    )
    slide.shapes.add_picture(BytesIO(art), Inches(1), Inches(3), Inches(1))
    chart = CategoryChartData()
    chart.categories = ["A", "B"]
    chart.add_series("Group", (1.0, 2.5))
    slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        Inches(4),
        Inches(4),
        Inches(4),
        Inches(2),
        chart,
    )
    buffer = BytesIO()
    ppt.save(buffer)
    return buffer.getvalue()


def test_full_deck_changes_and_foreign_checkout(local):
    def post(url, data):
        return local.post(url, content=data, headers=RAW)

    raw = authored()
    doc = post("/api/import?kind=pptx", raw)
    assert doc.is_success, doc.text[:200]
    path = "/api/projects/" + doc.json()["key"]

    def full(expected):
        resp = local.post(
            path + "/deliver", json=dict(mode="office", expected=expected)
        )
        assert resp.is_success, resp.text[:200]
        proof = resp.json()
        assert (
            proof["powerpoint"]["kind"] == "native" and proof["powerpoint"]["roundtrip"]
        )
        assert "checkout.json" in proof["files"]
        return local.get(proof["files"]["figure.pptx"]).content

    deck = Presentation(BytesIO(full(1)))
    box, caption = deck.slides[0].shapes[0], deck.slides[0].shapes[1]
    box.left += Inches(0.1)
    box.width += Inches(0.2)
    box.fill.fore_color.rgb = RGBColor(0x8B, 0x33, 0x55)
    caption.text = "Edited caption"
    manual = BytesIO()
    deck.save(manual)
    other = post("/api/import?kind=pptx", raw).json()
    wrong = post(
        "/api/projects/" + other["key"] + "/sync?expected=1", manual.getvalue()
    )
    assert wrong.status_code == 400
    result = post(path + "/sync?expected=1", manual.getvalue())
    assert result.is_success, result.text[:250]
    assert result.json()["revision"] == 2
    returned = full(2)
    shapes = Presentation(BytesIO(returned)).slides[0].shapes
    assert shapes[0].left == box.left and shapes[0].width == box.width
    assert str(shapes[0].fill.fore_color.rgb) == "8B3355"
    assert shapes[1].text == "Edited caption" and shapes[2].rotation == 37
    assert shapes[3].image.blob and shapes[4].has_chart
    with ZipFile(BytesIO(returned)) as z, ZipFile(manual) as source:
        assert b"softEdge" in z.read("ppt/slides/slide1.xml")
        assert all(
            z.read(n) == source.read(n)
            for n in source.namelist()
            if n.startswith(("ppt/media/", "ppt/charts/", "ppt/embeddings/"))
        )
    items = result.json()["objects"]
    layer = next(o["id"] for o in items if o["label"] == "target" or o["id"] == "target")
    crop = local.post(
        path + "/deliver", json=dict(mode="office", expected=2, only=[layer])
    ).json()
    assert not crop["powerpoint"]["roundtrip"] and "checkout.json" not in crop["files"]
    assert local.get(path).json()["revision"] == 2
