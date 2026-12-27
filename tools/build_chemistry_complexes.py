"""Rebuild Chemistry's five reference geometries from local CIF and PubChem files.

Usage: python tools/build_chemistry_complexes.py CIF_DIRECTORY PUBCHEM_DIRECTORY
Requires Biopython only for regeneration. See docs/chemistry.md for sources.
"""

import json
import math
import sys
from pathlib import Path

from Bio.PDB.MMCIF2Dict import MMCIF2Dict

DEST = Path(__file__).resolve().parents[1] / "docs/play/chemistry/complexes.json"
ORDERS = {"SING": "single", "DOUB": "double", "TRIP": "triple"}


def rows(data, table, fields):
    return zip(*(data[table + key] for key in fields.split()), strict=True)


def ligand(data, code):
    """Isolate a single component, using *only* explicitly recorded connections."""
    if code == "CNC":
        atoms = [
            [label, element.title(), float(x), float(y), float(z)]
            for comp, chain, label, element, x, y, z in rows(
                data,
                "_atom_site.",
                "label_comp_id label_asym_id label_atom_id type_symbol Cartn_x Cartn_y Cartn_z",
            )
            if comp == code and chain == "C" and element != "H"
        ]
        # MetalCoord includes the base-on contact missing from the generic component.
        sphere = next(
            number
            for number, chain, comp, metal, source in rows(
                data,
                "_pdbx_nonpoly_atom_coordination_sphere.",
                "id label_asym_id label_comp_id label_atom_id provenance",
            )
            if (chain, comp, metal, source) == ("C", code, "CO", "MetalCoord")
        )
        donors = [
            donor
            for number, chain, comp, donor in rows(
                data,
                "_pdbx_nonpoly_atom_coordination_sphere_order.",
                "sphere_id label_asym_id label_comp_id label_atom_id",
            )
            if (number, chain, comp) == (sphere, "C", code)
        ]
        assert sorted(donors) == ["C1A", "N21", "N22", "N23", "N24", "N3B"]
    else:
        assert data["_chem_comp.id"] == [code]
        assert data["_chem_comp.pdbx_ideal_coordinates_details"] == ["MetalCoord"]
        atoms = [
            [label, element.title(), float(x), float(y), float(z)]
            for label, element, x, y, z in rows(
                data,
                "_chem_comp_atom.",
                "atom_id type_symbol "
                + " ".join(f"pdbx_model_Cartn_{k}_ideal" for k in "xyz"),
            )
        ]
    indexes = {atom[0]: i for i, atom in enumerate(atoms)}
    bonds = []
    for comp, a, b, order, aromatic in rows(
        data,
        "_chem_comp_bond.",
        "comp_id atom_id_1 atom_id_2 value_order pdbx_aromatic_flag",
    ):
        if comp != code or a not in indexes or b not in indexes:
            continue
        if code == "CNC" and "CO" in (a, b):
            continue
        kind = "aromatic" if aromatic == "Y" else ORDERS[order.upper()]
        if {a, b} & {"MG", "FE", "PT1"}:
            kind = "coordination"
        bonds.append([indexes[a], indexes[b], kind])
    if code == "CNC":
        bonds.extend([indexes["CO"], indexes[d], "coordination"] for d in donors)
    return atoms, bonds


def ferrocene(data):
    """COD 7033930, major orientation, inversion through Fe1 (operation 3_566)."""

    def value(s):
        return float(s.split("(")[0])

    a, b, c = (value(data["_cell_length_" + k][0]) for k in "abc")
    beta = math.radians(value(data["_cell_angle_beta"][0]))
    assert data["_symmetry_equiv_pos_as_xyz"][2].replace(" ", "") == "-x,-y,-z"
    sites = {}
    for label, x, y, z, group, occupancy in rows(
        data, "_atom_site_", "label fract_x fract_y fract_z disorder_group occupancy"
    ):
        if label == "Fe1":
            assert tuple(map(value, (x, y, z))) == (0, 0.5, 0.5)
        elif group == "2":
            assert value(occupancy) == 0.691
            # Translate to Fe1 before applying the inversion.
            u, v, w = value(x), value(y) - 0.5, value(z) - 0.5
            sites[label] = (
                a * u + c * w * math.cos(beta),
                b * v,
                c * w * math.sin(beta),
            )
    atoms = [["Fe1", "Fe", 0, 0, 0]]
    bonds = []
    for sign in (1, -1):
        indexes = {"Fe1": 0}
        for name, xyz in sites.items():
            indexes[name] = len(atoms)
            label = name if sign == 1 else name + "'"
            atoms.append([label, name[0], *(round(sign * n, 5) for n in xyz)])
        for left, right, image in rows(
            data, "_geom_bond_", "atom_site_label_1 atom_site_label_2 site_symmetry_2"
        ):
            if image == "." and left in indexes and right in indexes:
                kind = "eta5" if "Fe1" in (left, right) else "aromatic"
                bonds.append([indexes[left], indexes[right], kind])
        for i in range(6, 11):
            bonds.append([indexes[f"C{i}"], indexes[f"H{i}"], "single"])
    return atoms, bonds


def build(cifs, pubchem):
    records = []
    for cid, name, file, code in (
        (7611, "ferrocene", "7033930", None),
        (5702198, "cisplatin", "CPT", "CPT"),
        (4973, "heme", "HEM", "HEM"),
        (12085802, "chlorophyll a", "CLA", "CLA"),
        (165339223, "vitamin B12", "1N4A", "CNC"),
    ):
        data = MMCIF2Dict(str(cifs / f"{file}.cif"))
        atoms, bonds = ligand(data, code) if code else ferrocene(data)
        table = json.loads((pubchem / f"{name}.json").read_bytes())["PropertyTable"]
        (match,) = [p for p in table["Properties"] if p["CID"] == cid]
        record = dict(
            cid=cid, smiles=match["SMILES"], source=file, atoms=atoms, bonds=bonds
        )
        records.append(json.dumps(record, separators=(",", ":")))
    DEST.write_text(
        "[\n" + ",\n".join(records) + "\n]\n", encoding="utf-8", newline="\n"
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
