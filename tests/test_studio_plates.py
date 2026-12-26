"""Production routes exercise editable graphs, local coordinates and saved artefacts."""

from __future__ import annotations

import csv
import json
import sys
from io import BytesIO, StringIO
from pathlib import Path
from zipfile import ZipFile

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))
import test_structure_atlas
import test_workbench
from harness.graph import Graph
from harness.scene import Scene
from pypdf import PdfReader

coords = test_structure_atlas.coords
local = test_workbench.local


def post(local, url, **kwargs):
    reply = local.post(url, json=kwargs)
    assert reply.status_code == 200, reply.text[:320]
    return reply.json()


def figure(local, label="Marker"):
    scene = Scene(900, 600, label)
    text = scene.layer("label", "note", label)
    text.text(label, 450, 300, 10, "253352")
    text.frame = text.bounds
    line = scene.layer("edge", "node", "Edge")
    line.line([(100, 240), (500, 240)], "E76524", 0.2)
    line.frame = line.bounds
    res = local.post(
        "/api/import?kind=json", content=Graph.model_validate(scene).model_dump_json()
    )
    assert res.status_code == 200, res.text[:180]
    return "/api/projects/" + res.json()["key"]


def ref(path):
    return {"key": path.split("/")[-1], "revision": 1}


def archive(local, data):
    return ZipFile(BytesIO(local.get(data["zip"]).content))


def test_preflight_repair_is_guarded_previewable_and_undoable(local):
    path = figure(local)
    options = {"expected": 1, "paper": {"id": "nature-single"}}
    repair = dict(
        options,
        fixes=[
            {"layer": "label", "code": "font_too_small"},
            {"layer": "edge", "code": "line_too_thin"},
        ],
    )
    old = local.get(path + "/art").text
    preview = post(local, path + "/proof/repair", **repair)
    assert preview["svg"] != old
    assert local.get(path + "/art").text == old
    codes = {issue["code"] for issue in preview["before"]["issues"]}
    assert {"font_too_small", "line_too_thin"} <= codes
    assert not {"font_too_small", "line_too_thin"} & {
        issue["code"] for issue in preview["after"]["issues"]
    }
    updated = post(local, path + "/proof/repair", **repair, apply=True)
    assert updated["revision"] == 2 and set(updated["changed"]) == {"label", "edge"}
    assert local.post(path + "/proof/repair", json=repair).status_code == 400
    assert post(local, path + "/jump", expected=2, target="undo")["revision"] == 1
    assert local.get(path + "/art").text == old


def test_print_handoff_uses_delivered_files_and_pixel_proof(local):
    path = figure(local)
    data = post(
        local,
        path + "/proof/deliver",
        expected=1,
        paper={"id": "nature-single"},
        review={"labels": True, "notes": "Keep thin line as a guide."},
    )
    with archive(local, data) as bundle:
        handoff = json.loads(bundle.read("handoff.json"))
        assert handoff["version"] and handoff["checked_utc"]
        assert handoff["review"]["labels"] == "confirmed"
        assert handoff["review"]["guidelines"] == "not_checked"
        assert handoff["status"] == "review"
        assert handoff["files"]["figure.tiff"]["mode"] == "RGB"
        assert handoff["files"]["figure.png"]["icc_sha256"]
        assert handoff["files"]["figure.svg"]["width_mm"] == 89
        assert handoff["files"]["figure.pptx"]["width_mm"] == 89
        assert handoff["files"]["figure.pdf"]["width_mm"] == pytest.approx(89, abs=0.01)
        assert "proof.png" in bundle.namelist()
        assert (
            json.loads(bundle.read("pixel-report.json"))["sheets"][0]["sha256"]
            == (handoff["files"]["figure.png"]["sha256"])
        )
        assert "report.json" in bundle.namelist()
    assert len(data["pixels"]["modes"]) == 5
    assert not local.get(path).json()["undo"]


