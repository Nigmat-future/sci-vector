"""End-to-end calls against a real workspace. No mocks, network or Office required."""

import re
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sci-vector/scripts"))


@pytest.fixture
def local(tmp_path: Path):
    from studio.service import application

    with TestClient(application(tmp_path), base_url="http://127.0.0.1:8101") as app:
        response = app.get("/")
        assert response.status_code == 200
        hit = re.search('<meta name="sv-token" content="([^"]+)">', response.text)
        assert hit
        app.headers.update({"X-Sci-Vector": hit[1]})
        yield app


def create(app):
    r = app.post("/api/new", json={"kind": "blank", "title": "Proof"})
    assert r.status_code == 200, r.text[:160]
    return "/api/projects/" + r.json()["key"]


def test_partial_history_rebuilds_visibility_and_checks_the_target(local, tmp_path):
    path = create(local)
    item = {"expected": 1, "item": {"key": "neuron"}}
    local.post(path + "/add", json=item).raise_for_status()
    step = {"op": "hide", "ids": ["neuron-1"]}
    hidden = local.post(
        path + "/edit", json={"expected": 2, "steps": [step], "partial": True}
    ).json()
    assert "<g " not in hidden["delta"]
    undo = {"target": "undo", "expected": 3, "partial": True}
    shown = local.post(path + "/jump", json=undo).json()
    assert 'id="neuron-1"' in shown["delta"] and 'id="paper"' not in shown["delta"]
    assert shown["revision"] == 2 and shown["redo"]
    redo = {"target": "redo", "expected": 2, "partial": True}
    assert local.post(path + "/jump", json=undo).status_code == 400
    assert "<g " not in local.post(path + "/jump", json=redo).json()["delta"]
    folder = tmp_path / shown["key"] / "revisions"
    target = folder / "000002/graph.json"
    original = target.read_bytes()
    target.write_bytes(b"{}")
    assert local.post(path + "/jump", json=undo).status_code == 400
    assert local.get(path).json()["revision"] == 3
    target.write_bytes(original)
    (folder / "000003/graph.json").write_bytes(b"{}")
    recovered = local.post(path + "/jump", json=undo).json()
    assert recovered["revision"] == 2 and "delta" not in recovered


def test_private_workspace_rejects_foreign_origins(tmp_path: Path) -> None:
    from studio.service import application

    with TestClient(application(tmp_path), base_url="http://127.0.0.1") as app:
        assert app.get("/", headers={"Host": "attacker.test"}).status_code in (400, 403)
        assert app.post("/api/new", json={"kind": "blank"}).status_code == 403
        assert app.get("/api/projects").status_code == 403
        assert app.get("/", headers={"Origin": "http://bad.invalid"}).status_code == 403


def test_builtin_preview_requires_verified_graph_and_visible_layers(
    local, tmp_path, monkeypatch
):
    from studio import routes
    from studio.history import index

    path = create(local)
    folder = tmp_path / path.rsplit("/", 1)[1]
    local.post(
        path + "/add", json={"expected": 1, "item": {"key": "neuron"}}
    ).raise_for_status()
    expected = local.get(path + "/art").content
    digest = index(folder).current.graph_hash
    file = f"plate-{digest}.svg"
    (folder / file).write_bytes(b"untrusted")
    preview = tmp_path / "application"
    preview.mkdir()
    monkeypatch.setattr(routes, "BUILTIN_ART", preview)
    assert local.get(path + "/art").content == expected
    (preview / file).write_bytes(expected)
    with monkeypatch.context() as mp:
        mp.setattr(
            routes, "svg_text", lambda _: pytest.fail("Redrew the bundled preview")
        )
        assert local.get(path + "/art?revision=2").content == expected
    step = {"op": "hide", "ids": ["neuron-1"]}
    local.post(path + "/edit", json={"expected": 2, "steps": [step]}).raise_for_status()
    assert index(folder).current.graph_hash == digest
    assert "neuron-1" not in local.get(path + "/art").text
    (folder / "revisions/000002/graph.json").write_bytes(b"{}")
    assert local.get(path + "/art?revision=2").status_code == 400


