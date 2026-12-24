"""Sweep a cross-section along the chain and cut the result into flat facets.

A helix is a strip wound on the cylinder that its alpha carbons lie on, with the
strip edges parallel to the axis. Such a strip is a piece of a developable
surface: it folds along straight lines where it turns away from the viewer, as
cut paper does. The winding angle is read from the atoms, never assumed.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
from scipy.interpolate import CubicSpline

from .backbone import HELIX, LOOP

LIGHT = np.array([-0.5, -0.62, 0.6]) / np.linalg.norm([-0.5, -0.62, 0.6])
SHADE, BODY, BRIGHT = 0, 1, 2
RESIDUE = 3.8  # Angstrom of chain per residue


@dataclass(frozen=True)
class Size:
    """Half-widths and half-thicknesses in style units."""

    helix: float
    strand: float
    head: float
    strip: float  # backbone of a nucleic acid
    thick: float
    tube: float
    rung: float
    stick: float
    ion: float

    @classmethod
    def at(cls, scale, finest=1.0):
        """Natural sizes in Angstrom, never thinner than a line that prints."""

        def wide(natural, least):
            return max(natural * scale, least * finest)

        return cls(
            helix=wide(1.55, 3.4),
            strand=wide(1.32, 3.0),
            head=wide(2.1, 4.7),
            strip=wide(1.9, 3.4),
            thick=wide(0.28, 0.6),
            tube=wide(0.46, 1.25),
            rung=wide(0.95, 1.6),
            stick=wide(0.34, 1.1),
            ion=wide(1.05, 2.4),
        )


@dataclass
class Facets:
    """Small flat pieces of the drawing with a depth plane each."""

    outline: list[np.ndarray] = field(default_factory=list)  # (k, 2), convex
    plane: list[tuple] = field(default_factory=list)  # z = a x + b y + c
    low: list[float] = field(default_factory=list)
    high: list[float] = field(default_factory=list)
    tone: list[int] = field(default_factory=list)
    item: list[int] = field(default_factory=list)  # helix, strand, loop or ligand
    chain: list[int] = field(default_factory=list)
    along: list[float] = field(default_factory=list)  # place on the chain, Angstrom
    away: list[float] = field(default_factory=list)  # distance from it, for a base

    def take(self, chosen) -> Facets:
        return Facets(*([v[k] for k in chosen] for v in self.__dict__.values()))

    def add(self, corners, tone, item, chain, along, *, z=None, away=0.0):
        outline = cv2.convexHull(corners[:, :2].astype(np.float32))[:, 0]
        if len(outline) < 3 or cv2.contourArea(outline) < 1e-3:
            return
        depth = corners[:, 2]
        middle = corners.mean(0)
        if z is None:
            spread = corners - middle
            fit = np.linalg.lstsq(
                np.c_[spread[:, :2], np.zeros(len(spread))] + 1e-9,
                spread[:, 2],
                rcond=1e-3,
            )[0]
            plane = (
                fit[0],
                fit[1],
                middle[2] - fit[0] * middle[0] - fit[1] * middle[1],
            )
        else:
            plane = (0.0, 0.0, z)
            depth = np.array([z, z])
        self.outline.append(outline.astype(float))
        self.plane.append(plane)
        self.low.append(float(depth.min()))
        self.high.append(float(depth.max()))
        self.tone.append(tone)
        self.item.append(item)
        self.chain.append(chain)
        self.along.append(along)
        self.away.append(away)


@dataclass
class Sweep:
    """One helix, strand, loop, backbone strip or base before it is cut up."""

    kind: str
    first: int  # residue numbers
    last: int
    at: np.ndarray  # place on the chain in residues, one per sample
    path: np.ndarray
    wide: np.ndarray | None = None  # unit vector across the strip
    face: np.ndarray | None = None  # unit vector out of the strip
    half: np.ndarray | None = None  # half-width, or the radius of a tube
    thick: float = 0.0
    inside: bool = False  # the second face is the inside of a coil
    away: np.ndarray | None = None  # distance from the chain in Angstrom


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def _soft(values, times=1):
    """Smooth along the chain. Ends keep their place."""
    values = np.array(values, float)
    for _ in range(times):
        if len(values) > 2:
            values[1:-1] = (values[:-2] + 2 * values[1:-1] + values[2:]) / 4
    return values


def _spline(at, values):
    if len(at) == 2:
        return lambda u: (
            values[0]
            + np.multiply.outer(
                (np.asarray(u) - at[0]) / (at[1] - at[0]), values[1] - values[0]
            )
        )
    return CubicSpline(at, values)


def coil(points, samples):
    """Path, axis direction and outward normal of a helix at sample positions."""
    n = len(points)
    inward = unit(points[2:] - 2 * points[1:-1] + points[:-2])
    axis = np.cross(inward[:-1], inward[1:])
    step = points[2:-1] - points[1:-2]
    axis = unit(axis * np.sign((axis * step).sum(1, keepdims=True)))
    axis = unit(_soft(np.r_[axis[:1], axis, axis[-1:]], 3))[1:-1]
    rise = (step * axis).sum(1)
    turn = np.arccos(np.clip((inward[:-1] * inward[1:]).sum(1), -1, 1))
    across = np.linalg.norm(step - rise[:, None] * axis, axis=1)
    radius = float(np.median(across / (2 * np.sin(np.maximum(turn, 0.3) / 2))))
    middle = points[1:-1] + radius * inward
    lead = float(np.median(rise))
    middle = np.r_[[middle[0] - lead * axis[0]], middle, [middle[-1] + lead * axis[-1]]]
    line = _spline(np.arange(n), _soft(middle, 4 if n > 6 else 2))
    knots = np.arange(n, dtype=float)

    def frame(u):
        ahead = unit(line(u + 0.05) - line(u - 0.05))
        e = np.zeros_like(ahead)
        e[0] = unit(np.cross(ahead[0], np.eye(3)[np.abs(ahead[0]).argmin()]))
        for k in range(1, len(ahead)):
            e[k] = unit(e[k - 1] - (e[k - 1] @ ahead[k]) * ahead[k])
        return ahead, e, np.cross(ahead, e)

    # One frame for atoms and samples, so that the angles agree.
    every = np.unique(np.r_[knots, samples])
    ahead, e, f = frame(every)
    own = np.searchsorted(every, knots)
    out = points - line(knots)
    angle = np.unwrap(np.arctan2((out * f[own]).sum(1), (out * e[own]).sum(1)))
    even = np.polyval(np.polyfit(knots, angle, 1), knots)
    angle = even + _soft(angle - even, 2)
    here = np.searchsorted(every, samples)
    phi = _spline(knots, angle)(samples)[:, None]
    normal = np.cos(phi) * e[here] + np.sin(phi) * f[here]
    return line(samples) + radius * normal, ahead[here], normal


def _ramp(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def _helix(chain, a, b, size, fine):
    at = np.linspace(0, b - a, (b - a) * fine + 1)
    path, axis, normal = coil(chain.points[a : b + 1], at)
    grow = _ramp(np.minimum(at, at[-1] - at) / 0.9)
    half = size.tube + (size.helix - size.tube) * grow
    return Sweep(
        "Helix", chain.number[a], chain.number[b], at + a, path, axis, normal, half,
        size.thick, True,
    )  # fmt: skip


def across(chain, a, b):
    """Direction of the strand's flat side at every residue, without flips."""
    side = chain.side[a : b + 1].copy()
    points = chain.points
    for k in range(a, b + 1):
        if np.isnan(side[k - a, 0]):
            i = min(max(k, 1), len(points) - 2)
            bend = points[i - 1] - 2 * points[i] + points[i + 1]
            axis = points[i + 1] - points[i - 1]
            side[k - a] = np.cross(axis, bend)
            if np.linalg.norm(side[k - a]) < 1e-6:
                # A perfectly straight CA-only trace gives no sheet orientation.
                # Set its width in the image plane without introducing a twist.
                side[k - a] = np.cross(axis, [0, 0, 1])
    for k in range(1, len(side)):
        if side[k] @ side[k - 1] < 0:
            side[k] = -side[k]
    return side


