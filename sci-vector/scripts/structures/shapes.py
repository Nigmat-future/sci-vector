"""Shared shapes for the looks: visible regions, clean polygons and their light.

Paths are lists of closed (n, 2) point arrays in style units. Every function
returns paths without self-overlap, outer rings one way and holes the other, so
the non-zero rule of SVG and PDF and the even-odd rule of PowerPoint agree.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

import cv2
import numpy as np
import pyclipper
from harness.scene import line_ops
from scipy.ndimage import gaussian_filter1d

from .common import occlusion, stack
from .surface import EMPTY, SIDE, blur, normals

UNIT = 1024  # fixed-point steps per style unit
LIGHT = np.array([-0.5, -0.62, 0.6]) / np.linalg.norm([-0.5, -0.62, 0.6])


@dataclass
class Stage:
    """What the viewer sees: one depth buffer and the part that owns each pixel."""

    depths: list[np.ndarray]  # full canvas per part, EMPTY where it is absent
    owner: np.ndarray  # part index per pixel, valid where `seen`
    front: np.ndarray
    seen: np.ndarray

    def mask(self, i) -> np.ndarray:
        """Pixels where part `i` is the nearest one."""
        return self.seen & (self.owner == i)

    def order(self) -> list[int]:
        """Visible parts, farthest first, so the nearest layer ends on top."""
        shown = [i for i in range(len(self.depths)) if self.mask(i).any()]
        return sorted(shown, key=lambda i: float(self.front[self.mask(i)].mean()))

    @cached_property
    def shade(self) -> np.ndarray:
        """Light from the upper left less occlusion, 0 to 1 on every seen pixel."""
        lit = np.zeros((SIDE, SIDE), np.float32)
        for i, depth in enumerate(self.depths):
            mask = self.mask(i)
            if not mask.any():
                continue
            # The blur reaches 18 pixels. Beyond that nothing can change.
            y, x = (np.flatnonzero(mask.any(k)) for k in (1, 0))
            crop = np.s_[max(0, y[0] - 20) : y[-1] + 21, max(0, x[0] - 20) : x[-1] + 21]
            facing = normals(depth[crop], depth[crop] > EMPTY / 2, 4.2) @ LIGHT
            lit[crop][mask[crop]] = facing[mask[crop]]
        dark = occlusion(self.front, self.seen, 13, 48)
        return np.clip(0.12 + 0.85 * lit - 0.5 * dark, 0, 1)


def stage(subject) -> Stage:
    depths, owner, front = stack(subject.parts, subject.scale)
    return Stage(depths, owner, front, front > EMPTY / 2)


def _fixed(path):
    return [(round(float(x) * UNIT), round(float(y) * UNIT)) for x, y in path]


def _solid(paths):
    fixed = (_fixed(p) for p in paths)
    return [q for q in fixed if len(q) > 2 and abs(pyclipper.Area(q)) > 1]


def _loose(paths):
    return [np.array(p, float) / UNIT for p in paths]


def area(paths) -> float:
    """Filled area. Holes count against it."""
    return abs(sum(pyclipper.Area(p) for p in _solid(paths))) / UNIT**2


def _combine(kind, a, b):
    subject, clip = _solid(a), _solid(b)
    if not subject:
        return []
    tool = pyclipper.Pyclipper()
    tool.AddPaths(subject, pyclipper.PT_SUBJECT, True)
    if clip:
        tool.AddPaths(clip, pyclipper.PT_CLIP, True)
    return _loose(tool.Execute(kind, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO))


def both(a, b):
    return _combine(pyclipper.CT_INTERSECTION, a, b)


def without(a, b):
    return _combine(pyclipper.CT_DIFFERENCE, a, b)


def union(paths):
    """Melt overlapping shapes into one. Do this before they share a mark."""
    return _combine(pyclipper.CT_UNION, paths, [])


def offset(paths, amount, *, sharp=False):
    """Grow, or shrink with a negative amount."""
    tool = pyclipper.PyclipperOffset(2, 0.1 * UNIT)
    join = pyclipper.JT_MITER if sharp else pyclipper.JT_ROUND
    solid = _solid(paths)
    if not solid:
        return []
    tool.AddPaths(solid, join, pyclipper.ET_CLOSEDPOLYGON)
    return _loose(tool.Execute(amount * UNIT))


def resample(points, step, *, closed=True, least=6):
    """Even spacing along a line."""
    line = np.vstack([points, points[:1]]) if closed else np.asarray(points, float)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    count = max(least, round(along[-1] / step))
    at = np.linspace(0, along[-1], count, endpoint=not closed)
    return np.stack([np.interp(at, along, line[:, k]) for k in (0, 1)], 1)


def rings(mask, *, sigma=2.0, least=30.0, step=4.0):
    """Smooth outlines of a pixel mask, holes included."""
    large = cv2.resize(
        blur(mask, sigma), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC
    )
    large = np.pad(large, 4)
    found, _ = cv2.findContours(
        (large > 0.5).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE
    )
    paths = []
    for contour in found:
        if cv2.contourArea(contour) < least * 4:
            continue
        line = resample((contour[:, 0, :] - 4 + 0.5) / 2, 1.0)
        line = gaussian_filter1d(line, 1.6, axis=0, mode="wrap")
        paths.append(_fixed(resample(line, step)))
    return _loose(pyclipper.SimplifyPolygons(paths, pyclipper.PFT_EVENODD))


def regions(view: Stage, *, sigma=2.0, gap=0.0, least=60.0, step=4.0):
    """Visible outline of every part, pulled in by half the gap between parts."""
    found = []
    for i in range(len(view.depths)):
        mask = view.mask(i)
        paths = rings(mask, sigma=sigma, least=least, step=step) if mask.any() else []
        found.append(offset(paths, -gap / 2) if gap else paths)
    return found


def curves(paths, smooth=1.0):
    """Closed drawing commands. `smooth` 0 keeps corners, 1 gives round curves."""
    ops = []
    for path in paths:
        if len(path) > 2:
            ops += line_ops([tuple(map(float, p)) for p in path], True, smooth)
    return ops


def shift(paths, dx, dy):
    return [np.asarray(p) + (dx, dy) for p in paths]


def disc(centre, radius, count=16):
    turn = np.linspace(0, 2 * np.pi, count, endpoint=False)
    return np.asarray(centre) + radius * np.stack([np.cos(turn), np.sin(turn)], 1)


def capsule(a, b, radius, count=9):
    """A straight stroke with round ends as one polygon."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    heading = np.arctan2(*(b - a)[::-1])
    half = np.linspace(-np.pi / 2, np.pi / 2, count) + heading
    cap = radius * np.stack([np.cos(half), np.sin(half)], 1)
    return np.vstack([b + cap, a - cap])


def band(points, width):
    """An open line with constant or changing width as one polygon."""
    points = np.asarray(points, float)
    width = np.broadcast_to(width, len(points))[:, None] / 2
    along = np.gradient(points, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True) + 1e-9
    across = np.stack([-along[:, 1], along[:, 0]], 1)
    return np.vstack([points + across * width, (points - across * width)[::-1]])