def test_library_preview_matches_selected_detail(local) -> None:
    from studio.author import icon

    path = "/api/icons/heart?style=ink"
    previews = [local.get(f"{path}&detail={i}").text for i in (1, 2, 3)]
    assert previews == [icon("heart", "ink", i) for i in (1, 2, 3)]
    assert len(set(previews)) == 3
    assert local.get(path).text == previews[1]
    assert local.get(path + "&detail=4").status_code == 422


def test_gather_restores_nested_paint_order_in_studio(local):
    from test_reading import box

    im = Image.new("RGB", (450, 350), "white")
    paint = ImageDraw.Draw(im)
    paint.ellipse((30, 15, 400, 335), "#adc7de")
    paint.ellipse((105, 67, 305, 283), "#a58cc3")
    paint.ellipse((172, 119, 247, 194), "#674686")
    buf = BytesIO()
    im.save(buf, "PNG")
    doc = local.post("/api/import?kind=png&ocr=false", content=buf.getvalue()).json()
    path = "/api/projects/" + doc["key"]
    for row in [
        box("Nucleolus", 166, 116, 253, 199),
        box("Nucleus", 100, 61, 311, 288),
        box("Cell", 15, 5, 425, 342),
    ]:
        doc = local.post(
            path + "/correct",
            json={"expected": doc["revision"], "change": {"op": "gather", **row}},
        ).json()
    background, *parts = doc["objects"]
    assert background["role"] == "background"
    assert [o["label"] for o in parts] == ["Cell", "Nucleus", "Nucleolus"]


def test_cluster_preview_and_insertion_share_arrangement(local):
    from studio.author import icon

    path = create(local)
    url = "/api/icons/t-cell?style=ink&angle=22.5&count=3"
    expected = icon("t-cell", "ink", 2, 22.5, 3)
    assert local.get(url).text == expected
    assert local.get(url.replace("count=3", "count=13")).status_code == 422
    item = {"key": "t-cell", "style": "ink", "angle": 22.5, "count": 3}
    result = local.post(path + "/add", json={"expected": 1, "item": item})
    assert result.status_code == 200, result.text[:300]
    cluster = next(o for o in result.json()["objects"] if o["id"] == "t-cell-1")
    assert cluster["visible_count"] == expected.count("<path")
    assert cluster["visible_count"] > icon("t-cell", "ink").count("<path")


def test_structure_import_is_local_and_creates_a_vector_project(local):
    from test_structures import cif, rod

    url = "/api/import?kind=mmcif&look=ribbon&name=Protein"
    headers = {"content-type": "application/octet-stream"}
    bad = local.post(url, content=b"data_wrong\n", headers=headers)
    assert bad.status_code == 400
    assert local.get("/api/projects").json() == []
    response = local.post(url, content=cif(rod()).encode(), headers=headers)
    assert response.status_code == 200, response.text[:300]
    info = response.json()
    assert info["name"] == "Protein" and not info["image"]
    assert any(o["role"] == "node" and o["visible_count"] for o in info["objects"])
    art = local.get("/api/projects/" + info["key"] + "/art").text
    assert "<path" in art and "<image" not in art


def test_described_motion_is_a_preview_until_explicitly_saved(local):
    sample = local.post("/api/new", json={"kind": "sample"}).json()
    path = "/api/projects/" + sample["key"] + "/timeline"
    initial = local.get(path).json()
    body = {"expected": 1, "prompt": "Highlight the first receptor"}
    reply = local.post(path + "/preview", json=body)
    assert reply.status_code == 200, reply.text[:300]
    assert set(reply.json()["tracks"]) == {"receptor-1"}
    for change in [{"expected": 2}, {"prompt": "Highlight the missing cell"}]:
        assert local.post(path + "/preview", json=body | change).status_code == 400
    assert local.get(path).json() == initial
    saved = local.post(path, json={"expected": 1, "timeline": reply.json()})
    assert saved.status_code == 200
    assert local.get(path).json() == reply.json()


