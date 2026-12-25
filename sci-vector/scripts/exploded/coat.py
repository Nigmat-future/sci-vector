"""The clathrin-coated vesicle, built from three entries and a drawn membrane."""

from __future__ import annotations

import math

import numpy as np
from structures.cif import StructureError, assemble

from .forms import Bowl, Dome, Lump, Piece, Tubes, clash
from .paint import AXIS, Sheet
from .stack import Note, Stack, Tier, source


def frame(up, spin=0.0):
    """Rows of a turn that brings `up` onto the axis."""
    up = np.asarray(up, float) / np.linalg.norm(up)
    side = np.cross(up, [0.31, 0.95, 0.05])
    side /= np.linalg.norm(side)
    back = np.cross(up, side)
    c, s = math.cos(spin), math.sin(spin)
    return np.stack([c * side + s * back, -s * side + c * back, up])


# ---------------------------------------------------------------- coat


def splice(legs):
    """Rejoin each physical leg of entry 1XI4.

    It names three stretches of a leg after three different chains, so one chain jumps
    by about 150 angstroms after residues 838 and 1279. The neighbouring residue across
    each break lies 3 to 10 angstroms away, under another name.
    """
    names = list(legs)
    ends = {r: np.array([legs[n][r - 1] for n in names]) for r in (838, 1279)}

    def before(point, residue):
        gap = np.linalg.norm(ends[residue] - point, axis=1)
        if gap.min() > 10:
            raise StructureError("The legs of the clathrin coat do not join.")
        return names[int(gap.argmin())]

    whole, used = {}, []
    for name in names:
        middle = before(legs[name][1279], 1279)
        outer = before(legs[middle][838], 838)
        used.append((outer, middle))
        whole[name] = np.vstack(
            [legs[outer][:838], legs[middle][838:1279], legs[name][1279:]]
        )
    if any(len(set(column)) != len(names) for column in zip(*used)):
        raise StructureError("A stretch of the clathrin coat is used twice.")
    return whole


def like(model, *words):
    """Polymer atoms of every entity whose description holds one of the words."""
    ids = [
        k for k, v in model.names.items() if any(w.lower() in v.lower() for w in words)
    ]
    found = np.isin(model.entity, ids) & model.polymer
    if not found.any():
        raise StructureError(f"{model.id} has no part named {' or '.join(words)}.")
    return found


def each(model, mask):
    """Every chain of every copy: its name and its atoms."""
    for copy in np.unique(model.copy[mask]):
        for name in np.unique(model.chain[mask & (model.copy == copy)]):
            take = mask & (model.copy == copy) & (model.chain == name)
            yield (name if copy == 0 else f"{name}-{copy + 1}"), take


def triskelia(model):
    """Legs of the coat, collected in threes around their shared hub."""
    legs = {
        name: model.xyz[take][np.argsort(model.seq[take])]
        for name, take in each(model, like(model, "clathrin heavy"))
    }
    legs = splice(legs)
    hubs = {n: x[-40:].mean(0) for n, x in legs.items()}
    left, groups = sorted(legs), []
    while left:
        near = sorted(left, key=lambda n: np.linalg.norm(hubs[n] - hubs[left[0]]))[:3]
        groups.append(near)
        left = [n for n in left if n not in near]
    return [
        dict(legs=[legs[n] for n in g], hub=np.mean([hubs[n] for n in g], 0))
        for g in groups
    ]


def adaptor(model):
    """AP2 core by subunit, turned so its bound inositol phosphate faces down."""
    q = model.polymer
    middle = model.xyz[q].mean(0)
    _, _, v = np.linalg.svd(model.xyz[q] - middle, full_matrices=False)
    if (v @ (model.xyz[~q & (model.comp == "IHP")].mean(0) - middle))[2] > 0:
        v[2] = -v[2]
    v[0] *= np.sign(np.linalg.det(v))
    groups = (("alpha",), ("beta",), ("mu", "sigma"))
    return [(model.xyz[like(model, *g)] - middle) @ v.T for g in groups]


