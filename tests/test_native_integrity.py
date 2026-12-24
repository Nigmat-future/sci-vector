"""A manual Office edit may change runs, slide order and connector sites separately."""

from pathlib import Path
from zipfile import ZipFile

import pytest
from harness.exports import write_powerpoint
from harness.graph import Graph
from harness.scene import Scene
from lxml import etree as ET
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Inches, Pt
from studio.delivery import deliver, sync
from studio.history import active, directory, index, start, update
from studio.native import import_slide
from studio.state import Sheet, Step
from test_object_edits import sample
from test_roundtrip import hand_edit


def begin(tmp_path: Path, deck):
    path = tmp_path / "input.pptx"
    deck.save(str(path))
    project = tmp_path / "project"
    start(project, import_slide(path), path)
    return project


def snapshot(project: Path):
    return directory(project, index(project).head) / "source.pptx"


def test_replace_one_rich_text_run_without_touching_next_paragraph(tmp_path: Path):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(2))
    box.name = "node-text"
    frame = box.text_frame
    a = frame.paragraphs[0].add_run()
    a.text = "Alpha"
    b = frame.paragraphs[0].add_run()
    b.text = "Beta"
    b.font.bold = True
    frame.add_paragraph().text = "DO NOT TOUCH"
    project = begin(tmp_path, deck)
    update(project, [Step(op="text", ids=("node-text",), mark=1, text="REPLACEMENT")])
    after = Presentation(snapshot(project)).slides[0].shapes[0].text_frame
    assert [p.text for p in after.paragraphs] == ["AlphaREPLACEMENT", "DO NOT TOUCH"]
    assert after.paragraphs[0].runs[1].font.bold


def test_native_group_resize_preserves_absolute_font_and_stroke_units(tmp_path: Path):
    drawing = Scene(1200, 720, "Physical type")
    pair = drawing.layer("node-pair", "node", "Pair")
    pair.line([(300, 240), (900, 240)], "F40F0F", width=20)
    pair.text("Scale", 600, 460, 102, "163DAD")
    src = tmp_path / "group.pptx"
    write_powerpoint(drawing, src)
    project = tmp_path / "project"
    start(project, import_slide(src, width=1200), src)
    update(project, [Step(op="scale", ids=("node-pair",), factor=0.5)])
    native = Presentation(snapshot(project)).slides[0].shapes[0].shapes
    assert native[0].line.width == Pt(8)
    assert native[1].text_frame.paragraphs[0].runs[0].font.size.pt == pytest.approx(
        40.8
    )
    reopened = import_slide(snapshot(project), width=1200).objects["node-pair"].marks
    assert reopened[0].width == pytest.approx(10)
    assert reopened[1].size == pytest.approx(51)


def test_native_text_scale_and_generated_opacity(tmp_path: Path):
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    box = slide.shapes.add_textbox(Inches(2), Inches(2), Inches(3), Inches(1))
    box.name = "node-text"
    box.text = "Original"
    box.text_frame.paragraphs[0].runs[0].font.size = Pt(20)
    project = begin(tmp_path, deck)
    update(project, [Step(op="scale", ids=("node-text",), factor=2)])
    after = Presentation(snapshot(project)).slides[0].shapes[0]
    assert after.text_frame.paragraphs[0].runs[0].font.size == Pt(40)
    other = tmp_path / "another"
    start(other, sample())
    update(
        other,
        [
            Step(op="opacity", ids=("title",), alpha=0.25),
            Step(op="text", ids=("title",), text="B"),
        ],
    )
    assert active(other).objects["title"].marks[0].opacity == 0.25
    path = tmp_path / "generated.pptx"
    write_powerpoint(active(other).visible(), path)
    assert import_slide(path).objects["title"].marks[0].opacity == pytest.approx(0.25)


def test_generated_bare_id_and_lock_survive_sync(tmp_path: Path):
    s = Scene(1000, 500, "Demo")
    s.layer("keep", "node", "").oval(90, 90, 40, 40, "FA9300")
    s.layer("other", "node", "Other").oval(520, 100, 40, 40, "E30340")
    project = tmp_path / "source"
    start(project, Sheet(graph=Graph.model_validate(s), locked=frozenset({"keep"})))
    deliver(project, tmp_path / "export")
    ppt = tmp_path / "export/figure.pptx"
    hand_edit(ppt, "other")
    sync(project, ppt)
    assert "keep" in active(project).locked
    assert "keep" in active(project).objects