def test_create_insert_change_and_export(local) -> None:
    path = create(local)
    r = local.post(path + "/add", json={"expected": 1, "item": {"key": "neuron"}})
    assert r.status_code == 200, r.text[:160]
    assert r.json()["revision"] == 2
    key = r.json()["changed"][0]
    assert key in local.get(path + "/art").text
    req = {"expected": 2, "prompt": f"将{key}改成蓝色"}
    check = local.post(path + "/edit", json={**req, "preview": True}).json()
    assert check["changed"] == [key]
    assert check["order"] == ["paper", key]
    assert 'id="paper"' not in check["delta"]
    assert key in check["delta"]
    assert local.get(path).json()["revision"] == 2
    r = local.post(path + "/edit", json=req)
    assert r.status_code == 200, r.text[:160]
    assert r.json()["revision"] == 3
    assert local.post(path + "/edit", json=req).status_code in (400, 409)
    result = local.post(
        path + "/deliver", json={"mode": "office", "expected": 3}
    ).json()
    with ZipFile(BytesIO(local.get(result["zip"]).content)) as bundle:
        assert "figure.pptx" in bundle.namelist()
        assert "graph.json" in bundle.namelist()
        assert "sources.json" not in bundle.namelist()
        response = local.post(
            "/api/import?kind=pptx", content=bundle.read("figure.pptx")
        )
        assert response.status_code == 200, response.text[:160]
        assert response.json()["native"]
    assert (
        local.post(path + "/jump", json={"target": "undo", "expected": 3}).json()[
            "revision"
        ]
        == 2
    )


def test_detail_proof_and_download_share_a_revision(local) -> None:
    path = create(local)
    data = local.post(
        path + "/add", json={"expected": 1, "item": {"key": "neuron"}}
    ).json()
    key = data["changed"][0]
    body = {"expected": 2, "only": [key], "detail": {"label": "Neuronal process"}}
    ref = local.post(path + "/detail", json=body)
    assert ref.status_code == 200 and "Neuronal process" in ref.text
    assert local.post(path + "/detail", json={**body, "expected": 1}).status_code == 400
    assert (
        local.post(path + "/detail", json={**body, "only": ["paper"]}).status_code
        == 400
    )
    result = local.post(
        path + "/deliver", json={**body, "mode": "detail", "formats": []}
    )
    result.raise_for_status()
    assert result.json()["revision"] == 2
    with ZipFile(BytesIO(local.get(result.json()["zip"]).content)) as bundle:
        assert bundle.read("plate.svg") == ref.content
        assert "plate.pptx" in bundle.namelist()
        assert not any(n.startswith("animation.") for n in bundle.namelist())
    assert local.get(path).json()["revision"] == 2


def test_narrative_roundtrip(local) -> None:
    paper = b"From tissue to cells\n\nWe used microscopy to study tissue. RNA profiles were associated with cell states."
    res = local.post("/api/drafts?kind=txt", content=paper)
    assert res.status_code == 200, res.text[:240]
    info = res.json()
    assert len(info["layouts"]) == 4
    response = local.post("/api/choose", json={"draft": info["key"], "layout": "flow"})
    assert response.status_code == 200, response.text[:200]
    path = "/api/projects/" + response.json()["key"]
    assert local.get(path + "/review").json()["objects"]
    assert local.get(path + "/art").headers["content-type"].startswith("image/svg+xml")
    check = local.post(path + "/preflight", json={"id": "single"})
    assert check.status_code == 200, check.text[:160]
    for mode in ("motion", "print"):
        response = local.post(path + "/deliver", json={"expected": 1, "mode": mode})
        assert response.status_code == 200, response.text[:200]
        names = response.json()["files"]
        assert ("animation.html" if mode == "motion" else "figure.pdf") in names


def test_image_reconstruction_and_correction(local) -> None:
    image = Image.new("RGB", (420, 240), "white")
    pen = ImageDraw.Draw(image)
    for x in (30, 250):
        pen.ellipse((x, 60, x + 100, 160), fill="#8a36c8")
    buf = BytesIO()
    image.save(buf, format="PNG")
    response = local.post("/api/import?kind=png&ocr=false", content=buf.getvalue())
    assert response.status_code == 200, response.text[:160]
    path = "/api/projects/" + response.json()["key"]
    assert local.get(path + "/source").headers["content-type"].startswith("image/png")
    parts = local.get(path + "/review").json()["objects"]
    assert len(parts) == 2
    response = local.post(
        path + "/correct",
        json={
            "expected": 1,
            "change": {"op": "merge", "ids": [p["id"] for p in parts], "name": "Pair"},
        },
    )
    assert response.status_code == 200, response.text[:260]
    assert len(local.get(path + "/review").json()["objects"]) == 1
    assert (
        local.post(path + "/jump", json={"target": "undo", "expected": 2}).status_code
        == 200
    )
    assert len(local.get(path + "/review").json()["objects"]) == 2


