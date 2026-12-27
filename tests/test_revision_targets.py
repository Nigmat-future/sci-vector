"""Target safety on real reconstructions and project-local object names."""

from io import BytesIO
from pathlib import Path

import pytest
import resvg_py
import test_desktop_flow
import test_workbench
from harness.graph import Graph
from harness.scene import Scene
from PIL import Image, ImageDraw
from studio.edit import apply
from studio.history import active
from studio.language import Clarification, parse
from studio.state import EditError, Sheet, Step
from studio.targets import with_aliases
from test_studio_plates import post

local = test_workbench.local
page = test_desktop_flow.page
ROOT = Path(__file__).resolve().parents[1]


def sample():
    scene = Scene(480, 240, "Two shapes")
    for key, label, x in [("a", "Marker", 80), ("b", "Dot", 380)]:
        layer = scene.layer(key, "node", label)
        layer.oval(x, 110, 25, 25, "CC5522")
        layer.frame = layer.bounds
    return Sheet(graph=Graph.model_validate(scene))


def create(client):
    r = client.post("/api/import?kind=json", content=sample().graph.model_dump_json())
    r.raise_for_status()
    return "/api/projects/" + r.json()["key"]


def test_direction_questions_require_an_explicit_pick(local):
    url = create(local)
    body = {"expected": 1, "prompt": "Make the right marker blue"}
    question = post(local, url + "/edit", **body, preview=True)["question"]
    assert question["direction"] and question["candidates"] == ["a"]
    assert local.post(url + "/edit", json=body).status_code == 400
    invalid = {question["key"]: "b"}
    assert (
        local.post(url + "/edit", json=dict(body, clarifications=invalid)).status_code
        == 400
    )
    picked = {question["pick_key"]: "b"}
    chosen = dict(body, clarifications=picked)
    assert post(local, url + "/edit", **chosen, preview=True)["changed"] == ["b"]
    assert local.get(url).json()["revision"] == 1
    for other_input in ({"prompt": "Make the right marker red"}, {"selection": ["b"]}):
        assert local.post(url + "/edit", json=chosen | other_input).status_code == 400
    other = create(local)
    assert local.post(other + "/edit", json=chosen).status_code == 400
    assert post(local, url + "/edit", **chosen)["changed"] == ["b"]
    assert local.post(url + "/edit", json=dict(chosen, expected=2)).status_code == 400
    assert local.get(url).json()["revision"] == 2


@pytest.mark.parametrize("op", ["hide", "lock"])
def test_repick_skips_unavailable_layers(op):
    sheet = apply(sample(), [Step(op=op, ids=("b",))]).sheet
    prompt = "Make the right marker blue"
    with pytest.raises(Clarification) as question:
        parse(sheet, prompt)
    with pytest.raises(EditError, match="visible, unlocked"):
        parse(sheet, prompt, clarifications={question.value.pick_key: "b"})


def test_direction_is_not_an_ordinal_or_a_literal_name():
    sheet = sample()
    for text in ("Make the rightmost marker blue", "把右边的Marker改成蓝色"):
        with pytest.raises(Clarification) as q:
            parse(sheet, text)
        assert q.value.direction
    for text in (
        "Make the left marker blue",
        "Make the first marker from the right blue",
    ):
        assert parse(sheet, text)[0].ids == ("a",)
    named = apply(sheet, [Step(op="rename", ids=("a",), text="Right ventricle")]).sheet
    assert parse(named, 'Make "Right ventricle" blue')[0].ids == ("a",)


