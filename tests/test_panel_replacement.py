"""A partial panel change must leave the plate around it intact."""

import json
import os
from io import BytesIO
from zipfile import ZipFile

import pytest
import test_workbench
from pptx import Presentation
from studio.history import active, index
from test_studio_plates import figure, post, ref

local = test_workbench.local


def path(doc):
    return "/api/projects/" + doc["key"]


def plate(local, width=183, letters="ABCDEF"):
    sources = [ref(figure(local, letter + "01")) for letter in letters]
    doc = post(
        local,
        path(sources[0]) + "/panels/draw",
        expected=1,
        sources=sources,
        style={
            "width_mm": width,
            "columns": 3,
            "font_pt": 7,
            "margin_mm": 2,
            "legend": "Shared legend",
            "colors": {"Edge": "215E81"},
        },
    )
    return doc, sources, ref(figure(local, "C02"))


def change(local, doc, *steps):
    return post(local, path(doc) + "/edit", expected=doc["revision"], steps=steps)


def replace(local, doc, source, letter="C", *, preview=False):
    return post(
        local,
        path(doc) + "/panels/replace",
        expected=doc["revision"],
        letter=letter,
        source=source,
        preview=preview,
    )


def blocked(local, doc, source, reason, letter="C"):
    projects = local.get("/api/projects").json()
    for preview in (True, False):
        body = {
            "expected": doc["revision"],
            "letter": letter,
            "source": source,
            "preview": preview,
        }
        result = local.post(path(doc) + "/panels/replace", json=body)
        assert result.status_code == 400, result.text[:300]
        assert reason.lower() in result.json()["detail"].lower()
    assert local.get("/api/projects").json() == projects


