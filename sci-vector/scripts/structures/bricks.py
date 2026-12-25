"""Toy building bricks: the molecule rebuilt from studded blocks on one lattice.

A block fills cells of a cubic lattice in which the deposited atoms of one part
are dense, so blocks show the volume of a chain at the size of a cell and never
single atoms or residues.

The view stays the one that was asked for. Not the molecule but the lattice is
turned, until a space diagonal of its cells points at the viewer. The outline is
therefore the true front view, and every block appears in standard isometric
projection: one axis up, one to the lower right, one to the lower left.

In that projection a cell covers six triangles of a flat triangular grid, and
all cells on one line of sight cover the same triangle. The nearest of them owns
it. Occlusion is thus exact, and layers never overlap, whatever their order.
Studs obey it too: they are low and narrow enough to stay inside the top face
that they stand on, so they are seen whole, by halves, or not at all.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import pyclipper
from harness.scene import mix
from scipy.ndimage import find_objects, gaussian_filter, label

from .common import add
from .common import layer as new_layer
from .shapes import both, curves, offset
from .surface import SIDE

PAPER = "FFF6DC"
PALETTE = {
    "ink": "3470C4",
    "steel": "5FB0DE",
    "clay": "E4513A",
    "ochre": "F7BF2F",
    "sage": "47A56A",
    "blush": "F2919B",
    "stone": "CFC4AE",
}
VIOLET = "2A1F4A"  # what little cold light the shaded sides receive
HAZE = 0.36  # share of paper for a part as far back as the molecule is deep

# Lattice axes in style units: up, lower right, lower left, all toward the viewer.
_TURN = np.deg2rad([-90, 30, 150])
AXES = np.stack(
    [
        np.sqrt(2 / 3) * np.cos(_TURN),
        np.sqrt(2 / 3) * np.sin(_TURN),
        np.full(3, np.sqrt(1 / 3)),
    ],
    1,
)
TOP, RIGHT, LEFT = range(3)
FACES = ("Tops", "Right sides", "Left sides")
SHADES = ("", ", lighter", ", deeper")
# The six triangles of a cell, clockwise from the top: face, grid step, half.
SECTORS = (
    (TOP, (0, 0), 0),
    (RIGHT, (0, 0), 1),
    (RIGHT, (-1, 0), 0),
    (LEFT, (-1, -1), 1),
    (LEFT, (-1, -1), 0),
    (TOP, (0, -1), 1),
)
HALVES = np.array([[(0, 0), (1, 0), (1, 1)], [(0, 0), (1, 1), (0, 1)]])
STEPS = np.vstack([np.eye(3, dtype=int), -np.eye(3, dtype=int)])

LEVEL = 0.024  # heavy atoms per cubic Angstrom at the surface of a part
BREAK = 9.5  # Angstrom. Guide points farther apart are not bonded
CRUMB = 4  # a loose piece with fewer cells is not worth showing
STUD, RISE = 0.29, 0.17  # radius and height in cells. Together below a half
# Start and two curves of the light on a stud, in radii of its lid.
GLINT = (
    (-0.8, -0.05),
    *((-0.8, -0.5), (-0.5, -0.8), (-0.08, -0.8)),
    *((-0.36, -0.66), (-0.62, -0.42), (-0.8, -0.05)),
)
# Footprints to try, longest side first. Three sets keep the wall lively.
SETS = (
    ((4, 2), (3, 2), (2, 2), (3, 1), (2, 1), (1, 1)),
    ((3, 2), (2, 2), (4, 1), (2, 1), (1, 1)),
    ((2, 2), (3, 1), (2, 1), (1, 1)),
)


@dataclass
class Lattice:
    """Cubic cells of one size. Cell (a, b, c) spans a to a + 1, b to b + 1, c to c + 1."""

    size: float  # style units
    origin: np.ndarray  # style units, the corner of cell (0, 0, 0)
    shape: tuple[int, ...]

    def cells(self, points):
        return (points - self.origin) @ AXES.T / self.size

    def page(self, grid):
        """From the triangular grid to style units."""
        return self.origin[:2] + np.asarray(grid, float) @ AXES[:2, :2] * self.size


@dataclass
class Sight:
    """Visible triangles, one row each."""

    cell: np.ndarray
    face: np.ndarray
    corner: np.ndarray  # on the triangular grid
    half: np.ndarray
    owner: np.ndarray
    block: np.ndarray
    shaded: np.ndarray

    def __getitem__(self, rows):
        return Sight(*(v[rows] for v in vars(self).values()))


def _lattice(subject) -> Lattice:
    """Cells that suit the area of the molecule, but never as fine as its atoms."""
    points = np.concatenate([p.points for p in subject.parts])
    pitch = 4 * subject.scale
    covered = len(np.unique(np.floor(points[:, :2] / pitch), axis=0)) * pitch**2
    hexagons = min(280 + 7 * len(subject.parts), 900)
    size = np.clip(np.sqrt(covered / hexagons / np.sqrt(3)), 9, 52)
    size = max(float(size), 2.1 * subject.scale)
    middle = (points.min(0) + points.max(0)) / 2
    spread = (points - middle) @ AXES.T / size
    low = np.floor(spread.min(0)).astype(int) - 3
    high = np.ceil(spread.max(0)).astype(int) + 3
    return Lattice(size, middle + low @ AXES * size, tuple(high - low))


def _density(part, lattice, scale):
    """Smoothed atoms per cell, 1 at the surface, and the window they lie in."""
    at = lattice.cells(part.points)
    reach = 3.0 if part.weight > 1 else 1.9  # Angstrom
    sigma = max(0.75, reach * scale / lattice.size)
    pad = int(np.ceil(2.5 * sigma)) + 1
    low = np.maximum(np.floor(at.min(0)).astype(int) - pad, 0)
    high = np.minimum(np.ceil(at.max(0)).astype(int) + pad, lattice.shape)
    x, y, z = high - low
    fine = (2 * x, 2 * y, 2 * z)
    index = np.floor(2 * (at - low)).astype(int)
    count = np.bincount(np.ravel_multi_index(index.T, fine), minlength=8 * x * y * z)
    grid = count.reshape(fine).astype(np.float32)
    grid = gaussian_filter(grid, 2 * sigma, truncate=2.5, mode="constant")
    grid = grid.reshape(x, 2, y, 2, z, 2).sum((1, 3, 5))
    # Thin parts lose density when they are smoothed, so the level follows the peak.
    peak = float(np.percentile(grid[grid > 0.1 * grid.max()], 99))
    level = min(LEVEL * (lattice.size / scale) ** 3 / part.weight, 0.42 * peak)
    return grid / level, tuple(slice(a, b) for a, b in zip(low, high))


def _spine(part, lattice, scale):
    """Cells along the backbone."""
    if part.guide is None or len(part.guide) < 2:
        return np.empty((0, 3), int)
    step = np.diff(part.guide, axis=0)
    bonded = np.linalg.norm(step, axis=1) < BREAK * scale
    along = np.linspace(0, 1, 24)[None, :, None]
    line = part.guide[:-1][bonded][:, None] + step[bonded][:, None] * along
    cells = np.floor(lattice.cells(line.reshape(-1, 3))).astype(int)
    cells = np.unique(cells, axis=0)
    return cells[((cells >= 0) & (cells < lattice.shape)).all(1)]


def _fill(subject, lattice):
    """Owner of every cell, or -1. The part that is densest there gets the cell."""
    best = np.zeros(lattice.shape, np.float32)
    total = np.zeros(lattice.shape, np.float32)
    owner = np.full(lattice.shape, -1, np.int32)
    cores = []
    for i, part in enumerate(subject.parts):
        dense, window = _density(part, lattice, subject.scale)
        total[window] += dense
        wins = dense > best[window]
        best[window][wins] = dense[wins]
        owner[window][wins] = i
        core = np.argsort(-dense, axis=None, kind="stable")[:2]
        core = np.stack(np.unravel_index(core, dense.shape), 1)
        cores.append(core + [w.start for w in window])
    owner[total < 1] = -1
    _smooth(owner, total)
    for i, part in enumerate(subject.parts):
        if _pieces(owner, i)[0] > 1:
            spine = _spine(part, lattice, subject.scale)
            free = owner[tuple(spine.T)] < 0
            owner[tuple(spine[free].T)] = i
        _sweep(owner, i)
    held = np.bincount(owner[owner >= 0], minlength=len(cores))
    for i in np.flatnonzero(held < 2):
        owner[tuple(cores[i].T)] = i
    return owner


def _near(owner):
    """How many of the six neighbours of each cell are filled."""
    full = np.pad(owner >= 0, 1).astype(np.int8)
    return sum(np.roll(full, s, (0, 1, 2)) for s in STEPS)[1:-1, 1:-1, 1:-1]


def _heir(owner, cell, but=-1):
    """The part that holds most of the neighbours of a cell, or -1."""
    beside = [int(owner[tuple(q)]) for q in cell + STEPS if _inside(owner, q)]
    beside = [i for i in beside if i not in (-1, but)]
    return max(sorted(set(beside)), key=beside.count, default=-1)


def _inside(owner, cell):
    return (cell >= 0).all(-1) & (cell < owner.shape).all(-1)


def _smooth(owner, total):
    """Take off lone knobs and close pits, both only where the atoms leave a choice."""
    for _ in range(2):
        owner[(owner >= 0) & (_near(owner) < 2) & (total < 1.5)] = -1
    for _ in range(2):
        near = _near(owner)
        pits = (owner < 0) & ((near > 4) | (near == 4) & (total > 0.7))
        cells = np.argwhere(pits)
        heirs = [_heir(owner, cell) for cell in cells]
        owner[tuple(cells.T)] = heirs


def _pieces(owner, i):
    """Number of separate pieces of a part, their labels and their window."""
    window = (find_objects((owner == i).astype(np.int8)) or [None])[0]
    if window is None:
        return 0, None, None
    marks, count = label(owner[window] == i)
    return count, marks, window


def _sweep(owner, i):
    """Give loose crumbs of a part to whatever holds them."""
    count, marks, window = _pieces(owner, i)
    if count < 2:
        return
    size = np.bincount(marks.ravel())
    size[0] = size.max() + 1
    loose = size < min(CRUMB, size[1:].max())
    for cell in np.argwhere(loose[marks]) + [w.start for w in window]:
        owner[tuple(cell)] = _heir(owner, cell, but=i)


def _crop(owner, lattice):
    """Leave out cells that would cross the edge of the canvas."""
    cells = np.argwhere(owner >= 0)
    middle = lattice.page(cells[:, :2] - cells[:, 2:])
    room = np.array([np.sqrt(1 / 2), np.sqrt(2 / 3)]) * lattice.size + 1
    out = ((middle < room) | (middle > SIDE - room)).any(1)
    owner[tuple(cells[out].T)] = -1


def _look(owner) -> Sight:
    """The nearest cell on every line of sight."""
    cells = np.argwhere(owner >= 0)
    cells = cells[np.argsort(cells.sum(1), kind="stable")]
    faces, steps, halves = (np.array(v) for v in zip(*SECTORS))
    corner = (cells[:, None, :2] - cells[:, None, 2:] + steps).reshape(-1, 2)
    half = np.tile(halves, len(cells))
    low = corner.min(0)
    front = np.full((*(corner.max(0) - low + 1), 2), -1)
    # Rows run from far to near, so the nearest one is written last and stays.
    front[(*(corner - low).T, half)] = np.arange(len(corner))
    hit = np.sort(front[front >= 0])
    cell, face = cells[hit // 6], faces[hit % 6]
    return Sight(
        cell,
        face,
        corner[hit],
        half[hit],
        owner[tuple(cell.T)],
        _blocks(owner, cell),
        _shaded(owner, cell) & (face == TOP),
    )


def _shaded(owner, cells):
    """Whether a wall to the upper left keeps the light off a top face."""
    dark = np.zeros(len(cells), bool)
    for k in range(1, 5):
        at = cells + (k, -k, 0)
        inside = _inside(owner, at)
        dark[inside] |= owner[tuple(at[inside].T)] >= 0
    return dark


def _dice(*values):
    """A fixed number for choices that should look unplanned."""
    mixed = 0
    for value in values:
        mixed = ((mixed ^ int(value)) * 1540483477 + 12345) & 0xFFFFFFFF
        mixed ^= mixed >> 15
    return mixed


def _blocks(owner, cells):
    """Lay blocks over the visible cells and number them.

    Work starts at the near corner, so whole blocks show and odd ends hide at
    the back. The long side turns from course to course, as in a real wall.
    """
    laid = {}
    rows = [tuple(q) for q in cells.tolist()]
    for a, b, c in sorted(set(rows), key=lambda q: (q[0], -q[1] - q[2], q[1])):
        if (a, b, c) in laid:
            continue
        for long, short in SETS[_dice(a, b, c) % len(SETS)]:
            wide, deep = (long, short) if a % 2 else (short, long)
            block = [(a, b - i, c - j) for i in range(wide) for j in range(deep)]
            if min(b - wide, c - deep) >= -1 and all(
                q not in laid and owner[q] == owner[a, b, c] for q in block
            ):
                break
        laid.update(dict.fromkeys(block, len(laid)))
    return np.array([laid[q] for q in rows])


def _shifts(sight, tones):
    """A lightness step per part, so that touching parts of one tone differ."""
    low = sight.corner.min(0) - 1
    page = np.full((*(sight.corner.max(0) - low + 2), 2), -1)
    page[(*(sight.corner - low).T, sight.half)] = sight.owner
    one, two = page[..., 0], page[..., 1]
    beside = (two, np.roll(two, 1, 1), np.roll(two, -1, 0))
    pairs = np.concatenate([np.stack([one, v], -1).reshape(-1, 2) for v in beside])
    rivals = defaultdict(set)
    for i, j in np.unique(pairs, axis=0).tolist():
        if min(i, j) >= 0 and i != j and tones[i] == tones[j]:
            rivals[i].add(j)
            rivals[j].add(i)
    steps = {}
    for i in np.unique(sight.owner).tolist():
        taken = {steps.get(j) for j in rivals[i]}
        steps[i] = next((k for k in range(4) if k not in taken), i % 4)
    return steps


def _deep(color):
    """The pigment lit by its own colour, so shaded plastic stays saturated."""
    parts = (int(color[i : i + 2], 16) for i in (0, 2, 4))
    return "".join(f"{round(v * v / 255):02X}" for v in parts)


def _plastic(color):
    """Black is moulded as charcoal, or its faces could not be told apart."""
    light = max(int(color[i : i + 2], 16) for i in (0, 2, 4)) / 255
    return mix(color, "FFFFFF", 0.2 - light)


def _vary(color, step, strength=1.0):
    """Pure, lighter, deeper, lightest."""
    way = ((color, 0), ("FFFFFF", 0.13), (_deep(color), 0.26), ("FFFFFF", 0.25))
    target, share = way[step]
    return mix(color, target, share * strength)


def _melt(sight):
    """Outline of a set of triangles. Whole numbers keep it exact."""
    tool = pyclipper.Pyclipper()
    shapes = sight.corner[:, None] + HALVES[sight.half]
    tool.AddPaths(shapes.tolist(), pyclipper.PT_SUBJECT, True)
    rule = pyclipper.PFT_NONZERO
    return tool.Execute(pyclipper.CT_UNION, rule, rule)


def _arc(x, y, rx, ry, quarter):
    """A quarter of an ellipse, clockwise on the page. Quarter 0 starts right."""
    k = 0.55228474983
    c, s = ((1, 0), (0, 1), (-1, 0), (0, -1))[quarter]
    turned = ((c - k * s, s + k * c), (k * c - s, k * s + c), (-s, c))
    return ("C", *((x + rx * u, y + ry * v) for u, v in turned))


def _stud(x, y, size, halves, cut):
    """Side, lid and glint. Half 0 is the right one and half 1 the left one.

    A stud of which only one half shows ends `cut` short of its middle.
    """
    rx, ry = STUD * size, STUD * size * np.sqrt(1 / 3)
    high = y - RISE * size * np.sqrt(2 / 3)
    foot, lid = {
        (0, 1): ((0, 1), (0, 1, 2, 3)),
        (0,): ((0,), (3, 0)),
        (1,): ((1,), (1, 2)),
    }[halves]
    x += {(0, 1): 0, (0,): cut, (1,): -cut}[halves]
    left, right = x - rx * (1 in halves), x + rx * (0 in halves)
    start = {0: (x + rx, 0), 1: (x, ry), 3: (x, -ry)}
    side = [("M", (start[foot[0]][0], y + start[foot[0]][1]))]
    side += [_arc(x, y, rx, ry, q) for q in foot]
    side += [("L", (left, high)), ("L", (right, high)), ("Z",)]
    top = [("M", (start[lid[0]][0], high + start[lid[0]][1]))]
    top += [*(_arc(x, high, rx, ry, q) for q in lid), ("Z",)]
    if 1 not in halves:
        return side, top, []
    # A crescent on the rim that faces the light.
    path = np.array(GLINT) * (rx, ry) + (x, high)
    start, *turn = [tuple(map(float, p)) for p in path]
    glint = [("M", start), ("C", *turn[:3]), ("C", *turn[3:]), ("Z",)]
    return side, top, glint


def _studs(sight, lattice, cut):
    halves = defaultdict(list)
    tops = sight[sight.face == TOP]
    for cell, half in zip(tops.cell.tolist(), tops.half.tolist()):
        halves[tuple(cell)].append(half)
    side, lid, glint = [], [], []
    for (a, b, c), seen in sorted(halves.items()):
        x, y = map(float, lattice.page((a - c + 0.5, b - c)))
        shapes = _stud(x, y, lattice.size, tuple(sorted(seen)), cut)
        for ops, more in zip((side, lid, glint), shapes):
            ops += more
    return side, lid, glint


def _outline(sight, lattice):
    """Visible region of a set of triangles in style units."""
    return [lattice.page(path) for path in _melt(sight)]


def _faces(sight, lattice):
    """Visible part of every block face, sorted by face and one of three shades."""
    order = np.lexsort((sight.face, sight.block))
    key = 3 * sight.block[order] + sight.face[order]
    found = defaultdict(list)
    for rows in np.split(order, np.flatnonzero(np.diff(key)) + 1):
        shade = _dice(sight.block[rows[0]]) % 3
        found[int(sight.face[rows[0]]), shade] += _outline(sight[rows], lattice)
    return sorted(found.items())


def _dark(color):
    return mix(_deep(color), VIOLET, 0.22)


def _tone(color, face, shade):
    body = _vary(color, shade, 0.5)
    if face == TOP:
        return mix(body, "FFFFFF", 0.27)
    return mix(body, _dark(body), 0.8 if face == RIGHT else 0.18)


def _paint(group, sight, lattice, color, box):
    """All marks of one part, from the joints up."""
    size = lattice.size
    joint, rim = 0.026 * size, max(0.045 * size, 0.85)
    whole = _outline(sight, lattice)
    inner = offset(whole, -rim, sharp=True)

    def put(name, paths, fill, opacity=1.0):
        add(group, name, curves(paths, 0), box, fill=fill, opacity=opacity)

    # A little fat closes the hairline that two abutting layers would leave.
    put("Joints", offset(whole, 0.2, sharp=True), mix(_dark(color), VIOLET, 0.3))
    flat = {
        key: both(offset(paths, -joint / 2, sharp=True), inner)
        for key, paths in _faces(sight, lattice)
    }
    edges = [path for (face, _), paths in flat.items() if face == TOP for path in paths]
    put("Edges", edges, mix(color, "FFFFFF", 0.52))
    for (face, shade), paths in flat.items():
        if face == TOP:
            paths = offset(paths, -0.03 * size, sharp=True)
        put(FACES[face] + SHADES[shade], paths, _tone(color, face, shade))

    side, lid, glint = _studs(sight, lattice, rim)
    add(group, "Stud sides", side, box, fill=mix(color, _dark(color), 0.36))
    add(group, "Studs", lid, box, fill=mix(color, "FFFFFF", 0.42))
    add(group, "Glints", glint, box, fill=mix(color, "FFFFFF", 0.7))
    if sight.shaded.any():
        cast = both(_outline(sight[sight.shaded], lattice), inner)
        put("Cast", cast, mix(_deep(color), VIOLET, 0.1), 0.42)


def bricks(scene, subject, box, *, prefix="", tones=None, paper=None):
    """Studded blocks in flat plastic colours. One layer per visible part."""
    palette = {**PALETTE, **(tones or {})}
    paper = paper or PAPER
    lattice = _lattice(subject)
    owner = _fill(subject, lattice)
    _crop(owner, lattice)
    if not (owner >= 0).any():
        return
    sight = _look(owner)
    steps = _shifts(sight, [p.tone for p in subject.parts])
    depth = sight.cell.sum(1)
    mean = {i: float(depth[sight.owner == i].mean()) for i in steps}
    near, deep = max(mean.values()), max(np.ptp(depth), 1)
    for i in sorted(mean, key=mean.get):
        part = subject.parts[i]
        far = (near - mean[i]) / deep
        color = mix(_vary(_plastic(palette[part.tone]), steps[i]), paper, HAZE * far)
        group = new_layer(scene, part.key, part.label, box, prefix)
        _paint(group, sight[sight.owner == i], lattice, color, box)
