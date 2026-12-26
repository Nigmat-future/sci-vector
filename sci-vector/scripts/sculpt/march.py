"""Find the nearest surface of each part, then light all of them together."""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

EMPTY = -1e6
POOL = ThreadPoolExecutor(max(2, (os.cpu_count() or 4) - 6))
SUN = np.array([-0.52, 0.62, 0.59]) / np.linalg.norm([-0.52, 0.62, 0.59])


def stops(ink):
    """A list of colours from dark to light means the same as one string of them."""
    if isinstance(ink, (list, tuple)) and all(isinstance(c, str) for c in ink):
        ink = " ".join(ink)
    return ink.replace("#", "").replace(",", " ") if isinstance(ink, str) else ink


@dataclass
class Part:
    """One object: a distance field in its own frame, placed in the scene."""

    id: str
    label: str
    ink: object
    f: Callable
    box: tuple
    at: tuple = (0, 0, 0)
    turn: tuple = (0, 0, 0)
    size: float = 1.0
    carve: Callable | None = None  # World points; positive where the solid is removed.
    tint: Callable | None = None  # (local points, on the cut) to an ink number.
    inks: tuple = ()  # Further (name, ink) pairs for `tint`, from number 1.
    cut_ink: object = None  # Shorthand: one ink for the whole cut face.
    tones: int = 9
    grain: float = 0.05
    detail: float = 6.5  # Page units between two points of a contour.
    least: float = 8.0  # Smallest wash, in square page units.
    soften: float = 0.6
    relax: float = 0.85
    base: tuple = (0.10, 0.58, 0.30)  # Floor, sun, sky.
    lift: tuple = ()  # Extra light for each ink, for the inside of a deep hollow.
    casts: bool = True  # Leave fine lines and beads out of the shadows.
    floats: bool = False  # Say so when a part is meant to touch nothing.
    basis: np.ndarray = field(init=False)

    def __post_init__(self):
        self.basis = Rotation.from_euler("xyz", self.turn, degrees=True).as_matrix()
        self.at = np.asarray(self.at, float)
        self.ink = stops(self.ink)
        self.inks = tuple((name, stops(ink)) for name, ink in self.inks)
        if self.cut_ink is not None and self.tint is None:
            self.tint = lambda p, cut: cut.astype(np.uint8)
            self.inks = (("Section", stops(self.cut_ink)),)
        # Inks without a word about extra light get none.
        self.lift = (*self.lift, *[0] * (1 + len(self.inks) - len(self.lift)))

    def local(self, p):
        return ((p - self.at) @ self.basis / self.size).astype(np.float32)

    def solid(self, p):
        return self.f(self.local(p)) * self.size

    def __call__(self, p):
        d = self.solid(p)
        return d if self.carve is None else np.maximum(d, self.carve(p))

    @property
    def corners(self):
        lo, hi = map(np.asarray, self.box)
        c = np.array(np.meshgrid(*zip(lo, hi))).reshape(3, -1).T
        return self.at + (c * self.size) @ self.basis.T


@dataclass
class Eye:
    """A parallel view. Rows of `basis`: right, up, toward the viewer."""

    basis: np.ndarray
    origin: np.ndarray
    step: float
    w: int
    h: int

    def project(self, p):
        v = (p - self.origin) @ self.basis.T
        return (
            v[..., 0] / self.step + self.w / 2,
            self.h / 2 - v[..., 1] / self.step,
            v[..., 2],
        )

    def around(self, p, pad=2):
        x, y, z = self.project(p)
        return (
            max(0, int(x.min()) - pad),
            max(0, int(y.min()) - pad),
            min(self.w, int(np.ceil(x.max())) + pad),
            min(self.h, int(np.ceil(y.max())) + pad),
            z.min(),
            z.max(),
        )

    def rays(self, x, y):
        a = (x + 0.5 - self.w / 2) * self.step
        b = (self.h / 2 - y - 0.5) * self.step
        return self.origin + a[..., None] * self.basis[0] + b[..., None] * self.basis[1]


def frame(azimuth, elevation):
    a, e = np.radians([azimuth, elevation])
    right = np.array([np.cos(a), np.sin(a), 0])
    near = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
    return np.stack([right, np.cross(near, right), near])


@dataclass
class Sheet:
    """What one part shows in one view, on its own rectangle of pixels."""

    part: Part
    box: tuple
    z: np.ndarray
    n: np.ndarray | None = None
    cut: np.ndarray | None = None
    ink: np.ndarray | None = None
    value: np.ndarray | None = None
    seen: np.ndarray | None = None  # Pixels where this part is the nearest of all.

    @property
    def at(self):
        x, y, r, b = self.box
        return np.s_[y:b, x:r]


