"""Windows Studio integration of reproducible spatial editions and teaching views."""

import json
from io import BytesIO
from zipfile import ZipFile

import pytest
import test_workbench
from pptx import Presentation
from pypdf import PdfReader
from quick import route
from spatial.examples import EXAMPLES
from spatial.model import Finish, Recipe

local = test_workbench.local


@pytest.mark.parametrize(
    "goal,briefs",
    [
        (
            "editions",
            [
                "比较材质",
                "看看不同材质",
                "给我四个材质版本",
                "对比叶绿体的表面效果",
                "切换材质比较",
                "Compare finishes",
                "compare material options",
                "preview several materials",
                "show different finishes",
                "make spatial editions",
            ],
        ),
        (
            "palette",
            [
                "批量改色",
                "批量配色",
                "整图换色",
                "给选区重新配色",
                "使用颜色映射",
                "batch recolor",
                "recolour selected layers",
                "map colours",
                "change the palette",
                "load a color map",
            ],
        ),
        (
            "orbit",
            [
                "绕一圈",
                "做环绕动画",
                "相机旋转动画",
                "光照扫动",
                "剖切动画",
                "orbit the camera",
                "sweep the cut plane",
                "animate the lighting",
                "make a turntable",
                "rotate the camera 360 degrees",
            ],
        ),
        (
            "atlas",
            [
                "做结构图谱",
                "蛋白质多角度",
                "对比结构风格",
                "不同视角的结构",
                "生成分子图谱",
                "make an atlas",
                "PDB style comparison",
                "compare protein views",
                "several structure angles",
                "compare structure styles",
            ],
        ),
    ],
)
def test_quick_intents(goal, briefs):
    for brief in briefs:
        assert route(brief)["task"] == goal, brief
        assert route(brief)["guidance"]
        assert route(brief, "slide.pptx")["task"] == "edit"
        assert route("上一版 " + brief)["task"] == "edit"


def _recipe(name):
    return EXAMPLES[name]().model_dump(mode="json")


def test_every_scene_recovers_and_is_replayable(local):
    from typing import get_args

    base = test_workbench.create(local)
    examples = local.get("/api/spatial/examples").json()
    assert examples.keys() == EXAMPLES.keys()
    for name, recipe in examples.items():
        recipe["camera"]["azimuth"] += 2
        saved = local.post(
            base + "/recovery/" + name,
            content=json.dumps({"revision": 1, "recipe": recipe}),
            headers={"content-type": "application/octet-stream"},
        )
        assert saved.status_code == 200, saved.text
        assert local.get(base + "/recovery/" + name).json()["recipe"] == recipe
    assert local.get(base + "/recovery").json().keys() == EXAMPLES.keys()
    assert local.get(base + "/variations").json()["finishes"] == list(get_args(Finish))
    assert local.get(base + "/recovery/bad").status_code == 422


