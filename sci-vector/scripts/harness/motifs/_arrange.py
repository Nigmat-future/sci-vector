"""Turn a drawing, or gather several copies of it into a loose, even cluster.

One upright, single drawing never passes through here. Everything else is
painted in a scratch layer first, so its real outline decides the final size
and spacing. A syringe then packs along its length and a cell packs as a disc.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable

import numpy as np

from ..scene import Box, Layer

Paint = Callable[[Layer, Box, float, int], None]

_SIDE = 200
_GAP = 0.06
_DIRECTIONS = np.array(
    [(math.cos(i * math.pi / 16), math.sin(i * math.pi / 16)) for i in range(32)]
)


def _turned(marks, angle):
    """Rotate about the middle of the square. Exact bounds include the strokes."""
    a = math.radians(angle)
    co, si = math.cos(a), math.sin(a)
    moved = []
    for m in marks:
        ops = [
            (
                op[0],
                *(
                    ((x - 100) * co - (y - 100) * si, (x - 100) * si + (y - 100) * co)
                    for x, y in op[1:]
                ),
            )
            for op in m.ops
        ]
        moved.append((m, ops))
    return moved


def _reach(moved):
    """How far the drawing extends in each of 32 directions from the middle."""
    reach = np.full(32, -np.inf)
    for m, ops in moved:
        points = np.array([p for op in ops for p in op[1:]])
        half = m.width / 2 if m.stroke else 0
        reach = np.maximum(reach, (points @ _DIRECTIONS.T).max(axis=0) + half)
    return reach


def _settle(count, reach, rng):
    """Let copies drift together until they almost touch. Return centres, scale.

    Two copies collide inside the difference of their convex outlines, whose
    width in any direction is the width of the drawing itself.
    """
    width = np.maximum(0.001, reach + np.roll(reach, 16))
    size = np.array([width[0], width[8]])
    pairs = ~np.eye(count, dtype=bool)

    def distance(points):
        """Pairwise separation. At 1, two full-size copies just touch."""
        delta = points[:, None] - points[None]
        return delta, (np.einsum("ijk,lk->ijl", delta, _DIRECTIONS) / width).max(2)

    trials = []
    for _ in range(6):
        points = np.array([(rng.gauss(0, 1), rng.gauss(0, 1)) for _ in range(count)])
        points *= size * math.sqrt(count) * 0.6
        for i in range(90):
            points *= 1 - 0.08 * (1 - i / 90)
            delta, near = distance(points)
            near = np.where(pairs, np.maximum(near, 0.05), np.inf)
            push = np.clip((1 + _GAP) / near - 1, 0, 1)
            points += 0.42 * (delta * push[..., None]).sum(axis=1)
        points /= distance(points)[1][pairs].min() / (1 + _GAP)
        points -= (points.max(axis=0) + points.min(axis=0)) / 2
        scale = (_SIDE / (np.ptp(points, axis=0) + size)).min()
        trials.append((min(1, scale), points))
    # Several arrangements are about as compact. The seed picks one of them.
    limit = 0.965 * max(s for s, _ in trials)
    scale, points = rng.choice([row for row in trials if row[0] >= limit])
    return 100 + points * scale, scale


def arrange(
    layer: Layer,
    box: Box,
    paint: Paint,
    *,
    angle: float = 0,
    count: int = 1,
    seed: int = 0,
    loose: bool = True,
) -> None:
    """Place turned copies inside the centred square of the box.

    Loose subjects, such as cells and particles, also vary in direction. Those
    that stand on a surface stay upright and vary only slightly in size.
    """
    rng = random.Random(f"{seed}/{count}")
    square = Box(0, 0, _SIDE, _SIDE)

    def copy(index, turn):
        scratch = Layer(layer.id, layer.role, layer.label, square)
        paint(scratch, square, turn, seed + index * 7919)
        return _turned(scratch.marks, turn)

    copies = [copy(0, angle)]
    for i in range(1, count):
        copies.append(copy(i, angle + (rng.uniform(-13, 13) if loose else 0)))
    edges = [_reach(moved) for moved in copies]
    if count == 1:
        reach = edges[0]
        # Shrink only when a turned corner would leave the square.
        width, height = reach[0] + reach[16], reach[8] + reach[24]
        fit = min(1, _SIDE / max(width, height))
        places = [((100, 100), fit)] if fit < 1 else [(None, 1)]
    else:
        # Include the widest projection of every turned copy so that the
        # rotation of a long molecule cannot push it into a neighbour.
        envelope = []
        for reach in edges:
            middle = np.array([reach[0] - reach[16], reach[8] - reach[24]]) / 2
            envelope.append(reach - _DIRECTIONS @ middle)
        spots, size = _settle(count, np.max(envelope, axis=0), rng)
        order = sorted(range(count), key=lambda i: tuple(spots[i][::-1]))
        vary = 0.12 if loose else 0.05
        places = [(tuple(spots[i]), size * (1 - vary * rng.random())) for i in order]

    unit = min(box.w, box.h) / _SIDE
    left, top = box.cx - 100 * unit, box.cy - 100 * unit
    for i, (spot, scale) in enumerate(places):
        moved = copies[i]
        edge = edges[i] * scale
        if spot is None:
            # Keep the original place unless that would push it over the edge.
            x = min(max(100, edge[16]), _SIDE - edge[0])
            y = min(max(100, edge[24]), _SIDE - edge[8])
        else:
            x = spot[0] - (edge[0] - edge[16]) / 2
            y = spot[1] - (edge[8] - edge[24]) / 2
            x = min(max(x, edge[16]), _SIDE - edge[0])
            y = min(max(y, edge[24]), _SIDE - edge[8])
        for m, ops in moved:
            layer.path(
                f"{m.name} [{i + 1}]" if count > 1 else m.name,
                [
                    (
                        op[0],
                        *(
                            (
                                left + (x + u * scale) * unit,
                                top + (y + v * scale) * unit,
                            )
                            for u, v in op[1:]
                        ),
                    )
                    for op in ops
                ],
                m.fill,
                m.stroke,
                m.width * scale * unit,
                m.opacity,
            )