@pytest.mark.parametrize("width", [89, 183])
@pytest.mark.parametrize("edits", [0, 3, 5])
def test_keep_every_non_target_layer_and_pinned_revision(local, tmp_path, width, edits):
    old, sources, new = plate(local, width)
    steps = [
        {"op": "text", "ids": ["A-label"], "text": "A edited", "mark": 0},
        {"op": "move", "ids": ["B-edge"], "dx": 8},
        {"op": "recolor", "ids": ["D-edge"], "color": "2459B6"},
        {"op": "lock", "ids": ["E-edge"]},
        {"op": "hide", "ids": ["F-edge"]},
    ]
    if edits:
        old = change(local, old, *steps[:edits])
    folder = tmp_path / old["key"]
    before, journal = active(folder), index(folder)
    # A's newer drawing must neither block replacement nor leak into the copy.
    change(local, sources[0], {"op": "text", "ids": ["label"], "text": "A source v2"})
    original = local.get(path(old) + "/panels").json()
    assert (
        local.post(
            path(old) + "/panels/draw",
            json={**original, "expected": old["revision"], "preview": True},
        ).status_code
        == 400
    )
    files = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    proof = replace(local, old, new, preview=True)
    assert files == {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    sources[2] = new
    assert proof["letter"] == "C" and proof["sources"] == sources
    assert "C02" in proof["svg"] and "A source v2" not in proof["svg"]
    assert proof["report"]["dimensions"]["width_mm"] == width
    saved = replace(local, old, new)
    assert saved["key"] != old["key"] and saved["revision"] == 1
    assert active(folder) == before and index(folder) == journal
    assert local.get(path(saved) + "/art").text == proof["svg"]
    after = active(tmp_path / saved["key"])
    assert list(after.objects) == list(before.objects)
    assert [
        key for key, obj in before.objects.items() if obj != after.objects[key]
    ] == ["C-label"]
    assert after.objects["C-label"].marks[0].text == "C02"
    assert after.objects["C-edge"].marks[0].stroke == "215E81"
    assert after.locked == before.locked and after.hidden == before.hidden
    assert after.review == before.review and after.revised == before.revised
    new_recipe = local.get(path(saved) + "/panels").json()
    assert new_recipe["sources"] == sources and new_recipe["style"] == original["style"]
    assert local.get(path(old) + "/panels").json() == original


def test_replacement_after_archive_keeps_local_changes_and_previous_replacement(
    local, tmp_path
):
    doc, sources, new = plate(local)
    doc = change(
        local,
        doc,
        {"op": "move", "ids": ["A-label"], "dx": 7},
        {"op": "group", "ids": ["B-label", "B-edge"], "text": "Combined B"},
        {"op": "front", "ids": ["E-label"]},
        {"op": "duplicate", "ids": ["F-edge"], "dx": 9},
    )
    doc = post(
        local,
        path(doc) + "/aliases",
        expected=doc["revision"],
        id="B-label",
        aliases=["My signal", "我的信号"],
    )
    first = replace(local, doc, new)
    proof = post(local, path(first) + "/deliver", mode="project", expected=1)
    blob = local.get(proof["zip"]).content
    replay = local.post(
        "/api/restore",
        content=blob,
        headers={"content-type": "application/octet-stream"},
    )
    assert replay.is_success, replay.text[:200]
    restored = replay.json()["project"]
    d = ref(figure(local, "D02"))
    second = replace(local, restored, d, "D")
    old, final = (active(tmp_path / item["key"]) for item in (first, second))
    assert old.aliases == final.aliases == {"B-label": ("My signal", "我的信号")}
    assert old.objects["C-label"].marks[0].text == "C02"
    assert [k for k in old.objects if old.objects[k] != final.objects[k]] == ["D-label"]
    assert list(old.objects) == list(final.objects)
    sources[2:4] = [new, d]
    assert local.get(path(second) + "/panels").json()["sources"] == sources
    for letter in "ABEF":
        blocked(local, second, new, "local edits", letter)
    # A clean replacement is a new source, not an edit on the replaced panel.
    again = replace(local, second, ref(figure(local, "C03")))
    assert active(tmp_path / again["key"]).objects["C-label"].marks[0].text == "C03"


@pytest.mark.parametrize(
    "step,reason",
    [
        ({"op": "text", "ids": ["C-label"], "text": "Changed"}, "local edits"),
        ({"op": "move", "ids": ["C-edge"], "dx": 4}, "local edits"),
        ({"op": "front", "ids": ["C-label"]}, "local edits"),
        ({"op": "duplicate", "ids": ["C-edge"]}, "local edits"),
        ({"op": "delete", "ids": ["C-label"]}, "local edits"),
        ({"op": "lock", "ids": ["C-edge"]}, "locked"),
        ({"op": "hide", "ids": ["C-label"]}, "hidden"),
        ({"op": "group", "ids": ["B-label", "C-label"], "text": "Mixed"}, "group"),
        (
            {"op": "group", "ids": ["B-edge", "C-edge"], "text": "Anonymous marks"},
            "group",
        ),
        (
            {"op": "connect", "ids": ["B-label", "C-label"], "link": "line"},
            "connection",
        ),
    ],
)
def test_refuse_local_target_edits_and_mixed_panels(local, step, reason):
    doc, _, new = plate(local, letters="ABC")
    edited = change(local, doc, step)
    blocked(local, edited, new, reason)
    # Discarded branches do not taint a later edit from the clean base.
    restored = post(local, path(doc) + "/jump", expected=2, target="undo")
    branch = change(local, restored, {"op": "move", "ids": ["A-label"], "dx": 3})
    assert replace(local, branch, new, preview=True)["letter"] == "C"


def test_unassigned_art_and_target_aliases_are_conflicts(local):
    doc, _, new = plate(local, letters="ABC")
    added = post(
        local,
        path(doc) + "/add",
        expected=1,
        item={"key": "text", "text": "Annotation"},
    )
    blocked(local, added, new, "unassigned")
    post(local, path(doc) + "/jump", expected=2, target=1)
    named = post(
        local,
        path(doc) + "/aliases",
        expected=1,
        id="C-edge",
        aliases=["Signal border", "信号边界"],
    )
    blocked(local, named, new, "aliases")


@pytest.mark.parametrize("subject", ["source", "plate"])
def test_recheck_both_heads_at_save(local, subject):
    doc, _, new = plate(local, letters="ABC")
    replace(local, doc, new, preview=True)
    if subject == "plate":
        change(local, doc, {"op": "move", "ids": ["A-label"], "dx": 3})
    else:
        change(local, new, {"op": "move", "ids": ["edge"], "dx": 3})
    blocked(local, doc, new, "changed")


def test_legacy_plate_and_changed_layer_count(local, tmp_path):
    doc, sources, new = plate(local, letters="ABC")
    folder = tmp_path / doc["key"]
    # Older projects have the public recipe and immutable Studio revisions only.
    recipe = local.get(path(doc) + "/panels").json()
    (folder / "panels.json").write_text(json.dumps(recipe), encoding="utf8")
    doc = change(local, doc, {"op": "back", "ids": ["B-label"]})
    change(local, new, {"op": "duplicate", "ids": ["edge"], "dy": 30})
    new["revision"] = 2
    before = active(folder)
    # The old A source may even be offline.
    (tmp_path / sources[0]["key"]).rename(tmp_path / "unavailable")
    preview = replace(local, doc, new, preview=True)
    assert (preview["before"], preview["after"]) == (2, 3)
    result = replace(local, doc, new)
    after = active(tmp_path / result["key"])
    assert after.objects["C-edge-copy-1"].marks
    assert [o for o in before.graph.layers if not o.id.startswith("C-")] == [
        o for o in after.graph.layers if not o.id.startswith("C-")
    ]


def test_default_style_and_two_slots_using_different_revisions_of_one_source(
    local, tmp_path
):
    source = ref(figure(local, "Old"))
    doc = post(
        local, path(source) + "/panels/draw", expected=1, sources=[source, source]
    )
    doc = change(
        local, doc, {"op": "connect", "ids": ["A-label", "A-edge"], "link": "line"}
    )
    change(local, source, {"op": "text", "ids": ["label"], "text": "New"})
    newer = {**source, "revision": 2}
    result = replace(local, doc, newer, "B")
    after = active(tmp_path / result["key"])
    assert after.objects["A-label"].marks[0].text == "Old"
    assert after.objects["B-label"].marks[0].text == "New"
    assert after.objects["link-1"] == active(tmp_path / doc["key"]).objects["link-1"]
    assert local.get(path(result) + "/panels").json()["sources"] == [source, newer]
    blocked(local, result, newer, "local edits", "A")


def test_foreign_inventory_and_spoofed_layer_id_are_not_panel_members(local, tmp_path):
    from studio.edit import Result
    from studio.history import replace_sheet

    doc, _, new = plate(local, letters="ABC")
    folder = tmp_path / doc["key"]
    record = folder / "panels.json"
    original = record.read_bytes()
    altered = json.loads(original)
    altered["inventory"]["members"]["C-edge"] = "B"
    record.write_text(json.dumps(altered), encoding="utf8")
    blocked(local, doc, new, "ownership")
    record.write_bytes(original)
    current = active(folder)
    extra = current.objects["B-edge"].model_copy(update={"id": "C-extra"})
    graph = current.graph.model_copy(update={"layers": (*current.graph.layers, extra)})
    changed = current.model_copy(update={"graph": graph})
    replace_sheet(folder, Result(changed, (extra.id,)), expected=1, title="New layer")
    blocked(local, {**doc, "revision": 2}, new, "unassigned")


@pytest.mark.parametrize("reference", ["owner", "mark", "source", "target"])
def test_cross_slot_references_cannot_hide_inside_an_unrelated_layer(
    local, tmp_path, reference
):
    from studio.edit import Result
    from studio.history import replace_sheet

    doc, _, new = plate(local, letters="ABC")
    folder = tmp_path / doc["key"]
    current = active(folder)
    scene = current.graph.scene()
    obj = scene.get("B-edge")
    if reference == "mark":
        obj.marks[0].owner = "C-label"
    else:
        setattr(obj, reference, "C-label")
    changed = current.model_copy(
        update={"graph": type(current.graph).model_validate(scene)}
    )
    replace_sheet(
        folder, Result(changed, ("B-edge",)), expected=1, title="External change"
    )
    doc["revision"] = 2
    blocked(local, doc, new, "cross-panel")


def test_returned_powerpoint_blocks_replacement(local):
    doc, _, new = plate(local, letters="ABC")
    original = post(local, path(doc) + "/deliver", mode="office", expected=1)
    with ZipFile(BytesIO(local.get(original["zip"]).content)) as bundle:
        deck = Presentation(BytesIO(bundle.read("figure.pptx")))
    group = next(s for s in deck.slides[0].shapes if s.name.startswith("A-label "))
    group.left += 80000
    edited = BytesIO()
    deck.save(edited)
    reopened = Presentation(BytesIO(edited.getvalue()))
    assert (
        next(s for s in reopened.slides[0].shapes if s.name == group.name).left
        == group.left
    )
    synced = local.post(
        path(doc) + "/sync?expected=1",
        content=edited.getvalue(),
        headers={"content-type": "application/octet-stream"},
    )
    assert synced.is_success, synced.text[:200]
    blocked(local, synced.json(), new, "PowerPoint")


@pytest.mark.skipif(
    os.environ.get("SCI_VECTOR_POWERPOINT") != "1",
    reason="Set SCI_VECTOR_POWERPOINT=1 with desktop PowerPoint and pywin32.",
)
@pytest.mark.parametrize("width", [89, 183])
def test_desktop_powerpoint_moves_the_replacement_group(local, tmp_path, width):
    from harness.gate import verify_office

    doc, _, new = plate(local, width)
    doc = change(
        local,
        doc,
        {"op": "text", "ids": ["A-label"], "text": "A edited"},
        {"op": "move", "ids": ["B-edge"], "dx": 8},
        {"op": "recolor", "ids": ["D-edge"], "color": "2459B6"},
        {"op": "lock", "ids": ["E-edge"]},
        {"op": "hide", "ids": ["F-edge"]},
    )
    group = change(
        local, new, {"op": "group", "ids": ["label", "edge"], "text": "New C"}
    )
    saved = replace(local, doc, {k: group[k] for k in ("key", "revision")})
    scene = active(tmp_path / saved["key"]).visible()
    output = post(local, path(saved) + "/deliver", expected=1, mode="office")
    for name in ("figure.png", "figure.pptx"):
        (tmp_path / name).write_bytes(local.get(output["files"][name]).content)
    report = verify_office(scene, tmp_path)
    assert report["moved_in_temporary_copy"] == "C-label"
    assert report["delta_pt"] == pytest.approx(15, abs=0.03)
    assert report["other_positions_checked"] == len(scene.layers) - 1
