"""End-to-end command examples and conservative reference resolution."""

import pytest
from harness.graph import Graph
from studio.edit import apply
from studio.language import Clarification, parse
from studio.plate import specimen
from studio.state import EditError, Sheet, Step
from studio.targets import resolve
from test_object_edits import sample

RECEPTORS = ("receptor-1", "receptor-2", "receptor-3")


def test_three_edits_on_the_studio_drawing():
    sheet = Sheet(graph=Graph.model_validate(specimen()))
    prompt = (
        "Make the second receptor blue, move it 12 px to the right and enlarge it by 15%. "
        "Keep everything else unchanged."
    )
    expected = (
        Step(op="recolor", ids=("receptor-2",), color="2459B6"),
        Step(op="move", ids=("receptor-2",), dx=12),
        Step(op="scale", ids=("receptor-2",), factor=1.15),
    )
    assert parse(sheet, prompt, ["receptor-1"]) == expected
    assert (
        parse(sheet, "把第二个受体改成蓝色，向右移动12像素并放大15%。其余保持不变。")
        == expected
    )
    assert (
        parse(
            sheet,
            "请先将第二个受体的颜色改为蓝色，再把它向右移 12 个像素，最后放大它 15％，其他部分保持原样。",
        )
        == expected
    )
    result = apply(sheet, expected)
    assert result.changed == ("receptor-2",)
    before = sheet.objects["receptor-2"].layer().bounds
    after = result.sheet.objects["receptor-2"].layer().bounds
    assert after.cx == pytest.approx(before.cx + 12)
    assert after.w == pytest.approx(before.w * 1.15)
    assert resolve(sheet, "the second receptor from the left") == ("receptor-1",)
    assert resolve(sheet, "从左数第二个受体") == ("receptor-1",)
    assert resolve(sheet, "the receptor in the upper-right corner") == ("receptor-2",)


@pytest.mark.parametrize(
    ("prompt", "expected"),
    [
        (
            "Recolour the rightmost purple receptor teal",
            Step(op="recolor", ids=("receptor-3",), color="1A878B"),
        ),
        (
            "Set the colour of the receptor on the far left to #a3bc9D",
            Step(op="recolor", ids=("receptor-1",), color="A3BC9D"),
        ),
        (
            "将最右边的紫色受体染成蓝色",
            Step(op="recolor", ids=("receptor-3",), color="2459B6"),
        ),
        ("将倒数第二个受体向左挪动8像素", Step(op="move", ids=("receptor-2",), dx=-8)),
        (
            "Nudge the last receptor upwards by 2.5 pixels",
            Step(op="move", ids=("receptor-3",), dy=-2.5),
        ),
        (
            "Shift the second-to-last receptor 3.75 px down",
            Step(op="move", ids=("receptor-2",), dy=3.75),
        ),
        (
            "Make the middle receptor 25% larger",
            Step(op="scale", ids=("receptor-2",), factor=1.25),
        ),
        (
            "Reduce the size of receptor-1 by 10%",
            Step(op="scale", ids=("receptor-1",), factor=0.9),
        ),
        (
            "Turn the leftmost receptor 30 degrees counter-clockwise",
            Step(op="rotate", ids=("receptor-1",), degrees=-30),
        ),
        (
            "Rotate receptor-2 clockwise by 12.5°",
            Step(op="rotate", ids=("receptor-2",), degrees=12.5),
        ),
        (
            "把最后一个受体逆时针旋转15度",
            Step(op="rotate", ids=("receptor-3",), degrees=-15),
        ),
        (
            "Set receptor-2's transparency to 25%",
            Step(op="opacity", ids=("receptor-2",), alpha=0.75),
        ),
        (
            "将第二个受体的不透明度设置为75%",
            Step(op="opacity", ids=("receptor-2",), alpha=0.75),
        ),
        (
            "Bring the first and third receptors to the front",
            Step(op="front", ids=RECEPTORS[::2]),
        ),
        (
            "Send receptor-1 and receptor-3 to the back",
            Step(op="back", ids=RECEPTORS[::2]),
        ),
        ("把第一个和第三个受体置于底层", Step(op="back", ids=RECEPTORS[::2])),
        ("Reveal both purple receptors", Step(op="show", ids=RECEPTORS[::2])),
        ("Hide all #862DB6 receptors", Step(op="hide", ids=RECEPTORS[::2])),
    ],
)
def test_common_phrasings(prompt, expected):
    assert parse(sample(), prompt) == (expected,)