def test_preserve_correct_slide_when_presentation_order_changes(tmp_path: Path):
    deck = Presentation()
    for name in ("One", "Two"):
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1))
        box.text = name
    project = begin(tmp_path, deck)
    deliver(project, tmp_path / "export")
    ppt = tmp_path / "export/figure.pptx"
    external = Presentation(ppt)
    external.slides[0].shapes[0].text = "Modified one"
    ids = external.slides._sldIdLst
    ids.insert(0, ids[-1])
    external.save(str(ppt))
    sync(project, ppt)
    assert active(project).native.slide == 2
    assert [
        m.text for o in active(project).graph.layers for m in o.marks if m.text
    ] == ["Modified one"]
    assert Presentation(snapshot(project)).slides[0].shapes[0].text == "Two"


def test_wrong_base_and_wrong_project_refused_even_without_checkout_file(
    tmp_path: Path,
):
    project = tmp_path / "project"
    other = tmp_path / "other"
    for folder in [project, other]:
        start(folder, sample())
    deliver(project, tmp_path / "output")
    deck = tmp_path / "output/figure.pptx"
    (deck.parent / "checkout.json").unlink()
    hand_edit(deck, "receptor-1")
    update(project, [Step(op="recolor", ids=("receptor-3",), color="FF0000")])
    with pytest.raises(ValueError, match="revision"):
        sync(project, deck, base_revision=2)
    with pytest.raises(ValueError, match="project"):
        sync(other, deck, base_revision=1)
    sync(project, deck)
    assert active(project).objects["receptor-3"].marks[0].fill == "FF0000"


def diagram():
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    for i in (1, 2, 3):
        box = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(2 * i), Inches(2), Inches(1), Inches(1)
        )
        box.name = f"node-{i}"
    connector = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(3), Inches(2.5), Inches(4), Inches(2.5)
    )
    connector.name = "edge-1"
    connector.begin_connect(slide.shapes[0], 3)
    connector.end_connect(slide.shapes[1], 1)
    return deck


def test_native_connector_is_still_attached_after_moving_node(tmp_path: Path):
    project = begin(tmp_path, diagram())
    update(project, [Step(op="move", ids=("node-1",), dx=-20, dy=37)])
    with ZipFile(snapshot(project)) as z:
        slide = ET.fromstring(z.read("ppt/slides/slide1.xml"))
        assert slide.find(".//{*}cxnSp") is not None
    reread = import_slide(snapshot(project)).objects["edge-1"]
    assert (reread.source, reread.target) == ("node-1", "node-2")
    shape = Presentation(snapshot(project)).slides[0].shapes[3]
    assert shape.begin_x < Inches(3)
    assert shape.begin_y > Inches(2.5)
    assert shape.end_x == Inches(4)


def test_native_reconnect_in_powerpoint_keeps_new_endpoint(tmp_path: Path):
    project = begin(tmp_path, diagram())
    deliver(project, tmp_path / "export")
    ppt = tmp_path / "export/figure.pptx"
    external = Presentation(ppt)
    shapes = external.slides[0].shapes
    shapes[-1].end_connect(shapes[2], 1)
    external.save(str(ppt))
    sync(project, ppt)
    assert active(project).objects["edge-1"].target == "node-3"
    update(project, [Step(op="delete", ids=("node-2",))])
    assert "edge-1" in import_slide(snapshot(project)).objects


def test_single_site_connector_respects_flips_scale_and_locks(tmp_path: Path):
    deck = diagram()
    edge = deck.slides[0].shapes[-1]._element
    end = edge.find(".//{*}endCxn")
    end.getparent().remove(end)
    project = begin(tmp_path, deck)
    update(project, [Step(op="scale", ids=("node-1",), factor=2)])
    assert Presentation(snapshot(project)).slides[0].shapes[-1].begin_x == Inches(3.5)
    update(project, [Step(op="move", ids=("node-1",), dx=320)])
    shape = Presentation(snapshot(project)).slides[0].shapes[-1]
    assert shape.begin_x == Inches(5.5)
    assert shape.end_x == Inches(4)
    assert index(project).current.dependent == ("edge-1",)
    update(project, [Step(op="lock", ids=("edge-1",))])
    with pytest.raises(ValueError, match="edge-1"):
        update(project, [Step(op="move", ids=("node-1",), dx=-100)])


def test_editing_a_caption_preserves_the_locked_route():
    from studio.edit import apply

    sheet = apply(sample(), [Step(op="lock", ids=("edge-1",))]).sheet
    result = apply(
        sheet, [Step(op="text", ids=("receptor-1",), text="New caption", mark=2)]
    )
    assert result.changed == ("receptor-1",)
    assert result.sheet.objects["edge-1"] is sheet.objects["edge-1"]
    assert result.sheet.revised == {"receptor-1"}
