"""Revision-level human decisions on a diagram and on individual cited relations."""

import json

import pytest
import test_workbench
from studio.history import active
from test_studio_readers import drawing

local = test_workbench.local


def paper(local, text=b"AA activates BB. BB inhibits CC.", layout="flow"):
    draft = local.post("/api/drafts?kind=txt", content=text)
    assert draft.is_success, draft.text
    chosen = local.post(
        "/api/choose", json={"draft": draft.json()["key"], "layout": layout}
    )
    assert chosen.is_success, chosen.text
    return "/api/projects/" + chosen.json()["key"]


def image(local):
    return (
        "/api/projects/"
        + local.post("/api/import?kind=png&ocr=false", content=drawing()).json()["key"]
    )


def check(local, url, ids, action="confirm", **fields):
    endpoint = url + "/readers"
    review = local.get(endpoint).json()
    body = {
        "expected": review["revision"],
        "digest": review["digest"],
        "ids": ids,
        "action": action,
        "attested": action == "confirm",
    }
    return local.post(endpoint, json=body | fields)


def test_picture_batch_requires_attestation_and_rechecks_after_changes(local, tmp_path):
    url = image(local)
    path = url + "/readers"
    initial = local.get(path).json()
    ids = [item["id"] for item in initial["items"]]
    assert len(ids) == 2 and all(item["unnamed"] for item in initial["items"])
    assert check(local, url, ids, attested=False).status_code == 400
    assert check(local, url, ids + ["bad"]).status_code == 400
    assert check(local, url, ids, digest="a" * 64).status_code == 400
    saved = check(local, url, ids, note="Compared with image")
    assert saved.is_success, saved.text
    assert saved.json()["revision"] == 2 and local.get(path).json()["complete"]
    changed = local.post(
        url + "/edit",
        json={
            "expected": 2,
            "steps": [{"op": "rename", "ids": ids[:1], "text": "Left"}],
        },
    )
    assert changed.is_success
    review = local.get(path).json()
    assert [it["status"] for it in review["items"]] == ["changed", "confirmed"]
    assert not review["complete"]
    assert check(local, url, ids[:1], "flag", note="Need author").is_success
    assert not local.get(path).json()["complete"]
    undo = local.post(url + "/jump", json={"expected": 4, "target": 1})
    assert undo.is_success and local.get(path).json() == initial
    assert (tmp_path / url.split("/")[-1] / "input.bin").read_bytes() == drawing()


def test_edited_original_blocks_confirmation(local, tmp_path):
    url = image(local)
    folder = tmp_path / url.split("/")[-1]
    (folder / "input.bin").write_bytes(drawing() + b"changed")
    review = local.get(url + "/readers").json()
    assert review["stale"] and not review["complete"]
    assert check(local, url, ["obj_001"]).status_code == 400


def test_decisions_survive_four_layouts_and_undo(local):
    url = paper(local)
    path = url + "/readers"
    review = local.get(path).json()
    assert len(review["items"]) == 2
    assert not review["complete"]
    first = review["items"][0]
    assert first["quote"] and first["refs"] == ["s0001"]
    assert check(local, url, ["edge-1"], "delete").is_success
    result = check(local, url, ["edge-1"])
    assert result.is_success, result.text
    for layout in ("panels", "landscape", "focus", "flow"):
        data = local.get(path).json()
        assert len(data["items"]) == 1
        assert data["items"][0]["status"] == "confirmed"
        assert data["items"][0]["stable"] == "edge-2"
        assert data["items"][0]["verb"] == "inhibits"
        assert len(data["removed"]) == 1
        body = {
            "expected": data["revision"],
            "digest": data["digest"],
            "layout": layout,
        }
        preview = local.post(path + "/layout", json=body | {"preview": True})
        assert preview.is_success and "<svg" in preview.json()["svg"]
        assert local.get(path).json() == data
        saved = local.post(path + "/layout", json=body)
        assert saved.is_success, saved.text
        assert local.post(path + "/layout", json=body).status_code == 400
    assert local.get(path).json()["complete"]
    packet = local.get(path + "/packet?expected=7").json()
    assert len(packet["captions"]) == 1
    assert packet["captions"][0]["stable"] == "edge-2"
    assert packet["captions"][0]["zh"] and packet["captions"][0]["en"]
    assert len(packet["terms"]) == 2 and not packet["pending"]
    assert local.post(url + "/jump", json={"target": 1, "expected": 7}).is_success
    assert local.get(path).json() == review


