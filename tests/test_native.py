"""PowerPoint copy-on-write edits, including previous manual changes."""

import sys
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))


def authored(path: Path) -> None:
    deck = Presentation()
    one = deck.slides.add_slide(deck.slide_layouts[6])
    for i in (1, 2):
        shape = one.shapes.add_shape(
            MSO_SHAPE.OVAL, Inches(i * 2), Inches(2), Inches(1), Inches(2)
        )
        shape.name = f"node-{i}  ·  Receptor {i}"
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor.from_string("EE633D")
    box = one.shapes.add_textbox(Inches(2), Inches(0.4), Inches(5), Inches(0.6))
    box.text = "Before"
    box.name = "heading"
    box.text_frame.paragraphs[0].runs[0].font.size = Pt(21)
    one.notes_slide.notes_text_frame.text = "Manual note"
    two = deck.slides.add_slide(deck.slide_layouts[6])
    two.shapes.add_textbox(
        Inches(1), Inches(3), Inches(2), Inches(2)
    ).text = "Keep slide 2"
    deck.save(str(path))


def test_native_patch_preserves_untouched_slide_and_earlier_manual_edit(
    tmp_path: Path,
) -> None:
    from studio.history import active, start, update
    from studio.language import parse
    from studio.native import import_slide

    source = tmp_path / "source.pptx"
    authored(source)
    manual = Presentation(source)
    manual.slides[0].shapes[1].left = Inches(6)
    manual.save(str(source))
    raw = source.read_bytes()
    folder = tmp_path / "folder"
    start(folder, import_slide(source), source)
    sheet = active(folder)
    update(
        folder,
        parse(
            sheet, "recolor node-1 blue, move node-1 down 40, 把heading的文字改为审校后"
        ),
    )
    new = folder / "revisions/000002/source.pptx"
    assert source.read_bytes() == raw
    deck = Presentation(new)
    assert str(deck.slides[0].shapes[0].fill.fore_color.rgb) == "2459B6"
    assert deck.slides[0].shapes[0].top == Inches(2.25)
    assert deck.slides[0].shapes[1].left == Inches(6)
    assert deck.slides[0].shapes[2].text == "审校后"
    with ZipFile(new) as next_deck, ZipFile(source) as previous:
        assert [
            n for n in previous.namelist() if previous.read(n) != next_deck.read(n)
        ] == ["ppt/slides/slide1.xml"]
        original = previous.read("ppt/slides/slide1.xml")
        part = original.split(b"<p:sp>")[2].split(b"</p:sp>")[0]
        assert part in next_deck.read("ppt/slides/slide1.xml")


def test_group_copy_and_visibility_roundtrip(tmp_path: Path) -> None:
    from harness.exports import write_powerpoint
    from studio.history import active, directory, start, update
    from studio.language import parse
    from studio.native import import_slide
    from test_object_edits import drawing

    p = tmp_path / "group.pptx"
    write_powerpoint(drawing(), p)
    folder = tmp_path / "work"
    start(folder, import_slide(p), p)
    update(folder, parse(active(folder), "duplicate receptor-1, hide receptor-2"))
    two = directory(folder, 2) / "source.pptx"
    reloaded = import_slide(two)
    assert (
        "receptor-1-copy-1" in reloaded.objects and "receptor-2" not in reloaded.objects
    )
    with ZipFile(two) as z:
        tree = ET.fromstring(z.read("ppt/slides/slide1.xml"))
        ids = [item.get("id") for item in tree.iterfind(".//{*}cNvPr")]
        assert len(ids) == len(set(ids))
    update(folder, parse(active(folder), "show receptor-2, delete receptor-1-copy-1"))
    assert set(import_slide(directory(folder, 3) / "source.pptx").objects) == set(
        import_slide(p).objects
    )


def test_synthetic_background_cannot_be_silently_edited(tmp_path: Path) -> None:
    import pytest
    from studio.edit import apply
    from studio.native import import_slide
    from studio.state import Step

    p = tmp_path / "source.pptx"
    authored(p)
    deck = Presentation(p)
    deck.slides[0].background.fill.solid()
    deck.slides[0].background.fill.fore_color.rgb = RGBColor.from_string("EEFEFA")
    deck.save(str(p))
    sheet = import_slide(p)
    assert "ppt-background" in sheet.locked
    with pytest.raises(ValueError, match="background"):
        apply(sheet, [Step(op="unlock", ids=("ppt-background",))])


def test_native_duplicate_keeps_paint_at_time_of_copy(tmp_path: Path) -> None:
    from studio.history import active, directory, start, update
    from studio.language import parse
    from studio.native import import_slide

    p = tmp_path / "source.pptx"
    authored(p)
    folder = tmp_path / "work"
    start(folder, import_slide(p), p)
    update(folder, parse(active(folder), "duplicate node-1, recolor node-1 blue"))
    deck = Presentation(directory(folder, 2) / "source.pptx")
    assert str(deck.slides[0].shapes[-1].fill.fore_color.rgb) == "EE633D"
    assert str(deck.slides[0].shapes[0].fill.fore_color.rgb) == "2459B6"
