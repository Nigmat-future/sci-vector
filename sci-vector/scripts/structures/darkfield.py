"""Stacked sections of the density, drawn as fine contours on a dark page.

Each molecule is cut by planes parallel to the page. A section carries a faint
veil, which dims whatever lies behind it, and a contour. The planes are spaced
so that every molecule shows a similar number of lines per area, and a narrow
seam separates neighbouring subunits.
"""

from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np
from harness.scene import mix

from .common import PAPER, add
from .common import layer as new_layer
from .surface import EMPTY, SIDE, VOXEL, Density, merge, slopes, trace

# Far and near colour of the lines. The recipe decides which parts are warm, the
# tone shifts the hue a little so that neighbouring subunits can be told apart.
COOL = {
    "ink": ("3A78B8", "D8ECFF"),
    "steel": ("3787B6", "DAF4FF"),
    "clay": ("2F90B0", "DFFBFF"),
    "ochre": ("2C98A4", "D9FFFA"),
    "sage": ("349C98", "DEFFF3"),
    "blush": ("5088BC", "E6F1FF"),
    "stone": ("667C90", "E6EBF0"),
}
WARM = {
    "ink": ("D0603A", "FFF0C2"),
    "steel": ("D06E3A", "FFF0C6"),
    "clay": ("D65C3C", "FFE4BC"),
    "ochre": ("CE8034", "FFF3C4"),
    "sage": ("C98436", "FFF5CE"),
    "blush": ("D4664E", "FFE8CC"),
    "stone": ("B47C60", "F7E9D8"),
}
LINES = 0.105  # contour length per unit of visible area, in style units
NEAREST, WIDEST = 5.5, 15.0  # limits for the distance between two planes
VEIL = 0.36  # share of the light that a veil takes away every 16 style units
SEAM = 7.0  # higher values draw a narrower gap between touching subunits
SHELL = 24  # copies of one protein from which a shell is drawn as one surface


class Body:
    """Density of one subunit, or of strands that share a name."""

    def __init__(self, parts, scale, hot):
        self.hot, self.tone = hot, parts[0].tone
        self.name = _name(parts[0])
        nucleic = parts[0].nucleic
        size = np.median([p.sigma for p in parts]) / (10.6 if nucleic else 13.25)
        self.density = Density(
            np.concatenate([p.points for p in parts]),
            (7.4 if nucleic else 10.0) * size,
            scale,
            0.033 if nucleic else 0.029,
            weight=parts[0].weight,
        )
        used = [z for _, z in self.density.sections()]
        self.low, self.high = (min(used), max(used)) if used else (0.0, -1.0)

    def cut(self, depth):
        """Density in units of the drawing level, with its place on the canvas."""
        d = self.density
        k = depth / VOXEL - 0.5 - d.origin[2]
        below = int(np.floor(k))
        if below < -1 or below >= len(d.grid):
            return None
        field = np.zeros((d.h, d.w), np.float32)
        for index, share in ((below, 1 - k + below), (below + 1, k - below)):
            if 0 <= index < len(d.grid) and share > 0:
                field += share * d.section(index)
        x0, y0 = max(0, d.x), max(0, d.y)
        x1, y1 = min(SIDE, d.x + d.w), min(SIDE, d.y + d.h)
        if x1 <= x0 or y1 <= y0:
            return None
        crop = field[y0 - d.y : y1 - d.y, x0 - d.x : x1 - d.x] / d.level
        return np.s_[y0:y1, x0:x1], crop


def _name(part):
    return part.label.split(", chain")[0]


def bodies(subject):
    """Split a subject into bodies with a seam between them.

    Every protein chain keeps its own body. Nucleic acid strands with one name
    are joined, so a duplex reads as one helix. The copies of a capsid interlock
    and are joined as well.
    """
    copies = Counter(_name(part) for part in subject.parts)
    groups = defaultdict(list)
    for part in subject.parts:
        name = _name(part)
        joined = part.nucleic or copies[name] >= SHELL
        groups[name if joined else part.key, part.key in subject.accent].append(part)
    return [Body(parts, subject.scale, hot) for (_, hot), parts in groups.items()]


def visible_depth(members):
    """Front depth of the whole molecule, EMPTY where the page shows."""
    front = np.full((SIDE, SIDE), EMPTY, np.float32)
    for body in members:
        np.maximum(front, body.density.relief().place(), out=front)
    return front