def walk(part, eye, x, y, start, far, tol, stop):
    """Depth at which each ray comes within `stop` of the solid, or EMPTY."""
    toward = eye.basis[2].astype(np.float32)
    o = eye.rays(x, y).astype(np.float32)
    t = np.broadcast_to(np.asarray(start, np.float32), len(x))
    found = np.full(len(x), EMPTY, np.float32)
    live = np.flatnonzero(t > EMPTY / 2)
    t = t[live]
    # A ray along a wall needs many short steps. Stopping early leaves a hole in the wall.
    for _ in range(1500):
        if not len(live):
            break
        d = part(o[live] + t[:, None] * toward)
        hit = d < stop
        found[live[hit]] = t[hit]
        t -= np.maximum(d - stop * 0.9, tol) * part.relax
        keep = ~hit & (t > far - 0.01)
        live, t = live[keep], t[keep]
    return found


def march(part, eye, full=True):
    x0, y0, x1, y1, far, near = eye.around(part.corners)
    if x1 <= x0 or y1 <= y0:
        return None
    w, h = x1 - x0, y1 - y0
    tol = eye.step * (0.12 if full else 0.4)
    toward = eye.basis[2]
    # Blocks of pixels first. A block that stays clear of the solid is empty.
    b = 8
    cy, cx = np.mgrid[0 : -(-h // b), 0 : -(-w // b)]
    shape = cx.shape
    cx, cy = cx.ravel(), cy.ravel()
    wide = eye.step * b * 0.78 / part.relax
    size = 6_000
    lots = [np.s_[i : i + size] for i in range(0, len(cx), size)]
    coarse = np.concatenate(
        list(
            POOL.map(
                lambda s: walk(
                    part,
                    eye,
                    cx[s] * b + x0 + b / 2 - 0.5,
                    cy[s] * b + y0 + b / 2 - 0.5,
                    near + wide,
                    far - wide,
                    tol,
                    wide,
                ),
                lots,
            )
        )
    ).reshape(shape)
    start = np.repeat(np.repeat(coarse, b, 0), b, 1)[:h, :w].ravel()
    todo = np.flatnonzero(start > EMPTY / 2)
    z = np.full(w * h, EMPTY, np.float32)

    def run(ids):
        z[ids] = walk(
            part,
            eye,
            (ids % w + x0).astype(float),
            (ids // w + y0).astype(float),
            start[ids],
            far,
            tol,
            tol,
        )

    size = 24_000
    list(POOL.map(run, [todo[i : i + size] for i in range(0, len(todo), size)]))
    start = todo = None  # Release the ray starts before allocating normals.
    sheet = Sheet(part, (x0, y0, x1, y1), z.reshape(h, w))
    if not full:
        return sheet
    hits = np.flatnonzero(z > EMPTY / 2)
    n = np.zeros((w * h, 3), np.float32)
    cut = np.zeros(w * h, bool)
    ink = np.zeros(w * h, np.uint8)

    def finish(ids):
        p = eye.rays((ids % w + x0).astype(float), (ids // w + y0).astype(float))
        p = p + z[ids, None] * toward
        e = max(eye.step * 0.7, 0.004)
        g = 0
        for s in ((1, -1, -1), (-1, -1, 1), (-1, 1, -1), (1, 1, 1)):
            s = np.array(s, float)
            g = g + s * part(p + e * s)[:, None]
        n[ids] = g / np.maximum(1e-9, np.linalg.norm(g, axis=1, keepdims=True))
        if part.carve is not None:
            cut[ids] = part.carve(p) > part.solid(p) - tol
        if part.tint is not None:
            ink[ids] = part.tint(part.local(p), cut[ids])

    list(POOL.map(finish, np.array_split(hits, max(1, len(hits) // size))))
    sheet.n = n.reshape(h, w, 3)
    sheet.cut = cut.reshape(h, w)
    sheet.ink = ink.reshape(h, w)
    return sheet


def blur(a, sigma):
    return cv2.GaussianBlur(a, (0, 0), max(0.3, sigma))


def blur_surface(values, mask, sigma):
    """Smooth a zero-filled surface in its own buffer, ignoring the empty pixels."""
    weights = blur(mask.astype(np.float32), sigma)
    np.maximum(1e-3, weights, out=weights)
    np.divide(blur(values, sigma), weights, out=values)
    values[~mask] = 0


def spiral(n):
    i = np.arange(n) + 0.5
    return np.stack(
        [np.sqrt(i / n) * np.cos(i * 2.39996), np.sqrt(i / n) * np.sin(i * 2.39996)], 1
    )


def bands(height, rows=64):
    """Keep a whole image row together when splitting up temporary arrays."""
    for top in range(0, height, rows):
        yield slice(top, min(top + rows, height))


def surface_batches(mask, seed):
    """Project whole rows, then pack only surface pixels into a short remap row."""
    # Keeping the original row width avoids changing matrix rounding when a
    # strip contains just one hit. Include covered parts so they remain editable.
    rng = np.random.default_rng(seed)
    rows = max(1, 24_000 // mask.shape[1])  # cv2.remap needs both axes below 32767.
    for band in bands(len(mask), rows):
        # Empty pixels still consume their original random angles.
        spin = rng.uniform(0, 2 * np.pi, mask[band].shape).astype(np.float32)
        y, x = np.nonzero(mask[band])
        if len(y):
            at = y[None, :], x[None, :]
            yield band, at, spin[at]


class Lamp:
    """Soft shadows: the further the blocker, the wider the edge."""

    def __init__(self, parts, sun, size=1200, soft=0.16, widest=0.8):
        side = np.cross(sun, [0, 0, 1])
        side /= np.linalg.norm(side)
        basis = np.stack([side, np.cross(sun, side), sun])
        c = np.vstack([p.corners for p in parts if p.casts])
        v = c @ basis.T
        lo, hi = v.min(0), v.max(0)
        self.eye = Eye(
            basis, ((lo + hi) / 2) @ basis, max((hi - lo)[:2]) / (size - 40), size, size
        )
        self.top = np.full((size, size), EMPTY, np.float32)
        self.soft, self.widest = soft, widest
        for part in parts:
            if part.casts:
                s = march(part, self.eye, False)
                if s is not None:
                    np.maximum(self.top[s.at], s.z, out=self.top[s.at])
                    del s

    def look(self, x, y):
        return cv2.remap(
            self.top,
            x.astype(np.float32),
            y.astype(np.float32),
            cv2.INTER_NEAREST,
            borderValue=EMPTY,
        )

    def on(self, p, *, at=Ellipsis, spin=None):
        """Share of the light that is kept from each point of an image of points."""
        step = self.eye.step
        soft, widest, bias = self.soft, self.widest, 0.03 + 2.5 * step
        x, y, z = (a[at].astype(np.float32) for a in self.eye.project(p))
        if spin is None:
            rng = np.random.default_rng(5)
            spin = rng.uniform(0, 2 * np.pi, p.shape[:-1])[at].astype(np.float32)
        c, s = np.cos(spin), np.sin(spin)

        def around(offsets, radius):
            for u, v in offsets.astype(np.float32):
                yield self.look(
                    x + radius * (u * c - v * s), y + radius * (u * s + v * c)
                )

        count = total = 0
        for top in around(spiral(14), widest / step):
            b = top > z + bias
            count = count + b
            total = total + np.where(b, top - z, 0)
        gap = total / np.maximum(count, 1)
        radius = np.clip(gap * soft, 1.2 * step, widest) / step
        kept = 0
        for top in around(spiral(26), radius):
            kept = kept + (top > z + bias)
        return np.where(count > 0, kept / 26, 0).astype(np.float32)


def recess(sheet, depth, eye, reach, count=16, seed=2):
    """Ambient occlusion from the depth buffer of the whole picture."""
    m = sheet.z > EMPTY / 2
    x0, y0 = sheet.box[:2]
    offsets = spiral(count).astype(np.float32)
    total = np.zeros(m.shape, np.float32)
    basis = eye.basis.T.astype(np.float32)
    for band, at, spin in surface_batches(m, seed):
        y, x = at
        xx, yy = x.astype(np.float32) + x0, (y + band.start).astype(np.float32) + y0
        c, s = np.cos(spin), np.sin(spin)
        n = (sheet.n[band] @ basis)[at]
        surface = sheet.z[band][at]
        value = np.zeros(spin.shape, np.float32)
        for uv in offsets:
            u, v = uv * reach
            dx, dy = u * c - v * s, u * s + v * c
            z = cv2.remap(
                depth,
                (xx + dx / eye.step).astype(np.float32),
                (yy - dy / eye.step).astype(np.float32),
                cv2.INTER_NEAREST,
                borderValue=EMPTY,
            )
            dz = np.minimum(z - surface, 3 * reach)
            d2 = dx * dx + dy * dy + dz * dz
            facing = (dx * n[..., 0] + dy * n[..., 1] + dz * n[..., 2]) - 0.02 * reach
            near = np.maximum(0, 1 - d2 / (2.2 * reach) ** 2)
            value += np.maximum(0, facing) / np.sqrt(d2 + 1e-4) * near
        total[band][at] = value * 2 / count
    sigma = max(1.0, 0.10 * reach / eye.step)
    blur_surface(total, m, sigma)
    return total
