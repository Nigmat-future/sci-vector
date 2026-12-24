"""Semantic names, relationships, atomic operations and inert agent proposals."""

import argparse
import itertools
import json

import pytest
from harness.graph import Graph
from harness.routing import arrow
from harness.scene import Box, Scene
from semantics import task
from studio import cli
from studio.edit import apply
from studio.history import active, index, restore, start, update
from studio.language import Clarification, edit_steps, edit_task, parse
from studio.plate import specimen
from studio.state import EditError, Native, Sheet, Step
from studio.targets import resolve


@pytest.fixture
def drawing():
    scene = Scene(640, 400, "Schematic")
    for key, label, x, y, radius, color in [
        ("a", "T cell 1", 70, 160, 30, "2459B6"),
        ("b", "Tumor cell", 170, 160, 40, "2459B6"),
        ("c", "树突状细胞", 360, 160, 55, "CA432D"),
        ("d", "T cell 2", 70, 260, 22, "2459B6"),
        ("e", "T cell 3", 170, 260, 22, "2459B6"),
        ("gp", "GPCR", 290, 300, 10, "CA432D"),
        ("tr", "T cell receptor", 450, 300, 10, "CA432D"),
        ("shell", "Vesicle", 520, 210, 60, "A5D6F0"),
        ("inside", "RNA 1", 520, 210, 15, "FFA000"),
        ("outside", "RNA 2", 590, 330, 10, "FFA000"),
    ]:
        scene.layer(key, "node", label).oval(x, y, radius, radius, color)
    for i in range(4):
        scene.layer(f"line{i}", "text", "Secret wording").text(
            f"Secret wording {i}", 518, 25 + 17 * i, 15, "344456", align="left"
        )
    scene.layer("footer", "legend", "Cell-state map").rect(
        Box(0, 382, 640, 8), "CCCCCC"
    )
    return Sheet(graph=Graph.model_validate(scene))


@pytest.mark.parametrize(
    ("prompt", "op", "ids"),
    [
        ("Make all the blue cells orange", "recolor", ("a", "b", "d", "e")),
        ("把所有蓝色的细胞改成橙色", "recolor", ("a", "b", "d", "e")),
        ("Move the third T cell 10 px left", "move", ("e",)),
        ("把第三个T细胞向左移动10像素", "move", ("e",)),
        ("Make all cells orange", "recolor", ("a", "b", "c", "d", "e")),
        ("把所有受体改成紫色", "recolor", ("gp", "tr")),
        ("Make the largest cell teal", "recolor", ("c",)),
        ("把最右边的细胞改成绿色", "recolor", ("c",)),
        (
            "Delete the text in the upper right corner",
            "delete",
            ("line0", "line1", "line2", "line3"),
        ),
        ("删除右上角的文字", "delete", ("line0", "line1", "line2", "line3")),
        ("Make the RNA inside the vesicle blue", "recolor", ("inside",)),
        ("把囊泡外的RNA改成蓝色", "recolor", ("outside",)),
        ("Make a the same colour as c", "recolor", ("a",)),
        ("让a和b一样大", "scale", ("a",)),
        ("Hide the cell above d", "hide", ("a",)),
        ("隐藏b下方的细胞", "hide", ("e",)),
    ],
)
def test_resolve_by_meaning_and_drawing(drawing, prompt, op, ids):
    steps = parse(drawing, prompt)
    assert [(s.op, s.ids) for s in steps] == [(op, ids)]
    assert set(apply(drawing, steps).changed) == set(ids)


def test_membrane_count_requires_three_distinct_answers():
    sheet = Sheet(graph=Graph.model_validate(specimen()))
    ids = tuple(f"receptor-{i}" for i in range(1, 6))
    for prompt in [
        "Make the three receptors on the membrane blue",
        "把膜上的三个受体改成蓝色",
    ]:
        answers = {}
        for key in ids[:3]:
            with pytest.raises(Clarification) as exc:
                parse(sheet, prompt, clarifications=answers)
            assert exc.value.candidates == ids[len(answers) :]
            answers[exc.value.key] = key
        assert parse(sheet, prompt, clarifications=answers) == (
            Step(op="recolor", ids=ids[:3], color="2459B6"),
        )


