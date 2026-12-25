"""A small local plate with a known 3D distance and distinct author numbering."""

from __future__ import annotations

import json
from xml.etree import ElementTree
from zipfile import ZipFile

import numpy as np
import pytest
from harness.scene import Box
from structures.cif import StructureError, assemble, read
from structures.plate import select
from structures.pocket import neighbours, options, view
from test_structure_plate import run
from test_structures import cif, helix, row


@pytest.fixture()
def source(tmp_path):
    coords = helix(18, radius=2.3, rise=1.5, step=np.deg2rad(100))
    rows = [row(i, p, auth=100 + i) for i, p in enumerate(coords, 1)]
    rows.extend(
        [
            row(19, (6.3, 0, -2.9), name="CB", comp="VAL", auth=247, chain="K"),
            row(20, (6.31, 0, -2.9), name="CB", comp="THR", auth=248, chain="K"),
            row(
                21,
                (2.3, 0, -2.9),
                kind="HETATM",
                comp="LIG",
                name="O1",
                el="O",
                seq=".",
                entity="3",
                auth=408,
            ),
            row(
                22,
                (1.0, 0, -2.9),
                kind="HETATM",
                comp="LIG",
                name="C2",
                seq=".",
                entity="3",
                auth=408,
            ),
            row(
                23,
                (2.4, 0, -2.9),
                kind="HETATM",
                comp="HOH",
                name="O",
                el="O",
                seq=".",
                entity="2",
                auth=419,
            ),
        ]
    )
    p = tmp_path / "local.cif"
    p.write_text(cif(rows), encoding="utf-8")
    return p


SELECTOR = "ligand:H:LIG:408@1"


def test_author_numbering_assembly_copies_and_cutoff(source):
    model = read(source)
    assert [s["selector"] for s in options(model)] == [SELECTOR, "ligand:H:LIG:408@2"]
    assert options(model, chains=["K"]) == []
    whole = assemble(model)
    for copy in [1, 2]:
        ligand, _ = select(whole, SELECTOR[:-1] + str(copy))
        _, data = neighbours(whole, ligand)
        assert data["nearby_residues"] == 2
        a, b = data["contacts"]
        assert a["auth_seq_id"] == 101 and a["label_seq_id"] == 1
        assert a["copy"] == b["copy"] == copy
        assert a["residue_atom"] == "CA" and a["ligand_atom"] == "O1"
        assert (a["distance_angstrom"], b["distance_angstrom"]) == (2.9, 4.0)
        assert b["chain"] == "K" and b["auth_seq_id"] == 247


def test_studio_geometry_is_offline_and_rotation_independent(source, monkeypatch):
    model = read(source)

    def fail(*args, **kwargs):
        pytest.fail("The in-memory drawing must never resolve a coordinate source.")

    monkeypatch.setattr("structures.plate.locate", fail)
    for look, turn in [("ribbon", (0, 0, 0)), ("cutout", (15, 70, 0))]:
        scene, record = view(
            model,
            selector=SELECTOR,
            look=look,
            chains=["H"],
            turn=turn,
            ligands=["LIG"],
            angle="fixed",
        )
        assert record["source"] is None
        assert json.loads(json.dumps(record))["look"] == look
        assert record["info"]["look"] == look
        assert record["info"]["ligands"][0]["visible"]
        assert scene.get("locator-reference").marks
        data = record["selection"]["pocket"]
        (contact,) = data["contacts"]
        assert contact["chain"] == "H" and contact["distance_angstrom"] == 2.9
        assert data["ligand_color"] in {
            m.fill for m in scene.get("reference-ligand-lig").marks
        }
        assert data["ligand_color"] in {
            m.fill for m in scene.get("detail-selection").marks
        }
        assert scene.get("detail-residue-1").marks
        assert all(
            not m.box.outside(Box(0, 0, scene.w, scene.h), 1)
            for layer in scene.layers
            for m in layer.marks
        )
        bars = set()
        for key, item in record["views"].items():
            unit = item["scale_bar"]["angstrom"]
            bars.add(unit)
            assert scene.get(f"scale-{key}").marks[0].box.w == pytest.approx(
                item["projection_scale"] * unit
            )
        assert len(bars) == 1
    with pytest.raises(StructureError, match="displayed chains"):
        view(model, selector=SELECTOR, chains=["K"], look="cutout", angle="fixed")
    with pytest.raises(StructureError, match="ligand"):
        view(model, selector="chain:H")


def test_ligand_cli_replay_and_native_distances(source, monkeypatch):
    monkeypatch.chdir(source.parent)
    target = source.parent / "drawing"
    assert (
        run(
            monkeypatch,
            "structures",
            source,
            "--plate",
            "--offline",
            "--look",
            "cutout",
            "--detail",
            SELECTOR,
            "-o",
            target,
        )
        == 0
    )
    record = json.loads((target / "source.json").read_text(encoding="utf-8"))
    assert record["selection"]["pocket"]["nearby_residues"] == 2
    with ZipFile(target / "figure.pptx") as deck:
        slide = ElementTree.fromstring(deck.read("ppt/slides/slide1.xml"))
        assert not slide.findall(".//{*}pic")
        text = [n.text for n in slide.findall(".//{*}t")]
        assert "2.9 Å" in text and "4.0 Å" in text
        assert any("ALA 101" in v for v in text)
        assert any("VAL 247" in v for v in text)
        assert not any("hydrogen" in v.lower() for v in text)
    assert run(monkeypatch, *record["replay_args"], "-o", "replayed") == 0
    assert (source.parent / "replayed/graph.json").read_bytes() == (
        target / "graph.json"
    ).read_bytes()
