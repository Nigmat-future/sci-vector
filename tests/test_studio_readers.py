"""Studio reader exchanges must preserve editable projects and manuscript provenance."""

import json
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import test_workbench
from PIL import Image, ImageDraw

local = test_workbench.local
ROOT = Path(__file__).resolve().parents[1]
ARTICLE = ROOT / "examples/evidence/articles/PMC10660914.txt"
PLAN = ROOT / "examples/narratives/PMC10660914.reply.json"


def parts():
    return [
        {"name": "Left", "outline": [[100, 100], [300, 100], [300, 300], [100, 300]]},
        {"name": "Right", "outline": [[330, 100], [530, 100], [530, 300], [330, 300]]},
    ]


def drawing():
    picture = Image.new("RGB", (640, 400), "white")
    pen = ImageDraw.Draw(picture)
    pen.ellipse((150, 135, 270, 265), fill="#25878C")
    pen.ellipse((370, 135, 490, 265), fill="#375CC1")
    stream = BytesIO()
    picture.save(stream, "PNG")
    return stream.getvalue()


def exchange(data, *, pictures):
    with ZipFile(BytesIO(data)) as archive:
        task = json.loads(archive.read("task.json"))
        template = json.loads(archive.read("reply-template.json"))
        assert template["digest"] == task["digest"]
        assert set(archive.namelist()) == {
            "task.json",
            "reply-template.json",
            "Read me.txt",
            *(item["file"] for item in task["pictures"]),
        }
        assert bool(task["pictures"]) == pictures
        assert "input.bin" not in str(task) and "project.json" not in str(task)
        return template


def test_outline_preview_is_selective_source_bound_and_undoable(local, monkeypatch):
    def unavailable(*_):
        raise AssertionError("The file exchange must not contact a model")

    monkeypatch.setattr("studio.advice.ask", unavailable)
    initial = local.post("/api/import?kind=png&ocr=false", content=drawing()).json()
    url = "/api/projects/" + initial["key"]
    path = url + "/reading/"
    template = exchange(local.get(path + "question?expected=1").content, pictures=True)
    proposal = path + "preview?expected=1"
    template["reply"] = {"parts": [*parts(), {"name": "Missing outline"}]}
    for body in [
        {"file": "{}"},
        {"local": True, "file": "{}"},
        {},
        {"local": "false"},
        {"file": json.dumps({**template, "digest": "0" * 64})},
    ]:
        assert local.post(proposal, json=body).status_code in (400, 422)
    answer = {"file": json.dumps(template)}
    preview = local.post(proposal, json=answer).json()
    assert len(preview["changes"]) == 2
    assert len(preview["skipped"]) == 1
    assert local.get(url).json() == initial
    selected = {
        "expected": 1,
        "digest": preview["digest"],
        "changes": preview["changes"][:1],
    }
    for bad in [
        {"digest": "1" * 64},
        {"changes": []},
        {"changes": [{"op": "rename", "ids": ["obj_001"], "name": "Fake"}]},
    ]:
        assert local.post(path + "apply", json=selected | bad).status_code in (400, 422)
    assert local.get(url).json() == initial
    saved = local.post(path + "apply", json=selected).json()
    assert saved["revision"] == 2
    labels = {o["label"] for o in saved["objects"]}
    assert "Left" in labels and "Right" not in labels
    assert local.post(path + "apply", json=selected).status_code == 400
    assert local.post(path + "preview?expected=2", json=answer).status_code == 400
    restored = local.post(url + "/jump", json={"target": "undo", "expected": 2}).json()
    assert restored["objects"] == initial["objects"]


def test_reading_rejects_a_replaced_source_even_when_pixels_match(local, tmp_path):
    img = drawing()
    pic = local.post("/api/import?kind=png&ocr=false", content=img).json()
    (tmp_path / pic["key"] / "input.bin").write_bytes(img + b"changed")
    url = "/api/projects/" + pic["key"] + "/reading/question?expected=1"
    response = local.get(url)
    assert response.status_code == 400 and "source image changed" in response.text


def test_local_model_requires_an_explicit_preview(local, monkeypatch):
    calls = []

    def read(task, provider):
        calls.append((task.name, provider))
        return task.read(json.dumps({"parts": parts()}))

    monkeypatch.setattr("studio.advice.ask", read)
    pic = local.post("/api/import?kind=png&ocr=false", content=drawing()).json()
    url = "/api/projects/" + pic["key"]
    assert calls == []
    reply = local.post(url + "/reading/preview?expected=1", json={"local": True})
    assert len(reply.json()["changes"]) == 2
    assert calls == [("reading", "local")]
    assert local.get(url).json() == pic