def test_largest_one_needs_a_reference_group(drawing):
    with pytest.raises(EditError, match="direction and distance for e"):
        parse(drawing, "Move the third T cell")
    with pytest.raises(EditError):
        parse(drawing, "Make the largest one green")
    assert parse(drawing, "Make the largest one green", ["a", "b", "c"])[0].ids == (
        "c",
    )
    assert parse(drawing, "把最大的那个改成绿色", ["a", "b", "c"])[0].ids == ("c",)


def test_numbered_names_survive_reordering_but_do_not_settle_ties():
    scene = Scene(400, 300, "Rebuilt")
    for i, number in enumerate((2, 1)):
        scene.layer(f"part{i}", "node", f"Mitochondrion {number}").oval(
            90 + 140 * i, 140, 25, 15, "EB7743"
        )
    sheet = Sheet(graph=Graph.model_validate(scene))
    for prompt in (
        "把第二个线粒体改成蓝色",
        "把线粒体2改成蓝色",
        "把线粒体 2 改成蓝色",
        "Make the second mitochondrion blue",
        "Make mitochondrion 2 blue",
    ):
        assert parse(sheet, prompt) == (
            Step(op="recolor", ids=("part0",), color="2459B6"),
        )
    assert resolve(sheet, "the second mitochondrion from the left") == ("part1",)
    assert resolve(sheet, "从左数第二个线粒体") == ("part1",)
    scene.layer("copy", "node", "Mitochondrion 2").oval(350, 100, 25, 15, "EB7743")
    sheet = Sheet(graph=Graph.model_validate(scene))
    for phrase in (
        "第二个线粒体",
        "线粒体2",
        "the second mitochondrion",
        "mitochondrion 2",
    ):
        with pytest.raises(Clarification) as caught:
            resolve(sheet, phrase)
        assert caught.value.candidates == ("part0", "copy")


def test_model_connection_is_explicit_and_preview_only(
    drawing, tmp_path, monkeypatch, capsys
):
    parser = argparse.ArgumentParser()
    cli.register(parser.add_subparsers())
    root = tmp_path / "project"
    start(root, drawing)
    providers = []

    def respond(question, provider):
        providers.append(provider)
        return question.read('{"steps":[{"op":"move","ids":["a"],"dx":5}]}')

    monkeypatch.setattr(task, "ask", respond)
    args = ["studio", "edit", str(root), "--say", "Move a 5 px right"]
    assert cli.run(parser.parse_args([*args, "--preview"])) == 0
    assert not providers
    capsys.readouterr()
    assert cli.run(parser.parse_args([*args, "--model", "local"])) == 0
    assert json.loads(capsys.readouterr().out)["preview"] is True
    assert providers == ["local"]
    assert index(root).head == 1


def test_structural_edits_are_atomic_and_undoable(drawing, tmp_path):
    path = tmp_path / "sheet"
    start(path, drawing)
    steps = parse(drawing, "Connect d to e with an inhibition bar")
    update(path, steps, expected=1)
    second = active(path)
    edge = second.objects["link-1"]
    assert (edge.source, edge.target) == ("d", "e")
    assert any(m.name == "Terminal stem" for m in edge.marks)
    assert set(resolve(second, "everything connected to d")) == {"e", "link-1"}
    locked = apply(second, [Step(op="lock", ids=("link-1",))]).sheet
    with pytest.raises(EditError, match="Unlock"):
        apply(locked, parse(locked, "Group d and e as Pair"))
    update(path, parse(second, "Group d and e as Pair"), expected=2)
    assert "link-1" not in active(path).objects
    assert "e" not in active(path).objects
    restore(path, "undo", expected=3)
    assert active(path) == second
    restore(path, "undo", expected=2)
    assert active(path) == drawing


