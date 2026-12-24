"""Read the parts of a PDBx/mmCIF file that a drawing needs.

Coordinates, chain names, entity descriptions and biological assembly operators
are taken from the file as deposited. Nothing is modelled, relaxed or completed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path

import numpy as np

_TOKEN = re.compile(r"'(?:[^']|'(?=\S))*'(?=\s|$)|\"(?:[^\"]|\"(?=\S))*\"(?=\s|$)|\S+")
_KEEP = (
    "_struct.",
    "_entity.",
    "_struct_asym.",
    "_entity_poly.",
    "_pdbx_struct_assembly_gen.",
    "_pdbx_struct_oper_list.",
    "_citation.",
)
_WATER = {"HOH", "DOD", "WAT"}
_PER_ATOM = (
    "xyz",
    "asym",
    "chain",
    "entity",
    "seq",
    "comp",
    "atom",
    "polymer",
    "copy",
)


class StructureError(ValueError):
    """The file cannot be drawn. The message says what to change."""


@dataclass
class Model:
    """Heavy atoms of one model, one alternate location, waters removed."""

    id: str
    title: str
    xyz: np.ndarray
    asym: np.ndarray  # label_asym_id, the key used by assembly operators
    chain: np.ndarray  # auth_asym_id, the name printed in papers
    entity: np.ndarray
    seq: np.ndarray  # auth_seq_id
    comp: np.ndarray
    atom: np.ndarray
    polymer: np.ndarray
    names: dict[str, str] = field(default_factory=dict)  # entity id -> description
    kinds: dict[str, str] = field(default_factory=dict)  # entity id -> polymer type
    copy: np.ndarray | None = None  # assembly operator index per atom
    doi: str = ""
    # assembly id -> [(label_asym_ids, rotation, translation)]
    assemblies: dict[str, list] = field(default_factory=dict)

    def take(self, mask) -> Model:
        values = dict(self.__dict__)
        for key in _PER_ATOM:
            values[key] = values[key][mask]
        return Model(**values)

    def nucleic(self) -> np.ndarray:
        ids = [k for k, v in self.kinds.items() if "nucleotide" in v]
        return np.isin(self.entity, ids)


def _tokens(lines):
    block = None
    for line in lines:
        if line.startswith(";"):
            if block is None:
                block = [line[1:].strip()]
            else:
                yield " ".join(v for v in block if v)
                block = None
        elif block is not None:
            block.append(line.strip())
        else:
            for t in _TOKEN.findall(line):
                yield t[1:-1] if t[0] in "'\"" and len(t) > 1 and t[-1] == t[0] else t


def _tables(lines):
    """Split a file into atom rows and the small category tables listed above."""
    tables, atoms, columns = {}, [], []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        if line.startswith("_atom_site."):
            while i < n and lines[i].startswith("_atom_site."):
                columns.append(lines[i].strip().split(".", 1)[1])
                i += 1
            while i < n and lines[i].startswith(("ATOM", "HETATM")):
                atoms.append(lines[i].split())
                i += 1
            continue
        if line.startswith(_KEEP):
            loop = lines[i - 1].strip() == "loop_"
            prefix = line.split(".", 1)[0] + "."
            j = i
            while j < n and not lines[j].startswith(("#", "loop_", "data_")):
                j += 1
            body = lines[i:j]
            if loop:
                keys = [v.strip()[len(prefix) :] for v in body if v.startswith(prefix)]
                values = list(_tokens(body[len(keys) :]))
                rows = [
                    dict(zip(keys, values[k : k + len(keys)]))
                    for k in range(0, len(values) - len(keys) + 1, len(keys))
                ]
            else:
                values = list(_tokens(body))
                rows = [
                    {k[len(prefix) :]: v for k, v in zip(values[::2], values[1::2])}
                ]
            tables[prefix[1:-1]] = rows
            i = j
            continue
        i += 1
    return tables, atoms, columns


def read(path: Path | str) -> Model:
    path = Path(path)
    lines = path.read_text("utf-8", errors="replace").splitlines()
    tables, rows, columns = _tables(lines)
    if not rows:
        raise StructureError(
            f"{path.name} has no atom_site records. Supply a PDBx/mmCIF coordinate file."
        )
    at = {name: k for k, name in enumerate(columns)}
    width = len(columns)
    bad = next((r for r in rows if len(r) != width), None)
    if bad:
        raise StructureError(
            f"{path.name} has a malformed atom row: {' '.join(bad)[:90]}"
        )
    table = np.array(rows, dtype=object)

    def col(name, fallback=None):
        key = name if name in at else fallback
        if key not in at:
            raise StructureError(f"{path.name} is missing atom_site.{name}.")
        return np.array(
            [str(v).strip("\"'") if v[:1] in "\"'" else v for v in table[:, at[key]]]
        )

    keep = ~np.isin(col("type_symbol"), ["H", "D"])
    if "pdbx_PDB_model_num" in at:
        model = col("pdbx_PDB_model_num")
        keep &= model == model[0]
    comp = col("label_comp_id")
    keep &= ~np.isin(comp, list(_WATER))
    seq = col("label_seq_id")
    polymer = ~np.isin(seq, [".", "?"])
    if "label_alt_id" in at:
        # One conformer per residue: the first alternate id that the file lists.
        alt = col("label_alt_id")
        site = np.char.add(np.char.add(col("label_asym_id"), "/"), col("auth_seq_id"))
        first = {}
        for s, a in zip(site[alt != "."], alt[alt != "."]):
            first.setdefault(s, a)
        keep &= np.array([a in ".?" or first[s] == a for s, a in zip(site, alt)])
    auth = col("auth_seq_id", "label_seq_id")
    data = {
        "xyz": np.stack([col("Cartn_" + a).astype(np.float64) for a in "xyz"], 1),
        "asym": col("label_asym_id"),
        "chain": col("auth_asym_id", "label_asym_id"),
        "entity": col("label_entity_id"),
        "seq": np.array([int(v) if re.fullmatch(r"-?\d+", v) else 0 for v in auth]),
        "comp": comp,
        "atom": col("label_atom_id"),
        "polymer": polymer,
        "copy": np.zeros(len(rows), int),
    }
    first = (tables.get("struct") or [{}])[0]
    cite = next(
        (c for c in tables.get("citation", []) if c.get("id") == "primary"), {}
    ).get("pdbx_database_id_DOI", "")
    model = Model(
        id=(first.get("entry_id") or path.stem).upper(),
        title=first.get("title", path.stem),
        names={
            e["id"]: e.get("pdbx_description", "") for e in tables.get("entity", [])
        },
        kinds={
            e["entity_id"]: e.get("type", "") for e in tables.get("entity_poly", [])
        },
        doi="" if cite in ("?", ".") else cite,
        assemblies=_assemblies(tables),
        **data,
    )
    return model.take(keep)


def _expression(text):
    """Expand an operator expression such as '(1-60)' or '(X0)(1-5,7)'."""
    groups = re.findall(r"\(([^)]*)\)", text) or [text]
    result = []
    for group in groups:
        ids = []
        for item in group.replace(" ", "").split(","):
            span = re.fullmatch(r"(\d+)-(\d+)", item)
            ids += (
                [str(v) for v in range(int(span[1]), int(span[2]) + 1)]
                if span
                else [item]
            )
        result.append(ids)
    return list(product(*result))


def _assemblies(tables):
    operators = {}
    for row in tables.get("pdbx_struct_oper_list", []):
        matrix = [
            [float(row[f"matrix[{i}][{j}]"]) for j in (1, 2, 3)] for i in (1, 2, 3)
        ]
        operators[row["id"]] = (
            np.array(matrix),
            np.array([float(row[f"vector[{i}]"]) for i in (1, 2, 3)]),
        )
    result = {}
    for row in tables.get("pdbx_struct_assembly_gen", []):
        for ids in _expression(row["oper_expression"]):
            r, t = np.eye(3), np.zeros(3)
            for key in reversed(ids):
                a, b = operators[key]
                r, t = a @ r, a @ t + b
            result.setdefault(row["assembly_id"], []).append(
                (row["asym_id_list"].replace(" ", "").split(","), r, t)
            )
    return result


def assemble(model: Model, assembly: str = "1") -> Model:
    """Build the author- or software-defined biological assembly."""
    known = model.assemblies
    if not known:
        return model
    if assembly not in known:
        raise StructureError(
            f"{model.id} has no assembly {assembly}. Available: {', '.join(known)}."
        )
    parts = []
    for index, (asyms, r, t) in enumerate(known[assembly]):
        part = model.take(np.isin(model.asym, asyms))
        part.xyz = part.xyz @ r.T + t
        part.copy = np.full(len(part.xyz), index)
        parts.append(part)
    values = {**parts[0].__dict__, "assemblies": {}}
    for key in _PER_ATOM:
        values[key] = np.concatenate([p.__dict__[key] for p in parts])
    return Model(**values)