def _strand(chain, a, b, guide, size, fine):
    knots = np.arange(b - a + 1, dtype=float)
    line = _spline(knots, _soft(guide[a : b + 1], 1))
    head = min(1.9, 0.55 * (b - a))
    neck = b - a - head
    at = np.unique(np.r_[np.linspace(0, b - a, (b - a) * fine + 1), neck])
    path = line(at)
    ahead = unit(line(at + 0.05) - line(at - 0.05))
    wide = _spline(knots, _soft(unit(across(chain, a, b)), 2))(at)
    wide = unit(wide - (wide * ahead).sum(1, keepdims=True) * ahead)
    split = int(np.searchsorted(at, neck))
    tip = 0.95 * size.tube
    half = np.where(
        at <= neck, size.strand, size.head + (tip - size.head) * (at - neck) / head
    )
    keep = np.r_[np.arange(split + 1), np.arange(split, len(at))]
    half = np.r_[half[: split + 1], size.head, half[split + 1 :]]
    return Sweep(
        "Strand", chain.number[a], chain.number[b], at[keep] + a, path[keep],
        wide[keep], np.cross(ahead, wide)[keep], half, size.thick,
    )  # fmt: skip


def _loop(chain, a, b, guide, ends, size, fine):
    """A tube from one element to the next, slimmer half way."""
    points = _soft(guide[a : b + 1])
    speed = [None, None]
    for k, end in enumerate(ends):
        if end is not None:
            points[-k], speed[k] = end[0], end[1]
    step = np.maximum(np.linalg.norm(np.diff(points, axis=0), axis=1), 1e-6)
    knots = np.r_[0, np.cumsum(np.sqrt(step))]
    if len(points) == 2 and ends == (None, None):
        line = _spline(knots, points)
    else:
        pace = [step[0] / (knots[1] - knots[0]), step[-1] / (knots[-1] - knots[-2])]
        kind = [
            (1, s * p) if s is not None else (2, np.zeros(3))
            for s, p in zip(speed, pace)
        ]
        line = CubicSpline(knots, points, bc_type=tuple(kind))
    at = np.linspace(0, b - a, (b - a) * fine + 1)
    path = line(np.interp(at, np.arange(b - a + 1), knots))
    slim = np.minimum(at, 1.6) if ends[0] is not None else np.full_like(at, 1.6)
    if ends[1] is not None:
        slim = np.minimum(slim, at[-1] - at)
    half = size.tube * (1.0 - 0.2 * _ramp(slim / 1.6))
    for free, gone in ((ends[0] is None, at), (ends[1] is None, at[-1] - at)):
        if free:
            half = half * (0.42 + 0.58 * _ramp(gone / 1.8))
    return Sweep("Loop", chain.number[a], chain.number[b], at + a, path, half=half)