def test_a_wrong_arrow_is_corrected_in_place(drawing):
    """Direction, kind and wording each take one command, and nothing else moves."""
    sheet = apply(drawing, parse(drawing, "Connect d to e with an arrow")).sheet
    edge = sheet.objects["link-1"]
    route = next(m for m in edge.marks if m.name == "Route").ops
    tip = next(m for m in edge.marks if m.name == "Arrowhead").ops[0][1]
    for prompt in (
        "Reverse the arrow from d to e",
        "Flip link-1",
        "把d到e的箭头反过来",
        "把从d到e的箭头反向",
        "Connect e to d",
    ):
        result = apply(sheet, parse(sheet, prompt))
        new = result.sheet.objects["link-1"]
        assert (new.source, new.target) == ("e", "d"), prompt
        assert result.changed == ("link-1",)
        assert next(m for m in new.marks if m.name == "Route").ops[0][1] == tip
        assert (
            next(m for m in new.marks if m.name == "Arrowhead").ops[0][1]
            == (route[0][1])
        )
        assert "link-1" in result.sheet.review & result.sheet.revised
        again = apply(result.sheet, parse(result.sheet, "Reverse link-1")).sheet
        assert again.objects["link-1"] == edge
    for prompt in (
        "Turn the arrow from d to e into an inhibition bar",
        "Make link-1 an inhibition bar",
        "把d到e的箭头改成抑制线",
    ):
        bar = apply(sheet, parse(sheet, prompt)).sheet
        new = bar.objects["link-1"]
        assert (new.source, new.target) == ("d", "e"), prompt
        assert any(m.name == "Terminal stem" for m in new.marks)
        back = apply(bar, parse(bar, "把d到e的箭头改成箭头")).sheet
        assert back.objects["link-1"].marks == edge.marks
    assert parse(sheet, "反向", ("link-1",)) == parse(sheet, "Reverse link-1")
    with pytest.raises(EditError, match="already connected"):
        apply(sheet, parse(sheet, "Connect d to e with an arrow"))
    with pytest.raises(EditError, match="Unlock"):
        locked = apply(sheet, [Step(op="lock", ids=("link-1",))]).sheet
        apply(locked, parse(locked, "Reverse link-1"))
    with pytest.raises(EditError):
        parse(sheet, "Reverse d")


def test_a_wrapped_caption_is_replaced_and_moved_as_one():
    scene = Scene(500, 300, "Caption")
    for key, x in (("a", 60), ("b", 440)):
        scene.layer(key, "node", key).oval(x, 150, 30, 30, "AA4433")
    layer = scene.layer("edge-1", "edge", "binds and then strongly activates")
    layer.source, layer.target = "a", "b"
    arrow(layer, [(96, 150), (404, 150)], "223344", 3, 1)
    layer.paragraph(["binds and then", "strongly activates"], 250, 100, 16, "223344")
    layer.frame = layer.bounds
    sheet = Sheet(graph=Graph.model_validate(scene))
    turned = apply(sheet, parse(sheet, "Reverse edge-1")).sheet.objects["edge-1"]
    assert [m for m in turned.marks if m.text] == [
        m for m in sheet.objects["edge-1"].marks if m.text
    ]
    text = "blocks the activity of its nearest partner"
    sheet = apply(sheet, [Step(op="text", ids=("edge-1",), text=text)]).sheet
    edge = sheet.objects["edge-1"]
    lines = [m for m in edge.marks if m.text]
    assert edge.label == " ".join(m.text for m in lines) == text and len(lines) > 1
    moved = apply(sheet, [Step(op="move", ids=("b",), dy=-90)]).sheet.objects["edge-1"]
    lines = [m.box.box() for m in moved.marks if m.text]
    assert all(b.y - a.y > 12 for a, b in itertools.pairwise(lines))
    points = [c[1] for c in next(m for m in moved.marks if m.name == "Route").ops]
    (x, y), (u, v) = points[0], points[-1]
    for box in lines:
        for corner in (box.x, box.right):
            assert box.bottom < y + (v - y) * (corner - x) / (u - x)


def test_swap_both_centres_and_refuse_native_structure(drawing):
    swapped = apply(drawing, parse(drawing, "Swap a and b")).sheet
    assert (
        swapped.objects["a"].layer().bounds.center
        == drawing.objects["b"].layer().bounds.center
    )
    assert (
        swapped.objects["b"].layer().bounds.center
        == drawing.objects["a"].layer().bounds.center
    )
    native = Native(
        part="ppt/slides/slide1.xml", slide=1, page_emu=(640, 400), shape_ids={}
    )
    sheet = drawing.model_copy(update={"native": native})
    for prompt in ("Connect a to c with an arrow", "Group a and b as Pair"):
        with pytest.raises(EditError, match="PowerPoint"):
            apply(sheet, parse(sheet, prompt))