def test_decisions_include_defer_reverse_uncertain_and_changed_source(local, tmp_path):
    url = paper(local)
    path = url + "/readers"
    assert check(local, url, ["edge-1"], "defer").is_success
    assert check(local, url, ["edge-2"], "uncertain").is_success
    rows = local.get(path).json()["items"]
    assert [x["status"] for x in rows] == ["deferred", "uncertain"]
    assert rows[1]["kind"] == "optional"
    assert check(local, url, ["edge-1"], "reverse").is_success
    row = local.get(path).json()["items"][0]
    assert row["source"] == rows[0]["target"] and row["risks"]
    assert check(local, url, ["edge-1"]).status_code == 400
    folder = tmp_path / url.split("/")[-1]
    file = folder / active(folder).reference / "sources.json"
    source = json.loads(file.read_text(encoding="utf8"))
    source["entries"]["s0001"]["text"] = "AA activates BB."
    file.write_text(json.dumps(source), encoding="utf8")
    assert local.get(path).json()["stale"]
    assert check(local, url, ["edge-2"]).status_code == 400
    packet = local.get(path + "/packet?expected=4").json()
    assert not packet["captions"] and len(packet["pending"]) == 2


def test_cross_figure_label_conflict_reopens_wording(local):
    one, two = paper(local), paper(local)
    assert check(local, one, ["edge-1"]).is_success
    assert check(local, two, ["edge-1"]).is_success
    node = local.get(two + "/readers").json()["items"][0]["source"]
    edit = local.post(
        two + "/edit",
        json={
            "expected": 2,
            "steps": [{"op": "rename", "ids": [node], "text": "Alternate"}],
        },
    )
    assert edit.is_success
    packet = local.get(
        one + "/readers/packet?expected=2&other=" + two.split("/")[-1]
    ).json()
    assert packet["conflicts"]
    assert not local.get(two + "/readers/packet?expected=3").json()["captions"]
    assert local.get(one + "/readers/packet?expected=1").status_code == 400


@pytest.mark.parametrize(
    ("quote", "verb", "risk"),
    [
        ("In cold rooms, AA activates BB.", "activates", "condition"),
        ("AA is associated with BB.", "causes", "causal"),
        ("AA does not activate BB.", "activates", "negation"),
        ("AA activates BB after 2 hours.", "activates after 2 minutes", "unit"),
    ],
)
def test_fidelity_checks(quote, verb, risk):
    from narratives.trace import inspect_claim

    data = inspect_claim(quote, "AA", verb, "BB")
    assert any(risk in note.casefold() for note in data["risks"])


def test_inspect_and_correct_terminal_preserves_source_and_neighbours(local):
    from io import BytesIO

    from PIL import Image, ImageDraw

    image = Image.new("RGB", (460, 210), "white")
    pen = ImageDraw.Draw(image)
    pen.rectangle((20, 55, 150, 160), "#128080")
    pen.rectangle((305, 55, 440, 160), "#AA5634")
    pen.rectangle((165, 104, 292, 108), "#1D1A35")
    pen.rectangle((288, 91, 292, 121), "#1D1A35")
    stream = BytesIO()
    image.save(stream, format="PNG")
    source = stream.getvalue()
    check = local.post("/api/readers/inspect", content=source)
    assert check.is_success and len(check.json()["regions"]) == 9
    initial = local.post("/api/import?kind=png&ocr=false", content=source).json()
    url = "/api/projects/" + initial["key"]
    original = local.get(url + "/source").content
    report = local.get(url + "/readers").json()
    item = next(it for it in report["items"] if it["route"])
    assert item["route"]["kind"] == "possible inhibition bar"
    key = item["id"]
    body = {
        "expected": 1,
        "digest": report["digest"],
        "id": key,
        "tail": [166, 106],
        "tip": [290, 106],
        "kind": "inhibition",
    }
    assert not local.post(
        url + "/readers/route", json=body | {"tail": [461, 106]}
    ).is_success
    saved = local.post(url + "/readers/route", json=body)
    assert saved.is_success, saved.text
    assert saved.json()["changed"] == [key]

    def neighbours(doc):
        return [o for o in doc["objects"] if o["id"] != key]

    assert neighbours(saved.json()) == neighbours(initial)
    assert local.get(url + "/source").content == original
    assert (
        local.post(url + "/jump", json={"expected": 2, "target": "undo"}).json()[
            "objects"
        ]
        == initial["objects"]
    )