def test_followups_keep_focus_and_explicit_selection_is_independent():
    sheet = sample()
    steps = parse(
        sheet,
        "Recolor all purple receptors green. Then nudge them 3 px left, shrink by 10% "
        "and set opacity to 50%. Move the selection down 5 px. Leave the rest as is.",
        ["title"],
    )
    assert [s.ids for s in steps] == [RECEPTORS[::2]] * 4 + [("title",)]
    assert [s.op for s in steps] == ["recolor", "move", "scale", "opacity", "move"]
    assert (steps[1].dx, steps[2].factor, steps[3].alpha, steps[4].dy) == (
        -3,
        0.9,
        0.5,
        5,
    )
    assert parse(sheet, "Make all receptors red and turn the second one blue") == parse(
        sheet, "把所有受体改为红色，再把其中第二个改成蓝色"
    )
    assert parse(sheet, "把第一个受体置顶，并将其不透明度调到40%")[1].alpha == 0.4
    assert parse(sheet, "Move right 10 px and enlarge by 20%", ["title"])[1] == Step(
        op="scale", ids=("title",), factor=1.2
    )


@pytest.mark.parametrize(
    "prompt",
    [
        "Make all receptors except receptor-2 blue.",
        "Make all receptors blue except the second.",
        "Set the color of all receptors excluding the second receptor to blue",
        "将除第二个受体外的所有受体改为蓝色，其他对象保持不变。",
        "把除了第二个以外的全部受体涂成蓝色。",
    ],
)
def test_exclusion_must_narrow_one_named_group(prompt):
    (step,) = parse(sample(), prompt)
    assert step == Step(op="recolor", ids=RECEPTORS[::2], color="2459B6")


def test_quotes_protect_commands_punctuation_negations_and_case():
    sheet = sample()
    prompt = 'Rename title to “A, B and C. Do not delete” and set its text to "R&D, 2.5%; and hide receptor-2."'
    steps = parse(sheet, prompt)
    assert steps == (
        Step(op="rename", ids=("title",), text="A, B and C. Do not delete"),
        Step(op="text", ids=("title",), text="R&D, 2.5%; and hide receptor-2."),
    )
    result = apply(sheet, steps)
    assert result.changed == ("title",)
    assert result.sheet.objects["title"].marks[0].text == steps[1].text
    assert parse(result.sheet, 'Move the layer "A, B and C. Do not delete" up by 3 px')[
        0
    ].ids == ("title",)
    new = parse(
        result.sheet,
        "把“A, B and C. Do not delete”的文字改成「先观察，然后测量。不要删除」",
    )
    assert new[0].text == "先观察，然后测量。不要删除"
    assert resolve(result.sheet, "'A, B and C. Do not delete'") == ("title",)


def test_literal_replacement_matches_visible_text_and_not_just_the_layer_name():
    sheet = sample()
    expected = Step(op="text", ids=("receptor-1",), text="a, b and C", mark=2)
    assert parse(sheet, 'Replace "R1" with "a, b and C"') == (expected,)
    assert parse(sheet, "把标签“R1”改为“a, b and C”") == (expected,)
    with pytest.raises(EditError, match="exactly"):
        parse(sheet, 'Replace "Membrane receptor 1" with "New caption"')
    repeated = apply(sheet, parse(sheet, 'Change the label "R1" to "R2"')).sheet
    with pytest.raises(Clarification) as question:
        parse(repeated, 'Replace "R2" with "R3"')
    assert question.value.candidates == RECEPTORS[:2]


def test_movement_can_include_a_group_and_two_directions():
    sheet = sample()
    steps = parse(
        sheet,
        "Move receptor-1 and receptor-3 14 px to the left and 7 px down, then paint them orange",
    )
    assert steps[0] == Step(op="move", ids=RECEPTORS[::2], dx=-14, dy=7)
    assert steps[1].ids == RECEPTORS[::2]
    with pytest.raises(EditError, match="same axis"):
        parse(sheet, "Move receptor-1 right 5 and left 10")


def test_ordered_groups_and_short_followups():
    sheet = sample()
    steps = parse(sheet, "Make the last two receptors purple and 15% larger")
    assert steps == parse(sheet, "把最后两个受体改为紫色并放大15%")
    assert steps[1] == Step(op="scale", ids=RECEPTORS[1:], factor=1.15)
    assert parse(sheet, "将前两个受体改成蓝色并右移12像素")[1].ids == RECEPTORS[:2]
    assert resolve(sheet, "the first 2 purple receptors") == RECEPTORS[::2]
    for phrase in ("the first 4 receptors", "the 2th receptor", "the last 0 receptors"):
        with pytest.raises(EditError):
            resolve(sheet, phrase)


