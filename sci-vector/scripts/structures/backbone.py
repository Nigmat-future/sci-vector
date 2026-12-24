"""Follow the chain: alpha carbons or phosphates, and what each residue belongs to.

Coordinates arrive already turned and scaled for the page. Helices and strands
come from the deposited file, or from `secondary` when the file has none. Nothing
is modelled: a gap in the coordinates stays a gap in the drawing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.spatial.transform import Rotation

HELIX, STRAND, LOOP = 1, 2, 0
# Fewest residues that read as a turn of ribbon or an arrow at page size.
SHORTEST = {HELIX: 5, STRAND: 3}
TIGHT = ("5", "3")  # deposited classes for 3-10 and pi turns, drawn when longer
STANDARD = frozenset(
    [
        "ALA",
        "ARG",
        "ASN",
        "ASP",
        "CYS",
        "GLN",
        "GLU",
        "GLY",
        "HIS",
        "ILE",
        "LEU",
        "LYS",
        "MET",
        "PHE",
        "PRO",
        "SER",
        "THR",
        "TRP",
        "TYR",
        "VAL",
        "MSE",
        "SEC",
        "PYL",
        "ASX",
        "GLX",
        "UNK",
    ]
)
_BASE = ("foot", "tip", "plane")


def open_view(model, upright):
    """Prefer a broad silhouette with fewer coincident backbone sites."""
    sites = model.polymer & np.isin(model.atom, ["CA", "P"])
    points = model.xyz[sites]
    if len(points) < 8 or len(points) > 1200 or model.nucleic()[sites].all():
        return upright
    points = points - points.mean(0)

    def score(view):
        xy = view.apply(points)[:, :2]
        span = np.ptp(xy, axis=0)
        cells = np.floor((xy - xy.min(0)) / 3.8).astype(int)
        coverage = len(np.unique(cells[:, 0] + (1 + cells[:, 0].max()) * cells[:, 1]))
        return coverage * (span.min() / max(span.max(), 1)) ** 0.24

    return max(
        (
            Rotation.from_euler("xy", [x, y], degrees=True) * upright
            for x in (0, -20, 20)
            for y in (0, 30, -30, 60, -60, 90)
        ),
        key=score,
    )


@dataclass
class Backbone:
    """One unbroken stretch of a chain, a row per residue, in style units."""

    points: np.ndarray  # alpha carbon or phosphorus
    side: np.ndarray  # along C=O, or from the backbone to the base. NaN if unknown
    kind: np.ndarray  # HELIX, STRAND or LOOP
    run: np.ndarray  # number of the helix or strand a residue belongs to, or -1
    number: np.ndarray  # residue number printed in papers
    nucleic: bool = False
    foot: np.ndarray | None = None  # sugar end of a base
    tip: np.ndarray | None = None  # pairing edge of a base
    plane: np.ndarray | None = None  # normal of a base
    strand: tuple = ()  # chain and copy, shared by the stretches of one chain
    offset: int = 0  # rows of that chain before this stretch


@dataclass
class Molecule:
    """A ligand as atoms, bonds and rings."""

    points: np.ndarray
    element: np.ndarray
    bonds: list[tuple[int, int]] = field(default_factory=list)
    rings: list[list[int]] = field(default_factory=list)


def ranges(model):
    """Per label_asym_id: helix and strand ranges that do not overlap."""
    found = {}
    for asym, first, last, kind in model.helices:
        long = 6 if kind in TIGHT else SHORTEST[HELIX]
        if last - first + 1 >= long or (kind == "1" and last - first >= 3):
            found.setdefault(asym, []).append((first, last, HELIX))
    for asym, first, last in sorted(model.strands):
        spans = found.setdefault(asym, [])
        for a, b, kind in list(spans):
            if first > b or last < a:
                continue
            if kind == STRAND and min(b, last) - max(a, first) >= 2:
                # The same strand listed in two sheets.
                spans.remove((a, b, kind))
                first, last = min(a, first), max(b, last)
            elif first >= a:
                first = b + 1
            else:
                last = a - 1
        if last - first + 1 >= SHORTEST[STRAND]:
            spans.append((first, last, STRAND))
    return {asym: sorted(spans) for asym, spans in found.items()}


def follow(model, flat, mask, spans, scale, *, onward=True) -> list[Backbone]:
    """Backbones of the polymer atoms in `mask`. `flat` holds page coordinates.

    With `onward` a stretch reaches to the first residue of whatever follows it,
    so two domains of one chain still meet.
    """
    result = []
    nucleic = model.nucleic()
    order = np.flatnonzero(mask & model.polymer)
    breaks = np.flatnonzero(
        (model.asym[order[1:]] != model.asym[order[:-1]])
        | (np.diff(model.copy[order]) != 0)
    )
    for atoms in np.split(order, breaks + 1):
        if not len(atoms):
            continue
        here = (model.asym == model.asym[atoms[0]]) & (
            model.copy == model.copy[atoms[0]]
        )
        whole = np.flatnonzero(here & model.polymer)
        rows = (_nucleotides if nucleic[atoms[0]] else _residues)(model, flat, whole)
        if not len(rows["points"]):
            continue
        own = np.isin(rows["position"], np.unique(model.position[atoms]))
        if model.position[atoms].max() == 0:
            own[:] = True
        specified = spans.get(model.asym[atoms[0]], [])
        kind, run = _kinds(rows["position"], specified)
        reach = np.linalg.norm(np.diff(rows["points"], axis=0), axis=1) / scale
        jump = np.diff(rows["position"]) > 1
        limit = 9.5 if nucleic[atoms[0]] else 8.0
        cut = (reach > limit) | jump
        for stretch in np.split(np.arange(len(own)), np.flatnonzero(cut) + 1):
            if not specified and not nucleic[atoms[0]]:
                kind[stretch], run[stretch] = secondary(rows["points"][stretch] / scale)
            for part in _owned(stretch, own, onward):
                if len(part) < 2:
                    continue
                result.append(
                    Backbone(
                        rows["points"][part],
                        rows["side"][part],
                        kind[part],
                        run[part],
                        rows["number"][part],
                        bool(nucleic[atoms[0]]),
                        *(rows[k][part] if k in rows else None for k in _BASE),
                        (str(model.asym[atoms[0]]), int(model.copy[atoms[0]])),
                        int(part[0]),
                    )
                )
    return result


def secondary(points):
    """Estimate secondary structure from four-site C-alpha distance patterns.

    One turn of an alpha helix places i+3 close to i. In an extended strand
    the same pair is almost 10 Angstrom apart. Require consecutive windows
    before marking a run to avoid turning one sharp corner into a helix.
    """
    kind = np.full(len(points), LOOP, int)
    if len(points) >= 4:
        d2 = np.linalg.norm(points[2:] - points[:-2], axis=1)
        d3 = np.linalg.norm(points[3:] - points[:-3], axis=1)
        short = (d2 > 4.7) & (d2 < 6.1)
        helix = short[:-1] & short[1:] & (d3 > 4.25) & (d3 < 6.2)
        extended = (d2 > 6.05) & (d2 < 7.55)
        strand = extended[:-1] & extended[1:] & (d3 > 8.7) & (d3 < 11.2)
        for match, value in ((strand, STRAND), (helix, HELIX)):
            edges = np.flatnonzero(np.diff(np.r_[False, match, False].astype(int)))
            for start, end in edges.reshape(-1, 2):
                if end - start >= 2:
                    kind[start : end + 3] = value
    run = np.cumsum(np.r_[True, kind[1:] != kind[:-1]])
    return kind, np.where(kind == LOOP, -1, run)


def _owned(stretch, own, onward):
    """Runs of residues that belong to a group, with one more to lead on."""
    held = own[stretch]
    edges = np.flatnonzero(np.diff(np.r_[False, held, False].astype(np.int8)))
    for a, b in edges.reshape(-1, 2):
        yield stretch[a : b + 1 if onward and b < len(stretch) else b]


def _kinds(position, spans):
    kind = np.zeros(len(position), int)
    run = np.full(len(position), -1)
    for k, (first, last, what) in enumerate(spans):
        inside = (position >= first) & (position <= last)
        if inside.sum() >= 3:
            kind[inside], run[inside] = what, k
    return kind, run


def _groups(model, atoms):
    """Number the residues of one chain in file order."""
    position, comp = model.position[atoms], model.comp[atoms]
    new = np.r_[True, (np.diff(position) != 0) | (comp[1:] != comp[:-1])]
    if position.max() == 0:
        new = np.r_[True, np.diff(model.seq[atoms]) != 0]
    return np.cumsum(new) - 1


def _pick(model, flat, atoms, residue, count, name):
    """Coordinates of one named atom per residue, NaN where it is missing."""
    found = np.full((count, 3), np.nan)
    here = model.atom[atoms] == name
    found[residue[here]] = flat[atoms[here]]
    return found


def _first(count, residue, values):
    result = np.empty(count, values.dtype)
    result[residue[::-1]] = values[::-1]
    return result


def _residues(model, flat, atoms):
    residue = _groups(model, atoms)
    count = residue[-1] + 1
    trace = _pick(model, flat, atoms, residue, count, "CA")
    side = _pick(model, flat, atoms, residue, count, "O") - _pick(
        model, flat, atoms, residue, count, "C"
    )
    position = _first(count, residue, model.position[atoms])
    number = _first(count, residue, model.seq[atoms])
    rows = [
        (trace[k], side[k], position[k], number[k])
        for k in range(count)
        if not np.isnan(trace[k, 0])
    ]
    for k in np.flatnonzero(np.isnan(trace[:, 0])):
        # A chromophore made from several residues numbers its alpha carbons.
        inside = atoms[residue == k]
        names = model.atom[inside]
        for name in ("CA1", "CA2", "CA3"):
            if name in names:
                xyz = flat[inside[names == name][0]]
                rows.append((xyz, np.full(3, np.nan), position[k], number[k]))
    rows.sort(key=lambda row: row[2] if row[2] else row[3])
    keys = ("points", "side", "position", "number")
    return {k: np.array(v) for k, v in zip(keys, zip(*rows))} or {"points": []}


def _nucleotides(model, flat, atoms):
    residue = _groups(model, atoms)
    count = residue[-1] + 1

    def pick(name):
        return _pick(model, flat, atoms, residue, count, name)

    trace = pick("P")
    for name in ("O5'", "C5'", "C4'", "C1'"):
        trace = np.where(np.isnan(trace), pick(name), trace)
    foot = pick("C1'")
    purine = ~np.isnan(pick("N9")[:, :1])
    tip = np.where(purine, pick("N1"), pick("N3"))
    side = np.where(np.isnan(tip), foot, tip) - trace
    rows = {
        "points": trace,
        "side": side,
        "position": _first(count, residue, model.position[atoms]),
        "number": _first(count, residue, model.seq[atoms]),
        "foot": foot,
        "tip": tip,
        "plane": np.cross(pick("C4") - pick("C2"), pick("C6") - pick("C2")),
    }
    known = ~np.isnan(trace[:, 0])
    rows = {k: v[known] for k, v in rows.items()}
    # The last sugar ends the strand. Its phosphate belongs to the next residue.
    last = pick("O3'")[-1]
    if known[-1] and not np.isnan(last[0]):
        none = np.full(3, np.nan)
        ends = (last, rows["side"][-1], rows["position"][-1], rows["number"][-1])
        for key, value in zip(rows, (*ends, none, none, none)):
            rows[key] = np.concatenate([rows[key], [value]])
    return rows


_METALS = frozenset(
    [
        "FE",
        "ZN",
        "MG",
        "MN",
        "CA",
        "NA",
        "K",
        "CU",
        "NI",
        "CO",
        "CD",
        "HG",
        "MO",
        "W",
        "V",
        "SR",
        "BA",
        "CS",
        "RB",
        "PT",
        "AU",
    ]
)


def molecule(points, element, scale) -> Molecule:
    """Bonds from distances. Coordination to a metal is not drawn as a bond."""
    points = np.asarray(points, float)
    metal = np.isin(element, list(_METALS))
    big = np.isin(element, ["S", "P", "CL", "BR", "I", "SE"])
    far = np.linalg.norm(points[:, None] - points[None], axis=-1) / scale
    limit = 1.85 + 0.25 * (big[:, None] | big[None])
    near = (far < limit) & (far > 0.6) & ~metal[:, None] & ~metal[None]
    bonds = [(int(a), int(b)) for a, b in np.argwhere(np.triu(near))]
    return Molecule(points, np.asarray(element), bonds, _rings(len(points), bonds))


def _rings(count, bonds, largest=6):
    """Rings of five and six atoms."""
    near = [set() for _ in range(count)]
    for a, b in bonds:
        near[a].add(b)
        near[b].add(a)
    if any(len(neighbours) > 6 for neighbours in near):
        # Implausibly crowded coordinates do not establish a ring system.
        return []
    found = {}
    for start in range(count):
        paths = [[start]]
        for _ in range(largest - 1):
            paths = [
                p + [k] for p in paths for k in near[p[-1]] if k > start and k not in p
            ]
            for p in paths:
                if len(p) >= 5 and start in near[p[-1]]:
                    found.setdefault(frozenset(p), p)
    return list(found.values())
