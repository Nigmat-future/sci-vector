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
    "_struct_conf.",
    "_struct_sheet_range.",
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
    "position",
    "element",
)
# Above this many atoms a drawing cannot show side chains. One point per residue,
# weighted by the atoms it stands for, gives the same envelope.
LARGE = 600_000
MAX_OPERATORS = 4096
MAX_SITES = 2_000_000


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
    position: np.ndarray | None = None  # label_seq_id, 0 outside polymers
    element: np.ndarray | None = None
    weight: float = 1.0  # deposited atoms that one point stands for
    # (label_asym_id, first, last, helix class) and (label_asym_id, first, last)
    helices: list[tuple] = field(default_factory=list)
    strands: list[tuple] = field(default_factory=list)

    def take(self, mask) -> Model:
        values = dict(self.__dict__)
        for key in _PER_ATOM:
            if values[key] is not None:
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


class _Rows:
    """Atom rows as lists of tokens. Works for any layout, slowly."""

    def __init__(self, rows, columns, name):
        width = len(columns)
        bad = next((r for r in rows if len(r) != width), None)
        if bad:
            raise StructureError(
                f"{name} has a malformed atom row: {' '.join(bad)[:90]}"
            )
        self.table, self.count = np.array(rows, dtype=object), len(rows)

    def column(self, k, chosen=slice(None)):
        return np.array([_bare(v) for v in self.table[chosen, k]])


class _Grid:
    """Atom rows of equal length with aligned columns, read in place.

    The archive writes its files this way. Slicing columns out of the mapped file
    needs a fraction of the time and memory of splitting every row.
    """

    def __init__(self, cells, spans):
        self.cells, self.spans, self.count = cells, spans, len(cells)

    @classmethod
    def find(cls, data, start, stop, width):
        """Return the grid, or None when any row breaks the pattern."""
        size = data.find(b"\n", start, stop) - start + 1
        if size < 2 or (stop - start) % size:
            return None
        cells = np.frombuffer(data, np.uint8, stop - start, start).reshape(-1, size)
        used = np.zeros(size, bool)
        for k in range(0, len(cells), 100_000):
            block = cells[k : k + 100_000]
            ends = block == 10
            if not ends[:, -1].all() or ends[:, :-1].any() or (block < 10).any():
                return None
            used |= (block != 32).any(0)
        used[-1] = False
        if size > 2 and (cells[:, -2] == 13).all():
            used[-2] = False
        edges = np.flatnonzero(np.diff(np.r_[False, used, False].astype(np.int8)))
        spans = edges.reshape(-1, 2)
        return cls(cells, spans) if len(spans) == width else None

    def column(self, k, chosen=slice(None)):
        a, b = self.spans[k]
        text = self.cells[chosen, a:b]
        blank = text == 32
        # Left-aligned words have no blank before a letter and are never empty.
        if blank[:, 0].any() or (blank[:, :-1] & ~blank[:, 1:]).any():
            raise _Irregular
        text = np.ascontiguousarray(np.where(blank, 0, text).astype(np.uint8))
        words = np.char.decode(text.view(f"S{b - a}")[:, 0], "utf-8")
        quoted = np.isin(text[:, 0], (34, 39))
        if quoted.any():
            words[quoted] = [_bare(v) for v in words[quoted]]
        return words


class _Irregular(Exception):
    """A file that looked aligned holds a row that is not."""


def _bare(word):
    """Drop the quotes around a value, but keep the prime of a name such as O5'."""
    word = str(word)
    if word[:1] in ("'", '"') and len(word) > 1 and word[-1] == word[0]:
        return word[1:-1]
    return word


def _open(path):
    """Category tables, atom column names and a source of atom columns."""
    if path.stat().st_size:
        try:
            import mmap

            with path.open("rb") as file:
                data = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        except (ImportError, OSError, NotImplementedError):
            # Pyodide's virtual filesystem need not implement memory maps.
            data = path.read_bytes()
        head = data.find(b"\n_atom_site.")
        row = min(
            (
                k
                for k in (data.find(b"\n" + w, head) for w in (b"ATOM", b"HETATM"))
                if k > 0
            ),
            default=-1,
        )
        stop = data.find(b"\n#", row)
        if 0 <= head < row < stop:
            names = data[head:row].decode("utf-8", "replace").split()
            if all(v.startswith("_atom_site.") for v in names):
                grid = _Grid.find(data, row + 1, stop + 1, len(names))
                if grid:
                    rest = (data[:head] + data[stop:]).decode("utf-8", "replace")
                    tables, _, _ = _tables(rest.splitlines())
                    return tables, [v.split(".", 1)[1] for v in names], grid
    tables, rows, columns = _split(path)
    return tables, columns, rows


def _split(path):
    lines = path.read_text("utf-8", errors="replace").splitlines()
    tables, rows, columns = _tables(lines)
    if not rows:
        raise StructureError(
            f"{path.name} has no atom_site records. Supply a PDBx/mmCIF coordinate file."
        )
    return tables, _Rows(rows, columns, path.name), columns


def read(path: Path | str) -> Model:
    path = Path(path)
    tables, columns, rows = _open(path)
    try:
        try:
            return _model(path, tables, columns, rows)
        except _Irregular:
            tables, rows, columns = _split(path)
            return _model(path, tables, columns, rows)
    except StructureError:
        raise
    except (ValueError, KeyError, OverflowError) as exc:
        raise StructureError(
            f"{path.name} has malformed mmCIF values. {str(exc)[:120]}"
        ) from exc


