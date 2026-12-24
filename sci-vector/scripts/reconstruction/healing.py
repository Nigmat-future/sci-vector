"""Estimate the paint that a thin stroke hides, from the paint on either side."""

from __future__ import annotations

import itertools

import numpy as np

MARGIN = 1.25  # antialiasing on either side of the measured width


def footprint(shape, stroke):
    """Every pixel the stroke may have tinted, including its soft edge."""
    mask = np.zeros(shape, bool)
    reach = stroke.width / 2 + stroke.casing + MARGIN
    for path in stroke.paths:
        for a, b in itertools.pairwise(path):
            a, b = np.array(a), np.array(b)
            x, y = np.floor(np.minimum(a, b) - reach - 1).astype(int).clip(0)
            r, c = np.ceil(np.maximum(a, b) + reach + 1).astype(int)
            v, u = np.mgrid[y : min(c, shape[0]), x : min(r, shape[1])]
            step = b - a
            t = ((u + 0.5 - a[0]) * step[0] + (v + 0.5 - a[1]) * step[1]) / (
                step @ step
            )
            t = t.clip(0, 1)
            gap = np.hypot(u + 0.5 - a[0] - t * step[0], v + 0.5 - a[1] - t * step[1])
            mask[v[gap <= reach], u[gap <= reach]] = True
    for x, y, radius in stroke.rings:
        v, u = np.ogrid[: shape[0], : shape[1]]
        mask |= abs(np.hypot(u + 0.5 - x, v + 0.5 - y) - radius) <= reach
    for x, y, radius in stroke.dots:
        v, u = np.ogrid[: shape[0], : shape[1]]
        mask |= np.hypot(u + 0.5 - x, v + 0.5 - y) <= radius + MARGIN
    return mask


def heal(pixels, mask, reach=14):
    """Join the paint on either side of a narrow gap, along the direction that agrees best."""
    result = pixels.copy()
    v, u = np.nonzero(mask)
    if not len(v):
        return result
    h, w = mask.shape
    best = np.full(len(v), np.inf, np.float32)
    value = np.zeros((len(v), pixels.shape[2]), np.float32)
    source = pixels.astype(np.float32)
    for angle in np.arange(0, 180, 11.25):
        dx, dy = np.cos(np.radians(angle)), np.sin(np.radians(angle))
        ends = []
        for sign in (1, -1):
            gap = np.full(len(v), np.inf, np.float32)
            tone = np.zeros_like(value)
            todo = np.ones(len(v), bool)
            for step in range(1, reach + 1):
                k = np.flatnonzero(todo)
                if not len(k):
                    break
                a = np.rint(u[k] + sign * step * dx).astype(int)
                b = np.rint(v[k] + sign * step * dy).astype(int)
                ok = (a >= 0) & (b >= 0) & (a < w) & (b < h)
                ok[ok] = ~mask[b[ok], a[ok]]
                gap[k[ok]] = step
                tone[k[ok]] = source[b[ok], a[ok]]
                todo[k[ok]] = False
            ends.append((gap, tone))
        (d, first), (e, second) = ends
        both = np.isfinite(d) & np.isfinite(e)
        cost = np.where(
            both, np.abs(first - second).max(1) + 2.0 * (d + e), np.inf
        ).astype(np.float32)
        one = np.minimum(d, e)
        cost = np.where(both, cost, 600 + one)
        better = cost < best
        share = np.where(both, e / np.where(both, d + e, 1), d < e)[:, None]
        blend = first * share + second * (1 - share)
        # Never average paint with transparency or two unrelated colours.
        hard = np.where((d <= e)[:, None], first, second)
        blend = np.where(np.abs(first - second).max(1)[:, None] > 40, hard, blend)
        value[better] = blend[better]
        best[better] = cost[better]
    known = np.isfinite(best)
    result[v[known], u[known]] = np.rint(value[known]).clip(0, 255)
    return result
