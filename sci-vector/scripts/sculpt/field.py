"""Solid shapes as distance fields. Every function takes points and returns a distance.

Negative is inside. Fields may be a little off a true distance; `Part.relax` covers that.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

GOLDEN = np.pi * (3 - np.sqrt(5))


def length(v):
    return np.sqrt(np.einsum("...i,...i->...", v, v))


def smin(a, b, k):
    """Union with a fillet of about `k`."""
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h * h * k / 4


def smax(a, b, k):
    return -smin(-a, -b, k)


def ball(p, c, r):
    return length(p - np.asarray(c, np.float32)) - r


def egg(p, radii, c=(0, 0, 0)):
    q = (p - np.asarray(c, np.float32)) / np.asarray(radii, np.float32)
    k0 = length(q)
    k1 = length(q / np.asarray(radii, np.float32))
    return k0 * (k0 - 1) / np.maximum(k1, 1e-6)


def rod(p, a, b, r):
    """A capsule. `r` may be a pair, for a taper from a to b."""
    a, b = np.asarray(a, np.float32), np.asarray(b, np.float32)
    ab = b - a
    t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
    if np.ndim(r):
        r = r[0] + (r[1] - r[0]) * t
    return length(p - a - t[..., None] * ab) - r


def disc(p, radius, thick):
    """A coin with a round edge, lying in XY."""
    out = np.maximum(np.hypot(p[..., 0], p[..., 1]) - radius, 0)
    return np.hypot(out, p[..., 2]) - thick


def box(p, half, r=0.0):
    q = np.abs(p) - (np.asarray(half, np.float32) - r)
    return length(np.maximum(q, 0)) + np.minimum(q.max(-1), 0) - r


def plane(p, normal, offset=0.0):
    """Positive on the side the normal points to."""
    n = np.asarray(normal, np.float32)
    return p @ (n / np.linalg.norm(n)) - offset


def _wave_terms(size, seed):
    rng = np.random.default_rng(seed)
    terms = []
    for i in range(3):
        k = rng.normal(size=3)
        k *= (0.8 + 0.5 * i) * 2 * np.pi / size / np.linalg.norm(k) / 1.6
        j = np.roll(k, 1) * rng.choice([-1, 1], 3)
        a, b = rng.uniform(0, 6.28, 2)
        terms.append((k.astype(np.float32), j.astype(np.float32), a, b))
    return terms


_seeded_wave_terms = lru_cache(maxsize=64, typed=True)(_wave_terms)


def wave(p, size, seed=0):
    """Smooth noise around zero, about -1 to 1, with features of `size`."""
    # Fixed seeds give the same three waves at every ray step. A Generator
    # or None must still draw fresh coefficients on each call.
    fixed = isinstance(seed, (int, np.integer)) and np.isscalar(size)
    terms = _seeded_wave_terms(size, seed) if fixed else _wave_terms(size, seed)
    total = 0
    for k, j, a, b in terms:
        total = total + np.sin(p @ k + a) * np.cos(p @ j * 0.7 + b)
    return total / 1.7


def lattice(n):
    """Evenly spread unit vectors."""
    i = np.arange(n) + 0.5
    z = 1 - 2 * i / n
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(i * GOLDEN), r * np.sin(i * GOLDEN), z], 1)


def spline(points, step=0.05, soft=1.0):
    """A smooth line through or close to a few points, evenly sampled."""
    p = np.asarray(points, float)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    n = max(8, int(along[-1] / step))
    t = np.linspace(0, along[-1], n)
    q = np.stack([np.interp(t, along, p[:, i]) for i in range(p.shape[1])], 1)
    gap = along[-1] / max(1, len(p) - 1) / (along[-1] / n)
    ends = q[[0, -1]].copy()
    q = gaussian_filter1d(q, max(0.5, 0.36 * gap * soft), axis=0, mode="nearest")
    # Smoothing pulls the ends in. Put them back without a kink.
    w = np.linspace(0, 1, n)[:, None]
    return q + (ends[0] - q[0]) * (1 - w) ** 6 + (ends[1] - q[-1]) * w**6


class Cloud:
    """Many balls as one shape: beads, grains, or tubes along sampled lines.

    Give a list of arrays to draw several lines. Points closer together than their radius
    form a smooth tube. Others stay separate balls.
    """

    def __init__(self, points, radius, reach=1.5):
        lines = [
            np.asarray(q, float).reshape(-1, 3)
            for q in (points if isinstance(points, list) else [points])
        ]
        self.points = np.vstack(lines)
        if isinstance(
            radius, (list, tuple)
        ):  # One radius, or one per point, for every line.
            radius = np.concatenate(
                [np.broadcast_to(r, len(q)) for q, r in zip(lines, radius)]
            )
        self.radius = np.broadcast_to(np.asarray(radius, np.float32), len(self.points))
        self.along = np.zeros_like(
            self.points, np.float32
        )  # Tangent times half the gap.
        self.taper = np.zeros(len(self.points), np.float32)
        i = 0
        for q in lines:
            n, r = len(q), self.radius[i : i + len(q)]
            if n > 2 and length(np.diff(q, axis=0)).max() < r.min():
                self.along[i : i + n] = np.gradient(q, axis=0) / 2
                self.along[[i, i + n - 1]] = 0
                self.taper[i : i + n] = np.gradient(r) / 2
            i += n
        self.tree = cKDTree(self.points)
        self.reach = reach

    def __call__(self, p):
        d, i = self.tree.query(p, distance_upper_bound=self.reach)
        out = np.full(len(p), self.reach - self.radius.max(), np.float32)
        hit = i < len(self.points)
        i = i[hit]
        v = (p[hit] - self.points[i]).astype(np.float32)
        half = self.along[i]
        # Slide along the line between two samples, so that no beads show.
        t = np.clip(
            np.einsum("ij,ij->i", v, half)
            / np.maximum(np.einsum("ij,ij->i", half, half), 1e-12),
            -1,
            1,
        )
        out[hit] = length(v - t[:, None] * half) - self.radius[i] - t * self.taper[i]
        return out

    @property
    def box(self):
        r = float(self.radius.max()) + 0.02
        return self.points.min(0) - r, self.points.max(0) + r


def merge(*fields, k=0.0):
    """Several fields as one, and which of them each point belongs to."""
    d = np.stack(fields)
    near = d.argmin(0)
    out = d[0]
    for e in d[1:]:
        out = smin(out, e, k) if k else np.minimum(out, e)
    return out, near


def bore(line, radius, depth=0.5, wall=0.34):
    """Cut the start of a tube square and hollow it. Returns (carve, ink picker).

    Combine: `np.maximum(tube(p), carve(p))`. Ink 1 is the lumen, ink 2 the cut wall.
    """
    end = np.asarray(line[0], np.float32)
    axis = np.asarray(line[0] - line[min(12, len(line) - 1)], np.float32)
    axis /= np.linalg.norm(axis)
    free = (1 - wall) * radius

    def where(p):
        u = (p - end) @ axis
        return u, length(p - end - u[:, None] * axis)

    def carve(p):
        u, off = where(p)
        return np.maximum(
            u, np.where(off < 2 * radius, -np.maximum(off - free, -u - depth), -9)
        )

    def pick(p):
        u, off = where(p)
        close = off < 2 * radius
        return np.where(
            close & (off < free + 0.02 * radius) & (u > -depth - 0.03),
            1,
            np.where(close & (u > -0.015), 2, 0),
        ).astype(np.uint8)

    return carve, pick


def tube(points, radius, step=None):
    """A smooth round tube through a few points. `radius` may vary along it."""
    r = np.asarray(radius, float)
    q = spline(points, step or float(r.min()) / 4)
    if r.ndim:
        r = np.interp(np.linspace(0, 1, len(q)), np.linspace(0, 1, len(r)), r)
        r = gaussian_filter1d(r, len(q) / 14, mode="nearest")
    return Cloud(q, r)