def protein(chain, size, fine):
    """Helices, strands and the loops that join them, in chain order."""
    guide = _soft(chain.points)
    if len(guide) > 3:
        guide[0] = chain.points[0]
    runs, k = [], 0
    n = len(chain.points)
    while k < n:
        j = k
        while j + 1 < n and chain.run[j + 1] == chain.run[k]:
            j += 1
        if chain.kind[k] != LOOP and j - k + 1 >= (4 if chain.kind[k] == HELIX else 3):
            runs.append((k, j, chain.kind[k]))
        k = j + 1
    solid = []
    for a, b, kind in runs:
        solid.append(
            _helix(chain, a, b, size, fine + 2)
            if kind == HELIX
            else _strand(chain, a, b, guide, size, fine)
        )
    result, before, start = [], None, 0
    for (a, b, _), sweep in zip([*runs, (n - 1, n - 1, LOOP)], [*solid, None]):
        after = None
        if sweep is not None:
            after = sweep.path[0], unit(sweep.path[1] - sweep.path[0])
        if a > start:
            result.append(_loop(chain, start, a, guide, (before, after), size, fine))
        if sweep is not None:
            result.append(sweep)
            before, start = (sweep.path[-1], unit(sweep.path[-1] - sweep.path[-3])), b
    return result


def nucleic(chain, size, scale, fine):
    """A backbone strip that faces outward, and a plank for every base."""
    n = len(chain.points)
    knots = np.arange(n, dtype=float)
    line = _spline(knots, chain.points)
    at = np.linspace(0, n - 1, (n - 1) * fine + 1)
    ahead = unit(line(at + 0.05) - line(at - 0.05))
    side = np.where(np.isnan(chain.side), 0, chain.side)
    if not side.any():
        # Phosphate-only entries locate a trace, but give no base directions.
        return [
            Sweep(
                "Backbone",
                chain.number[0],
                chain.number[-1],
                at,
                line(at),
                half=np.full(len(at), size.tube),
            )
        ]
    out = -_spline(knots, _soft(unit(side), 2))(at)
    out = unit(out - (out * ahead).sum(1, keepdims=True) * ahead)
    path = line(at)
    first, last = chain.number[0], chain.number[-1]
    result = [
        Sweep("Backbone", first, last, at, path, np.cross(ahead, out), out,
              np.full(len(at), size.strip), size.thick)
    ]  # fmt: skip
    for k in range(n):
        if np.isnan(chain.tip[k, 0]) or np.isnan(chain.foot[k, 0]):
            continue
        near = (
            max(0, (k - 1) * fine)
            + np.linalg.norm(
                path[max(0, (k - 1) * fine) : (k + 2) * fine] - chain.foot[k], axis=1
            ).argmin()
        )
        start, tip = path[near], chain.tip[k]
        share = np.linspace(0, 1, 5)
        way = unit(tip - start)
        flat = chain.plane[k]
        if np.isnan(flat[0]):
            flat = np.cross(chain.foot[k] - chain.points[k], way)
        flat = unit(flat - (flat @ way) * way)
        result.append(
            Sweep(
                "Base", chain.number[k], chain.number[k], np.full(5, at[near]),
                start + share[:, None] * (tip - start),
                np.repeat(np.cross(way, flat)[None], 5, 0), np.repeat(flat[None], 5, 0),
                np.full(5, size.rung), 1.3 * size.thick,
                away=share * np.linalg.norm(tip - start) / scale,
            )
        )  # fmt: skip
    return result


