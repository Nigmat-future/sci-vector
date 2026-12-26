"""Local, explicit, non-destructive figure edits."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))

from harness.graph import Graph
from harness.routing import arrow
from harness.scene import Scene


def drawing() -> Scene:
    scene = Scene(900, 480, "Demo")
    for i, x in enumerate([150, 450, 750], 1):
        layer = scene.layer(f"receptor-{i}", "node", f"Membrane receptor {i}")
        layer.oval(x, 220, 42, 66, "862DB6" if i != 2 else "8C8D90")
        layer.oval(x, 210, 22, 23, "A84DD1" if i != 2 else "AAA8A7")
        layer.text(f"R{i}", x, 305, 18, "272229")
        layer.frame = layer.bounds
    edge = scene.layer("edge-1", "edge", "", source="receptor-1", target="receptor-2")
    arrow(edge, [(200, 220), (400, 220)], "234641", 4, 1)
    edge.frame = edge.bounds
    title = scene.layer("title", "title", "A")
    title.text("A", 800, 42, 20, "333333")
    title.frame = title.bounds
    return scene


def sample():
    from studio.state import Sheet

    return Sheet(graph=Graph.model_validate(drawing()))


def test_appearance_edits_reuse_only_immutable_coordinates():
    from studio.edit import apply
    from studio.state import Step

    original = sample()
    before = original.graph.model_dump_json()
    layer = original.objects["receptor-1"]
    for op, opts in [
        ("rename", {"text": "β"}),
        ("opacity", {"alpha": 0.5}),
        ("recolor", {"color": "AA6622"}),
    ]:
        step = Step(op=op, ids=(layer.id,), **opts)
        changed = apply(original, [step]).sheet
        current = changed.objects[layer.id]
        assert current != layer
        assert current.marks[0].ops is layer.marks[0].ops
        assert (
            Graph.model_validate_json(changed.graph.model_dump_json()) == changed.graph
        )
        assert original.graph.model_dump_json() == before


@pytest.mark.parametrize(
    ("text", "ids", "op"),
    [
        ("把所有紫色受体改成蓝色", ["receptor-1", "receptor-3"], "recolor"),
        ("将右侧受体放大 20%", ["receptor-3"], "scale"),
        ("Move receptor-2 right by 20 px", ["receptor-2"], "move"),
        (
            "Recolor all receptors #162DEC",
            ["receptor-1", "receptor-2", "receptor-3"],
            "recolor",
        ),
        ("删除右上角的文字", ["title"], "delete"),
        ("隐藏第二个受体", ["receptor-2"], "hide"),
        ("Rotate receptor-3 by 45 degrees", ["receptor-3"], "rotate"),
        ("锁定所有受体", ["receptor-1", "receptor-2", "receptor-3"], "lock"),
    ],
)
def test_resolves_explicit_targets(text: str, ids: list[str], op: str) -> None:
    from studio.language import parse

    (step,) = parse(sample(), text)
    assert step.op == op
    assert list(step.ids) == ids


@pytest.mark.parametrize(
    "prompt",
    [
        "受体改为蓝色",
        "turn the sample into a different paper",
        "recolor receptor-89 red",
        "删除不存在的文字",
        "请不要删除所有受体",
        "删除五个受体",
        "把所有细胞改成红色",
    ],
)
def test_ambiguous_or_unsupported_requests_are_atomic(prompt: str) -> None:
    from studio.language import parse

    with pytest.raises(ValueError):
        parse(sample(), prompt)


def test_transform_preserves_unrelated_marks_and_adjusts_edge() -> None:
    from studio.edit import apply
    from studio.language import parse

    sheet = sample()
    result = apply(
        sheet,
        parse(sheet, "将第一个受体向下移动 40 像素，第三个受体放大 20%，其余不变"),
    )
    assert result.changed == ("receptor-1", "receptor-3", "edge-1")
    assert result.sheet.graph.layers[1] is sheet.graph.layers[1]
    assert result.sheet.visible().get("receptor-3").bounds.w == pytest.approx(84 * 1.2)
    assert result.sheet.visible().get("receptor-1").bounds.y == pytest.approx(194)
    assert result.sheet.visible().get("edge-1").bounds.h > 20
    assert sheet.graph.layers[0].frame.y == 154


def test_recolor_retains_shades_and_protects_text() -> None:
    from studio.edit import apply
    from studio.language import parse

    sheet = sample()
    updated = apply(sheet, parse(sheet, "把选中的受体改成 #145FE0", ["receptor-1"]))
    marks = updated.sheet.graph.layers[0].marks
    assert marks[0].fill == "145FE0"
    assert marks[1].fill not in {"145FE0", "A84DD1"}
    assert marks[2].fill == "272229"


def test_locked_explicit_or_dependent_layers_stop_entire_edit() -> None:
    from studio.edit import apply
    from studio.language import parse

    sheet = sample()
    locked = apply(sheet, parse(sheet, "lock edge-1")).sheet
    with pytest.raises(ValueError, match="edge-1"):
        apply(locked, parse(locked, "move receptor-1 down 33"))
    assert locked.visible().get("receptor-1").bounds.y == 154


def test_linked_relations_hide_and_return() -> None:
    from studio.edit import apply
    from studio.language import parse

    sheet = sample()
    hidden = apply(sheet, parse(sheet, "hide receptor-1")).sheet
    assert "edge-1" not in {l.id for l in hidden.visible().layers}
    assert apply(hidden, parse(hidden, "show receptor-1")).sheet == sheet


def test_english_ordinals_and_natural_phrases():
    from studio.language import parse
    from studio.state import Step

    sheet = sample()
    (change,) = parse(sheet, "Make the second receptor blue.")
    assert change.ids == ("receptor-2",) and change.color == "2459B6"
    assert parse(sheet, "Change the 3rd receptor to teal")[0].ids == ("receptor-3",)
    assert parse(sheet, "Set opacity of the first receptor to 20%")[0].alpha == 0.2
    assert parse(sheet, "Shrink the second receptor to 65%")[0].factor == 0.65
    assert parse(sheet, 'Replace the text in title with "Anatomy"')[0].text == "Anatomy"
    for prompt in (
        "Hide selected neurons",
        "删除选中的一个受体",
        "删除所有",
        "全部删除",
        "Delete everything",
        "Remove all",
        "Move the selected receptor left 10",
    ):
        with pytest.raises(ValueError):
            parse(sheet, prompt, ["title", "receptor-1"])
    with pytest.raises(ValueError, match="factor"):
        Step(op="move", ids=("title",), factor=2)


def test_motifs_keep_bilingual_names():
    from studio.author import Insert, blank, insert
    from studio.language import parse

    sheet = insert(blank(), Insert(key="neuron")).sheet
    assert parse(sheet, "将神经元改成蓝色") == parse(sheet, "Make the neuron blue")
    assert parse(sheet, "Hide all neurons")[0].ids == ("neuron-1",)


def test_every_name_in_the_atlas_resolves_to_one_layer():
    from harness.motifs import catalog, preview
    from studio.state import Sheet
    from studio.targets import resolve

    sheet = Sheet(graph=Graph.model_validate(preview.atlas()))
    for entry in catalog():
        expected = resolve(sheet, entry["id"])
        assert len(expected) == 1
        for name in (entry["zh"], entry["label"]):
            assert resolve(sheet, name) == expected, name
