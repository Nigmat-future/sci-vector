"""Offline recovery into a second isolated library, plus a three-way review."""

import json
from io import BytesIO
from zipfile import ZipFile

import pytest
import test_workbench

local = test_workbench.local

RAW = {"Content-Type": "application/octet-stream"}


def archive(local, tmp_path):
    from test_experience_delivery import graph

    path = graph(local)
    key = path.split("/")[-1]
    (tmp_path / key / "structure.json").write_text("{}")
    (tmp_path / key / "unrelated.txt").write_text("secret")
    local.post(
        path + "/edit",
        json={"expected": 1, "steps": [{"op": "move", "ids": ["public"], "dx": 10}]},
    )
    response = local.post(path + "/deliver", json={"mode": "project", "expected": 2})
    assert response.is_success, response.text
    return key, local.get(response.json()["zip"]).content


def test_restore_copy(local, tmp_path):
    from studio.history import active, index
    from studio.portable import restore_copy

    key, blob = archive(local, tmp_path)
    clean = tmp_path / "clean"
    clean.mkdir()
    report = restore_copy(clean, blob)
    second = report["project"]["key"]
    assert second != key and not (clean / second / "unrelated.txt").exists()
    assert index(clean / second) == index(tmp_path / key)
    assert active(clean / second) == active(tmp_path / key)
    assert any("coordinates" in n for n in report["warnings"])
    assert report["project"]["revision"] == 2
    response = local.post("/api/restore", content=blob, headers=RAW)
    assert response.is_success, response.text
    assert response.json()["project"]["key"] != key


@pytest.mark.parametrize("bad", ["../outside", "badgraph", "missing", "case"])
def test_block_incomplete_import(local, tmp_path, bad):
    key, blob = archive(local, tmp_path)
    data = BytesIO()
    with ZipFile(BytesIO(blob)) as before, ZipFile(data, "w") as z:
        for name in before.namelist():
            if bad == "missing" and name.endswith("000001/graph.json"):
                continue
            raw = before.read(name)
            z.writestr(
                name,
                raw + b" "
                if bad == "badgraph" and name.endswith("000002/graph.json")
                else raw,
            )
        if bad == "../outside":
            z.writestr(key + "/../outside", "invalid")
        if bad == "case":
            z.writestr(key + "/TITLE.JSON", "{}")
    r = local.post("/api/restore", content=data.getvalue(), headers=RAW)
    assert r.status_code == 400, r.text[:150]
    assert len(local.get("/api/projects").json()) == 1
    assert not (tmp_path / "outside").exists()


def test_revision_notes_detect_overlaps(local, tmp_path):
    key, blob = archive(local, tmp_path)
    local_path = "/api/projects/" + key
    other = local.post("/api/restore", content=blob, headers=RAW).json()["project"]
    remote = "/api/projects/" + other["key"]
    for path, dx in [(local_path, 20), (remote, 30)]:
        assert local.post(
            path + "/edit",
            json={"steps": [dict(op="move", ids=["public"], dx=dx)], "expected": 2},
        ).is_success
    for text in [
        "C:\\data\\input.txt",
        "token=abc",
        "/home/me/ref",
        "sk-" + ("a" * 25),
    ]:
        assert not local.post(
            remote + "/notes",
            json=dict(expected=3, target="public", text=text, author="R2"),
        ).is_success
    note = dict(
        expected=3, target="public", text="Please check this position.", author="R2"
    )
    assert local.post(remote + "/notes", json=note).is_success
    packet = local.get(remote + "/changes?base=2&expected=3").json()
    assert "marks" not in json.dumps(packet)
    assert packet["changes"][0]["target"] == "public"
    response = local.post(
        local_path + "/compare-notes", json=dict(expected=3, packet=packet)
    )
    assert response.is_success, response.text
    assert response.json()["conflicts"] == ["public"]
    assert response.json()["notes"][0]["revision"] == 3
    assert local.get(local_path).json()["revision"] == 3
    assert not local.post(
        local_path + "/compare-notes", json=dict(expected=2, packet=packet)
    ).is_success