def test_six_panels_replace_one_and_reuse_style(local):
    path, other = figure(local), figure(local, "Other")
    settings = {
        "width_mm": 89,
        "font_pt": 7,
        "margin_mm": 2,
        "legend": "Edge",
        "colors": {"Edge": "245597"},
    }
    choices = [ref(path)] * 6
    url = path + "/panels/draw"
    page = post(local, url, expected=1, sources=choices, style=settings)

    def marks(doc):
        from xml.etree import ElementTree as ET

        svg = local.get("/api/projects/" + doc["key"] + "/art").text
        return {
            g.attrib["id"]: "".join(g.itertext()).strip()
            for g in ET.fromstring(svg)
            if "id" in g.attrib
        }

    original = marks(page)
    assert {original[f"folio-{letter}"] for letter in "ABCDEF"} == set("ABCDEF")
    choices[2] = ref(other)
    settings["width_mm"] = 183
    edited = post(local, url, expected=1, sources=choices, style=settings)
    after = marks(edited)
    assert {k for k in original if original[k] != after[k]} == {"C-label"}
    assert after["C-label"] == "Other"
    assert (
        local.get("/api/projects/" + page["key"] + "/panels").json()["style"][
            "width_mm"
        ]
        == 89
    )
    assert local.get("/api/preferences/panels").json()["width_mm"] == 183
    assert local.get(path).json()["revision"] == 1


def test_offline_assemblies_atlas_and_publication_matrix(
    local, coords, monkeypatch, tmp_path
):
    monkeypatch.setattr(
        "structures.deliver.urlopen", lambda *_a, **_k: pytest.fail("network")
    )
    docs = []
    for kind, count in (("bearing", 4), ("optics", 5)):
        names = [f"Layer {i + 1}" for i in range(count)]
        data = post(local, "/api/plates/axial/draw", kind=kind, names=names)
        doc = data["project"]
        with archive(local, data) as bundle:
            assert "open-close.html" in bundle.namelist()
            with ZipFile(BytesIO(bundle.read("open-close.pptx"))) as deck:
                assert "ppt/slides/slide2.xml" in deck.namelist()
            recipe = json.loads(bundle.read("recipe.json"))
            assert [x["name"] for x in recipe["layers"]] == names
            assert (
                len(
                    [
                        p
                        for p in bundle.namelist()
                        if p.startswith("parts/") and p.endswith(".svg")
                    ]
                )
                == count
            )
            from exploded.recipes.axial import compose

            assert compose(recipe).names == names
        docs.append({"key": doc["key"], "revision": 1})
    assert (
        local.post(
            "/api/plates/axial/draw", json={"kind": "optics", "names": ["X"]}
        ).status_code
        == 400
    )
    source = local.post(
        "/api/import?kind=mmcif&look=ribbon", content=coords.read_bytes()
    ).json()
    path = "/api/projects/" + source["key"]
    settings = {
        "expected": 1,
        "looks": ["ribbon", "cutout"],
        "angles": [0, 45],
        "selector": "range:H:3-13@1",
        "linked": True,
        "assembly": "1",
    }
    atlas = post(local, path + "/atlas/draw", **settings)
    doc = atlas["project"]
    docs.append({"key": doc["key"], "revision": 1})
    with archive(local, atlas) as bundle:
        meta = json.loads(bundle.read("source.json"))
        assert meta["source_sha256"] == source["structure"]["sha256"]
        assert meta["selection"]["copy"] == 1
        assert meta["selection"]["observed_author_numbers"] == list(range(3, 14))
        assert len({round(p["projection_scale"], 9) for p in meta["panels"]}) == 1
        assert meta["panels"][0]["rotation_xyzw"] == meta["panels"][1]["rotation_xyzw"]
        assert {"overview", "detail", "separated"} <= set(meta["linked"]["views"])
        assert "linked.pptx" in bundle.namelist()
        assert "compare.html" in bundle.namelist()
    matrix = post(
        local,
        path + "/proof/matrix/deliver",
        expected=1,
        sources=docs,
        profiles=["single", "double"],
        widths=[89],
    )
    with archive(local, matrix) as bundle:
        rows = list(
            csv.DictReader(StringIO(bundle.read("matrix.csv").decode("utf-8-sig")))
        )
        pages = PdfReader(BytesIO(bundle.read("proof.pdf"))).pages
        assert len(rows) == len(pages) == 9
        report = json.loads(bundle.read("report.json"))
        assert [c["page"] for f in report["figures"] for c in f["checks"]] == list(
            range(1, 10)
        )
        assert [int(row["pdf_page"]) for row in rows] == list(range(1, 10))
        assert [row["page"] for row in matrix["rows"]] == list(range(1, 10))
    (tmp_path / source["key"] / "structure.cif").write_bytes(b"data_changed")
    assert local.post(path + "/atlas/draw", json=settings).status_code == 400
