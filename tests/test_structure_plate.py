"""End-to-end checks for local two-view figures and isolated selections."""

import hashlib
import json
import sys
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
import pytest
import sci_vector
from harness.scene import Box
from scipy.spatial.transform import Rotation
from structures.cif import StructureError, assemble, read
from structures.plate import build, select
from studio.document import load_scene
from test_structures import cif, helix, row


@pytest.fixture()
def local(tmp_path):
    coords = helix(18, radius=2.3, rise=1.5, step=np.deg2rad(100))
    rows = [row(i, p, auth=100 + i) for i, p in enumerate(coords, 1)]
    for n, x in enumerate([12, 13, 14, 15], 19):
        rows.append(
            row(
                n,
                (x, 1, 2),
                kind="HETATM",
                comp="LIG",
                seq=".",
                entity="3",
                auth=201 if x < 14 else 202,
            )
        )
    path = tmp_path / "unpublished.cif"
    path.write_text(cif(rows), encoding="utf-8")
    return path


def run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["sci-vector", *map(str, argv)])
    return sci_vector.main()


def test_plate_keeps_two_independent_views_and_an_isolated_range(local, monkeypatch):
    monkeypatch.chdir(local.parent)
    target = local.parent / "plate"
    assert (
        run(
            monkeypatch,
            "structures",
            local,
            "--plate",
            "--offline",
            "--turn",
            5,
            20,
            0,
            "--look",
            "ribbon",
            "--detail",
            "range:H:103-114@2",
            "-o",
            target,
        )
        == 0
    )
    record = json.loads((target / "source.json").read_text("utf-8"))
    assert record["source"] == local.name and record["pdb"] is None
    assert record["source_sha256"] == hashlib.sha256(local.read_bytes()).hexdigest()
    assert str(local.parent) not in str(record)
    assert record["selection"]["observed_author_numbers"] == list(range(103, 115))
    assert record["selection"]["copy"] == 2
    assert record["selection"]["overview_group"] == "entity-1"
    views = record["views"]
    a, b = views["reference"], views["side"]
    assert a["projection_scale"] == pytest.approx(b["projection_scale"])
    assert a["rotation_xyzw"] == views["detail"]["rotation_xyzw"]
    rel = (
        Rotation.from_quat(b["rotation_xyzw"])
        * Rotation.from_quat(a["rotation_xyzw"]).inv()
    )
    assert np.allclose(rel.as_rotvec(degrees=True), [0, 90, 0])
    scene = load_scene(target)
    assert len(scene.layers) == len({v.id for v in scene.layers})
    for key in views:
        assert any(
            v.id.startswith(key + "-") and v.role == "node" for v in scene.layers
        )
    assert all(
        not m.box.outside(Box(0, 0, scene.w, scene.h), 1)
        for layer in scene.layers
        for m in layer.marks
    )
    with ZipFile(target / "figure.pptx") as deck:
        slide = ElementTree.fromstring(deck.read("ppt/slides/slide1.xml"))
        assert not slide.findall(".//{*}pic")
        assert slide.findall(".//{*}grpSp")
        assert "Chain H, 103–114, copy 2" in [n.text for n in slide.findall(".//{*}t")]
    assert run(monkeypatch, *record["replay_args"], "-o", "replayed") == 0
    assert (local.parent / "replayed/graph.json").read_bytes() == (
        target / "graph.json"
    ).read_bytes()


def test_chain_and_ligand_do_not_mix_and_ambiguity_stops(local):
    model = assemble(read(local))
    chain, info = select(model, "chain:H@1")
    assert chain.polymer.all() and info["sites"] == 18
    ligand, info = select(model, "ligand:H:LIG:202@2")
    assert not ligand.polymer.any() and info["sites"] == 2
    assert info["observed_author_numbers"] == [202]
    for selector, reason in [
        ("chain:H", "Several assembly copies"),
        ("ligand:H:LIG@2", "Several sites"),
        ("chain:h@1", "No retained"),
        ("range:H:5-2@1", "inclusive"),
        ("range:H:1-5@1", "No retained"),
        ("ligand:H:ALA@1", "No retained"),
        ("chain:H@3", "No retained"),
        ("chain:H:201", "Use chain"),
    ]:
        with pytest.raises(StructureError, match=reason):
            select(model, selector)


def test_two_panel_plate_and_isolated_ligand(local):
    model = read(local)
    scene, record = build(model, None, "cutout", source=str(local))
    assert set(record["views"]) == {"reference", "side"}
    assert record["selection"] is None
    assert scene.w > scene.h
    scene, record = build(
        model, None, "ribbon", source=str(local), detail="ligand:H:LIG:201@1"
    )
    assert record["selection"]["representation"] == "sticks"
    assert scene.get("detail-selection").marks


@pytest.mark.parametrize(
    "flags",
    [
        ["--detail", "chain:H"],
        ["--plate", "--scene", "membrane"],
        ["--plate", "--list"],
    ],
)
def test_plate_cli_fails_before_writing_for_conflicting_inputs(
    monkeypatch, tmp_path, flags
):
    target = tmp_path / "result"
    assert run(monkeypatch, "structures", *flags, "-o", target) != 0
    assert not target.exists()
