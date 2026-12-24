"""Layout commands expand to ordinary moves in the same atomic edit."""

from itertools import pairwise

import pytest
from harness.graph import Graph
from harness.scene import Box, Scene, union
from studio.edit import apply
from studio.language import parse
from studio.state import EditError, Sheet
from test_object_edits import sample


def row():
    scene = Scene(800, 600, "Offset centres")
    for i, box in enumerate(
        [Box(40, 10, 40, 30), Box(230, 100, 100, 60), Box(560, 400, 60, 120)], 1
    ):
        layer = scene.layer(f"node-{i}", "node", f"Receptor {i}")
        layer.rect(box, "408060")
        layer.frame = layer.bounds
    return Sheet(graph=Graph.model_validate(scene))


def boxes(sheet):
    return [obj.layer().bounds for obj in sheet.graph.layers]


@pytest.mark.parametrize(
    ("prompt", "attribute", "value"),
    [
        ("Align all receptors to the left", "x", 40),
        ("Right-align all receptors", "right", 620),
        ("Align the selected objects to the top edge", "y", 10),
        ("把所有受体底部对齐", "bottom", 520),
        ("Align all nodes horizontally", "cy", 265),
        ("将所有受体垂直对齐", "cx", 330),
    ],
)
def test_align_against_the_group_bounds(prompt, attribute, value):
    sheet = row()
    steps = parse(sheet, prompt, list(sheet.objects))
    assert all(s.op == "move" for s in steps)
    after = boxes(apply(sheet, steps).sheet)
    assert all(getattr(box, attribute) == pytest.approx(value) for box in after)


@pytest.mark.parametrize(
    ("prompt", "axis", "gap"),
    [
        ("Distribute all receptors evenly horizontally", "x", None),
        ("Space all receptors vertically evenly", "y", None),
        ("将所有受体水平等间距分布", "x", None),
        ("把所有受体垂直均匀排列", "y", None),
        ("Space all nodes 12 px apart horizontally", "x", 12),
        ("Space all nodes vertically with a 25 px gap", "y", 25),
        ("Set horizontal spacing between all nodes to 14.5 pixels", "x", 14.5),
        ("将所有受体的垂直间距设为18像素", "y", 18),
    ],
)
def test_spacing_is_between_ink_edges_and_keeps_order(prompt, axis, gap):
    sheet = row()
    result = apply(sheet, parse(sheet, prompt))
    after = boxes(result.sheet)
    assert after[0] == boxes(sheet)[0]
    if gap is None:
        assert result.changed == ("node-2",)
        assert after[-1] == boxes(sheet)[-1]
    gaps = [
        b.x - a.right if axis == "x" else b.y - a.bottom for a, b in pairwise(after)
    ]
    assert gaps == pytest.approx([gap if gap is not None else gaps[0]] * 2)


def test_layout_after_resizing_and_followup_after_partial_movement():
    sheet = row()
    steps = parse(
        sheet,
        "Enlarge node-1 by 50%, then distribute all receptors horizontally and make them blue.",
    )
    assert [s.op for s in steps] == ["scale", "move", "recolor"]
    assert steps[1].ids == ("node-2",)
    assert steps[2].ids == tuple(sheet.objects)
    a, b, c = boxes(apply(sheet, steps).sheet)
    assert b.x - a.right == pytest.approx(c.x - b.right)
    assert a.w == pytest.approx(60)


def test_center_translates_the_group_as_one():
    sheet = row()
    steps = parse(sheet, "Center all nodes on the canvas")
    assert len(steps) == 1 and steps[0].ids == tuple(sheet.objects)
    before = boxes(sheet)
    after = boxes(apply(sheet, steps).sheet)
    assert union(after).center == pytest.approx((400, 300))
    assert after[1].cx - after[0].cx == pytest.approx(before[1].cx - before[0].cx)
    assert parse(sheet, "把所有受体水平居中") == parse(
        sheet, "Centre all nodes horizontally"
    )
    assert parse(sheet, "Center all nodes vertically")[0].dx == 0


def test_omitted_layout_subject_refers_to_all_of_the_previous_group():
    sheet = row()
    steps = parse(
        sheet,
        "Align all receptors at the top and distribute evenly horizontally",
        ["node-3"],
    )
    a, b, c = boxes(apply(sheet, steps).sheet)
    assert a.y == b.y == c.y == 10
    assert b.x - a.right == pytest.approx(c.x - b.right)
    assert parse(sheet, "Center horizontally", ["node-1"])[0].dy == 0


def test_unsafe_or_indeterminate_layouts_fail():
    sheet = sample()
    for prompt in (
        "Distribute all receptors vertically",
        "Space receptor-1 and receptor-2 horizontally",
        "Align receptor-1 left",
        "Center edge-1",
        "Enlarge all receptors by 600%, distribute them horizontally",
    ):
        with pytest.raises(EditError):
            parse(sheet, prompt)
    locked = apply(sheet, parse(sheet, "Lock receptor-2")).sheet
    steps = parse(locked, "Recolour receptor-3 blue, then align all receptors left")
    with pytest.raises(EditError, match="receptor-2"):
        apply(locked, steps)
    assert locked.objects["receptor-3"] is sheet.objects["receptor-3"]


def test_layout_must_fit_the_existing_batch_limit():
    scene = Scene(800, 600, "Wide row")
    for i in range(66):
        box = Box(10 * i, 100, 7, 5)
        layer = scene.layer(f"node-{i}", "node", "Dot")
        layer.rect(box, "408060")
        layer.frame = box
    with pytest.raises(EditError, match="64"):
        parse(Sheet(graph=Graph.model_validate(scene)), "Align all nodes left")
