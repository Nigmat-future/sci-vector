"""The two pilot illustrations support re-lighting, replay and branching."""

import pytest
import test_workbench

local = test_workbench.local


@pytest.mark.parametrize("subject", ["cell", "vesicle"])
def test_study_rebuild_and_conflict(local, tmp_path, subject):
    from studio.history import active, index
    from studio.study import previous

    parent = local.post("/api/new", json={"kind": "blank"}).json()
    params = local.get("/api/studies/" + subject).json()
    original = params["recipe"]

    def draw(doc, recipe):
        path = "/api/projects/" + doc["key"] + "/study"
        payload = {"expected": doc["revision"], "recipe": recipe, "draft": True}
        proof = local.post(path + "/draw", json=payload)
        assert proof.is_success, proof.text[:300]
        result = proof.json()
        assert result["png"]
        assert index(tmp_path / doc["key"]).head == doc["revision"]
        return path, result

    def accept(doc, params, conflict=False):
        path, result = draw(doc, params)
        assert bool(result["conflicts"]) == conflict
        submit = {"expected": doc["revision"], "token": result["token"]}
        if conflict:
            assert local.post(path + "/accept", json=submit).status_code == 400
            submit["confirm_conflicts"] = True
        created = local.post(path + "/accept", json=submit)
        assert created.is_success, created.text[:300]
        copy = created.json()
        assert copy["key"] != doc["key"]
        assert (
            local.get("/api/projects/" + copy["key"] + "/study").json()["recipe"]
            == params
        )
        return copy

    source = accept(parent, original)
    path = "/api/projects/" + source["key"]
    steps = [
        dict(op="rename", ids=["membrane"], text="Tracked membrane"),
        dict(op="move", ids=["membrane"], dx=4),
        dict(op="lock", ids=["membrane"]),
    ]
    edited = local.post(path + "/edit", json={"expected": 1, "steps": steps}).json()
    other = {
        **original,
        "light": "right",
        "section": 0.2,
        "accent": "4477A2",
        "azimuth": 12.0,
    }
    second = accept(edited, other)
    sheet = active(tmp_path / second["key"])
    assert (
        "membrane" in sheet.locked
        and sheet.objects["membrane"].label == "Tracked membrane"
    )
    assert len(previous(tmp_path / second["key"]).carried) == 3
    third = accept(second, {**other, "exclude": ["membrane"]}, True)
    assert "membrane" not in active(tmp_path / third["key"]).objects
    assert (
        active(tmp_path / second["key"]) == sheet
        and local.get(path).json()["revision"] == 2
    )
    assert (
        local.post(path + "/jump", json={"expected": 2, "target": 1}).json()["revision"]
        == 1
    )