def test_units_greek_indices_and_mixed_scripts_are_never_silently_normalized():
    from reconstruction.checks import check_text

    findings = check_text("β₂ 细胞 IL2 · 1.50 μm ⊣")
    assert len(findings) == 5


def test_read_only_inspection_does_not_accept_measured_plots(local):
    from io import BytesIO

    from PIL import Image, ImageDraw

    image = Image.new("RGB", (480, 320), "white")
    pen = ImageDraw.Draw(image)
    pen.line((40, 20, 40, 285, 462, 285), "black", width=3)
    for x in range(60, 451, 42):
        pen.line((x, 285, x, 295), "black", width=2)
    for y in range(33, 269, 31):
        pen.line((30, y, 40, y), "black", width=2)
    stream = BytesIO()
    image.save(stream, format="PNG")
    result = local.post("/api/readers/inspect", content=stream.getvalue()).json()
    assert result["reference_only"] and not result["regions"]
    assert not local.get("/api/projects").json()


def test_boundary_correction_keeps_untouched_reviews_and_one_undo(local):
    url = image(local)
    path = url + "/readers"
    ids = [item["id"] for item in local.get(path).json()["items"]]
    assert check(local, url, ids).is_success
    result = local.post(
        url + "/correct",
        json={
            "expected": 2,
            "change": {"op": "rename", "ids": ids[:1], "name": "Revised"},
        },
    )
    assert result.is_success, result.text
    rows = local.get(path).json()["items"]
    assert [row["status"] for row in rows] == ["changed", "confirmed"]
    assert local.post(url + "/jump", json={"target": "undo", "expected": 3}).is_success
    assert local.get(path).json()["complete"]


def test_source_context_is_verbatim_and_deletion_keeps_last_arrow_out(local):
    url = paper(local, b"Under cool conditions, AA activates BB.")
    path = url + "/readers"
    first = local.get(path).json()
    assert first["items"][0]["conditions"] == ["Under cool conditions"]
    assert (
        check(local, url, ["edge-1"], context="under broken conditions").status_code
        == 400
    )
    assert check(local, url, ["edge-1"], context="Under cool conditions").is_success
    assert check(local, url, ["edge-1"], "delete").is_success
    data = local.get(path).json()
    assert not data["items"] and len(data["removed"]) == 1
    result = local.post(
        path + "/layout",
        json={
            "expected": 3,
            "digest": data["digest"],
            "layout": "focus",
        },
    )
    assert result.is_success, result.text
    assert not local.get(path).json()["items"]


def test_plain_packet_keeps_notes_private_and_expands_only_attested_initials(local):
    from studio.readers140_packet import _expansion

    url = paper(local)
    marker = "Only in the source notes"
    assert check(local, url, ["edge-1"], note=marker).is_success
    endpoint = url + "/readers/packet?expected=2"
    assert marker not in local.get(endpoint).text
    assert marker in local.get(endpoint + "&include_quotes=true").text
    row = {"quote": "Compare near infrared (NI) measurements.", "refs": ["s0010"]}
    assert _expansion("NI", [row])["expansion"] == "near infrared"
    row2 = {"quote": "Not identified (NI).", "refs": ["s0011"]}
    assert not _expansion("NI", [row, row2])["expansion"]


def test_resolution_note_required_and_manual_edits_protected(local):
    url = paper(local)
    path = url + "/readers"
    assert check(local, url, ["edge-1"], "flag", note="Recheck terminology").is_success
    assert check(local, url, ["edge-1"]).status_code == 400
    assert check(
        local, url, ["edge-1"], note="Resolved by checking the quote"
    ).is_success
    data = local.get(path).json()
    node = data["items"][0]["source"]
    result = local.post(
        url + "/edit",
        json={"expected": 3, "steps": [{"op": "move", "ids": [node], "dx": 3}]},
    )
    assert result.is_success, result.text
    redraw = local.post(
        path + "/layout",
        json={"expected": 4, "layout": "focus", "digest": data["digest"]},
    )
    assert redraw.status_code == 400 and "manual edits" in redraw.text
    assert local.get(url).json()["revision"] == 4