def spacing(front, lines=LINES):
    """Distance between planes that gives the wanted line density.

    Planes `s` apart draw contours of total length `integral(|grad z|) / s` on
    the visible surface, so the relief of the molecule sets the distance.
    """
    seen = front > EMPTY / 2
    if not seen.any():
        return WIDEST
    steep = np.hypot(*slopes(np.where(seen, front, front[seen].min())))
    # Steps between two bodies are silhouettes, not slopes. They would widen the
    # spacing of slender molecules, which are mostly edge.
    surface = seen & (steep < 2.5)
    mean = steep[surface].mean() if surface.any() else WIDEST * lines
    return float(np.clip(mean / lines, NEAREST, WIDEST))


def nearness(front, first, last):
    """Map depth to 0 for the far side and 1 for the point nearest the viewer.

    Half of the scale follows depth and half follows the share of the visible
    surface that lies further back. An arm that recedes, such as the Fab of an
    antibody, then keeps enough light to be read.
    """
    visible = np.sort(front[front > EMPTY / 2])

    def scale(depth):
        linear = (depth - first) / max(last - first, 1)
        share = np.searchsorted(visible, depth) / max(len(visible), 1)
        return float(np.clip(0.5 * linear + 0.5 * share, 0, 1))

    return scale


def _regions(members, depth):
    """Contours at one depth, keyed by temperature, tone and name."""
    best = np.zeros((SIDE, SIDE), np.float32)
    second = np.zeros_like(best)
    owner = np.full(best.shape, -1, np.int16)
    for i, body in enumerate(members):
        found = (
            body.cut(depth) if body.low - VOXEL <= depth <= body.high + VOXEL else None
        )
        if found is None:
            continue
        place, value = found
        lead = value > best[place]
        second[place] = np.where(lead, best[place], np.maximum(second[place], value))
        best[place] = np.where(lead, value, best[place])
        owner[place] = np.where(lead, i, owner[place])
    field = np.minimum(best, SEAM * (best - second)) - 1
    kinds = defaultdict(list)
    for i in np.unique(owner[field > 0]):
        body = members[i]
        kinds[body.hot, body.tone, body.name].append(i)
    for kind, indices in sorted(kinds.items()):
        inside = np.isin(owner, indices)
        rows, cols = np.flatnonzero(inside.any(1)), np.flatnonzero(inside.any(0))
        crop = np.s_[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1]
        art = np.where(inside, field, -1)[crop]
        ops = merge(trace(art, area=14, tolerance=0.2, offset=(cols[0], rows[0])))
        if ops:
            yield kind, ops


def darkfield(
    scene,
    subject,
    box,
    *,
    prefix="",
    lines=LINES,
    page=PAPER["darkfield"],
    cool=None,
    warm=None,
):
    """Contours of evenly spaced density sections, back to front.

    `lines` sets the line density. `page` is the colour that the veils are mixed
    with, for a scene whose dark ground differs from the default. `cool` and
    `warm` replace single tones with a (far, near) pair of colours.
    """
    cool, warm = {**COOL, **(cool or {})}, {**WARM, **(warm or {})}
    members = [body for body in bodies(subject) if body.high >= body.low]
    if not members:
        return
    front = visible_depth(members)
    step = spacing(front, lines)
    first = min(body.low for body in members)
    last = max(body.high for body in members)
    near = nearness(front, first, last)
    veil = 1 - (1 - VEIL) ** (step / 16)
    for number, depth in enumerate(np.arange(first, last + step / 2, step)):
        t = near(depth)
        sides = defaultdict(list)
        for (hot, tone, name), ops in _regions(members, depth):
            sides[hot].append((tone, name, ops))
        for hot, drawn in sorted(sides.items()):
            names = " and ".join(dict.fromkeys(name for _, name, _ in drawn))
            group = new_layer(
                scene,
                f"section-{number + 1:03}-{'accent' if hot else 'body'}",
                f"Section {number + 1}, {names}"[:110],
                box,
                prefix,
            )
            for tone, name, ops in drawn:
                far, bright = (warm if hot else cool)[tone]
                color = mix(far, bright, 0.18 + 0.82 * t**0.85)
                # The veil keeps the deeper hue. Mixed from the line colour it
                # would turn grey towards the viewer.
                fill = mix(page, mix(far, bright, 0.3 * t), 0.17 + 0.27 * t)
                add(group, f"Veil, {name}", ops, box, fill=fill, opacity=veil)
                add(
                    group,
                    f"Contour, {name}",
                    ops,
                    box,
                    stroke=color,
                    width=0.85 + 0.7 * t,
                    opacity=0.54 + 0.44 * t,
                )
