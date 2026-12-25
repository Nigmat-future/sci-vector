"""Space-filling atoms in flat colour, after the paintings of David Goodsell.

Every disc is one deposited atom at its van der Waals radius. Where single atoms
would be too small or too many, a disc stands for the centre of about four
neighbouring atoms of a residue, then for a residue, then for a run of residues,
with the radius of a ball that holds as many atoms. Models with one point per
residue, such as CA traces, get one residue-sized disc per point. The tint marks
the element of an atom, or a group with clearly more oxygen, nitrogen or other
elements than the rest. The names of the marks say what their discs stand for.

The disc with the nearer centre hides the farther one. Balls that do not intersect,
and those of two chains rarely do, cover each other in the same order as their
surfaces. Of two bonded atoms the nearer one keeps its full circle.

The page is one flat map of discs. Its topology is read from pixels, its geometry
from the circles: every edge is an exact arc of the disc in front, shared by the
fills on both sides, the hairlines and the contour. A part draws only what is
visible of it, so no layer can cover a nearer atom of another one.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from harness.scene import mix
from scipy.sparse import coo_array
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from .common import add, layer, occlusion
from .surface import EMPTY, SIDE, normals

PAPER = "F4F6F8"
PALETTE = {
    "ink": "3F76B0",
    "steel": "8DB6DC",
    "clay": "EB8B6E",
    "ochre": "F3C466",
    "sage": "8EC0A6",
    "blush": "EBB0AC",
    "stone": "BDB9B1",
}
NIGHT = "1D2140"
LIGHT = np.array([-0.5, -0.62, 0.6]) / np.linalg.norm([-0.5, -0.62, 0.6])
# Van der Waals radii in Angstrom, after Bondi. Carbon stands in for the rest.
RADII = {"H": 1.2, "C": 1.7, "N": 1.55, "O": 1.52, "F": 1.47, "P": 1.8, "S": 1.8}
RADII |= {"CL": 1.75, "SE": 1.9, "BR": 1.85, "I": 1.98, "MG": 1.73, "ZN": 1.39}
CARBON, OXYGEN, NITROGEN, OTHER, METAL = range(5)
ELEMENTS = ("Carbon", "Oxygen", "Nitrogen", "Other elements", "Metal")
SHARES = ("", ", rich in oxygen", ", rich in nitrogen", ", other elements", ", metal")
KINDS = {"O": OXYGEN, "N": NITROGEN}
KINDS |= dict.fromkeys(("F", "P", "S", "CL", "SE", "BR", "I", "B", "SI", "AS"), OTHER)
KINDS |= dict.fromkeys(("LI", "NA", "K", "MG", "CA", "SR", "BA", "AL", "V"), METAL)
KINDS |= dict.fromkeys(("MN", "FE", "CO", "NI", "CU", "ZN", "MO", "W", "CD"), METAL)
KINDS |= dict.fromkeys(("RU", "PT", "AU", "HG", "PB", "GD", "SM", "YB", "U"), METAL)
COARSEST = 5  # levels: atoms, fours, residues, then runs of 3, 9 and 27 residues
SMALLEST = 5.0  # radius of the smallest useful disc, in style units
MOST = 4000  # visible discs that keep a drawing light enough to edit
UP = 3  # pixels per style unit in the label map
SPAN = np.deg2rad(120)  # longest arc in one cubic, off by 0.0015 of its radius
SPECK = 2.2  # length of the shortest outline of a fill, in style units
TURN = 2 * np.pi
PAGE = -1


@dataclass
class Discs:
    """Farthest first, so that the number of a disc is also its rank in depth."""

    points: np.ndarray
    radius: np.ndarray
    part: np.ndarray
    kind: np.ndarray
    level: int  # of detail, 0 for single atoms


@dataclass
class View:
    """The nearest disc of every pixel. Numbers past the discs are pits."""

    discs: Discs
    labels: np.ndarray
    corner: np.ndarray  # upper left corner of the map, in style units
    part: np.ndarray  # part of every disc and pit, then PAGE as the last entry
    height: np.ndarray  # depth of every centre, EMPTY for pits and the page


@dataclass
class Arcs:
    """Every edge once, as an arc of the disc in front, with growing angle."""

    front: np.ndarray
    back: np.ndarray
    start: np.ndarray  # junctions. A full circle has its own negative number
    stop: np.ndarray
    angle: np.ndarray
    sweep: np.ndarray


def atoms(scene, subject, box, *, prefix="", tones=None, paper=None):
    """Flat discs with hairlines and a heavier contour around every part."""
    palette, paper = {**PALETTE, **(tones or {})}, paper or PAPER
    view = _view(subject)
    discs, arcs = view.discs, _arcs(view)
    size = float(np.median(discs.radius))
    # One fill for every part, kind of atom (5) and band of light (6).
    code = np.full(len(view.part), PAGE)
    code[: len(discs.part)] = 30 * discs.part + 6 * discs.kind + _light(view, size)
    lines = _strokes(discs, arcs, _weights(view, arcs, size))
    hair = float(np.clip(0.05 * size, 0.36, 0.8))
    heavy = float(np.clip(0.18 * size, 1.3, 2.9))
    fills = _outlines(discs, arcs, code, SPECK)
    # A contour around less than its own width would print as a dot.
    rims = _outlines(discs, arcs, view.part, 6 * heavy)
    twin = _twins(subject.parts)
    for i in _order(view):
        if i not in rims:
            continue
        part = subject.parts[i]
        # Parts of one tone differ a little, so that two neighbours read as two.
        pigment = mix(palette[part.tone], "FFFFFF", 0.06 * twin[i])
        rich, names = _rich(pigment), _names(part, discs.level)
        soft = mix(mix(pigment, rich, 0.7), NIGHT, 0.44)
        ink = mix(rich, NIGHT, 0.82)
        group = layer(scene, part.key, part.label, box, prefix)
        add(group, "Depth", rims[i], box, fill=soft)
        for key in sorted(k for k in fills if k // 30 == i):
            kind, band = divmod(key % 30, 6)
            color = _color(pigment, kind, band, paper)
            add(group, names[kind], fills[key], box, fill=color)
        add(group, "Hairlines", lines.get(2 * i), box, stroke=soft, width=hair)
        add(group, "Folds", lines.get(2 * i + 1), box, stroke=ink, width=heavy / 2)
        # Both neighbours draw their common border, so either may lie on top.
        add(group, "Contour", rims[i], box, stroke=ink, width=heavy)


def _rich(color):
    """The pigment laid over itself: deeper, in its own hue and never grey."""
    return "".join(f"{int(color[i : i + 2], 16) ** 2 // 255:02X}" for i in (0, 2, 4))


def _names(part, level):
    """What the discs of a part stand for, by kind."""
    single = _single(part)
    if level == 0 and not single:
        return ELEMENTS if part.element is not None else ("Atoms",) * len(SHARES)
    if not single and (level == 1 or not _guided(part)):
        noun = "Groups of atoms"
    else:
        noun = "Residues" if level < 3 else "Runs of residues"
    return [noun + share for share in SHARES]


def _color(pigment, kind, band, paper):
    """Element, then shadow, then haze, all from one pigment."""
    rich = _rich(pigment)
    tint = {
        CARBON: mix(pigment, "FFFFFF", 0.08),
        OXYGEN: mix(mix(pigment, rich, 0.34), "F0603C", 0.10),
        NITROGEN: mix(mix(pigment, rich, 0.42), "5B62B8", 0.14),
        OTHER: mix(pigment, "FFF3D2", 0.28),
        METAL: mix(rich, NIGHT, 0.25),
    }[kind]
    dark = mix(_rich(tint), NIGHT, 0.22)
    far, shadow = divmod(band, 2)
    return mix(mix(tint, dark, 0.3 * shadow), paper, 0.15 * far)


def _twins(parts):
    """0, 1 or 2 in turn among the parts of each tone."""
    tones = [p.tone for p in parts]
    return [tones[:i].count(tone) % 3 for i, tone in enumerate(tones)]


def _order(view):
    """Visible parts, farthest first."""
    discs, count = view.discs, len(view.discs.part)
    seen = np.bincount(view.labels[view.labels >= 0], minlength=count)[:count]
    total = np.bincount(discs.part, seen)
    depth = np.bincount(discs.part, seen * discs.points[:, 2])
    shown = np.flatnonzero(total)
    return shown[np.argsort(depth[shown] / total[shown], kind="stable")].tolist()


# From atoms to discs


def _view(subject):
    """The finest level of detail whose discs are neither too small nor too many."""
    for level in range(COARSEST):
        discs = _discs(subject, level)
        if np.median(discs.radius) >= SMALLEST:
            view = _settle(discs, MOST)
            if view is not None:
                return view
    return _settle(_discs(subject, COARSEST), np.inf)


def _discs(subject, level):
    points, radius, part, kind = [], [], [], []
    for i, p in enumerate(subject.parts):
        group, amount = _groups(p, subject.scale, level)
        count = np.bincount(group)
        centre = [np.bincount(group, p.points[:, k]) / count for k in (0, 1, 2)]
        reach, element = _elements(p)
        alone = np.where(count == 1, np.bincount(group, reach), 1.7)
        points.append(np.stack(centre, 1))
        radius.append(alone * np.cbrt(np.bincount(group, amount)) * subject.scale)
        kind.append(_kinds(group, element, count))
        part.append(np.full(len(count), i))
    points = np.concatenate(points)
    order = np.argsort(points[:, 2], kind="stable")
    radius, part, kind = (np.concatenate(v)[order] for v in (radius, part, kind))
    points = points[order]
    # The page was fitted to points. Leave room for balls and for curve handles.
    middle = np.array([SIDE / 2, SIDE / 2, 0])
    reach = (np.abs(points - middle)[:, :2] + 1.3 * radius[:, None]).max()
    fit = min(1.0, (SIDE / 2 - 3) / reach)
    return Discs(middle + (points - middle) * fit, radius * fit, part, kind, level)


def _elements(part):
    """Radius in Angstrom and kind of every point."""
    if part.element is None or _single(part):
        return np.full(len(part.points), 1.7), np.full(len(part.points), CARBON)
    found, which = np.unique(np.asarray(part.element, str), return_inverse=True)
    names = [e.strip().upper() for e in found]
    radius = np.array([RADII.get(e, 1.7) for e in names])
    return radius[which], np.array([KINDS.get(e, CARBON) for e in names])[which]


def _kinds(group, element, count):
    """The element that colours a disc: one that clearly sets its atoms apart."""
    share = np.stack([np.bincount(group, element == k) for k in range(5)]) / count
    kind = np.full(len(count), CARBON)
    kind[share[OXYGEN] - share[NITROGEN] >= 0.2] = OXYGEN
    kind[share[NITROGEN] - share[OXYGEN] >= 0.2] = NITROGEN
    kind[share[OTHER] >= 0.2] = OTHER
    kind[share[METAL] >= 0.2] = METAL
    return kind


def _guided(part):
    return part.guide is not None and len(part.guide) > 1


def _single(part):
    """Whether the part has one point per residue."""
    trace = _guided(part) and len(part.guide) > 0.6 * len(part.points)
    return part.weight > 1 or trace


def _groups(part, scale, level):
    """The disc of every point, and how many atoms the point stands for."""
    count, amount = len(part.points), np.ones(len(part.points))
    single = _single(part)
    if single:
        amount *= max(part.weight, 20 if part.nucleic else 8)
    if level == 0 or (single and level < 3):
        return np.arange(count), amount
    if not single and not _guided(part):
        # Ligand atoms have no useful order, so neighbours in space go together.
        cell = np.floor(part.points / ((3.6, 5.5, 8, 11.5, 16.5)[level - 1] * scale))
        return np.unique(cell, axis=0, return_inverse=True)[1].reshape(-1), amount
    if single:
        residue, trace = np.arange(count), part.points
    else:
        residue, trace = _residues(part), part.guide
    if level == 1:
        size = np.bincount(residue)[residue]
        place = np.arange(count) - np.searchsorted(residue, residue)
        fours = np.maximum(1, np.round(size / 4)).astype(int)
        code = residue * 1024 + place * fours // size
        return np.unique(code, return_inverse=True)[1], amount
    # Runs end at chain breaks, so that no disc floats in a gap.
    gap = np.linalg.norm(np.diff(trace, axis=0), axis=1) > 9.5 * scale
    line = np.r_[0, np.cumsum(gap)]
    place = np.arange(len(trace)) - np.searchsorted(line, line)
    run = line * len(trace) + place // 3 ** (level - 2)
    return np.unique(run[residue], return_inverse=True)[1], amount


def _residues(part):
    """Residue of every atom from the order in the file, given its CA or P atom."""
    guide = part.guide
    away, at = cKDTree(part.points).query(guide)
    if (away > 1e-3).any() or (np.diff(at) <= 0).any():
        return np.sort(cKDTree(guide).query(part.points)[1])
    first = at if part.nucleic else at - 1  # N comes before CA
    index = np.searchsorted(first, np.arange(len(part.points)), "right") - 1
    return np.maximum(index, 0)


# From discs to a map of labels


def _settle(discs, most):
    """Paint, drop crumbs and paint again until what is left is clean.

    Returns nothing when more than `most` discs would show.
    """
    count, depth = len(discs.part), discs.points[:, 2]
    reach = discs.radius[:, None] + 2
    corner = np.floor((discs.points[:, :2] - reach).min(0))
    size = np.ceil((discs.points[:, :2] + reach).max(0)) - corner
    shape = tuple((size[::-1] * UP).astype(int))
    alive = np.ones(count, bool)
    for turn in range(8):
        labels = _paint(discs, alive, corner, shape)
        shown = np.bincount(labels[labels >= 0], minlength=count) > 0
        crumbs = _crumbs(discs, labels)
        if turn == 0 and (shown & ~crumbs).sum() > most:
            return None
        if not crumbs.any():
            break
        # What still lies hidden after three rounds would only show as crumbs.
        alive &= ~crumbs & (shown | (turn < 2))
    labels, part = _pits(discs, labels)
    height = np.full(len(part), EMPTY)
    height[:count] = depth
    return View(discs, labels, corner, part, height)


def _paint(discs, alive, corner, shape):
    """Number every pixel by its nearest disc, painting far to near."""
    labels = np.full(shape, PAGE, np.int32)
    fine = 6  # bits of a pixel fraction
    turn = np.linspace(0, TURN, 32, endpoint=False)
    rim = np.stack([np.cos(turn), np.sin(turn)], 1) * 1.003  # keeps the disc's area
    alive = np.flatnonzero(alive)
    centre = (discs.points[alive, None, :2] - corner) * UP - 0.5
    rims = centre + rim * discs.radius[alive, None, None] * UP
    rims = np.round(rims * (1 << fine)).astype(np.int32)
    for k, outline in zip(alive.tolist(), rims, strict=True):
        cv2.fillConvexPoly(labels, outline, k, cv2.LINE_8, fine)
    return labels


def _sides(labels):
    """Every pixel edge between two labels: tail, head and both labels.

    The points number the grid of pixel corners. Around the first label the edges
    run the way in which angles grow.
    """
    wide = labels.shape[1] + 1
    y, x = np.nonzero(labels[:, 1:] != labels[:, :-1])
    v, u = np.nonzero(labels[1:] != labels[:-1])
    tail = np.r_[y * wide + x + 1, (v + 1) * wide + u + 1]
    head = np.r_[(y + 1) * wide + x + 1, (v + 1) * wide + u]
    a = np.r_[labels[y, x], labels[v, u]]
    b = np.r_[labels[y, x + 1], labels[v + 1, u]]
    return tail, head, a, b


def _joined(count, a, b):
    """Component of each of `count` things that are linked in pairs."""
    links = coo_array((np.ones(len(a)), (a, b)), (count, count))
    return connected_components(links, directed=False)[1]


def _crumbs(discs, labels):
    """Slivers of a disc, and islands of a part too small to read as an object."""
    count, full = len(discs.part), np.pi * discs.radius**2
    seen = np.bincount(labels[labels >= 0], minlength=count) / UP**2
    sliver = seen < np.maximum(0.05 * full, 2.5)
    _, _, a, b = _sides(labels)
    same = (a >= 0) & (b >= 0) & (discs.part[a] == discs.part[b])
    island = _joined(count, a[same], b[same])
    share = np.bincount(island, seen / full)[island]
    main = np.zeros(discs.part.max() + 1)
    np.maximum.at(main, discs.part, share)
    least = np.where(share < main[discs.part], 0.7, 0.4)
    return (seen > 0) & (sliver | (share < least))


def _pits(discs, labels):
    """Give pinholes between atoms to the part that surrounds them."""
    count, parts = len(discs.part), int(discs.part.max()) + 1
    _, hole, stats, _ = cv2.connectedComponentsWithStats(
        (labels < 0).astype(np.uint8), connectivity=4
    )
    limit = 0.8 * np.pi * np.median(discs.radius) ** 2 * UP**2
    small = stats[:, cv2.CC_STAT_AREA] < limit
    small[[0, hole[0, 0]]] = False  # the discs and the open page
    number = np.where(small, count - 1 + np.cumsum(small), PAGE)
    labels = np.where(labels < 0, number[hole], labels).astype(np.int32)
    _, _, a, b = _sides(labels)
    a, b = np.r_[a, b], np.r_[b, a]
    edge = (a >= count) & (b >= 0) & (b < count)
    votes = np.zeros((int(small.sum()), parts))
    np.add.at(votes, (a[edge] - count, discs.part[b[edge]]), 1)
    return labels, np.r_[discs.part, votes.argmax(1), PAGE]


# From labels to exact arcs


def _arcs(view):
    """Follow the pixel edges between junctions and replace them by arcs."""
    discs, count = view.discs, len(view.discs.part)
    tail, head, a, b = _sides(view.labels)
    rank = np.r_[np.arange(count), np.full(len(view.part) - 1 - count, -1), -2]
    swap = rank[a] < rank[b]
    a, b = np.where(swap, b, a), np.where(swap, a, b)
    tail, head = np.where(swap, head, tail), np.where(swap, tail, head)
    arc, joint = _chains(tail, head)
    _, first, arc = np.unique(arc, return_index=True, return_inverse=True)
    front, back, total = a[first], b[first], len(first)
    start = -1 - np.arange(total)
    stop = start.copy()
    begins, ends = joint[tail], joint[head]
    start[arc[begins]], stop[arc[ends]] = tail[begins], head[ends]
    angle, sweep = np.zeros(total), np.full(total, TURN)
    cut = np.flatnonzero(start >= 0)
    if len(cut):
        near, vertex = np.unique(np.r_[start[cut], stop[cut]], return_inverse=True)
        wide = view.labels.shape[1] + 1
        near = np.stack([near % wide, near // wide], 1) / UP + view.corner
        spot = _meet(discs, near, vertex, np.tile(front[cut], 2))[vertex]
        way = spot - np.tile(discs.points[front[cut], :2], (2, 1))
        begin, end = np.arctan2(way[:, 1], way[:, 0]).reshape(2, -1)
        # Pixel stairs are longer than their arc by 4 / pi on average. They tell a
        # full turn from none where two junctions lie closer than a pixel.
        stairs = np.bincount(arc)[cut] * np.pi / 4 / UP / discs.radius[front[cut]]
        size = (end - begin) % TURN
        size -= TURN * (size - stairs > np.pi)
        size += TURN * (stairs - size > np.pi)
        angle[cut], sweep[cut] = begin, size
    return Arcs(front, back, start, stop, angle, sweep)


def _chains(tail, head):
    """Number the runs of pixel edges between junctions, and mark the junctions."""
    ends, side = np.r_[tail, head], np.tile(np.arange(len(tail)), 2)
    degree = np.bincount(ends)
    joint, met = degree > 2, degree > 0
    point = len(tail) + np.cumsum(met) - 1
    plain = ~joint[ends]
    run = _joined(len(tail) + int(met.sum()), side[plain], point[ends[plain]])
    return run[: len(tail)], joint


def _meet(discs, near, vertex, front):
    """Exact junctions: where the circles of the discs in front cross."""
    high, low = np.full(len(near), -1), np.full(len(near), len(discs.part))
    np.maximum.at(high, vertex, front)
    np.minimum.at(low, vertex, front)
    p, q = discs.points[high, :2], discs.points[low, :2]
    r, s = discs.radius[high], discs.radius[low]
    apart = np.linalg.norm(q - p, axis=1) + 1e-9
    axis = (q - p) / apart[:, None]
    across = np.stack([-axis[:, 1], axis[:, 0]], 1)
    along = (r**2 - s**2 + apart**2) / (2 * apart)
    rise = np.sqrt(np.maximum(r**2 - along**2, 0))[:, None]
    base = p + axis * along[:, None]
    spots = np.stack([base + across * rise, base - across * rise])
    miss = np.linalg.norm(spots - near, axis=2)
    spot = np.where((miss[0] < miss[1])[:, None], *spots)
    # Circles that barely touch have no reliable crossing. Stay on the nearer one.
    out = near - p
    out *= (r / (np.linalg.norm(out, axis=1) + 1e-9))[:, None]
    good = (miss.min(0) < 4 / UP) & (high != low)
    return np.where(good[:, None], spot, p + out)


# From arcs to paths


def _outlines(discs, arcs, group, least):
    """Closed paths, at least so long, around every group of labels but the page."""
    a, b = group[arcs.front], group[arcs.back]
    own = np.flatnonzero((a != b) & (a >= 0))
    other = np.flatnonzero((a != b) & (b >= 0))
    arc, code = np.r_[own, other], np.r_[a[own], b[other]]
    # A group keeps its area on one side, so holes run against their outline.
    ahead = np.r_[np.ones(len(own), bool), np.zeros(len(other), bool)]
    begin = np.where(ahead, arcs.start[arc], arcs.stop[arc])
    end = np.where(ahead, arcs.stop[arc], arcs.start[arc])
    after = np.empty(len(arc), int)
    after[np.lexsort((end, code))] = np.lexsort((begin, code))
    front, sweep = arcs.front[arc], np.where(ahead, 1, -1) * arcs.sweep[arc]
    angle = arcs.angle[arc] + np.where(ahead, 0, arcs.sweep[arc])
    smooth = (front == front[after]) & (ahead == ahead[after])
    corner = np.ones(len(arc), bool)
    corner[after[smooth]] = False
    return _paths(discs, front, angle, sweep, after, corner, code, least)


def _strokes(discs, arcs, group):
    """Open paths, one for every unbroken run of a group along a circle."""
    arc = np.flatnonzero(group >= 0)
    if not len(arc):
        return {}
    front, group, count = arcs.front[arc], group[arc], len(arc)
    ends = np.r_[arcs.stop[arc], arcs.start[arc]]
    keys = np.stack([np.tile(group, 2), np.tile(front, 2), ends])
    name = np.unique(keys, axis=1, return_inverse=True)[1].reshape(-1)
    begins = np.full(name.max() + 1, -1)
    begins[name[count:]] = np.arange(count)
    after = begins[name[:count]]
    corner = np.ones(count, bool)
    corner[after[after >= 0]] = False
    angle, sweep = arcs.angle[arc], arcs.sweep[arc]
    return _paths(discs, front, angle, sweep, after, corner, group)


def _paths(discs, front, angle, sweep, after, corner, code, least=None):
    """Drawing commands by group. `after` links the arcs, `corner` starts a run.

    Paths are closed when a least length is given.
    """
    closed = least is not None
    follow, used = after.tolist(), [False] * len(front)
    order, head = [], []
    for first in np.argsort(~corner, kind="stable").tolist():
        at = first
        while at >= 0 and not used[at] and (closed or at == first or not corner[at]):
            used[at] = True
            order.append(at)
            head.append(at == first)
            at = follow[at]
    order, head = np.array(order, int), np.array(head, bool)
    run = np.flatnonzero(head | corner[order])
    sweep = np.clip(np.add.reduceat(sweep[order], run), -TURN, TURN)
    front, angle, code = (v[order][run] for v in (front, angle, code))
    head, radius = head[run], discs.radius[front]
    if closed:
        path = np.cumsum(head) - 1
        long = np.bincount(path, np.abs(sweep) * radius)[path]
        front, angle, code, head, radius, sweep = (
            v[long > least] for v in (front, angle, code, head, radius, sweep)
        )
    return _cubics(discs.points[front, :2], radius, angle, sweep, code, head, closed)


def _cubics(centre, radius, angle, sweep, code, head, closed):
    """Each run of one circle as cubic segments. `head` marks the first of a path."""
    steps = np.maximum(1, np.ceil(np.abs(sweep) / SPAN - 1e-6)).astype(int)
    first = np.cumsum(steps) - steps
    turn = np.repeat(sweep / steps, steps)
    a = np.repeat(angle, steps) + turn * (
        np.arange(len(turn)) - np.repeat(first, steps)
    )
    b = a + turn
    centre, radius = np.repeat(centre, steps, 0), np.repeat(radius, steps)[:, None]
    handle = radius * (4 / 3 * np.tan(turn / 4))[:, None]
    p = centre + radius * np.stack([np.cos(a), np.sin(a)], 1)
    q = centre + radius * np.stack([np.cos(b), np.sin(b)], 1)
    out = p + handle * np.stack([-np.sin(a), np.cos(a)], 1)
    back = q - handle * np.stack([-np.sin(b), np.cos(b)], 1)
    fresh = np.zeros(len(turn), bool)
    fresh[first[head]] = True
    rows = zip(
        fresh.tolist(),
        np.repeat(code, steps).tolist(),
        *(map(tuple, v.tolist()) for v in (p, out, back, q)),
        strict=True,
    )
    paths = {}
    for new, key, *points in rows:
        ops = paths.setdefault(key, [])
        if new:
            if ops and closed:
                ops.append(("Z",))
            ops.append(("M", points[0]))
        ops.append(("C", *points[1:]))
    if closed:
        for ops in paths.values():
            ops.append(("Z",))
    return paths


# Line weight and light


def _weights(view, arcs, size):
    """Stroke group of every arc inside part i: 2 i for a hairline, 2 i + 1 heavy.

    A heavy line starts at a clear step in depth and runs on along the same disc
    while the step stays large. Short ones would read as dashes and stay thin.
    """
    part = view.part[arcs.front]
    inside = part == view.part[arcs.back]
    step = np.where(inside, view.height[arcs.front] - view.height[arcs.back], 0) / size
    deep = np.flatnonzero(step > 1.8)
    run = _touching(arcs, deep, arcs.front[deep])
    clear = np.bincount(run, step[deep] > 3.2) > 0
    deep = deep[clear[run]]
    line = _touching(arcs, deep, np.zeros(len(deep), int))
    long = np.bincount(line, arcs.sweep[deep] * view.discs.radius[arcs.front[deep]])
    heavy = np.zeros(len(part), int)
    heavy[deep[long[line] > 2.6 * size]] = 1
    return np.where(inside, 2 * part + heavy, PAGE)


def _touching(arcs, chosen, key):
    """Number the chosen arcs that hang together at junctions and share a key."""
    if not len(chosen):
        return np.zeros(0, int)
    ends = np.stack([np.tile(key, 2), np.r_[arcs.start[chosen], arcs.stop[chosen]]])
    joint = np.unique(ends, axis=1, return_inverse=True)[1].reshape(-1)
    count = len(chosen)
    side = np.tile(np.arange(count), 2)
    return _joined(count + int(joint.max()) + 1, side, count + joint)[:count]


def _light(view, size):
    """Lit or in shadow, and one of three steps into the haze, as one number."""
    labels = view.labels[1::UP, 1::UP]
    front = np.where(labels >= 0, view.height[labels], EMPTY).astype(np.float32)
    seen = front > EMPTY / 2
    dark = occlusion(front, seen, max(14.0, 1.5 * size), 42)
    tone = normals(front, seen, max(11.0, 1.3 * size)) @ LIGHT - 0.9 * dark
    count, on = len(view.discs.part), labels[seen]
    tone = np.bincount(on, tone[seen], count) / np.maximum(
        np.bincount(on, None, count), 1
    )
    low, high = np.percentile(front[seen], [2, 98])
    away = (high - view.discs.points[:, 2]) / max(high - low, 1)
    return 2 * np.digitize(away, (0.36, 0.68)) + (tone < 0.2)
