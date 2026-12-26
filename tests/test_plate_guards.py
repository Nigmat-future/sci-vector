"""Negative controls for Studio plate readback, scope and offline handling."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector/scripts"))
import test_structure_atlas
import test_workbench
from harness.graph import Graph
from harness.scene import Box, Scene
from test_studio_plates import archive, figure, post

coords = test_structure_atlas.coords
local = test_workbench.local


def colors(local, *, solid=False):
    scene = Scene(500, 1000, "Ink")
    for i, color in enumerate(("FF0000",) if solid else ("FF0000", "00A000")):
        layer = scene.layer(f"ink-{i}", "node", f"Category {i}")
        layer.rect(Box(250 * i, 0, 500 if solid else 250, 1000), color)
        layer.frame = layer.bounds
    data = Graph.model_validate(scene).model_dump_json()
    item = local.post("/api/import?kind=json", content=data).json()
    return "/api/projects/" + item["key"]


def test_size_and_category_findings_are_scoped(local):
    path = colors(local)
    opts = {"expected": 1, "paper": {"id": "nature-single"}}
    check = post(local, path + "/proof/repair", **opts)["before"]
    assert check["swatches"]["FF0000"] == ["ink-0"]
    assert check["fit_width_mm"] == 85
    shorter = post(
        local,
        path + "/proof/repair",
        expected=1,
        paper={"id": "nature-single", "width_mm": 85},
    )
    assert "height_limit" not in {
        issue["code"] for issue in shorter["before"]["issues"]
    }
    fix = {
        "code": "cvd_pair",
        "layer": "ink-0",
        "original": "FF0000",
        "replacement": "273A68",
    }
    preview = post(local, path + "/proof/repair", **opts, fixes=[fix])
    assert "#273A68" in preview["svg"] and "#00A000" in preview["svg"]
    assert "#FF0000" in local.get(path + "/art").text
    bad = {**fix, "layer": "ink-1"}
    assert (
        local.post(
            path + "/proof/repair", json={**opts, "fixes": [bad], "apply": True}
        ).status_code
        == 400
    )
    assert local.get(path).json()["revision"] == 1


def test_solid_pixels_have_no_rate_and_unmanaged_mode_is_explicit(local):
    path = colors(local, solid=True)
    data = post(
        local,
        path + "/proof/deliver",
        expected=1,
        paper={"width_mm": 55, "dpi": 100, "color_mode": "CMYK"},
    )
    assert data["pixels"]["eligible_pairs"] == 0
    assert all(
        item["lost_percent"] is None for item in data["pixels"]["modes"].values()
    )
    with archive(local, data) as bundle:
        handoff = json.loads(bundle.read("handoff.json"))
        assert handoff["files"]["figure.tiff"]["icc_status"] == "unmanaged"
        assert handoff["pixel_proof"]["status"] == "no_samples"
        assert any(item["code"] == "unmanaged_cmyk" for item in handoff["findings"])


def test_invalid_icc_and_stale_sources_do_not_publish(local, tmp_path):
    path = figure(local)
    key = path.split("/")[-1]
    assert (
        local.post(
            path + "/proof/deliver",
            json={"expected": 1, "paper": {"icc_path": "local.icc"}},
        ).status_code
        == 422
    )
    assert (
        local.post(
            path + "/proof/deliver",
            json={
                "expected": 1,
                "paper": {"color_mode": "CMYK"},
                "icc_base64": "SGVsbG8=",
            },
        ).status_code
        == 400
    )
    sources = [{"key": key, "revision": 2}]
    assert (
        local.post(
            path + "/proof/matrix/deliver", json={"expected": 1, "sources": sources}
        ).status_code
        == 400
    )
    assert not list((tmp_path / key / "exports").iterdir())


def test_assembly_cache_miss_and_changed_selection_are_explicit(
    local, coords, monkeypatch, tmp_path
):
    from structures.cif import read
    from structures.plate import select
    from studio.plates_linked import _distance

    monkeypatch.setattr(
        "structures.deliver.urlopen", lambda *_a, **_k: pytest.fail("network")
    )
    monkeypatch.setenv("SCIVECTOR_STRUCTURES", str(tmp_path / "cache"))
    assert local.post("/api/plates/cache/draw", json={"pdb": "1UBQ"}).status_code == 400
    doc = local.post(
        "/api/import?kind=mmcif&look=ribbon", content=coords.read_bytes()
    ).json()
    path = "/api/projects/" + doc["key"]
    info = local.get(path + "/atlas?expected=1").json()
    assert info["chains"] == [
        {"chain": "H", "copy": copy, "span": [1, 18]} for copy in (1, 2)
    ]
    alternate = local.get(path + "/atlas?expected=1&assembly=2").json()
    assert alternate["chains"] == [{"chain": "H", "copy": 1, "span": [1, 18]}]
    assert local.get(path + "/atlas?expected=1&assembly=3").status_code == 400
    assert (
        local.post(
            path + "/atlas/draw",
            json={
                "expected": 1,
                "linked": True,
                "looks": ["ribbon", "cutout"],
                "angles": [0],
            },
        ).status_code
        == 400
    )
    selected, _ = select(read(coords), "range:H:3-13@1")
    actual = _distance(selected)
    assert actual["author_numbers"] == [3, 13]
    import numpy as np

    assert actual["angstrom"] == pytest.approx(
        np.linalg.norm(selected.xyz[0] - selected.xyz[-1])
    )