def test_reconstructed_fragments_only_group_by_contact(drawing):
    scene = Scene(300, 150, "Rebuilt")
    for i, x in enumerate([25, 40, 130, 146]):
        scene.layer(f"obj_{i:03d}", "node", "T cell receptor").oval(
            x, 60, 10, 10, "AA4433"
        )
    sheet = Sheet(graph=Graph.model_validate(scene))
    with pytest.raises(Clarification):
        parse(sheet, "Hide the T cell receptor")
    sheet = sheet.model_copy(update={"reference": "a" * 16})
    steps = parse(sheet, "Extract each T cell receptor as its own group")
    assert steps == parse(sheet, "把每个T细胞受体单独提取成组")
    assert [s.ids for s in steps] == [("obj_000", "obj_001"), ("obj_002", "obj_003")]
    assert len(apply(sheet, steps).sheet.objects) == 2


@pytest.mark.parametrize(
    ("prompt", "row"),
    [
        (
            "Shift the pair below the first two down by eight.",
            {"op": "move", "ids": ["d", "e"], "dy": 8},
        ),
        (
            "给右边最大的细胞留七成不透明度。",
            {"op": "opacity", "ids": ["c"], "alpha": 0.7},
        ),
        (
            "Give the GPCR a quarter turn clockwise.",
            {"op": "rotate", "ids": ["gp"], "degrees": 90},
        ),
        (
            "把囊泡里面的那一条染成 #7C5040。",
            {"op": "recolor", "ids": ["inside"], "color": "7C5040"},
        ),
        (
            "Join the two along the bottom with a T-bar.",
            {"op": "connect", "ids": ["d", "e"], "link": "inhibition"},
        ),
        (
            "把左边上下两个T细胞收在一组，叫做Left。",
            {"op": "group", "ids": ["a", "d"], "text": "Left"},
        ),
    ],
)
def test_six_agent_folder_round_trips(drawing, tmp_path, capsys, prompt, row):
    parser = argparse.ArgumentParser()
    cli.register(parser.add_subparsers())
    root = tmp_path / "project"
    start(root, drawing)
    folder = tmp_path / "request"
    args = ["studio", "edit", str(root), "--say", prompt]
    assert cli.run(parser.parse_args([*args, "--ask", str(folder)])) == 0
    capsys.readouterr()
    question = json.loads((folder / "task.json").read_text(encoding="utf8"))
    assert "ops" not in json.dumps(question["data"])
    assert "Secret wording" not in json.dumps(question["data"])
    assert not question["pictures"]
    (folder / "reply.json").write_text(json.dumps({"steps": [row]}))
    assert cli.run(parser.parse_args([*args, "--reply", str(folder)])) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["preview"] and result["steps"] == [row]
    assert index(root).head == 1
    with pytest.raises(task.ModelError):
        task.collect(edit_task(drawing, "A different request"), folder)


def test_model_cannot_expand_selection_or_touch_locked_layers(drawing):
    sheet = apply(drawing, [Step(op="lock", ids=("c",))]).sheet
    question = edit_task(sheet, "Move by one pixel", ["a"])
    for name in ("missing", "b", "c"):
        reply = question.read(
            json.dumps({"steps": [{"op": "move", "ids": [name], "dx": 1}]})
        )
        with pytest.raises(EditError):
            edit_steps(sheet, reply, ["a"])
    for row in [
        {"op": "delete", "ids": ["a"]},
        {"op": "unlock", "ids": ["c"]},
        {"op": "opacity", "ids": ["a"]},
        {"op": "move", "ids": ["a"], "dx": True},
        {"op": "move", "ids": ["a"], "dx": 1, "alpha": 1},
    ]:
        with pytest.raises(task.ModelError):
            question.read(json.dumps({"steps": [row]}))
    with pytest.raises(EditError):
        edit_task(sheet, "Move this", ["c"])
