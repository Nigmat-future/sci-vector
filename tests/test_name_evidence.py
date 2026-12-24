"""A name reaches the shape its leader ends on, and a guessed name is put to the reader."""

from unittest.mock import patch

import pytest
from harness.graph import Graph
from harness.scene import typeface
from PIL import Image, ImageDraw, ImageFont
from reconstruction import reconstruct, select
from studio._evidence import name_evidence, weigh
from studio.edit import apply
from studio.language import Clarification, parse
from studio.panels import open_picture
from studio.state import EditError, Sheet, Step

MEMBRANE, BODY, NUCLEUS, GRAIN, INK = (
    "#0089AA",
    "#DCEFF2",
    "#1C818A",
    "#D88EBF",
    "#333345",
)
GRAINS = [(560, 130), (640, 330), (420, 380), (700, 210)]


def _word(draw, text, x, y, words):
    face = ImageFont.truetype(typeface()[0], 24)
    draw.text((x, y), text, anchor="rm", font=face, fill=INK)
    left, top, right, bottom = draw.textbbox((x, y), text, anchor="rm", font=face)
    box = [left - 2, top - 2, right + 2, bottom + 2]
    words.append({"text": text, "box": box, "confidence": 0.99})


def _cell(terminal="dot", grains=False):
    """Two labels point across a membrane, so its outline cuts both leaders."""
    image = Image.new("RGB", (820, 500), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((270, 40, 780, 460), fill=BODY, outline=MEMBRANE, width=6)
    draw.ellipse((470, 180, 590, 300), fill=NUCLEUS)
    for x, y in GRAINS:
        draw.ellipse((x - 14, y - 7, x + 14, y + 7), fill=GRAIN)
    words = []
    rows = [("Nucleus", 235, 520), ("Cytoplasm", 170, 400)]
    if grains:
        rows.append(("Mitochondrion", 380, 420))
    for text, y, tip in rows:
        _word(draw, text, 200, y, words)
        draw.line((206, y, tip, y), fill=INK, width=3)
        if terminal == "dot":
            draw.ellipse((tip - 6, y - 6, tip + 6, y + 6), fill=INK)
    return image, words


def _patched(words):
    return (
        patch("labels.detect", return_value=(words, [])),
        patch("reconstruction.recognition.refine", side_effect=lambda _, x, y: (x, y)),
    )


def _recover(tmp_path, image, words):
    path = tmp_path / "figure.png"
    image.save(path)
    detect, refine = _patched(words)
    with detect, refine:
        return reconstruct(path, ocr=True)


def _sheet(result):
    sheet = Sheet(graph=Graph.model_validate(result.scene))
    return sheet, weigh(result.report, sheet)


@pytest.mark.parametrize("terminal", ["dot", "plain"])
def test_a_leader_cut_by_an_outline_names_what_it_ends_on(tmp_path, terminal):
    result = _recover(tmp_path, *_cell(terminal))
    nucleus = select(result, point=(560, 270))[0]
    membrane = select(result, point=(526, 43))[0]
    assert result.scene.get(nucleus).label == "Nucleus"
    assert result.scene.get(membrane).label != "Nucleus"
    # The outline stays whole beneath the lines that crossed it.
    assert select(result, point=(272, 260)) == [membrane]
    assert select(result, point=(777, 260)) == [membrane]
    sheet, facts = _sheet(result)
    for prompt in ("把细胞核改成红色", "Make the nucleus red"):
        (step,) = parse(sheet, prompt, evidence=facts)
        assert step.ids == (nucleus,)


def test_a_dot_that_hides_a_small_target_names_nothing(tmp_path):
    result = _recover(tmp_path, *_cell(grains=True))
    label = next(w for w in result.report["labels"] if w["text"] == "Mitochondrion")
    assert label["association"] == "standalone"
    sheet, facts = _sheet(result)
    for prompt in ("Make all mitochondria blue", "把所有线粒体改成蓝色"):
        with pytest.raises(EditError, match="Only the lettering"):
            parse(sheet, prompt, evidence=facts)
    # Quoted wording still reaches the printed label itself.
    (step,) = parse(sheet, "把“Mitochondrion”改成蓝色", evidence=facts)
    assert step.ids == (label["id"],)


def test_an_arrowhead_is_not_taken_for_a_dot(tmp_path):
    image, words = _cell("plain")
    draw = ImageDraw.Draw(image)
    for _, y, tip in [("Nucleus", 235, 520), ("Cytoplasm", 170, 400)]:
        draw.polygon([(tip + 14, y), (tip - 8, y - 9), (tip - 8, y + 9)], fill=INK)
    assert not _recover(tmp_path, image, words).report["leaders"]


def _keyed():
    """A caption printed beside one of two like shapes, with no line between them."""
    image = Image.new("RGB", (640, 300), "white")
    draw = ImageDraw.Draw(image)
    for x in (120, 420):
        draw.ellipse((x, 60, x + 90, 150), fill="#317F8B")
    words = []
    _word(draw, "Kidney", 203, 178, words)
    return image, words


def test_a_name_from_nearby_text_asks_until_it_is_given(tmp_path):
    result = _recover(tmp_path, *_keyed())
    sheet, facts = _sheet(result)
    (key,) = facts.guessed
    assert sheet.objects[key].label == "Kidney"
    for prompt in ("Make the kidney red", "把肾改成红色"):
        with pytest.raises(Clarification) as caught:
            parse(sheet, prompt, evidence=facts)
        asked = caught.value
        assert asked.guessed and asked.candidates == (key,)
        steps = parse(sheet, prompt, clarifications={asked.key: key}, evidence=facts)
        assert steps[0].ids == (key,)
    # Pointing at the shape is an answer already.
    for prompt, chosen in ((f"Make {key} red", ()), ("Make it red", [key])):
        assert parse(sheet, prompt, chosen, evidence=facts)[0].ids == (key,)
    # A name given by the reader settles it.
    renamed = apply(sheet, parse(sheet, f"rename {key} to Left kidney")).sheet
    assert not weigh(result.report, renamed).guessed


def test_all_refuses_when_only_some_like_shapes_are_named(tmp_path):
    result = _recover(tmp_path, *_keyed())
    sheet, facts = _sheet(result)
    for prompt in ("Make all kidneys red", "把所有肾改成红色"):
        with pytest.raises(EditError, match="names 1 of 2 shapes that look alike"):
            parse(sheet, prompt, evidence=facts)
    twin = select(result, point=(465, 105))[0]
    named = apply(sheet, parse(sheet, f"rename {twin} to Kidney 2")).sheet
    (key,) = facts.guessed
    after = weigh(result.report, named)
    with pytest.raises(Clarification) as caught:
        parse(named, "Make all kidneys red", evidence=after)
    (step,) = parse(
        named,
        "Make all kidneys red",
        clarifications={caught.value.key: key},
        evidence=after,
    )
    assert set(step.ids) == {key, twin}


def test_a_word_on_the_page_is_not_the_shape_it_describes(tmp_path):
    image, words = _keyed()
    draw = ImageDraw.Draw(image)
    _word(draw, "Nucleoid", 580, 262, words)
    sheet, facts = _sheet(_recover(tmp_path, image, words))
    (caption,) = [o.id for o in sheet.objects.values() if o.label == "Nucleoid"]
    for prompt in ("Make the nucleoid red", "把Nucleoid改成红色"):
        with pytest.raises(EditError, match="Only the lettering uses that word"):
            parse(sheet, prompt, evidence=facts)
    for prompt in ('Make "Nucleoid" red', f"Make {caption} red"):
        assert parse(sheet, prompt, evidence=facts)[0].ids == (caption,)
    # A drawn figure has given names, so its words can be edited by name.
    assert parse(sheet, "Make the nucleoid red")[0].ids == (caption,)


def test_studio_reads_the_evidence_of_a_saved_picture(tmp_path):
    image, words = _keyed()
    source = tmp_path / "source.png"
    image.save(source)
    folder = tmp_path / "project"
    detect, refine = _patched(words)
    with detect, refine:
        open_picture(tmp_path, source, True, False, destination=folder)
    from studio.history import active, restore, update

    sheet = active(folder)
    assert len(name_evidence(folder, sheet).guessed) == 1
    assert not name_evidence(folder, sheet.model_copy(update={"reference": ""})).guessed
    (key,) = name_evidence(folder, sheet).guessed
    steps = [Step(op="recolor", ids=(key,), color="C03030")]
    update(folder, steps, confirmed=[key])
    assert not name_evidence(folder, active(folder)).guessed
    restore(folder, "undo")
    assert name_evidence(folder, active(folder)).guessed == {key}
    next(folder.rglob("review.json")).write_text("[]", encoding="utf8")
    assert not name_evidence(folder, sheet).guessed