def receptor(model):
    """Receptor dimer upright on its twofold axis, membrane side down."""
    pair = [t for _, t in each(model, like(model, "receptor"))]
    load = [t for _, t in each(model, like(model, "serotransferrin"))]
    a, b = (model.xyz[t] for t in pair)
    middle = (a.mean(0) + b.mean(0)) / 2
    u, _, vt = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
    turn = vt.T @ np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    axis = np.linalg.eigh((turn + turn.T) / 2)[1][:, -1]
    first = model.seq[pair[0]]
    first = first <= first.min() + 4
    if (a[first].mean(0) - middle) @ axis > 0:
        axis = -axis
    f = frame(axis)
    pair, load = ([(model.xyz[t] - middle) @ f.T for t in g] for g in (pair, load))
    return pair, load, [x[first].mean(0) for x in pair]


MEMBRANE = 158.0  # At this radius the adaptors clear the coat once it is closed.


def coat(fetch):
    """A clathrin-coated vesicle with its adaptors and one receptor."""
    lattice, clamp, complex_ = (
        assemble(fetch(key), "1") for key in ("1XI4", "2VGL", "3S9L")
    )
    level = dict(coat=430, upper=806, cargo=962, lower=1068, cradle=1352)
    sheet = Sheet(1200, 1800, 560, 0.90)
    lift = {k: (level["cradle"] - y) / sheet.rise for k, y in level.items()}
    right, front = sheet.right, sheet.front
    halves = {}
    for name, sign in (("coat", 1), ("cradle", -1)):
        half = [t for t in triskelia(lattice) if t["hub"][2] * sign > 0]
        halves[name] = []
        for i, t in enumerate(sorted(half, key=lambda t: t["hub"] @ sheet.near)):
            one = (name, i + 1) == ("coat", 16)
            haze = float(np.clip(0.42 - 0.72 * (t["hub"] @ front / 370), 0, 0.92))
            tube = Tubes(
                f"{name}-{i + 1:02}",
                f"Clathrin triskelion, {name} {i + 1}",
                t["legs"],
                head=330,
                joint=838,
                ink="vermilion" if one else "slate",
                haze=0.0 if one else haze,
                inner=0.42 if one else min(0.95, 0.68 + 0.38 * haze),
                air="F3DCCB" if one else "D9DFD8",
                seed=i + 3,
                accent=one,
            )
            halves[name].append((t["hub"] @ front > -40, tube))
    # Direction from the centre along the page and the axis, then the spin about it.
    spots = [
        (0.752, 0.314, 0.580, 4.94),
        (-0.829, 0.215, 0.516, 0.26),
        (-0.140, 0.442, 0.886, 0.84),
    ]
    ap2, clamps = adaptor(clamp), []
    for i, (a, b, c, turn) in enumerate(spots):
        f = frame(a * right + b * front + c * AXIS, turn)
        low = np.percentile(np.vstack(ap2)[:, 2], 1)
        chains = [(x - [0, 0, low]) @ f + (MEMBRANE - 1) * f[2] for x in ap2]
        pieces = [
            Piece(n, x, ink)
            for n, x, ink in zip(
                ("Alpha", "Beta", "Mu and sigma"), chains, ("ochre", "clay", "sand")
            )
        ]
        clamps.append(
            Lump(
                f"adaptor-{i + 1}",
                f"AP2 adaptor {i + 1}",
                pieces,
                soften=4.2 / 0.9,
                seed=i + 40,
                on="cap",
            )
        )
    pair, load, feet = receptor(complex_)
    # Turn the pair until both ligands show.
    spread = load[0].mean(0) - load[1].mean(0)
    turn = math.radians(sheet.azimuth) - math.atan2(spread[1], spread[0]) - 0.10
    c, s = math.cos(turn), math.sin(turn)
    spin = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    pieces = []
    for foot in feet:
        # One span per chain. Closed, it crosses both leaflets to the outer face.
        z = np.arange(-MEMBRANE, foot[2] + 2, 1.5)
        n = (z - z[0]) / (z[-1] - z[0])
        wave = np.stack(
            [foot[0] * (0.45 + 0.55 * n), foot[1] * (0.45 + 0.55 * n), z], 1
        )
        pieces.append(Piece("Stalk", wave @ spin, "sage", 6.0))
    pieces += [Piece("Receptor", x @ spin, "sage") for x in pair]
    pieces += [Piece("Transferrin", x @ spin, "mauve") for x in load]
    cargo = Lump(
        "cargo",
        "Transferrin on its receptor",
        pieces,
        soften=2.6 / 0.9,
        seed=60,
        on="bowl",
    )
    cap = Dome("cap", "Upper membrane", MEMBRANE)
    bowl = Bowl("bowl", "Lower membrane", MEMBRANE)
    # Work away from the sun, so no shadow falls over an adaptor drawn before it.
    sun = sheet.sun @ np.stack([right, front, AXIS]).T
    lit = sorted(range(3), key=lambda i: -np.dot(spots[i][:3], sun))
    ring = {
        k: [[t for near, t in half if near == side] for side in (False, True)]
        for k, half in halves.items()
    }
    order = [t.key for t in ring["cradle"][0] + ring["coat"][0]]
    order += ["bowl", "cargo", "cap"] + [clamps[i].key for i in lit]
    order += [t.key for t in ring["cradle"][1] + ring["coat"][1]]
    lines = np.vstack([x for h in halves.values() for _, t in h for x in t.legs])
    atoms = np.vstack([p.xyz for a in clamps for p in a.pieces])
    left, side = sheet.cx - MEMBRANE * sheet.scale, sheet.cx + MEMBRANE * sheet.scale
    edges = [(x, level["upper"] + 12, level["lower"] - 12) for x in (left, side)]
    x = sheet.cx
    return Stack(
        "Clathrin-coated vesicle | Exploded axonometric",
        [
            Tier(
                "coat",
                "Clathrin coat",
                [t for _, t in halves["coat"]],
                lift=lift["coat"],
            ),
            Tier("upper", "Upper membrane", [cap, *clamps], lift=lift["upper"]),
            Tier("cargo", "Transferrin on its receptor", [cargo], lift=lift["cargo"]),
            Tier("lower", "Lower membrane", [bowl], lift=lift["lower"]),
            Tier("cradle", "Lower coat", [t for _, t in halves["cradle"]], lift=0.0),
        ],
        notes=[
            Note("Clathrin coat", "36 triskelia, PDB 1XI4", "coat", (x + 170, 176)),
            Note(
                "One triskelion",
                "three legs from one hub",
                "coat-16",
                (x + 212, 267),
                True,
            ),
            Note("AP2 adaptor", "PDB 2VGL", "adaptor-1"),
            Note("Transferrin on its receptor", "PDB 3S9L", "cargo"),
            Note(
                "Lipid bilayer",
                "size is illustrative",
                "bowl",
                (x + (MEMBRANE - 9) * sheet.scale, level["lower"]),
            ),
        ],
        sources=[
            # The entry itself carries no DOI.
            source(lattice, "coat") | dict(doi="10.1038/nature03079"),
            source(clamp, "adaptors"),
            source(complex_, "receptor and ligand"),
        ],
        drawn="The coat, adaptors and receptor complex are drawn from deposited "
        "coordinates at one common scale. The size of the membrane, the number and "
        "places of the adaptors and receptors, the span that anchors each receptor "
        "chain, and all colours are illustrative.",
        checks={"adaptor atoms within 5 A of the coat": clash(atoms, lines, 5.0)},
        sheet=sheet,
        base=level["cradle"],
        order=order,
        guides=edges,
        label_x=872,
        bar=(84, 1716, 100),
    )
