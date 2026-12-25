"""Decide what is in front, and cut the rest back with a clean gap.

Every facet loses the outline of whatever lies nearer the viewer, widened by the
paper gap. The visible pieces never overlap, so the page can stay transparent
and the pieces of one chain can sit in one group whatever passes in front.
"""

from __future__ import annotations

from collections import defaultdict
from itertools import pairwise

import cv2
import numpy as np
import pyclipper

from .cif import StructureError
from .surface import EMPTY, SIDE
from .sweep import Facets

UNIT = 1024  # fixed-point steps per style unit
JOINED = 2.6  # Angstrom along the chain within which facets are one surface
APART = 11.0  # from here on, two pieces of a chain cross like strangers
_STEPS = 24  # widths of the gap between those two distances
_SEAL = 330  # fixed-point steps. Closes joints, and cracks too fine to print


def _fixed(points):
    return [(round(x * UNIT), round(y * UNIT)) for x, y in points]


def _widened(path, by):
    tool = pyclipper.PyclipperOffset(2.0, 0.02 * UNIT)
    tool.AddPath(path, pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
    return tool.Execute(by * UNIT)


def _pairs(boxes, gap):
    """Pairs of boxes that touch when one of them is widened by the gap."""
    order = np.argsort(boxes[:, 0])
    left = boxes[order, 0]
    stop = np.searchsorted(left, boxes[order, 2] + gap, "right")
    for place, i in enumerate(order):
        near = order[place + 1 : stop[place]]
        hit = (boxes[near, 1] < boxes[i, 3] + gap) & (
            boxes[near, 3] > boxes[i, 1] - gap
        )
        yield i, near[hit]


def exposed(facets: Facets) -> np.ndarray:
    """False for facets that lie wholly behind others. Saves most of the clipping.

    A coarse depth picture is enough: a facet counts as hidden only when every
    pixel in and around it belongs to something nearer.
    """
    front = np.full((SIDE, SIDE), EMPTY, np.float32)
    outlines = [np.round(p).astype(np.int32) for p in facets.outline]
    for k in np.argsort(facets.low):
        cv2.fillConvexPoly(front, outlines[k], float(facets.low[k]))
    front = cv2.erode(front, np.ones((3, 3), np.uint8))
    seen = np.ones(len(outlines), bool)
    for k, outline in enumerate(outlines):
        (x0, y0), (x1, y1) = np.maximum(outline.min(0), 0), outline.max(0) + 1
        crop = front[y0:y1, x0:x1]
        if not crop.size:
            continue
        inside = np.zeros(crop.shape, np.uint8)
        cv2.fillConvexPoly(inside, outline - [x0, y0], 1)
        seen[k] = not (crop[inside > 0] > facets.high[k]).all()
    return seen


def visible(facets: Facets, gap: float) -> dict[int, list]:
    """The part of every facet that can be seen, as fixed-point polygons."""
    kept = np.flatnonzero(exposed(facets)) if facets.outline else []
    if not len(kept):
        return {}
    # A nearly edge-on facet can collapse to a line on the fixed-point grid.
    # Keep its original index out of both subject and occluder lists.
    paths = [_fixed(facets.outline[i]) for i in kept]
    valid = [i for i, path in enumerate(paths) if pyclipper.Area(path)]
    if not valid:
        return {}
    kept = kept[valid]
    paths = [paths[i] for i in valid]
    facets = facets.take(kept)
    for path in paths:
        if not pyclipper.Orientation(path):
            path.reverse()
    boxes = np.array([(*p.min(0), *p.max(0)) for p in facets.outline])
    plane = np.array(facets.plane)
    low, high = np.array(facets.low), np.array(facets.high)
    chain, along = np.array(facets.chain), np.array(facets.along)
    away = np.array(facets.away)
    over = defaultdict(list)
    crossings = 0
    for i, near in _pairs(boxes, gap):
        if not len(near):
            continue
        apart = np.abs(along[near] - along[i]) + np.abs(away[near] - away[i])
        apart = np.where(chain[near] == chain[i], apart, APART)
        # A base always yields to a strand in front of it, even where it is attached.
        free = (apart >= JOINED) | ((away[near] > 0) != (away[i] > 0))
        near, apart = near[free], apart[free]
        crossings += len(near)
        if crossings > 3_000_000:
            raise StructureError(
                "Too many overlapping ribbon facets. Choose cutout or a smaller assembly."
            )
        # Compare depth in the middle of the shared area, within each facet's range.
        x = (
            np.maximum(boxes[near, 0], boxes[i, 0])
            + np.minimum(boxes[near, 2], boxes[i, 2])
        ) / 2
        y = (
            np.maximum(boxes[near, 1], boxes[i, 1])
            + np.minimum(boxes[near, 3], boxes[i, 3])
        ) / 2
        mine = np.clip(plane[i, 0] * x + plane[i, 1] * y + plane[i, 2], low[i], high[i])
        theirs = np.clip(
            plane[near, 0] * x + plane[near, 1] * y + plane[near, 2],
            low[near],
            high[near],
        )
        level = np.clip((apart - JOINED) / (APART - JOINED), 0, 1)
        level = np.ceil(level * _STEPS).astype(int)
        for j, front, step in zip(
            near.tolist(), (theirs > mine).tolist(), level.tolist()
        ):
            if front:
                over[i].append((j, step))
            else:
                over[j].append((int(i), step))
    wide = {}
    result = {}
    for i, path in enumerate(paths):
        if i not in over:
            result[int(kept[i])] = [path]
            continue
        tool = pyclipper.Pyclipper()
        tool.AddPath(path, pyclipper.PT_SUBJECT, True)
        for j, step in over[i]:
            if (j, step) not in wide:
                wide[j, step] = (
                    _widened(paths[j], gap * step / _STEPS) if step else [paths[j]]
                )
            if wide[j, step]:
                tool.AddPaths(wide[j, step], pyclipper.PT_CLIP, True)
        rest = tool.Execute(
            pyclipper.CT_DIFFERENCE, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO
        )
        if rest:
            result[int(kept[i])] = rest
    return result


def _fused(paths):
    tool = pyclipper.Pyclipper()
    tool.AddPaths(paths, pyclipper.PT_SUBJECT, True)
    return tool.Execute(
        pyclipper.CT_UNION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO
    )


def join(paths, least=0.0):
    """Fuse neighbouring facets and drop specks below `least` square units."""
    if not paths:
        return []
    tool = pyclipper.PyclipperOffset(3.0)
    tool.AddPaths(_fused(paths), pyclipper.JT_MITER, pyclipper.ET_CLOSEDPOLYGON)
    grown = tool.Execute(_SEAL)
    if not grown:
        return []
    tool = pyclipper.PyclipperOffset(3.0)
    tool.AddPaths(grown, pyclipper.JT_MITER, pyclipper.ET_CLOSEDPOLYGON)
    found = tool.Execute(-_SEAL)
    return [p for p in found if abs(pyclipper.Area(p)) >= least * UNIT**2]


def curves(paths, tolerance=0.12, sharp=38.0):
    """Closed cubic curves through the corners of polygons, sharp where they are."""
    ops = []
    for path in paths:
        points = np.array(path, float) / UNIT
        points = points[np.linalg.norm(points - np.roll(points, 1, 0), axis=1) > 0.02]
        if len(points) < 3:
            continue
        corner = _corners(points, sharp)
        start = int(np.argmax(corner)) if corner.any() else 0
        points, corner = np.roll(points, -start, 0), np.roll(corner, -start)
        closed = np.r_[points, points[:1]]
        stops = [*np.flatnonzero(corner).tolist(), len(points)]
        if stops[0] != 0:
            stops.insert(0, 0)
        ops.append(("M", tuple(closed[0].tolist())))
        smooth = not corner.any()
        for a, b in pairwise(stops):
            ops += _section(closed[a : b + 1], tolerance, smooth)
        ops.append(("Z",))
    return ops


def _corners(points, sharp, reach=0.9):
    """Vertices where the outline turns sharply within a short way."""
    after = np.roll(points, -1, 0) - points
    size = np.linalg.norm(after, axis=1)
    heading = np.arctan2(after[:, 1], after[:, 0])
    turn = np.angle(np.exp(1j * (heading - np.roll(heading, 1))))
    # A chamfer is one corner cut in two: add up turns that lie close together.
    total = turn.copy()
    short = size < reach
    total += np.where(short, np.roll(turn, -1), 0)
    strong = np.abs(total) > np.deg2rad(sharp)
    single = np.abs(turn) > np.deg2rad(sharp)
    return single | (strong & short & ~np.roll(single, -1))


def _section(points, tolerance, around):
    """Cubic segments through one smooth stretch."""
    if len(points) == 2:
        return [("L", tuple(points[1].tolist()))]
    points = points[_thin(points, tolerance)]
    if len(points) == 2:
        return [("L", tuple(points[1].tolist()))]
    span = np.linalg.norm(np.diff(points, axis=0), axis=1)
    slope = np.empty_like(points)
    # Finite differences weighted by distance keep long straight runs straight.
    chord = np.diff(points, axis=0) / span[:, None]
    weight = span[1:, None] / (span[1:, None] + span[:-1, None])
    slope[1:-1] = weight * chord[:-1] + (1 - weight) * chord[1:]
    if around:
        w = span[0] / (span[0] + span[-1])
        slope[0] = slope[-1] = w * chord[-1] + (1 - w) * chord[0]
    else:
        slope[0] = 2 * chord[0] - slope[1]
        slope[-1] = 2 * chord[-1] - slope[-2]
    slope /= np.maximum(np.linalg.norm(slope, axis=1, keepdims=True), 1e-9)
    out = points[:-1] + slope[:-1] * span[:, None] / 3
    back = points[1:] - slope[1:] * span[:, None] / 3
    return [
        ("C", tuple(p), tuple(q), tuple(r))
        for p, q, r in zip(out.tolist(), back.tolist(), points[1:].tolist())
    ]


def _thin(points, tolerance):
    """Ramer-Douglas-Peucker. Returns the indices to keep."""
    keep = np.zeros(len(points), bool)
    keep[[0, -1]] = True
    if np.allclose(points[0], points[-1]):
        keep[len(points) // 2] = True
    pending = list(zip(np.flatnonzero(keep)[:-1], np.flatnonzero(keep)[1:]))
    while pending:
        a, b = pending.pop()
        if b - a < 2:
            continue
        chord = points[b] - points[a]
        inner = points[a + 1 : b] - points[a]
        t = np.clip(inner @ chord / max(float(chord @ chord), 1e-9), 0, 1)
        away = np.linalg.norm(inner - t[:, None] * chord, axis=1)
        k = int(away.argmax())
        if away[k] > tolerance:
            k += a + 1
            keep[k] = True
            pending += [(a, k), (k, b)]
    return np.flatnonzero(keep)