def test_edition_proof_and_archive(local, tmp_path):
    base = test_workbench.create(local)
    body = {
        "expected": 1,
        "recipe": _recipe("chloroplast"),
        "keep": ["envelope"],
        "finishes": ["gouache", "lacquer", "woodcut", "halo"],
        "palettes": ["original", "marine"],
    }
    proof = local.post(base + "/editions/draw", json=body)
    assert proof.status_code == 200, proof.text[:220]
    rows = proof.json()["variants"]
    assert len(rows) == 8 and all(
        r["image"].startswith("data:image/png;") for r in rows
    )
    assert local.get(base).json()["revision"] == 1
    assert not (tmp_path / base.split("/")[-1] / "exports").exists()
    invalid = dict(
        body,
        finishes=body["finishes"] + ["contour"],
        palettes=["original", "marine", "ember", "fern", "dusk"],
    )
    assert local.post(base + "/editions/draw", json=invalid).status_code in (400, 422)
    assert local.post(
        base + "/editions/choose", json={**body, "index": 8}
    ).status_code in (400, 422)
    res = local.post(base + "/editions/deliver", json={**body, "draft": True})
    assert res.status_code == 200, res.text[:220]
    with ZipFile(BytesIO(local.get(res.json()["zip"]).content)) as archive:
        items = json.loads(archive.read("editions.json"))["variants"]
        assert [i["label"] for i in items] == [r["label"] for r in rows]
        slides = Presentation(BytesIO(archive.read("editions.pptx"))).slides
        assert [s.name for s in slides] == [r["label"] for r in rows]
        assert len(PdfReader(BytesIO(archive.read("editions.pdf"))).pages) == len(rows)
        chosen = Recipe.model_validate_json(archive.read("marine-halo/scene.json"))
    response = local.post(
        base + "/editions/choose", json={**body, "index": 7, "confirmed": True}
    )
    assert response.status_code == 200, response.text[:150]
    copy = response.json()
    assert copy["revision"] == 1 and copy["lineage"]["edition"]["finish"] == "halo"
    assert "envelope" in copy["lineage"]["edition"]["protected_layers"]
    child = "/api/projects/" + copy["key"]
    assert (
        child != base
        and Recipe.model_validate(local.get(child + "/scene").json()) == chosen
    )
    assert local.get(child + "/variations").json()["original"] == body["recipe"]
    assert local.get(base + "/variations").json()["exports"][0]["revision"] == 1
    assert [o["id"] for o in local.get(base).json()["objects"]] == ["paper"]


def test_orbit_steps_and_story(local):
    base = test_workbench.create(local)
    recipe = _recipe("planet")
    plan = {"turn": 90, "frames": 3, "keys": 2, "size": 260, "draft": True}
    body = {"expected": 1, "recipe": recipe, "plan": plan}
    result = local.post(base + "/orbit/draw", json=body)
    assert result.status_code == 200, result.text[:250]
    assert result.json()["order"] == [1, 2, 3, 2]
    assert len(result.json()["images"]) == 3
    first = recipe["items"][0]["id"]
    cues = [
        {"key": 1, "target": first, "caption": "Outer shell", "zoom": 1.2},
        {"key": 2, "target": first, "caption": "同一物体", "zoom": 1.5},
    ]
    bad = local.post(
        base + "/orbit/deliver",
        json={**body, "story": [{**cues[0], "target": "missing"}]},
    )
    assert bad.status_code in (400, 422) and "missing" in bad.text
    assert local.get(base + "/variations").json()["exports"] == []
    result = local.post(base + "/orbit/deliver", json={**body, "story": cues})
    assert result.status_code == 200, result.text[:240]
    with ZipFile(BytesIO(local.get(result.json()["zip"]).content)) as archive:
        assert {
            "index.html",
            "orbit.gif",
            "keyframes.pptx",
            "scene.json",
            "orbit.json",
            "story/animation.html",
            "story/timeline.json",
            "story/graph.json",
            "story/chapters.json",
            "keys/001/figure.pdf",
        } <= set(archive.namelist())
        assert len(Presentation(BytesIO(archive.read("keyframes.pptx"))).slides) == 2
        timeline = json.loads(archive.read("story/timeline.json"))
        assert [x["text"] for x in timeline["captions"]] == ["Outer shell", "同一物体"]
        assert any(
            y.get("scale") == 1.5 for x in timeline["tracks"].values() for y in x
        )
    assert local.get(base).json()["revision"] == 1


def test_explorer_private_scope(local):
    doc = local.post("/api/new", json={"kind": "sample"}).json()
    base = "/api/projects/" + doc["key"]
    hidden = "receptor-1"
    local.post(
        base + "/edit", json={"expected": 1, "steps": [{"op": "hide", "ids": [hidden]}]}
    )
    scope = local.get(base + "/variations").json()["scope"]
    assert hidden in scope["hidden"] and not scope["original"]
    assert (
        local.post(base + "/explorer/deliver", json={"expected": 1}).status_code == 400
    )
    response = local.post(
        base + "/explorer/deliver", json={"expected": 2, "language": "zh"}
    )
    assert response.status_code == 200, response.text[:220]
    doc = local.get(response.json()["files"]["explorer.html"]).text
    assert (
        '<html lang="zh-CN">' in doc
        and 'id="receptor-1"' not in doc
        and 'id="receptor-2"' in doc
    )
    assert "data:image" not in doc and "https://" not in doc and "按 I" in doc


