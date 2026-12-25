"""Printed cloth: every chain is cut from its own patterned fabric.

The motifs identify chains and stand for nothing in the coordinates. Only the
outlines, the darker shaded side and the slight fading of far chains come from
the structure.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import cv2
import numpy as np
import pyclipper
from harness.scene import mix
from scipy.ndimage import distance_transform_edt

from .common import add, layer, occlusion, pieces
from .cutout import LIGHT, _clip, _contours, _curves, _flat, _regions, _settle
from .shapes import stage
from .surface import EMPTY, SIDE, blur_inside, normals

PALETTE = {
    "ink": "2F4468",
    "steel": "4F8A8B",
    "clay": "CF6146",
    "ochre": "E9B44C",
    "sage": "9DB48F",
    "blush": "EBB3A6",
    "stone": "CFC4AF",
}
PAPER = "FBF7EF"
CREAM, NIGHT = "FFF9EC", "1F1A2B"
EDGE = 2.8
FINE = 64  # fixed-point steps per style unit in raster masks
UNIT = 1024


@dataclass
class Stamp:
    """One closed shape of a motif and the grid on which it repeats."""

    ink: str  # "print" or "accent"
    ops: list  # drawing commands around the origin
    at: tuple  # centre inside the first cell
    grid: tuple  # one or two repeat vectors


# (inverted, turned, scale), one per chain that shares a tone
VARIANTS = (
    (0, 0, 1.0),
    (1, 1, 1.0),
    (0, 1, 1.45),
    (1, 0, 0.8),
    (0, 0, 0.8),
    (1, 1, 1.35),
)


def _light(color):
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


def _away(color, toward, ground, gap):
    """Push a colour toward a pole until its lightness clears the ground."""
    for k in np.linspace(0, 1, 21):
        shade = mix(color, toward, float(k))
        if abs(_light(shade) - _light(ground)) >= gap:
            break
    return shade


def _deep(color):
    """A darker tone that stays as saturated, as if the cloth were dyed twice."""
    return "".join(
        f"{round(int(color[i : i + 2], 16) ** 2 / 255):02X}" for i in (0, 2, 4)
    )


def _dye(pigment, inverted):
    """Ground, shaded ground, print, accent and edge from one pigment."""
    rich = mix(mix(_deep(_deep(pigment)), NIGHT, 0.35), pigment, 0.15)
    if not inverted:
        ground = pigment
        shade = mix(mix(ground, _deep(ground), 0.55), NIGHT, 0.12)
    else:
        pale = _light(pigment) < 0.8
        ground = mix(pigment, CREAM, 0.8) if pale else _away(rich, NIGHT, pigment, 0.34)
        shade = mix(ground, pigment if pale else NIGHT, 0.34)
    if _light(ground) < 0.58:
        print_ = _away(mix(pigment, CREAM, 0.86), "FFFFFF", ground, 0.34)
        accent = _away(ground, print_, ground, 0.15)
    else:
        # Dark inks have to stand out on the shaded cloth too.
        drop = _light(ground) - _light(shade)
        gap = max(0.34, drop + 0.30)
        print_ = _away(_away(pigment, rich, ground, gap), NIGHT, ground, gap)
        accent = _away(ground, print_, ground, max(0.15, drop + 0.08))
    return ground, shade, print_, accent, mix(pigment, NIGHT, 0.82)


def _polygon(*points):
    return [("M", points[0]), *(("L", p) for p in points[1:]), ("Z",)]


def _circle(r):
    k = 0.5523 * r
    return [
        ("M", (r, 0)),
        ("C", (r, k), (k, r), (0, r)),
        ("C", (-k, r), (-r, k), (-r, 0)),
        ("C", (-r, -k), (-k, -r), (0, -r)),
        ("C", (k, -r), (r, -k), (r, 0)),
        ("Z",),
    ]


def _arc(r, a, b):
    """One cubic along a circle, angles clockwise from straight up."""
    k = 4 / 3 * np.tan((b - a) / 4) * r
    p, q = (np.array([np.sin(t), -np.cos(t)]) * r for t in (a, b))
    u, v = (np.array([np.cos(t), np.sin(t)]) * k for t in (a, b))
    return ("C", tuple(p + u), tuple(q - v), tuple(q))


def _petal(length, width):
    x, y = length / 2, width * 0.72
    return [
        ("M", (-x, 0)),
        ("C", (-x * 0.35, -y), (x * 0.35, -y), (x, 0)),
        ("C", (x * 0.35, y), (-x * 0.35, y), (-x, 0)),
        ("Z",),
    ]


def _turned(ops, angle, scale=1.0):
    c, s = np.cos(angle) * scale, np.sin(angle) * scale
    return [(op[0], *((x * c - y * s, x * s + y * c) for x, y in op[1:])) for op in ops]


def _stripe(width, reach):
    w = width / 2
    return _polygon((-reach, -w), (reach, -w), (reach, w), (-reach, w))


def _scallops(reach):
    """Overlapping fans, the seigaiha wave of Japanese cloth."""
    grid = ((2.0, 0.0), (1.0, 0.5))
    gap = 0.07

    def end(r):
        # Angle at which a ring meets the fans in front of it.
        c = (r * r + 1.25 - (1 + gap) ** 2) / r
        return np.arctan(0.5) + np.arcsin(np.clip(c / 5**0.5, -1, 1))

    stamps = []
    for ink, far, near in (
        ("print", 1.0, 0.86),
        ("accent", 0.70, 0.56),
        ("print", 0.36, 0.0),
    ):
        a = end(far)
        start = (-np.sin(a) * far, -np.cos(a) * far)
        ops = [("M", start), _arc(far, -a, 0), _arc(far, 0, a)]
        if near:
            b = end(near)
            ops += [("L", (np.sin(b) * near, -np.cos(b) * near))]
            ops += [_arc(near, b, 0), _arc(near, 0, -b)]
        else:
            ops += [("L", (0, -0.08))]
        stamps.append(Stamp(ink, [*ops, ("Z",)], (0, 0), grid))
    return stamps


def _dots(reach):
    grid = ((1.0, 0.0), (0.5, 0.866))
    return [
        Stamp("print", _circle(0.27), (0, 0), grid),
        Stamp("accent", _circle(0.085), (0.5, 0.289), grid),
        Stamp("accent", _circle(0.085), (0.0, 0.577), grid),
    ]


def _stripes(reach):
    grid = ((0.0, 1.0),)
    return [
        Stamp("print", _stripe(0.40, reach), (0, 0), grid),
        Stamp("accent", _stripe(0.12, reach), (0, 0.5), grid),
    ]


def _lattice(reach):
    line = _stripe(0.17, reach)
    return [
        Stamp("print", line, (0, 0), ((0.0, 1.0),)),
        Stamp("print", _turned(line, np.pi / 2), (0, 0), ((1.0, 0.0),)),
        Stamp("accent", _circle(0.17), (0.5, 0.5), ((1.0, 0.0), (0.0, 1.0))),
    ]


def _petals(reach):
    grid = ((1.0, 0.0), (0.0, 1.0))
    leaf = _petal(0.84, 0.36)
    return [
        Stamp("print", leaf, (0.5, 0), grid),
        Stamp("print", _turned(leaf, np.pi / 2), (0, 0.5), grid),
        Stamp("accent", _circle(0.13), (0.5, 0.5), grid),
    ]


def _zigzag(reach):
    count = int(2 * reach) + 1
    x = np.arange(-count, count + 1) * 0.5
    y = np.where(np.arange(len(x)) % 2, 0.22, -0.22)

    def band(width):
        top = np.stack([x, y - width / 2], 1)
        low = np.stack([x, y + width / 2], 1)[::-1]
        return _polygon(*(tuple(p) for p in np.vstack([top, low])))

    grid = ((0.0, 1.0),)
    return [
        Stamp("print", band(0.36), (0, 0), grid),
        Stamp("accent", band(0.13), (0, 0.5), grid),
    ]


def _checks(reach):
    h = 0.25
    square = _polygon((-h, -h), (h, -h), (h, h), (-h, h))
    grid = ((1.0, 0.0), (0.0, 1.0))
    return [
        Stamp("print", square, (0, 0), grid),
        Stamp("accent", square, (0.5, 0), grid),
        Stamp("accent", square, (0, 0.5), grid),
    ]


# Motif, its angle, the turn that sets a sibling apart, and its size.
CLOTH = {
    "ink": (_lattice, 45, 45, 1.05),
    "steel": (_stripes, -52, 80, 0.85),
    "clay": (_scallops, 0, 180, 1.35),
    "ochre": (_dots, 15, 30, 1.0),
    "sage": (_petals, 45, 45, 1.2),
    "blush": (_zigzag, 0, 90, 1.0),
    "stone": (_checks, 0, 45, 1.0),
}


def _flatten(ops, tolerance=0.08):
    """One closed polyline, with just enough points for each curve."""
    line = []
    for op in ops:
        if op[0] in "ML":
            line.append(np.array([op[1]], float))
        elif op[0] == "C":
            a, (b, c, d) = line[-1][-1], np.array(op[1:], float)
            bend = max(np.linalg.norm(a - 2 * b + c), np.linalg.norm(b - 2 * c + d))
            count = max(2, int(np.ceil(np.sqrt(0.75 * bend / tolerance))))
            t = np.linspace(0, 1, count + 1)[1:, None]
            line.append(
                (1 - t) ** 3 * a
                + 3 * (1 - t) ** 2 * t * b
                + 3 * (1 - t) * t**2 * c
                + t**3 * d
            )
    return np.vstack(line)


class Field:
    """The area to print on: a clean outline and the distance to its edge."""

    def __init__(self, outline):
        points = [np.array(p, np.float32) / UNIT for p in outline]
        points = [cv2.approxPolyDP(p[:, None], 0.12, True)[:, 0] for p in points]
        self.outline = [(p * UNIT).round().astype(np.int64).tolist() for p in points]
        points = [(p * FINE).round().astype(np.int32) for p in points]
        mask = np.zeros((SIDE, SIDE), np.uint8)
        cv2.fillPoly(mask, [p - FINE // 2 for p in points], 1, shift=6)
        inside, outside = (
            cv2.distanceTransform(m, cv2.DIST_L2, cv2.DIST_MASK_PRECISE)
            for m in (mask, 1 - mask)
        )
        self.away = inside - outside
        self.radius = float(inside.max())
        edge = np.vstack(points) / FINE
        self.centre = (edge.min(0) + edge.max(0)) / 2
        self.reach = float(np.linalg.norm(edge - self.centre, axis=1).max())

    def distance(self, at):
        """Distance to the edge, negative outside the outline."""
        x, y = np.clip(at.round().astype(int), 0, SIDE - 1).T
        beyond = np.abs(at - np.stack([x, y], 1)).max(1)
        return self.away[y, x] - np.where(beyond > 1, beyond, 0)


def _printed(field, stamps, angle, pitch):
    """Commands per ink. Whole stamps keep their curves, only the rim is clipped."""
    ops, cut = {}, {}
    for stamp in stamps:
        shape = _turned(stamp.ops, angle, pitch)
        size = max(np.hypot(*p) for op in shape for p in op[1:])
        if size < 1.3:
            continue
        line = _flatten(shape)
        c, s = np.cos(angle) * pitch, np.sin(angle) * pitch
        turn = np.array([[c, s], [-s, c]])
        grid = np.array(stamp.grid) @ turn
        start = field.centre + np.array(stamp.at) @ turn
        span = (field.reach + pitch) * np.linalg.norm(np.linalg.pinv(grid), axis=0)
        far = [np.arange(-n, n + 1) for n in np.ceil(span).astype(int)]
        steps = np.stack(np.meshgrid(*far, indexing="ij"), -1).reshape(-1, len(grid))
        at = start + steps @ grid
        if len(grid) > 1:
            gap = field.distance(at)
            for x, y in at[gap > size + 1]:
                ops.setdefault(stamp.ink, []).extend(
                    (op[0], *((x + u, y + v) for u, v in op[1:])) for op in shape
                )
            at = at[(gap <= size + 1) & (gap > -size - 1)]
        rim = ((at[:, None] + line) * UNIT).round().astype(np.int64)
        cut.setdefault(stamp.ink, []).extend(rim.tolist())
    crumb = 0.02 * pitch**2
    for ink, paths in cut.items():
        kept = [p for p in _rim(paths, field.outline) if _solid(p, crumb)]
        for path in kept:
            points = [(x / UNIT, y / UNIT) for x, y in path]
            ops.setdefault(ink, []).extend(_polygon(*points))
    return ops


def _rim(paths, outline):
    if not paths:
        return []
    tool = pyclipper.Pyclipper()
    tool.AddPaths(paths, pyclipper.PT_SUBJECT, True)
    tool.AddPaths(outline, pyclipper.PT_CLIP, True)
    return tool.Execute(
        pyclipper.CT_INTERSECTION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO
    )


def _solid(path, crumb):
    line = np.array(path, float) / UNIT
    around = np.linalg.norm(np.roll(line, -1, 0) - line, axis=1).sum()
    size = abs(pyclipper.Area(path)) / UNIT**2
    return size > crumb and 2 * size / around > 0.55


def _variants(parts, shown, labels):
    """A colourway per chain: unlike its neighbours of the same tone."""
    size = len(parts) + 1
    border = np.zeros(size * size)
    for a, b in ((labels[:, :-6], labels[:, 6:]), (labels[:-6], labels[6:])):
        touch = (a != b) & (a > 0) & (b > 0)
        border += np.bincount(a[touch] * size + b[touch], minlength=size * size)
    border = border.reshape(size, size)[1:, 1:]
    border += border.T
    chosen = {}
    # Large chains choose first and take the full colour.
    for i in sorted(shown, key=lambda i: -round(np.log2((labels == i + 1).sum()))):
        kin = [j for j in chosen if parts[j].tone == parts[i].tone]

        def clash(k, i=i, kin=kin):
            alike = sum(
                border[i, j] * (1.0 if chosen[j] == k else 0.4)
                for j in kin
                if VARIANTS[chosen[j]][0] == VARIANTS[k][0]
            )
            return alike, sum(chosen[j] == k for j in kin), k

        chosen[i] = min(range(len(VARIANTS)), key=clash)
    return chosen


def _fitted(labels, rooms):
    """Close-fitting pieces of cloth: one part number per fine pixel, 0 for page.

    Slits and pinholes too small for two edges go to the nearest piece.
    """
    page = cv2.morphologyEx(
        (labels == 0).astype(np.uint8), cv2.MORPH_OPEN, _round(21), borderValue=1
    )
    page = pieces(page, 1400)
    cover = np.zeros(labels.shape, np.int32)
    for i, room in rooms.items():
        cover[room > 0] = i + 1
    at = distance_transform_edt(cover == 0, return_distances=False, return_indices=True)
    return np.where(page, 0, cover[tuple(at)])


def _round(size):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))


def _broad(mask, least):
    """The mask without small pieces and thin strips."""
    core = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, _round(13))
    core = pieces(core, least).astype(np.uint8)
    return mask & (cv2.dilate(core, _round(17)) > 0)


def _shade(view, i, dark, field):
    """The side of one part that faces away from the light, as calm shapes."""
    mask = view.mask(i)
    sigma = max(5.0, 0.09 * field.radius)
    pad = int(3 * sigma)
    y, x = (np.flatnonzero(mask.any(axis)) for axis in (1, 0))
    top, left = max(0, y[0] - pad), max(0, x[0] - pad)
    window = np.s_[top : y[-1] + pad, left : x[-1] + pad]
    mask, depth = mask[window], view.depths[i][window]
    light = normals(depth, depth > EMPTY / 2, sigma) @ LIGHT - 0.6 * dark[window]
    light = blur_inside(light, mask, sigma)
    level = min(0.34, float(np.quantile(light[mask], 0.38)))
    least = max(200, 0.06 * mask.sum())
    shaded = _broad(mask & (light < level), least)
    shaded = mask & ~_broad(mask & ~shaded, least)
    away = blur_inside(shaded, mask, 4) - 0.5
    found = _contours(cv2.resize(away, None, fx=2, fy=2), 5, least)
    found = [[(x + left * UNIT, y + top * UNIT) for x, y in path] for path in found]
    return _clip(found, field.outline, least)


def _cut(view, parts):
    """Visible part per fine pixel, and an outline for every piece of cloth."""
    labels = _regions(view.owner, view.seen, len(parts))
    # Every chain counts as its own kind, so no crumb joins a sibling's cloth.
    single = [replace(p, tone=p.key) for p in parts]
    labels, rooms = _settle(labels, np.zeros(labels.shape, bool), single, 0.5, 110)
    if not rooms:
        return labels, {}
    labels = _fitted(labels, rooms)
    outlines = {}
    for i in sorted(rooms):
        # A little overlap keeps the page from showing between two edges.
        cloth = cv2.dilate((labels == i + 1).astype(np.uint8), _round(5))
        outline = _curves(_contours(cloth, 2.6, 80))
        if outline and view.mask(i).any():
            outlines[i] = outline
    return labels, outlines


def pattern(scene, subject, box, *, prefix="", tones=None, paper=None):
    """Flat printed cloth, one motif per tone and one colourway per chain."""
    parts, paper = subject.parts, paper or PAPER
    palette = {**PALETTE, **(tones or {})}
    view = stage(subject)
    labels, outlines = _cut(view, parts)
    if not outlines:
        return
    fields = {i: Field(_flat(outline)) for i, outline in outlines.items()}
    size = np.array([f.radius for f in fields.values()])
    common = float(np.clip(0.22 * (size**3).sum() / (size**2).sum(), 13, 24))
    variants = _variants(parts, outlines, labels)
    low, high = np.percentile(view.front[view.seen], [3, 97])
    dark = occlusion(view.front, view.seen, 13, 48)
    for i in (i for i in view.order() if i in outlines):
        part, field, outline = parts[i], fields[i], outlines[i]
        plain = field.radius < 14
        inverted, turned, scale = VARIANTS[0 if plain else variants[i]]
        far = np.clip((high - view.front[view.mask(i)]) / max(high - low, 1), 0, 1)
        pigment = mix(palette[part.tone], paper, 0.15 * float(far.mean()))
        ground, shade, print_, accent, edge = _dye(pigment, inverted)
        group = layer(scene, part.key, part.label, box, prefix)
        add(group, "Cloth", outline, box, fill=ground)
        folds = _shade(view, i, dark, field)
        add(group, "Shade", _curves(folds, 24, 24), box, fill=shade)
        if not plain:
            motif, angle, turn, size = CLOTH[part.tone]
            pitch = max(10, min(common, 0.6 * field.radius) * scale * size)
            stamps = motif(field.reach / pitch * 1.5)
            inks = _printed(field, stamps, np.deg2rad(angle + turned * turn), pitch)
            add(group, "Accent", inks.get("accent"), box, fill=accent)
            add(group, "Print", inks.get("print"), box, fill=print_)
        add(group, "Edge", outline, box, stroke=edge, width=EDGE)
