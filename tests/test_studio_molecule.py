"""Molecular Studio workflows over the loopback API and in a real browser."""

import json
from io import BytesIO
from zipfile import ZipFile

import test_desktop_flow
import test_pocket
import test_workbench
from test_structures import cif, rod

local = test_workbench.local
page = test_desktop_flow.page
source = test_pocket.source
RAW = {"Content-Type": "application/octet-stream"}


def upload(client):
    result = client.post(
        "/api/import?kind=mmcif&look=cutout", content=cif(rod()).encode(), headers=RAW
    )
    assert result.status_code == 200, result.text[:300]
    doc = result.json()
    return doc, "/api/projects/" + doc["key"]


def test_private_pocket_uses_saved_coordinates_only(local, source, monkeypatch):
    def unreachable(*args, **kwargs):
        raise AssertionError("Rebuilding locally must never resolve a public ID")

    monkeypatch.setattr("structures.domains.fetch_domains", unreachable)
    monkeypatch.setattr("structures.deliver.fetch_pdb", unreachable)
    opened = local.post("/api/import?kind=cif", content=source.read_bytes(), headers=RAW)
    assert opened.is_success, opened.text[:240]
    doc = opened.json()
    key = doc["key"]
    (one, two) = doc["structure"]["pockets"]
    assert one["selector"] == test_pocket.SELECTOR
    assert two["selector"] == "ligand:H:LIG:408@2"
    settings = {"look": "cutout", "pocket": one["selector"], "angle": "fixed"}
    path = f"/api/projects/{key}/structure/redraw"
    reply = local.post(path, json={"expected": 1, "settings": settings})
    assert reply.is_success, reply.text[:240]
    result = reply.json()
    assert result["lineage"] == {"parent": key, "revision": 1}
    contacts = result["structure"]["detail"]["contacts"]
    assert contacts[0]["distance_angstrom"] == 2.9
    assert contacts[0]["auth_seq_id"] == 101
    assert any(o["id"] == "distance-1" for o in result["objects"])
    assert local.get("/api/projects/" + key).json() == doc
    settings["pocket"] = "ligand:not-present"
    assert local.post(path, json={"expected": 1, "settings": settings}).status_code == 400
    assert len(local.get("/api/projects").json()) == 2


def test_guide_needs_a_separate_fetch_click(local, monkeypatch):
    from structures import deliver

    requests = []

    def denied(*args, **kwargs):
        requests.append(str(args))
        raise OSError("offline")

    monkeypatch.setattr(deliver, "urlopen", denied)
    for brief, pdb in [
        ("Draw PDB 6x18", "6X18"),
        ("拉开 pdb_00006x18", "PDB_00006X18"),
        ("画4F5S的结构", "4F5S"),
    ]:
        assert local.post("/api/guide", json={"brief": brief}).json()["pdb"] == pdb
    for brief in ["1920 x 1080", "300dpi", "300px", "2.5D"]:
        assert "pdb" not in local.post("/api/guide", json={"brief": brief}).json()
    for invalid in ["C:/a", "file", "../a", "abc", ""]:
        assert local.post(
            "/api/structures/fetch", json={"pdb": invalid}
        ).status_code in (400, 422)
    assert not requests
    assert local.get("/api/projects").json() == []


def test_local_structure_redraw_and_private_history(local, tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Local structures stay offline")

    monkeypatch.setattr("urllib.request.urlopen", denied)
    monkeypatch.setattr("structures.deliver.urlopen", denied)
    doc, url = upload(local)
    source = doc["structure"]
    assert source["chains"] and not source["pdb"]
    key = doc["key"]
    assert (tmp_path / key / "structure.cif").read_bytes() == cif(rod()).encode()
    assert "reason" in local.get(url + "/structure/layers").json()
    identifier = next(o["id"] for o in doc["objects"] if o["role"] == "node")
    edit = local.post(
        url + "/edit",
        json={"expected": 1, "steps": [{"op": "move", "ids": [identifier], "dx": 8}]},
    )
    assert edit.is_success, edit.text[:250]
    original = local.get(url + "/art").content
    options = {
        **source["settings"],
        "turn": [12, 24, 0],
        "look": "ribbon",
        "grouping": "entity",
    }

    def redraw(expected, settings):
        return local.post(
            url + "/structure/redraw", json={"expected": expected, "settings": settings}
        )

    for wrong in [
        {"turn": [500, 0, 0]},
        {"chains": ["unknown"]},
        {"chains": []},
        {"look": "bogus"},
    ]:
        assert redraw(2, wrong).status_code in (400, 422)
    assert redraw(1, options).status_code == 400
    assert len(local.get("/api/projects").json()) == 1
    result = redraw(2, options)
    assert result.is_success, result.text[:240]
    replay = result.json()
    assert replay["lineage"] == {"parent": key, "revision": 2}
    assert replay["key"] != key
    assert replay["structure"]["settings"] == options
    assert local.get(url + "/art").content == original
    assert local.get(url).json()["revision"] == 2
    for mode in ("project", "office"):
        receipt = local.post(url + "/deliver", json={"mode": mode, "expected": 2})
        assert receipt.is_success, receipt.text[:250]
        with ZipFile(BytesIO(local.get(receipt.json()["zip"]).content)) as delivery:
            names = delivery.namelist()
            if mode == "project":
                assert delivery.read(key + "/structure.cif") == cif(rod()).encode()
                assert json.loads(delivery.read(key + "/structure.json")) == source
            else:
                assert not any(
                    n.endswith(("structure.cif", "structure.json")) for n in names
                )
    (tmp_path / key / "structure.cif").unlink()
    assert local.get(url).json()["structure"] is None
    assert local.get(url + "/art").content == original
    assert redraw(2, options).status_code == 400


@test_desktop_flow.pytestmark
def test_id_prefill_local_reprojection_and_jump(page):
    from playwright.sync_api import expect

    fetched = []
    page.on(
        "request",
        lambda req: (
            fetched.append(req.url) if req.url.endswith("/structures/fetch") else None
        ),
    )
    page.get_by_role("button", name="Start with a description", exact=True).click()
    page.get_by_label("Brief", exact=True).fill("帮我画 6x18")
    page.get_by_role("button", name="Suggest a first draft").click()
    expect(page.get_by_label("PDB ID")).to_have_value("6X18")
    assert not fetched
    page.locator('input[accept=".cif,.mmcif"]').set_input_files(
        {
            "name": "private.cif",
            "mimeType": "application/octet-stream",
            "buffer": cif(rod()).encode(),
        }
    )
    page.get_by_text("Structure settings", exact=True).click(timeout=30000)
    page.get_by_label("X (°)").fill("15")
    page.get_by_label("Drawing style").select_option("ribbon")
    page.get_by_role("button", name="Redraw as new project").click()
    page.get_by_role("button", name="Source project · v1").click(timeout=30000)
    expect(page.get_by_text("private", exact=True).first).to_be_visible()
    assert not fetched