def test_reconstruction_retains_hand_order_and_checks_partition(local, tmp_path):
    import json

    image = Image.new("RGB", (500, 220), "white")
    for x in (35, 180, 345):
        ImageDraw.Draw(image).ellipse((x, 55, x + 95, 150), fill="#2e609c")
    buf = BytesIO()
    image.save(buf, "PNG")
    doc = local.post("/api/import?kind=png&ocr=false", content=buf.getvalue()).json()
    path = "/api/projects/" + doc["key"]
    order = local.post(
        path + "/edit",
        json={"expected": 1, "steps": [{"op": "front", "ids": ["obj_001"]}]},
    ).json()
    change = {"op": "rename", "ids": ["obj_002"], "name": "Second disc"}
    fixed = local.post(path + "/correct", json={"expected": 2, "change": change})
    fixed.raise_for_status()
    ids = [o["id"] for o in order["objects"]]
    assert ids[-1] == "obj_001"
    assert [o["id"] for o in fixed.json()["objects"]] == ids
    for file in (tmp_path / doc["key"]).glob("*/recipe.json"):
        recipe = json.loads(file.read_text(encoding="utf8"))
        assert recipe["partition"]
        file.write_text(json.dumps({**recipe, "partition": "0" * 64}), encoding="utf8")
    assert (
        local.post(
            path + "/correct", json={"expected": 3, "change": change}
        ).status_code
        == 400
    )
    assert local.get(path).json()["revision"] == 3


def test_failed_import_and_no_arbitrary_files(local, tmp_path: Path) -> None:
    assert (
        local.post("/api/import?kind=png", content=b"not-an-image").status_code == 400
    )
    assert local.get("/api/projects/nonsense").status_code in (404, 422)
    assert local.post("/api/import?kind=exe", content=b"any").status_code in (400, 422)
    assert local.get("/api/projects").json() == []


def test_project_name_is_not_a_path_or_a_figure_title(local):
    path = create(local)
    changes = {"expected": 1, "name": "Study / version two"}
    response = local.post(path + "/name", json=changes)
    response.raise_for_status()
    assert response.json()["title"] == "Proof"
    assert local.get("/api/projects").json()[0]["title"] == changes["name"]
    assert (
        local.post(path + "/name", json={"expected": 1, "name": "   "}).status_code
        == 400
    )
    assert (
        local.get(
            "/api/projects/0000000000000000/download/9999999999999999/../../project.json"
        ).status_code
        != 200
    )


def test_unfold_preview_and_bundle_use_the_same_revision(local):
    path = create(local)
    art = local.post(path + "/add", json={"expected": 1, "item": {"key": "heart"}})
    art.raise_for_status()
    options = {
        "expected": 2,
        "only": art.json()["changed"],
        "detail": {"title": "Heart"},
    }
    preview = local.post(path + "/unfold", json=options)
    preview.raise_for_status()
    view = preview.json()
    assert len(view["timeline"]["tracks"]) > 12
    data = local.post(
        path + "/deliver",
        json={**options, "mode": "unfold", "formats": ["html", "pptx"]},
    )
    data.raise_for_status()
    with ZipFile(BytesIO(local.get(data.json()["zip"]).content)) as archive:
        assert archive.read("source.svg").decode() == view["svg"]
        assert archive.read("parts.svg") != archive.read("source.svg")
        for key in ("source.png", "parts.png"):
            assert Image.open(BytesIO(archive.read(key))).size == (1440, 1800)
        assert {
            "animation.pptx",
            "animation.html",
            "graph.json",
            "timeline.json",
        } <= set(archive.namelist())
    assert local.get(path).json()["revision"] == 2
    assert (
        local.post(path + "/unfold", json={**options, "expected": 1}).status_code == 400
    )