_ROUND = np.stack(
    [f(np.linspace(0, 2 * np.pi, 24, endpoint=False)) for f in (np.cos, np.sin)], 1
)


def capsule(a, b, ra, rb):
    """Corners of the outline around two discs."""
    front = np.r_[a[:2] + ra * _ROUND, b[:2] + rb * _ROUND]
    return np.c_[front, np.full(len(front), 0.0)]


def cut(sweep: Sweep, facets: Facets, item: int, chain: int, offset=0):
    """Append the visible faces of a sweep, sample by sample."""
    p, along = sweep.path, (sweep.at + offset) * RESIDUE
    # Bases stand edge-on in most views, so their edge carries the pigment.
    rim = BODY if sweep.kind == "Base" else SHADE
    if sweep.wide is None:
        for k in range(len(p) - 1):
            r = sweep.half[k : k + 2]
            z = float(p[k : k + 2, 2].mean() + r.mean())
            here = along[k : k + 2].mean()
            facets.add(capsule(p[k], p[k + 1], *r), BODY, item, chain, here, z=z)
        return
    w, n = sweep.wide * sweep.half[:, None], sweep.face * sweep.thick
    for k in range(len(p) - 1):
        i, j = k, k + 1
        ahead = p[j] - p[i]
        here = along[k : k + 2].mean()
        away = 0.0 if sweep.away is None else float(sweep.away[k : k + 2].mean())

        def face(a, b, tone, i=i, j=j, here=here, away=away):
            corners = np.array([p[i] + a[0], p[i] + b[0], p[j] + a[1], p[j] + b[1]])
            facets.add(corners, tone, item, chain, here, away=away)

        if np.linalg.norm(ahead) < 1e-6:
            # The arrowhead starts here: two small steps that face backwards.
            if (p[min(j + 1, len(p) - 1)] - p[j])[2] < 0:
                for s in (-1, 1):
                    face(
                        (s * w[i] + n[i], s * w[j] + n[j]),
                        (s * w[i] - n[i], s * w[j] - n[j]),
                        SHADE,
                    )
            continue
        up = np.cross(ahead, w[i] + w[j])
        up = unit(up * np.sign(up @ (n[i] + n[j])))
        side = np.cross(ahead, n[i] + n[j])
        side = side * np.sign(side @ (w[i] + w[j]))
        for s in (1, -1):
            if s * up[2] > 1e-6:
                tone = SHADE if sweep.inside and s < 0 else _tone(s * up)
                if rim == BODY:
                    tone = BRIGHT if s * up[1] < 0 else SHADE
                face(
                    (s * n[i] - w[i], s * n[j] - w[j]),
                    (s * n[i] + w[i], s * n[j] + w[j]),
                    tone,
                )
            if s * side[2] > 1e-6:
                face(
                    (s * w[i] - n[i], s * w[j] - n[j]),
                    (s * w[i] + n[i], s * w[j] + n[j]),
                    rim,
                )
    for k, way in ((0, p[0] - p[1]), (len(p) - 1, p[-1] - p[-2])):
        attached = k == 0 and sweep.away is not None
        if way[2] > 0 and not attached:
            corners = np.array(
                [p[k] + a * w[k] + b * n[k] for a in (-1, 1) for b in (-1, 1)]
            )
            away = 0.0 if sweep.away is None else float(sweep.away[k])
            facets.add(corners, SHADE, item, chain, along[k], away=away)


def sticks(molecule, size, facets: Facets, item: int, chain: int):
    """A ligand as short rods, with its flat rings filled and metals as discs."""
    p = molecule.points
    bonded = {k for bond in molecule.bonds for k in bond}
    for a, b in molecule.bonds:
        z = float(p[[a, b], 2].mean() + size.stick)
        facets.add(
            capsule(p[a], p[b], size.stick, size.stick), SHADE, item, chain, 0, z=z
        )
    for ring in molecule.rings:
        facets.add(p[ring], BRIGHT, item, chain, 0)
    for k in sorted(set(range(len(p))) - bonded):
        r = size.ion
        facets.add(
            capsule(p[k], p[k], r, r), BODY, item, chain, 0, z=float(p[k, 2] + r)
        )


def _tone(normal):
    lit = float(normal @ LIGHT)
    return BRIGHT if lit > 0.86 else BODY if lit > 0.12 else SHADE