def test_question_is_bound_to_the_command_selection_and_prior_choices():
    sheet = sample()
    prompt = "Make the receptor blue, move it 12 px right and hide the receptor."
    answers = {}
    for i, answer in enumerate(("receptor-1", "receptor-3")):
        with pytest.raises(Clarification) as caught:
            parse(sheet, prompt, ["receptor-2"], clarifications=answers)
        question = caught.value
        assert isinstance(question, EditError)
        assert question.target == "the receptor"
        assert question.candidates == RECEPTORS
        assert question.key not in answers
        assert question.candidates[0] in str(question)
        with pytest.raises(Clarification) as retry:
            parse(sheet, prompt, ["receptor-2"], clarifications=answers)
        assert retry.value.key == question.key
        with pytest.raises(EditError, match="current list"):
            parse(
                sheet,
                prompt,
                ["receptor-2"],
                clarifications={**answers, question.key: "title"},
            )
        answers[question.key] = answer
        assert len(answers) == i + 1
    steps = parse(sheet, prompt, ["receptor-2"], clarifications=answers)
    assert [s.ids for s in steps] == [("receptor-1",), ("receptor-1",), ("receptor-3",)]
    with pytest.raises(Clarification):
        parse(sheet, prompt, ["receptor-1"], clarifications=answers)
    with pytest.raises(Clarification):
        parse(
            sheet, prompt.replace("blue", "red"), ["receptor-2"], clarifications=answers
        )
    with pytest.raises(EditError, match="Unused"):
        parse(sheet, "Hide title", clarifications=answers)


def test_ties_duplicate_names_and_singular_references_never_pick_the_first_match():
    sheet = sample()
    labelled = apply(
        sheet, parse(sheet, 'Rename the first and third receptors to "A and B"')
    ).sheet
    for prompt, ids in (
        ("Delete the topmost receptor", RECEPTORS),
        ('Move "A and B" left by 10', RECEPTORS[::2]),
        ("Hide both purple receptors and show it", RECEPTORS[::2]),
    ):
        with pytest.raises(Clarification) as caught:
            parse(labelled, prompt)
        assert caught.value.candidates == ids
        assert parse(labelled, prompt, clarifications={caught.value.key: ids[-1]})[
            -1
        ].ids == (ids[-1],)


@pytest.mark.parametrize(
    "prompt",
    [
        "Don't delete the first receptor",
        "Never remove all receptors",
        "请不要删除所有受体",
        "Make receptor-1 blue and do not move it",
        "先把受体变成蓝色，再删除，但不要改标题",
        "Remove everything",
        "Delete all objects",
        "Delete all receptors except receptor-2",
        "Delete",
        "全部删除",
        "删除所有图层",
        "移除除第二个受体以外的所有受体",
        "Make all receptors except title red",
        "Hide everything except title",
        "Make all receptors except all receptors blue",
        "Recolor all receptors except unknown blue",
        "Make all receptors except the fourth green",
        "Move selected receptors left 12 px",
        "Move the zeroth receptor down 1",
        "Hide the 0th receptor",
        "删除五个受体",
        "Delete receptor-1 and receptor-1",
        "Copy receptor-1 and remove it",
        "Remove receptor-1, then recolour it blue",
        "Hide title, flatten the whole drawing",
        'Set text in title to "Missing quote',
        'Rename title to ""',
        'Rename title to "Okay" garbage',
        "Keep everything else unchanged.",
        "Rotate receptor-2 -15 degrees clockwise",
        "Set opacity of receptor-2 to 135%",
        "Shrink the second receptor by 110%",
        "Hide title; " * 17,
        "x" * 1601,
    ],
)
def test_invalid_requests_cannot_return_a_partial_batch(prompt):
    sheet = sample()
    before = sheet.model_dump_json()
    with pytest.raises(ValueError):
        parse(sheet, prompt, ["title", "receptor-1"])
    assert before == sheet.model_dump_json()


def test_named_ambiguity_ignores_selection_and_locked_dependencies_still_block_edits():
    sheet = sample()
    with pytest.raises(Clarification):
        parse(sheet, "Delete the receptor", ["receptor-2"])
    with pytest.raises(EditError, match="Select an object"):
        parse(sheet, "Make it blue")
    locked = apply(sheet, parse(sheet, "Lock edge-1")).sheet
    batch = parse(
        locked, "Recolour the third receptor green, then nudge receptor-1 left by 5 px"
    )
    with pytest.raises(EditError, match="edge-1"):
        apply(locked, batch)
    assert locked.objects["receptor-3"] is sheet.objects["receptor-3"]
