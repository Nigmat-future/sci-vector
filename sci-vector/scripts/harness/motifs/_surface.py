"""Turn pigment pools and lighting into native contours, with no image assets.

Only large, deliberately selected surfaces use this pass. A temporary distance
field follows the actual silhouette, including concavities and rotated objects.
The exported artwork consists entirely of ordinary editable path commands.
"""

from __future__ import annotations

import math

import cv2
import numpy as np

from ..sculpt import bands
from ._brush import WHITE, shade

_SIZE = 320
_SCALE = _SIZE / 200


def _mask(ops):
    contours = []
    points = []
    for cmd, *pts in ops:
        if cmd == "M":
            points = pts
        elif cmd == "L":
            points.extend(pts)
        elif cmd == "C":
            a = points[-1]
            b, c, d = pts
            for i in range(1, 13):
                t = i / 12
                s = 1 - t
                points.append(
                    tuple(
                        s**3 * p + 3 * s * s * t * q + 3 * s * t * t * r + t**3 * v
                        for p, q, r, v in zip(a, b, c, d)
                    )
                )
        elif cmd == "Z":
            contours.append(np.rint(np.array(points) * _SCALE).astype(np.int32))
    stencil = np.zeros((_SIZE, _SIZE), np.uint8)
    cv2.fillPoly(stencil, contours, 1)
    return cv2.distanceTransform(stencil, cv2.DIST_L2, 5) / _SCALE


def model(p, ops, color, name):
    distance = _mask(ops)
    depth = float(distance.max())
    if depth < 2:
        return

    def add(region, pigment, alpha, label):
        paths = bands((distance > 0.85) & region, _SIZE)
        if paths:
            p.a.draw(paths, pigment, opacity=alpha, name=f"{name} · {label}")

    if p.style == "relief":
        # A rounded bevel, lit from the upper left. Use four nested tonal
        # contours to describe curvature without repeating the source outline.
        bevel = min(depth, 24)
        z = np.minimum(1, distance / bevel)
        z = np.sqrt(z * (2 - z))
        y, x = np.gradient(cv2.GaussianBlur(z, (0, 0), max(1, bevel / 6)))
        a = math.radians(p.turn)
        u = 0.58 * math.cos(a) + 0.81 * math.sin(a)
        v = 0.81 * math.cos(a) - 0.58 * math.sin(a)
        light = (u * x + v * y) * _SCALE * bevel
        add(light < -0.16, shade(color, 0.78), 0.27, "half shade")
        add(light < -0.65, shade(color, 0.82), 0.27, "core shade")
        add(light > 0.17, WHITE, 0.23, "diffuse light")
        add(light > 0.73, WHITE, 0.43, "rim light")
        return

    # Superimpose broad wet areas and smaller blooms. The seed only affects
    # pigment placement. Edges and structural features never move.
    rng = np.random.default_rng(p.rng.getrandbits(64))

    def noise(n):
        grid = rng.standard_normal((n, n), dtype=np.float32)
        return cv2.resize(grid, (_SIZE, _SIZE), interpolation=cv2.INTER_CUBIC)

    wet = noise(9) + 0.44 * noise(26)
    if p.detail >= 2:
        wet += 0.19 * noise(64)
    edge = 1 - np.minimum(1, distance / min(0.7 * depth, 11))
    add(wet < -0.34, WHITE, 0.41, "paper")
    add(wet + edge > 0.35, shade(color, 0.23), 0.25, "wash")
    add(wet + edge * 2 > 1.31, shade(color, 0.55), 0.20, "pigment pool")
    if p.detail == 3:
        add(wet + noise(84) > 2.14, shade(color, 0.71), 0.17, "granulation")