def test_timeline_is_bound_to_revision(local):
    path = create(local)
    local.post(
        path + "/add", json={"expected": 1, "item": {"key": "neuron"}}
    ).raise_for_status()
    timeline = {"duration": 4, "tracks": {"neuron-1": [{"t": 0}, {"t": 4, "x": -23}]}}
    valid = local.post(path + "/timeline", json={"expected": 2, "timeline": timeline})
    valid.raise_for_status()
    assert local.get(path + "/timeline").json()["duration"] == 4
    local.post(
        path + "/jump", json={"target": "undo", "expected": 2}
    ).raise_for_status()
    assert (
        local.post(
            path + "/timeline", json={"expected": 2, "timeline": timeline}
        ).status_code
        == 400
    )
    assert (
        local.post(
            path + "/timeline", json={"expected": 1, "timeline": timeline}
        ).status_code
        == 400
    )
    assert "neuron-1" not in local.get(path + "/timeline").json()["tracks"]
    local.post(
        path + "/jump", json={"target": "redo", "expected": 1}
    ).raise_for_status()
    assert local.get(path + "/timeline").json()["tracks"]["neuron-1"][-1]["x"] == -23


def test_questions_preview_and_one_revision(local):
    path = create(local)
    for rev in (1, 2):
        added = local.post(
            path + "/add",
            json={"expected": rev, "item": {"key": "neuron", "x": 160 * rev, "y": 400}},
        )
        assert added.status_code == 200, added.text[:200]
    query = {
        "expected": 3,
        "prompt": "Make the neuron blue and move it up 12 px",
        "preview": True,
    }
    result = local.post(path + "/edit", json=query).json()
    q = result["question"]
    assert q["candidates"] == ["neuron-1", "neuron-2"]
    assert (
        local.post(path + "/edit", json={**query, "preview": False}).status_code == 400
    )
    query["clarifications"] = {q["key"]: "paper"}
    assert local.post(path + "/edit", json=query).status_code == 400
    query["clarifications"] = {q["key"]: "neuron-2"}
    preview = local.post(path + "/edit", json=query).json()
    assert [s["op"] for s in preview["steps"]] == ["recolor", "move"]
    assert preview["untouched"] == 2 and preview["changed"] == ["neuron-2"]
    assert local.get(path).json()["revision"] == 3
    commit = local.post(path + "/edit", json={**query, "preview": False}).json()
    assert commit["revision"] == 4 and commit["changed"] == preview["changed"]
    assert local.post(path + "/edit", json=query).status_code == 400
    restored = local.post(path + "/jump", json={"target": "undo", "expected": 4}).json()
    assert restored["revision"] == 3


def test_suggestion_is_opt_in_and_never_reruns_on_apply(local, monkeypatch):
    from studio import assist
    from studio.state import Step

    calls = []

    def suggest(sheet, prompt, selection):
        calls.append((prompt, selection))
        return (Step(op="move", ids=tuple(selection), dx=12),)

    monkeypatch.setattr(assist, "propose_steps", suggest)
    path = create(local)
    item = local.post(
        path + "/add", json={"expected": 1, "item": {"key": "neuron"}}
    ).json()
    request = {
        "expected": 2,
        "selection": item["changed"],
        "prompt": "Give this neuron more space.",
    }
    assert (
        local.post(path + "/edit", json={**request, "preview": True}).status_code == 400
    )
    assert (
        local.post(path + "/edit", json={**request, "assist": True}).status_code == 400
    )
    assert not calls
    plan = local.post(
        path + "/edit", json={**request, "assist": True, "preview": True}
    ).json()
    assert plan["revision"] == 2 and plan["steps"][0]["dx"] == 12
    assert local.get(path).json()["revision"] == 2
    accepted = local.post(
        path + "/edit", json={"steps": plan["steps"], "expected": 2}
    ).json()
    assert accepted["changed"] == item["changed"] and len(calls) == 1
    assert (
        local.post(
            path + "/suggest-names", json={"selection": item["changed"], "expected": 2}
        ).status_code
        == 400
    )
