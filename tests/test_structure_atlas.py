"""Exercise the offline atlas with a local synthetic helix and two assembly copies."""

import hashlib
import json
import sys
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import numpy as np
import pytest
import sci_vector
from harness.scene import Box
from scipy.spatial.transform import Rotation
from structure_atlas.board import build
from structure_atlas.viewer import viewer
from structures.cif import StructureError
from studio.document import load_scene
from test_structures import cif, helix, row


@pytest.fixture
def coords(tmp_path):
    path = tmp_path / "my local.cif"
    xyz = helix(18, radius=2.3, rise=1.5, step=np.deg2rad(100))
    path.write_text(cif([row(i, p) for i, p in enumerate(xyz, 1)]), "utf-8")
    return path


def cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["sci-vector", *map(str, args)])
    return sci_vector.main()


def test_aligned_panels_and_native_export(coords, monkeypatch):
    monkeypatch.chdir(coords.parent)
    out = coords.parent / "atlas"
    args = [
        "atlas",
        coords,
        "--axis",
        "x",
        "--angles",
        0,
        45,
        "--looks",
        "ribbon",
        "cutout",
        "--focus",
        "Test rod",
    ]
    assert cli(monkeypatch, *args, "-o", out) == 0
    record = json.loads((out / "source.json").read_text("utf-8"))
    assert record["assembly"] == "1"
    assert record["source"] == coords.name and record["pdb"] is None
    assert record["source_sha256"] == hashlib.sha256(coords.read_bytes()).hexdigest()
    assert str(coords.parent) not in str(record)
    a, b, c, d = record["panels"]
    assert a["rotation_xyzw"] == b["rotation_xyzw"]
    assert c["rotation_xyzw"] == d["rotation_xyzw"]
    diff = (
        Rotation.from_quat(c["rotation_xyzw"])
        * Rotation.from_quat(a["rotation_xyzw"]).inv()
    )
    assert np.allclose(diff.as_rotvec(degrees=True), [45, 0, 0])
    scene = load_scene(out)
    assert len({layer.id for layer in scene.layers}) == len(scene.layers)
    for panel in record["panels"]:
        assert panel["projection_scale"] == pytest.approx(a["projection_scale"])
        assert panel["visible_layers"]
        for key in panel["visible_layers"]:
            assert key.startswith(panel["id"] + "-")
            assert not scene.get(key).bounds.outside(Box(*panel["box"]), 1)
    assert all(
        not m.box.outside(Box(0, 0, scene.w, scene.h), 1)
        for layer in scene.layers
        for m in layer.marks
    )
    with ZipFile(out / "figure.pptx") as deck:
        slide = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
        assert not slide.findall(".//{*}pic")
        assert slide.findall(".//{*}grpSp")
        assert "45°" in [t.text for t in slide.findall(".//{*}t")]
    for name in (
        "preview.png",
        "figure.png",
        "figure.svg",
        "figure.pdf",
        "compare.html",
    ):
        assert (out / name).stat().st_size > 300
    assert cli(monkeypatch, *record["replay_args"], "-o", "repeated") == 0
    assert (out / "graph.json").read_bytes() == (
        coords.parent / "repeated/graph.json"
    ).read_bytes()


@pytest.mark.parametrize(
    "looks,angles,page",
    [
        (["ribbon"], [0], None),
        (["cutout", "cutout"], [0, 60], None),
        (["cutout", "ribbon"], [0, 360], None),
        (["cutout", "ribbon"], [-45, 315], None),
        (["cutout", "ribbon"], [float("inf")], None),
        (["cutout", "ribbon"], [0.123], None),
        (["cutout", "ribbon"], [0], "red"),
        (["cutout", "ribbon", "mesh", "atoms"], [0, 45, 90, 180], None),
    ],
)
def test_reject_invalid_matrices_before_read(looks, angles, page):
    with pytest.raises(
        StructureError, match="looks|angles|orientations|decimal|poster|panels"
    ):
        build("missing.cif", looks=looks, angles=angles, page=page)


def test_no_network_or_overwrite(monkeypatch, tmp_path):
    monkeypatch.setenv("SCIVECTOR_STRUCTURES", str(tmp_path))
    monkeypatch.setattr(
        "structures.deliver.urlopen", lambda *_a, **_k: pytest.fail("network")
    )
    out = tmp_path / "target"
    assert cli(monkeypatch, "atlas", "1UBQ", "-o", out) != 0
    assert not out.exists()
    out.mkdir()
    original = out / "figure.svg"
    original.write_text("original")
    assert cli(monkeypatch, "atlas", "1UBQ", "-o", out) != 0
    assert original.read_text() == "original"


def test_failed_export_leaves_no_partial_result(monkeypatch, tmp_path, coords):
    def interrupt(*_args):
        raise ValueError("simulated failed export")

    monkeypatch.setattr("structure_atlas.viewer.viewer", interrupt)
    out = tmp_path / "interrupted"
    assert (
        cli(
            monkeypatch,
            "atlas",
            coords,
            "--looks",
            "cutout",
            "poster",
            "--page",
            "mint",
            "--angles",
            0,
            "-o",
            out,
        )
        != 0
    )
    assert not out.exists()
    assert not list(tmp_path.glob(".sv-output-*"))


def test_isolated_range_uses_author_numbers_and_copy(coords):
    selector = "range:H:3-16@2"
    scene, record = build(
        coords, looks=["ribbon", "cutout"], angles=[0], selector=selector
    )
    assert record["selection"]["copy"] == 2
    assert record["selection"]["observed_author_numbers"] == list(range(3, 17))
    assert "Chain H, 3–16, copy 2" in scene.title
    assert record["replay_args"][-2:] == ["--select", selector]
    for invalid, reason in [
        ("chain:H", "Several assembly copies"),
        ("ligand:H:HEM", "polymer"),
        ("range:H:3-4@2", "at least three"),
    ]:
        with pytest.raises(StructureError, match=reason):
            build(coords, looks=["ribbon", "cutout"], angles=[0], selector=invalid)


def test_viewer_escapes_local_labels():
    text = "</title><script>injected()</script>"
    data = {
        "looks": ["ribbon", "mesh"],
        "angles": [0],
        "axis": "z",
        "title": text,
        "pdb": None,
        "entry_id": text,
        "doi": text,
        "note": text,
        "panels": [
            {"angle": 0, "box": [0, 0, 10, 10]},
            {"angle": 0, "box": [10, 0, 10, 10]},
        ],
    }
    html = viewer("<svg><g/></svg>", data)
    assert text not in html
    assert html.count("<script>") == 1
    assert 'href="#atlas-drawing"' in html