def test_paper_redraw_rechecks_arrows_and_keeps_the_first_draft(local):
    first = local.post("/api/drafts?kind=txt", content=ARTICLE.read_bytes()).json()
    base = "/api/drafts/" + first["key"]
    assert len(first["edges"]) >= 2 and all(e["quote"] for e in first["edges"])
    original = local.get(base + "/focus").content
    assert local.post(base + "/redraw", json={"omit": ["edge-999"]}).status_code == 400
    template = exchange(local.get(base + "/plan/question").content, pictures=False)
    template["reply"] = json.loads(PLAN.read_bytes())
    request = {
        "suggestion": {"file": json.dumps(template)},
        "theme": "marine",
        "style": "ink",
    }
    plan = local.post(base + "/plan/preview", json=request)
    assert plan.status_code == 200, plan.text[:300]
    info = plan.json()
    assert info["title"] == template["reply"]["title"]
    assert len(info["edges"]) == len(template["reply"]["relations"])
    assert info["changes"] == [] and not any(e["check"] for e in info["edges"])
    template["reply"]["relations"][0]["quote"] = "Invented conclusion."
    template["reply"]["relations"][1]["target"] = "node-nowhere"
    request["suggestion"]["file"] = json.dumps(template)
    marked = local.post(base + "/plan/preview", json=request).json()
    assert len(marked["edges"]) == len(info["edges"]) - 1
    assert "left out" in marked["changes"][0]
    assert marked["edges"][0]["check"] and marked["edges"][0]["issues"]
    assert not any(e["check"] for e in marked["edges"][1:])
    new = local.post(
        base + "/redraw", json={"omit": ["edge-1"], "theme": "marine"}
    ).json()
    assert new["key"] != first["key"]
    assert [e["quote"] for e in new["edges"]] == [
        e["quote"] for e in first["edges"][1:]
    ]
    assert local.get(base + "/focus").content == original
    assert local.get("/api/projects").json() == []
    chosen = local.post(
        "/api/choose", json={"draft": new["key"], "layout": "focus"}
    ).json()
    review = local.get("/api/projects/" + chosen["key"] + "/review").json()
    assert [e["quote"] for e in review["objects"].values() if e["role"] == "edge"] == [
        e["quote"] for e in new["edges"]
    ]


def test_correcting_a_marked_arrow_clears_the_mark(local):
    """The first draft may be wrong. A couple of corrections must put it right."""
    text = b"AA inhibits BB. CC may activate DD."
    draft = local.post("/api/drafts?kind=txt", content=text).json()
    base = "/api/drafts/" + draft["key"]
    template = exchange(local.get(base + "/plan/question").content, pictures=False)
    names = [f"{letter}{letter}" for letter in "ABCD"]
    ref = draft["sentences"][0]["ref"]
    template["reply"] = {
        "title": "Two effects",
        "title_ref": ref,
        "subjects": [
            {"id": f"node-{n.lower()}", "label": n, "glyph": "none", "ref": ref}
            for n in names
        ],
        "relations": [
            {
                "source": "node-bb",
                "target": "node-aa",
                "label": "activates",
                "ref": ref,
                "quote": "AA inhibits BB.",
            },
            {
                "source": "node-cc",
                "target": "node-dd",
                "label": "activates",
                "ref": ref,
                "quote": "CC may activate DD.",
            },
        ],
    }
    reply = {"suggestion": {"file": json.dumps(template)}}
    wrong = local.post(base + "/plan/preview", json=reply).json()
    assert [e["check"] for e in wrong["edges"]] == [True, True]
    url = "/api/drafts/" + wrong["key"] + "/redraw"
    turned = {"id": "edge-1", "reverse": True, "verb": "inhibits"}
    dashed = {"id": "edge-2", "optional": True}
    for bad in (
        [turned, turned],
        [{"id": "edge-9", "reverse": True}],
        [{"id": "edge-1", "verb": ""}],
    ):
        assert local.post(url, json={"fixes": bad}).status_code in (400, 422)
    right = local.post(url, json={"fixes": [turned, dashed]}).json()
    assert [(e["from"], e["verb"], e["to"], e["kind"]) for e in right["edges"]] == [
        ("AA", "inhibits", "BB", "flow"),
        ("CC", "activates", "DD", "optional"),
    ]
    assert not any(e["check"] for e in right["edges"])
    # The end of the connector follows the corrected verb in both directions.
    for draft, ends in ((wrong, ["arrow", "arrow"]), (right, ["inhibition", "arrow"])):
        figure = local.post(
            "/api/choose", json={"draft": draft["key"], "layout": "focus"}
        ).json()
        found = {o["id"]: o["link"] for o in figure["objects"] if o["link"]}
        assert [found["edge-1"], found["edge-2"]] == ends
    # A figure chosen before it is corrected still says which arrows to check.
    unfixed = local.post(
        "/api/choose", json={"draft": wrong["key"], "layout": "focus"}
    ).json()
    asked = {o["id"] for o in unfixed["objects"] if o["needs_review"]}
    assert {"edge-1", "edge-2"} <= asked


def test_cited_arrows_are_checked_and_preserve_prior_evidence(local):
    text = b"AA may activate BB. BB may inhibit CC."
    draft = local.post("/api/drafts?kind=txt", content=text).json()
    assert not draft["edges"] and len(draft["sentences"]) == 2
    base = "/api/drafts/" + draft["key"] + "/cite"
    first = dict(
        **draft["sentences"][0],
        subject="AA",
        verb="may activate",
        target="BB",
        optional=True,
    )
    for change, marked in [
        ({"quote": "AA may activate BB"}, False),
        ({"ref": "s9999"}, False),
        ({"verb": "inhibits"}, True),
        ({"subject": "BB", "target": "AA"}, True),
        ({"verb": "activates", "optional": False}, True),
        ({"quote": "AA was never measured."}, True),
    ]:
        edge = local.post(base, json=first | change).json()["edges"][0]
        assert edge["check"] == marked, change
        if not marked:
            assert edge["quote"] == first["quote"]
            assert edge["refs"] == [first["ref"]]
    saved = local.post(base, json=first)
    assert saved.status_code == 200, saved.text[:300]
    new = saved.json()
    assert len(new["edges"]) == 1 and new["edges"][0]["kind"] == "optional"
    path = "/api/drafts/" + new["key"] + "/cite"
    assert local.post(path, json=first).status_code == 400
    second = dict(
        **draft["sentences"][1],
        subject="BB",
        verb="may inhibit",
        target="CC",
        optional=True,
    )
    final = local.post(path, json=second).json()
    assert [edge["quote"] for edge in final["edges"]] == [
        first["quote"],
        second["quote"],
    ]
    assert len(final["layouts"]) == 4 and local.get("/api/projects").json() == []