@pytest.mark.parametrize("name", ["vesicle", "chloroplast"])
def test_full_checkout_roundtrip(local, name):
    data = _recipe(name)
    parent = local.post(
        "/api/import?kind=json",
        content=json.dumps(data),
        headers={"content-type": "application/octet-stream"},
    ).json()
    source = "/api/projects/" + parent["key"]
    body = {
        "expected": 1,
        "recipe": data,
        "finishes": ["contour"],
        "palettes": ["original"],
        "index": 0,
    }
    response = local.post(source + "/editions/choose", json=body)
    assert response.status_code == 200, response.text[:250]
    child = "/api/projects/" + response.json()["key"]
    artist = local.get(child).json()
    original = local.get(child + "/art").content
    layer = next(
        o for o in artist["objects"] if o["role"] == "node" and not o["hidden"]
    )
    batch = {
        "expected": 1,
        "steps": [{"op": "recolor", "ids": [layer["id"]], "color": "AB1244"}],
    }
    assert (
        local.post(child + "/edit", json={**batch, "preview": True}).status_code == 200
    )
    assert local.get(child + "/art").content == original
    assert local.post(child + "/edit", json=batch).json()["revision"] == 2
    output = local.post(child + "/deliver", json={"expected": 2, "mode": "project"})
    assert output.status_code == 200, output.text[:250]
    with ZipFile(BytesIO(local.get(output.json()["zip"]).content)) as archive:
        source_info = json.loads(archive.read("scene-source.json"))
        assert source_info["edition"]["original"] == data
        assert json.loads(archive.read("checkout.json"))["revision"] == 2
        deck = Presentation(BytesIO(archive.read("figure.pptx")))
    group = next(
        s for s in deck.slides[0].shapes if s.name.startswith(layer["id"] + " ")
    )
    group.left += 90000
    edited = BytesIO()
    deck.save(edited)
    returned = local.post(
        child + "/sync?expected=2",
        content=edited.getvalue(),
        headers={"content-type": "application/octet-stream"},
    )
    assert returned.status_code == 200, returned.text[:250]
    reopened = local.get(child).json()
    assert reopened["revision"] == 3
    assert (
        next(o["bounds"] for o in reopened["objects"] if o["id"] == layer["id"])
        != layer["bounds"]
    )
    assert local.get(source).json()["revision"] == 1
    assert local.get(source + "/scene").json() == data
    assert (
        local.post(child + "/jump", json={"expected": 3, "target": 1}).status_code
        == 200
    )
    assert local.get(child + "/art").content == original


def test_mapped_and_protected_base_colors():
    from editions.build import audit, variant
    from spatial.examples import oval

    base = Recipe(
        title="Nine roles",
        items=[
            oval(f"id{i}", f"Role {i}", (0, 0, 0), (1, 1, 1), f"{i:06X}")
            for i in range(10)
        ],
    )
    chosen, mapping = variant(base, "halo", "marine", ("id9",))
    result = audit(base, chosen, mapping)
    assert result["cycled"] and result["affected"] == ["id0", "id8"]
    assert chosen.items[-1].color == base.items[-1].color
    assert chosen.items[-1].finish == base.finish


def test_cancellation_discards_orbit(tmp_path):
    from studio.jobs import Job, current
    from studio.library import Create, create
    from studio.variations_orbit import Orbit, export

    folder = tmp_path / create(tmp_path, Create(kind="blank"))["key"]
    state = (folder / "project.json").read_bytes()
    job = current.set(Job(cancelled=True))
    try:
        with pytest.raises(ValueError, match="Cancelled"):
            export(
                folder, Orbit(expected=1, recipe=_recipe("planet"), plan={"frames": 3})
            )
    finally:
        current.reset(job)
    assert not list((folder / "exports").iterdir())
    assert (folder / "project.json").read_bytes() == state
