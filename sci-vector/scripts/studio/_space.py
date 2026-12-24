"""Read inside, on, above and beside from the drawn shapes, never from names alone."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from functools import cached_property

import cv2
import numpy as np
from harness.graph import ObjectLayer, Paint
from harness.scene import Box, union

from .state import EditError, Sheet

_SIDE = 640
_STEPS = [
    ((1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t**2, t**3)
    for t in (i / 8 for i in range(1, 9))
]


class Unsure(EditError):
    """The drawing does not settle this relation. Ask instead of rounding it."""


def outline(obj: ObjectLayer) -> Box:
    """The drawn object without the caption that belongs to it."""
    art = [m.box.box() for m in obj.marks if not m.text]
    boxes = art or [m.box.box() for m in obj.marks]
    return union(boxes) if boxes else obj.frame.box()


def _contours(mark: Paint, k: float) -> list[np.ndarray]:
    lines: list[list[tuple[float, float]]] = []
    for op in mark.ops:
        if op[0] == "M":
            lines.append([op[1]])
        elif op[0] == "L":
            lines[-1].append(op[1])
        elif op[0] == "C":
            (x, y), (p, q), (u, v), (r, s) = lines[-1][-1], *op[1:]
            lines[-1].extend(
                (a * x + b * p + c * u + d * r, a * y + b * q + c * v + d * s)
                for a, b, c, d in _STEPS
            )
    return [np.rint(np.array(p) * k).astype(np.int32) for p in lines]


class Space:
    """Small filled silhouettes of the layers a command refers to."""

    def __init__(self, sheet: Sheet):
        self.sheet = sheet
        self.objects = sheet.objects
        w, h = sheet.graph.w, sheet.graph.h
        self.k = _SIDE / max(w, h)
        self.shape = max(1, round(h * self.k)), max(1, round(w * self.k))
        self._ink: dict[str, np.ndarray] = {}
        self._area: dict[tuple[str, ...], np.ndarray] = {}

    def ink(self, key: str) -> np.ndarray:
        """What the layer covers, with its caption only when nothing else is drawn."""
        if key not in self._ink:
            if len(self._ink) >= 48:
                self._ink.pop(next(iter(self._ink)))
            canvas = np.zeros(self.shape, np.uint8)
            obj = self.objects[key]
            art = [m for m in obj.marks if not m.text] or list(obj.marks)
            for mark in art:
                if mark.opacity <= 0.02:
                    continue
                if mark.text:
                    b = mark.box
                    p = (round(b.x * self.k), round(b.y * self.k))
                    q = (round((b.x + b.w) * self.k), round((b.y + b.h) * self.k))
                    cv2.rectangle(canvas, p, q, 1, -1)
                    continue
                lines = _contours(mark, self.k)
                if mark.fill:
                    one = np.zeros(self.shape, np.uint8)
                    cv2.fillPoly(one, lines, 1)
                    canvas |= one
                width = (
                    max(1, min(2 * _SIDE, round(mark.width * self.k)))
                    if mark.stroke
                    else 1
                )
                cv2.polylines(canvas, lines, mark.ops[-1][0] == "Z", 1, width)
            self._ink[key] = canvas
        return self._ink[key]

    def area(self, keys: Sequence[str]) -> np.ndarray:
        """The region enclosed by these layers together. A ring encloses its middle."""
        name = tuple(sorted(keys))
        if name not in self._area:
            if len(self._area) >= 48:
                self._area.pop(next(iter(self._area)))
            ink = np.zeros(self.shape, np.uint8)
            for key in name:
                ink |= self.ink(key)
            edges, _ = cv2.findContours(ink, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            filled = np.zeros(self.shape, np.uint8)
            cv2.drawContours(filled, edges, -1, 1, -1)
            self._area[name] = filled
        return self._area[name]

    def size(self, keys: Sequence[str]) -> float:
        return float(np.count_nonzero(self.area(keys)))

    def size_of(self, key: str) -> float:
        return self.size((key,))

    def share(self, subject: Sequence[str], anchor: Sequence[str]) -> float:
        """The part of the subject that lies in the anchor's outline."""
        a, b = self.area(subject), self.area(anchor)
        return float(np.count_nonzero(a & b)) / max(1, np.count_nonzero(a))

    def gap(self, a: Sequence[str], b: Sequence[str]) -> float:
        """Shortest clear distance between two outlines, in figure units."""
        distance = self._distance(tuple(sorted(b)))
        inked = self.area(a) > 0
        return float(distance[inked].min()) / self.k if inked.any() else float("inf")

    def _distance(self, keys: tuple[str, ...]) -> np.ndarray:
        if keys not in self._far:
            if len(self._far) >= 8:
                self._far.pop(next(iter(self._far)))
            self._far[keys] = cv2.distanceTransform(
                1 - self.area(keys), cv2.DIST_L2, cv2.DIST_MASK_PRECISE
            )
        return self._far[keys]

    @cached_property
    def _far(self) -> dict[tuple[str, ...], np.ndarray]:
        return {}

    def touching(self, a: Sequence[str], b: Sequence[str]) -> bool:
        return self.gap(a, b) * self.k <= 1.5

    def band(self, keys: Sequence[str]) -> bool:
        """A membrane drawn as a strip rather than as a closed outline."""
        area = self.area(keys)
        ys, xs = np.nonzero(area)
        if not len(xs):
            return False
        depth = 2 * float(
            cv2.distanceTransform(area, cv2.DIST_L2, cv2.DIST_MASK_PRECISE).max()
        )
        return depth < 0.3 * max(np.ptp(xs) + 1, np.ptp(ys) + 1)

    def clusters(self, keys: Iterable[str]) -> list[tuple[str, ...]]:
        """Join the layers whose drawn shapes meet, keeping their order."""
        groups: list[list[str]] = []
        for key in keys:
            met = [g for g in groups if any(self._meet(key, other) for other in g)]
            joined = [k for g in met for k in g] + [key]
            groups = [g for g in groups if g not in met] + [joined]
        order = {k: i for i, k in enumerate(self.objects)}
        rows = [tuple(sorted(g, key=order.__getitem__)) for g in groups]
        return sorted(rows, key=lambda g: order[g[0]])

    def _meet(self, a: str, b: str) -> bool:
        p, q = outline(self.objects[a]), outline(self.objects[b])
        near = 3 / self.k
        return p.grow(near).overlap(q.grow(near)) > 0 and self.touching((a,), (b,))

    def box(self, keys: Sequence[str]) -> Box:
        return union(outline(self.objects[k]) for k in keys)

    # Each relation answers yes, no, or raises Unsure near the dividing line.

    def inside(self, a: Sequence[str], b: Sequence[str]) -> bool:
        if self.size(a) >= 0.9 * self.size(b):
            return False
        return self._clear(self.share(a, b), 0.76, 0.92)

    def outside(self, a: Sequence[str], b: Sequence[str]) -> bool:
        return self._clear(1 - self.share(a, b), 0.8, 0.94)

    def on(self, a: Sequence[str], b: Sequence[str]) -> bool:
        """Crossing or resting on an outline. Contents deep inside do not count."""
        if not self.touching(a, b):
            return False
        return self.band(b) or self.share(a, b) < 0.92

    def beyond(self, a: Sequence[str], b: Sequence[str], side: str) -> bool:
        """Clear of the anchor on one side and level with it, not merely higher up."""
        p, q = self.box(a), self.box(b)
        if side in {"left", "right"}:
            p, q = (Box(o.y, o.x, o.h, o.w) for o in (p, q))
        level = min(p.right, q.right) - max(p.x, q.x)
        if level < 0.5 * min(p.w, q.w):
            return False
        slack = 0.2 * min(p.h, q.h)
        if side in {"above", "left"}:
            return p.bottom <= q.y + slack
        return p.y >= q.bottom - slack

    @staticmethod
    def _clear(value: float, low: float, high: float) -> bool:
        if low < value < high:
            raise Unsure("The outlines overlap too much to tell.")
        return value >= high