def test_eclipse_review_then_save_only_the_selected_region(local):
    image = ROOT / "examples/reconstruction/external/eclipse.png"
    result = local.post("/api/import?kind=png&ocr=true", content=image.read_bytes())
    result.raise_for_status()
    url = "/api/projects/" + result.json()["key"]
    original = local.get(url + "/art").content
    # Fixed source points from eclipse.json, left penumbra, right penumbra and umbra.
    for prompt, target, point, reason in [
        ("Make Right penumbra blue", "obj_010", (401, 829), "direction"),
        ("Make Umbra blue", "obj_009", (350, 813), "guessed"),
    ]:
        cmd = {"expected": 1, "prompt": prompt}
        q = post(local, url + "/edit", **cmd, preview=True)["question"]
        assert q[reason] and q["pick_key"]
        assert local.post(url + "/edit", json=cmd).status_code == 400
        assert local.get(url + "/art").content == original
        cmd["clarifications"] = {q["pick_key"]: target}
        assert post(local, url + "/edit", **cmd, preview=True)["changed"] == [target]
        saved = post(local, url + "/edit", **cmd)
        assert saved["changed"] == [target]
        svg = local.get(url + "/art").text
        rendered = Image.open(
            BytesIO(resvg_py.svg_to_bytes(svg_string=svg, width=700))
        ).convert("RGB")
        for p in [(305, 829), (401, 829), (350, 813)]:
            assert (rendered.getpixel(p) == (36, 89, 182)) == (p == point)
        post(local, url + "/jump", expected=saved["revision"], target="undo")
        assert local.get(url + "/art").content == original
    assert post(
        local, url + "/edit", expected=1, prompt="Make Left penumbra blue", preview=True
    )["changed"] == ["obj_007"]
    # A one-off pick must not confirm the incorrect inferred name for later edits.
    assert post(
        local, url + "/edit", expected=1, prompt="Make Umbra blue", preview=True
    )["question"]["guessed"]
    named = post(
        local,
        url + "/aliases",
        expected=1,
        id="obj_010",
        aliases=["Right penumbra", "右半影"],
    )
    assert local.get(url + "/art").content == original
    for prompt in ("Make Right penumbra blue", "把右半影改成蓝色"):
        assert post(
            local,
            url + "/edit",
            expected=named["revision"],
            prompt=prompt,
            preview=True,
        )["changed"] == ["obj_010"]
    post(local, url + "/jump", expected=named["revision"], target="undo")
    assert post(
        local,
        url + "/edit",
        expected=1,
        prompt="Make Right penumbra blue",
        preview=True,
    )["question"]["direction"]


def test_aliases_are_local_undoable_and_do_not_change_the_art(local, tmp_path):
    url, unrelated = create(local), create(local)
    art = local.get(url + "/art").content
    names = ["West gate", "西门", "A and B"]
    body = {"id": "a", "aliases": names, "expected": 1}
    doc = post(local, url + "/aliases", **body)
    assert doc["revision"] == 2 and doc["objects"][0]["aliases"] == names
    assert local.get(url + "/art").content == art
    assert local.post(url + "/aliases", json=body).status_code == 400
    sheet = active(tmp_path / doc["key"])
    assert sheet.objects["a"].label == "Marker"
    for prompt in ("Make WEST gate blue", "把西门改成蓝色", 'Make "A and B" blue'):
        assert parse(sheet, prompt)[0].ids == ("a",)
        assert post(local, url + "/edit", expected=2, prompt=prompt, preview=True)[
            "changed"
        ] == ["a"]
    r = local.post(
        unrelated + "/edit",
        json={"expected": 1, "prompt": "Make West gate blue", "preview": True},
    )
    assert r.status_code == 400
    assert not post(local, url + "/jump", expected=2, target="undo")["objects"][0][
        "aliases"
    ]
    assert (
        post(local, url + "/jump", expected=1, target="redo")["objects"][0]["aliases"]
        == names
    )
    assert not post(local, url + "/aliases", expected=2, id="a", aliases=[])["objects"][
        0
    ]["aliases"]


def test_alias_lifetime_and_conflicts():
    s = with_aliases(sample(), "a", ("West gate",))
    for names in [("west GATE",), ("a",), ("Marker",), ("Door", "door"), (" ",)]:
        with pytest.raises(EditError):
            with_aliases(s, "b", names)
    for op in ("duplicate", "move"):
        assert apply(s, [Step(op=op, ids=("a",), dx=4)]).sheet.aliases == s.aliases
    assert not apply(s, [Step(op="delete", ids=("a",))]).sheet.aliases
    assert not apply(s, [Step(op="group", ids=("a", "b"), text="Group")]).sheet.aliases
    renamed = apply(s, [Step(op="rename", ids=("b",), text="West Gate")]).sheet
    with pytest.raises(EditError, match="conflicts"):
        parse(renamed, "Make West gate blue")
    locked = apply(s, [Step(op="lock", ids=("a",))]).sheet
    with pytest.raises(EditError, match="Unlock"):
        with_aliases(locked, "a", ())


