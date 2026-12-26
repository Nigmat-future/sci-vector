"""Studio structure primitives, exercised without an internet connection."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sci-vector" / "scripts"))

from exploded import library
from exploded.automatic import Chain, title_of
from harness.graph import Graph
from structures.cif import StructureError, read
from structures.deliver import fetch_pdb, locate
from structures.editor import render
from studio import structure_worker
from test_exploded import cif as assembly_cif
from test_exploded import machine
from test_structures import cif, rod, row


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("SCIVECTOR_STRUCTURES", str(tmp_path / "cache"))
    with patch("structures.deliver.urlopen", side_effect=AssertionError("network")):
        yield


def test_extended_id_uses_the_archive_filename_and_legacy_cache(tmp_path):
    stages = []
    with patch(
        "structures.deliver.urlopen", return_value=io.BytesIO(b"data_6X18\n")
    ) as open_:
        path = fetch_pdb("PDB_00006x18", checkpoint=stages.append)
        assert (
            open_.call_args.args[0].full_url
            == "https://files.rcsb.org/download/pdb_00006X18.cif"
        )
    assert path == locate("6x18", offline=True) == fetch_pdb("pdb_00006X18")
    assert stages[0].startswith("Contacting") and stages[1].startswith("Downloading")
    assert path.read_bytes() == b"data_6X18\n"
    with pytest.raises(StructureError, match="exceeds"):
        fetch_pdb("6X18", max_bytes=5)
    # Not every extended accession is an alias of a legacy entry.
    with patch(
        "structures.deliver.urlopen", return_value=io.BytesIO(b"data_PDB_00016X18\n")
    ):
        assert fetch_pdb("pdb_00016x18").name == "pdb_00016X18.cif"


def test_fetch_never_treats_user_text_as_a_local_path(tmp_path):
    file = tmp_path / "6X18"
    file.write_bytes(b"private")
    for value in [
        str(file),
        "../6X18",
        "6X18.cif",
        "pdb_00006X18?",
        "file:///6X18",
        "1K18",
    ]:
        with pytest.raises(StructureError, match="PDB ID"):
            fetch_pdb(value)
    assert locate(str(file)) == file


def test_network_failures_and_interruption_leave_no_partial_cache(tmp_path):
    for exc, message in (
        (URLError("offline"), "connection"),
        (HTTPError("url", 404, "not found", {}, None), "no entry"),
        (HTTPError("url", 503, "unavailable", {}, None), "503"),
    ):
        with (
            patch("structures.deliver.urlopen", side_effect=exc),
            pytest.raises(StructureError, match=message),
        ):
            fetch_pdb("6X18")
    for size, content, message in (
        ("99", b"data_6X18", "exceeds"),
        ("18", b"data_6X18", "Incomplete"),
        (None, b"data_6X18" + b"x" * 30, "exceeds"),
        (None, b"data_4F5S", "requested mmCIF"),
        (None, b"<html>", "requested mmCIF"),
    ):
        response = io.BytesIO(content)
        response.headers = {"Content-Length": size}
        with (
            patch("structures.deliver.urlopen", return_value=response),
            pytest.raises(StructureError, match=message),
        ):
            fetch_pdb("6X18", max_bytes=20)

    def interrupt(stage):
        if stage.startswith("Downloading"):
            raise ValueError("Cancelled")

    with (
        patch(
            "structures.deliver.urlopen",
            return_value=io.BytesIO(b"data_6X18\n" + b"x" * 140000),
        ),
        pytest.raises(ValueError, match="Cancelled"),
    ):
        fetch_pdb("6X18", checkpoint=interrupt)
    assert not list((tmp_path / "cache").iterdir())


def test_local_chain_projection_is_repeatable_and_reports_omissions(tmp_path):
    file = tmp_path / "local.cif"
    extra = row(
        61, (4, 1, 3), kind="HETATM", el="C", name="C1", comp="LIG", seq=".", auth=100
    )
    file.write_text(cif([*rod(), extra]), encoding="utf8")
    model = read(file)
    original = model.xyz.copy()
    with patch("socket.socket.connect", side_effect=AssertionError("socket")):
        base, info = render(model, look="cutout")
        turned, _ = render(model, look="cutout", turn=(0, 60, 10), chains=["H"])
        joined, _ = render(model, look="cutout", grouping="entity")
        repeat, _ = render(model, look="cutout")
    assert info["chains"] == [{"id": "H", "name": "Test rod", "kind": "polypeptide(L)"}]
    assert "LIG" in " ".join(info["warnings"])
    assert (
        Graph.model_validate(repeat)
        == Graph.model_validate(base)
        != Graph.model_validate(turned)
    )
    assert len(joined.layers) < len(base.layers)
    assert np.array_equal(model.xyz, original)
    for option in (
        {"turn": (0, np.inf, 0)},
        {"chains": []},
        {"chains": ["h"]},
        {"grouping": "bad"},
    ):
        with pytest.raises(StructureError):
            render(model, **option)


def test_author_chain_picker_retains_case_and_non_protein_choices(tmp_path):
    path = tmp_path / "machine.cif"
    path.write_text(assembly_cif(machine()), encoding="utf-8")
    model = read(path)
    model.kinds["2"] = "polydeoxyribonucleotide"
    del model.names["2"]
    scene, info = render(model, look="cutout", chains=["a"])
    choices = {v["id"]: v for v in info["chains"]}
    assert set(choices) == {"A", "a", "C"}
    assert choices["a"]["kind"] == "polydeoxyribonucleotide"
    assert all("chain a" in label for label in scene.parts)


def test_exploded_analysis_and_custom_headings_are_local(tmp_path):
    path = tmp_path / "machine.cif"
    path.write_text(assembly_cif(machine()), encoding="utf-8")
    model = read(path)
    result = library.analyze(model)
    assert result["available"] and len(result["layers"]) == 3
    cap = next(layer for layer in result["layers"] if layer["name"] == "Cap")
    assert cap["chains"] == ["C"]
    assert "chain C" in cap["members"][0]
    stack = library.from_model(model, names=["受体与小肽", "", "Base"])
    assert (
        stack.tiers[0].label
        == stack.notes[0].head
        == stack.checks["layers"][0]["name"]
        == "受体与小肽"
    )
    assert stack.tiers[1].label == result["layers"][1]["name"]
    for names in (["one"], ["a", "b", "two\nlines"], ["a", "b", "c" * 101]):
        with pytest.raises(StructureError):
            library.from_model(model, names=names)
    path.write_text(assembly_cif([machine()[-1]]), encoding="utf-8")
    unavailable = library.analyze(read(path))
    assert not unavailable["available"] and "single chain" in unavailable["reason"]
    model.names = {"1": "Glucagon-like receptor", "2": "Glucagon-like peptide"}
    pair = [
        Chain(name, str(i), 0, np.zeros((i, 3)), None, None)
        for i, name in enumerate("aA", 1)
    ]
    head, detail = title_of(model, pair)
    assert "receptor" in head and "peptide" in head and "a" in detail and "A" in detail


def test_worker_rejects_recipe_and_preserves_an_existing_destination(tmp_path):
    recipe = tmp_path / "recipe.json"
    recipe.write_text("{}", encoding="utf-8")
    with pytest.raises(StructureError, match="local mmCIF"):
        structure_worker.run_explode(recipe, tmp_path / "result", [], True)
    local = tmp_path / "local.cif"
    local.write_text("data_local", encoding="utf-8")
    with pytest.raises(StructureError, match="new output"):
        structure_worker.run_explode(local, tmp_path, [], True)
    assert local.read_text(encoding="utf-8") == "data_local"


def test_worker_cancellation_interrupts_a_running_process(tmp_path, monkeypatch):
    def interrupt(stage):
        if stage == "Drawing test":
            raise ValueError("Cancelled")

    monkeypatch.setattr(structure_worker, "checkpoint", interrupt)
    task = "import sys,time; print('Drawing test', file=sys.stderr, flush=True); time.sleep(5)"
    with pytest.raises(ValueError, match="Cancelled"):
        structure_worker._run([sys.executable, "-c", task], tmp_path)


def test_edge_on_ribbon_facet_drops_without_renumbering_visible_pieces():
    from structures.overlap import visible
    from structures.sweep import Facets

    facets = Facets()
    for index, width in enumerate((0.0002, 12)):
        corners = np.array(
            [[10, 5, 1], [40, 5, 1], [40, 5 + width, 1], [10, 5 + width, 1]]
        )
        facets.add(corners, 1, index, index, 0)
    assert len(facets.outline) == 2
    assert set(visible(facets, 2)) == {1}


def test_domain_masks_use_internal_positions_and_leave_a_separate_remainder(tmp_path):
    from structures.editor import recipe_for
    from structures.selection import group_mask

    local = tmp_path / "test.cif"
    local.write_text(cif(rod()), encoding="utf8")
    model = read(local)
    model.seq += 100
    model.seq[21:23] = (101, 102)
    regions = [
        {
            "chain": "H",
            "name": "First",
            "spans": [[101, 110], [115, 119]],
            "positions": [[1, 10], [15, 19]],
        },
        {"chain": "H", "name": "Second", "spans": [[140, 150]]},
    ]
    recipe, info = recipe_for(model, regions=regions, look="cutout")
    first, second, remainder = recipe.groups
    assert info["samples"] == 48
    assert len({g.tone for g in recipe.groups}) == 3
    assert "101–110" in first.label and "115–119" in first.label
    assert not group_mask(model, first)[21]
    assert group_mask(model, remainder)[21]
    assert (np.sum([group_mask(model, g) for g in recipe.groups], axis=0) == 1).all()
    assert sum(group_mask(model, second)) == 11
    with pytest.raises(StructureError, match="Overlapping"):
        recipe_for(model, regions=regions * 2)


def test_every_look_draws_the_residues_outside_the_regions(tmp_path):
    from structures.deliver import compose
    from structures.editor import recipe_for
    from structures.looks import LOOKS

    local = tmp_path / "split.cif"
    local.write_text(cif(rod()), encoding="utf-8")
    model = read(local)
    regions = [{"chain": "H", "name": "First", "spans": [[1, 25]]}]
    # Darkfield keeps a second set of colours for the parts in focus.
    for look, focus in [*((k, None) for k in LOOKS), ("darkfield", ["Other residues"])]:
        recipe, _ = recipe_for(model, look=look, regions=regions, angle="fixed")
        assert "Other residues" in [g.label for g in recipe.groups]
        scene = compose(model, recipe, look, focus=focus)
        names = [m.name for layer in scene.layers for m in layer.marks]
        names += [layer.label for layer in scene.layers]
        assert any("Other residues" in str(name) for name in names), look


def test_entity_grouping_keeps_chain_specific_regions_separate(tmp_path):
    from structures.editor import recipe_for

    local = tmp_path / "two.cif"
    local.write_text(assembly_cif(machine()), encoding="utf-8")
    model = read(local)
    model.entity[model.chain == "a"] = "1"
    regions = [{"chain": "A", "spans": [[1, 10]]}, {"chain": "a", "spans": [[12, 19]]}]
    recipe, _ = recipe_for(model, grouping="entity", regions=regions, angle="fixed")
    spans = {g.chains: g.spans for g in recipe.groups if g.spans}
    assert spans == {("A",): ((1, 10),), ("a",): ((12, 19),)}


def test_main_ligand_is_editable_on_a_surface_and_ions_are_opt_in(tmp_path):
    from structures.deliver import compose, provenance

    file = tmp_path / "local.cif"
    extra = [
        row(
            61 + i,
            (2 + i, 1, 3),
            kind="HETATM",
            name=f"C{i}",
            comp="LIG",
            seq=".",
            auth=101,
        )
        for i in range(6)
    ]
    extra.append(
        row(
            67,
            (7, 5, 6),
            kind="HETATM",
            el="ZN",
            name="ZN",
            comp="ZN",
            seq=".",
            auth=102,
        )
    )
    file.write_text(cif([*rod(), *extra]), encoding="utf-8")
    model = read(file)
    scene = compose(model, None, "cutout")
    report = provenance(model, None, "cutout", scene)
    assert any(
        g.id == "ligand-lig" and g.marks for g in Graph.model_validate(scene).layers
    )
    assert [v["id"] for v in report["ligands"] if v["visible"]] == ["LIG"]
    assert "foreground" in " ".join(report["warnings"])
    _, selected = render(model, look="cutout", ligands=["ZN"], angle="fixed")
    assert selected["samples"] == 0
    assert [v["id"] for v in selected["ligands"] if v["visible"]] == ["ZN"]
