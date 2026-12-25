"""Finished illustrations in Studio: the gallery, a drawn project and a clean stop."""

from pathlib import Path
from threading import Thread
from time import monotonic, sleep

import test_workbench
from PIL import Image
from sculpt.subjects import SUBJECTS

local = test_workbench.local
ROOT = Path(__file__).resolve().parents[1] / "sci-vector/scripts"


def test_every_subject_has_a_module_and_a_picture(local):
    items = local.get("/api/illustrations").json()
    assert [i["name"] for i in items] == list(SUBJECTS)
    modules = {p.stem for p in (ROOT / "sculpt/subjects").glob("[a-z]*.py")}
    pictures = {p.stem for p in (ROOT / "studio/web/illustrations").iterdir()}
    assert modules == pictures == set(SUBJECTS)
    for item in items:
        assert item["title"] and item["note"]
        response = local.get(f"/assets/illustrations/{item['name']}.webp")
        assert response.status_code == 200 and len(response.content) < 60_000
        path = ROOT / f"studio/web/illustrations/{item['name']}.webp"
        assert Image.open(path).size == (560, 420)


def test_a_drawn_illustration_is_an_editable_project(local):
    body = {"name": "vesicle", "draft": True}
    response = local.post("/api/illustrations/draw", json=body)
    assert response.status_code == 200, response.text[:300]
    project = response.json()
    objects = {o["id"]: o for o in project["objects"]}
    assert objects["paper"]["locked"] and objects["shadow"]["locked"]
    assert not objects["pump"]["locked"] and objects["pump"]["visible_count"] > 1
    assert "Schematic" in project["warnings"][0]
    url = "/api/projects/" + project["key"]
    step = {"op": "move", "ids": ["pump"], "dx": 12}
    moved = local.post(url + "/edit", json={"expected": 1, "steps": [step]})
    assert moved.json()["changed"] == ["pump"]
    refused = local.post("/api/illustrations/draw", json={"name": "teapot"})
    assert refused.status_code == 400 and "gallery" in refused.text


def test_cancel_stops_the_drawing_and_leaves_nothing(local, tmp_path):
    key, answers = "c" * 32, []

    def request():
        headers = {"X-SV-Job": key}
        answers.append(
            local.post(
                "/api/illustrations/draw", json={"name": "cell"}, headers=headers
            )
        )

    thread = Thread(target=request)
    thread.start()
    limit = monotonic() + 60
    while "solids" not in local.get("/api/jobs/" + key).json()["stage"]:
        assert monotonic() < limit
        sleep(0.1)
    assert local.post(f"/api/jobs/{key}/cancel", json={}).json()["active"]
    thread.join(30)
    assert answers[0].status_code == 400 and "Cancelled" in answers[0].text
    # The worker is gone, so its folder can be removed too.
    assert (
        not list(tmp_path.glob(".sculpt-*")) and not local.get("/api/projects").json()
    )