@pytest.mark.parametrize("name", ["A and B", "it", "selection", "all nodes", "node"])
def test_alias_cannot_silently_edit_a_list_selection_or_category(name):
    sheet = with_aliases(sample(), "a", (name,))
    with pytest.raises(EditError, match="Quote"):
        parse(sheet, f"Make {name} blue", ("b",))
    assert parse(sheet, f'Make "{name}" blue', ("b",))[0].ids == ("a",)


def test_aliases_follow_disjoint_office_edits_and_stay_out_of_exports(local, tmp_path):
    from studio.delivery import deliver, sync
    from studio.history import directory
    from test_roundtrip import hand_edit

    url = create(local)
    folder = tmp_path / url.split("/")[-1]
    post(local, url + "/aliases", id="a", expected=1, aliases=["West gate"])
    exported = tmp_path / "export"
    deliver(folder, exported)
    assert b"West gate" not in (exported / "graph.json").read_bytes()
    post(local, url + "/aliases", id="b", expected=2, aliases=["East gate"])
    edited = exported / "figure.pptx"
    hand_edit(edited, "a")
    sync(folder, edited, expected=3)
    assert active(folder).aliases == {"b": ("East gate",)}
    # Updating a native project's names must leave the deck byte-for-byte intact.
    post(local, url + "/aliases", id="b", expected=4, aliases=["East gate", "东门"])
    assert (directory(folder, 5) / "source.pptx").read_bytes() == edited.read_bytes()
    assert post(local, url + "/edit", expected=5, prompt="把东门改成蓝色")[
        "changed"
    ] == ["b"]


def test_reconstruction_merge_forgets_only_affected_aliases(local):
    im = Image.new("RGB", (480, 220), "white")
    pen = ImageDraw.Draw(im)
    for x in (30, 180, 330):
        pen.ellipse((x, 60, x + 100, 160), fill="#8a36c8")
    raw = BytesIO()
    im.save(raw, format="PNG")
    doc = local.post("/api/import?kind=png&ocr=false", content=raw.getvalue()).json()
    url = "/api/projects/" + doc["key"]
    ids = [item["id"] for item in local.get(url + "/review").json()["objects"]]
    post(local, url + "/aliases", expected=1, id=ids[0], aliases=["Old region"])
    post(local, url + "/aliases", expected=2, id=ids[2], aliases=["Untouched"])
    updated = post(
        local,
        url + "/correct",
        expected=3,
        change={"op": "merge", "ids": ids[:2], "name": "Pair"},
    )
    assert {o["id"]: o["aliases"] for o in updated["objects"] if o["aliases"]} == {
        ids[2]: ["Untouched"]
    }


@test_desktop_flow.pytestmark
@pytest.mark.parametrize("pick", ["canvas", "list"])
def test_repick_and_bilingual_alias_in_chromium(page, tmp_path, pick):
    from playwright.sync_api import expect

    file = tmp_path / "shapes.json"
    file.write_text(sample().graph.model_dump_json(), encoding="utf8")
    page.locator("nav [data-panel=files]").click()
    page.locator('#margin input[type=file][accept*=".json"]').first.set_input_files(
        file
    )
    expect(page.locator("#art #a")).to_be_attached()
    cmd = page.locator("#request")
    cmd.fill("Make the right marker blue")
    cmd.press("Enter")
    expect(page.locator(".edit-plan")).to_contain_text("Check the position")
    page.get_by_role("button", name="Choose another object").click()
    if pick == "canvas":
        page.locator("#art #b").click()
    else:
        page.get_by_label("Choose a different layer").select_option("b")
        page.get_by_role("button", name="Preview selected object").click()
    expect(page.locator("#art #b [fill='#2459B6']")).to_be_attached()
    expect(page.locator("#revision")).to_contain_text("1")
    page.locator("#apply").click()
    expect(page.locator("#revision")).to_contain_text("2")
    page.get_by_role("button", name="Properties", exact=True).click()
    page.get_by_text("Project aliases", exact=True).click()
    page.get_by_label("Aliases, one per line").fill("East gate\n东门")
    page.get_by_role("button", name="Save aliases").click()
    expect(page.locator("#revision")).to_contain_text("3")
    cmd.fill("把东门改成红色")
    cmd.press("Enter")
    expect(page.locator("#apply")).to_be_visible()
    page.locator("#apply").click()
    expect(page.locator("#revision")).to_contain_text("4")
    expect(page.locator("#art #b [fill='#CA432D']")).to_be_attached()