def _model(path, tables, columns, rows):
    at = {name: k for k, name in enumerate(columns)}
    chosen, weight = slice(None), 1.0

    def col(name, fallback=None):
        key = name if name in at else fallback
        if key not in at:
            raise StructureError(f"{path.name} is missing atom_site.{name}.")
        return rows.column(at[key], chosen)

    if rows.count > LARGE:
        backbone = np.isin(col("label_atom_id"), ["CA", "P"])
        if backbone.sum() > 1000:
            chosen, weight = np.flatnonzero(backbone), rows.count / backbone.sum()
    symbol = col("type_symbol")
    keep = ~np.isin(symbol, ["H", "D"])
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
        alternate = np.flatnonzero(~np.isin(alt, [".", "?"]))
        if len(alternate):
            asym, auth = col("label_asym_id"), col("auth_seq_id", "label_seq_id")
            first = {}
            for i in alternate:
                keep[i] &= first.setdefault((asym[i], auth[i]), alt[i]) == alt[i]
    auth = col("auth_seq_id", "label_seq_id")
    xyz = np.stack([col("Cartn_" + a).astype(np.float64) for a in "xyz"], 1)
    if not np.isfinite(xyz).all() or np.abs(xyz).max() > 1e6:
        raise StructureError(
            f"{path.name} has non-finite or out-of-range atom coordinates."
        )
    if not keep.any():
        raise StructureError(f"{path.name} has no drawable heavy atoms.")
    data = {
        "xyz": xyz,
        "asym": col("label_asym_id"),
        "chain": col("auth_asym_id", "label_asym_id"),
        "entity": col("label_entity_id"),
        "seq": _numbers(auth),
        "comp": comp,
        "atom": col("label_atom_id"),
        "polymer": polymer,
        "copy": np.zeros(len(comp), int),
        "position": _numbers(seq),
        "element": np.char.upper(symbol),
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
        weight=weight,
        helices=_ranges(tables.get("struct_conf", []), "pdbx_PDB_helix_class"),
        strands=_ranges(tables.get("struct_sheet_range", [])),
        **data,
    )
    return model.take(keep)


def _numbers(words):
    """Whole numbers, with 0 for anything else."""
    known, where = np.unique(words, return_inverse=True)
    values = [int(v) if re.fullmatch(r"-?\d+", v) else 0 for v in known]
    return np.array(values, int)[where]


def _ranges(rows, extra=None):
    """Residue ranges of helices or strands, by label_asym_id and label_seq_id."""
    found = {}
    for row in rows:
        if extra and not row.get("conf_type_id", "").startswith("HELX"):
            continue
        chain = row.get("beg_label_asym_id")
        ends = [row.get(f"{end}_label_seq_id", "?") for end in ("beg", "end")]
        if chain != row.get("end_label_asym_id") or not all(map(str.isdigit, ends)):
            continue
        first, last = sorted(map(int, ends))
        # A closed barrel lists its first strand twice.
        found[
            (chain, first, last, row.get(extra, "?")) if extra else (chain, first, last)
        ] = None
    return list(found)


def _expression(text):
    """Expand an operator expression such as '(1-60)' or '(X0)(1-5,7)'."""
    if len(text) > 65536:
        raise StructureError("Oversized assembly operator expression.")
    groups = re.findall(r"\(([^)]*)\)", text) or [text]
    result, count = [], 1
    if len(groups) > 16:
        raise StructureError("Too many assembly operator factors.")
    for group in groups:
        ids = []
        for item in group.replace(" ", "").split(","):
            span = re.fullmatch(r"(\d+)-(\d+)", item)
            size = int(span[2]) - int(span[1]) + 1 if span else 1
            if size < 1 or (len(ids) + size) * count > MAX_OPERATORS:
                raise StructureError(
                    "Invalid or oversized assembly operator expression."
                )
            if span:
                ids.extend(str(v) for v in range(int(span[1]), int(span[2]) + 1))
            else:
                ids.append(item)
        count *= len(ids)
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
    result, total, references = {}, 0, 0
    for row in tables.get("pdbx_struct_assembly_gen", []):
        combinations = _expression(row["oper_expression"])
        total += len(combinations)
        if total > MAX_OPERATORS:
            raise StructureError("Too many assembly operators in this file.")
        chains = row["asym_id_list"].replace(" ", "").split(",")
        references += len(chains) * len(combinations)
        if references > MAX_SITES:
            raise StructureError("Too many chain references in assembly operators.")
        for ids in combinations:
            r, t = np.eye(3), np.zeros(3)
            for key in reversed(ids):
                if key not in operators:
                    raise StructureError(f"Missing assembly operator {key!r}.")
                a, b = operators[key]
                if not (np.abs(a) <= 2).all() or not (np.abs(b) <= 1e6).all():
                    raise StructureError("Invalid assembly operator coordinates.")
                r, t = a @ r, a @ t + b
            result.setdefault(row["assembly_id"], []).append((chains, r, t))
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
    sizes = dict(zip(*np.unique(model.asym, return_counts=True)))
    total = sum(sizes.get(c, 0) for ids, _, _ in known[assembly] for c in ids)
    if not total or total > MAX_SITES:
        raise StructureError(
            f"Assembly {assembly} has {total:,} sites. Supply a smaller, non-empty assembly."
        )
    parts = []
    for index, (asyms, r, t) in enumerate(known[assembly]):
        part = model.take(np.isin(model.asym, asyms))
        part.xyz = part.xyz @ r.T + t
        if not (np.abs(part.xyz) <= 1e6).all():
            raise StructureError("Invalid transformed assembly coordinates.")
        part.copy = np.full(len(part.xyz), index)
        parts.append(part)
    values = {**parts[0].__dict__, "assemblies": {}}
    for key in _PER_ATOM:
        if values[key] is not None:
            values[key] = np.concatenate([p.__dict__[key] for p in parts])
    return Model(**values)
