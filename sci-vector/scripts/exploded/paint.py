"""Parallel projection, matte light and wash outlines shared by every exploded part."""

from __future__ import annotations

import math
from copy import copy
from dataclasses import dataclass
from functools import cached_property, lru_cache

import cv2
import numpy as np
from harness.scene import mix
from scipy.ndimage import gaussian_filter1d
from structures.shapes import curves, resample

PAPER, SHADE, DARK = "F5EFE0", "5B5560", "27525A"
AXIS = np.array([0.0, 0.0, 1.0])
SUN = np.array([-0.52, 0.62, 0.59])  # Page right, page up, toward the viewer.
SUN /= np.linalg.norm(SUN)
EMPTY = -1e4

INKS = dict(
    slate="2F4A60 45627A 5F7D92 7F9AA9 A3B8BF CBD7D6",
    far="B4C0C1 BEC8C7 C9D0CC D3D8D2 DDE0D7 E7E7DC",
    vermilion="7A2A1B 9C3A24 BD5030 D56D47 E58F6B F2B898",
    skin="557F79 6D958C 87AB9F A2C0B2 BED2C4 D8E1D1 EAEBDC",
    lumen="94643F AF7C52 C89564 DBAE7E E8C79A F1DAB5 F6E8CD",
    tail="B98F4C CFAA66 E2C486 F0DBA9 F8EAC6",
    head="5B857F 86AAA1 B0CABD D5E1D2 F4F4E6",
    ochre="A88748 BC9C5C CFB277 E0C895 EDDBB2 F6EACD",
    clay="98694A AF8160 C69B78 D8B594 E7CDB1 F4E4CF",
    sand="A89E84 BDB499 D0C8AE E0DAC4 ECE8D7 F7F5EA",
    sage="5B7063 748A79 90A591 ACBDA8 C6D2BC DFE5D0",
    mauve="6B4359 845871 A0748A BA94A2 D1B4BA E6D3D1",
    teal="2F5F63 477A7C 669696 8AB1AD AFCAC3 D4E1D8",
    indigo="4A4C72 61648A 7E82A2 9DA2B8 BFC2CC DCDDDC",
)


def ramp(ink, t):
    """A colour from a dark to light ink. A tuple mixes an ink toward a second one."""
    if isinstance(ink, tuple):
        return mix(ramp(ink[0], t), ramp(ink[1], t), ink[2])
    colours = INKS.get(ink, ink).split()
    s = min(max(t, 0), 1) * (len(colours) - 1)
    i = min(int(s), len(colours) - 2)
    return mix(colours[i], colours[i + 1], s - i)


@dataclass(frozen=True)
class Sheet:
    """A page and its parallel view. A part looks the same wherever it is dragged."""

    w: int
    h: int
    cx: float
    scale: float  # Page units for one angstrom, shared by every part.
    elevation: float = 31.0
    azimuth: float = 12.0

    @cached_property
    def right(self):
        a = math.radians(self.azimuth)
        return np.array([math.cos(a), math.sin(a), 0.0])

    @cached_property
    def front(self):
        return np.cross(self.right, AXIS)

    @cached_property
    def rise(self):
        """Page units that one angstrom along the axis covers."""
        return self.scale * math.cos(math.radians(self.elevation))

    @cached_property
    def view(self):
        """Rows are page right, page up and the direction toward the viewer."""
        e = math.radians(self.elevation)
        up = AXIS * math.cos(e) - self.front * math.sin(e)
        return np.stack([self.right, up, self.front * math.cos(e) + AXIS * math.sin(e)])

    @property
    def near(self):
        return self.view[2]

    @cached_property
    def sun(self):
        return SUN @ self.view

    @cached_property
    def lamp(self):
        side = np.cross(self.sun, AXIS)
        side /= np.linalg.norm(side)
        return np.stack([side, np.cross(self.sun, side), self.sun])

    def see(self, world, level):
        """World angstroms to page position and depth, in page units."""
        v = np.asarray(world) @ self.view.T
        page = np.stack(
            [self.cx + self.scale * v[:, 0], level - self.scale * v[:, 1]], 1
        )
        return page, self.scale * v[:, 2]

    def around(self, page, pad):
        lo, hi = page.min(0) - pad, page.max(0) + pad
        return max(0, lo[0]), max(0, lo[1]), min(self.w, hi[0]), min(self.h, hi[1])


def stamp(top, x, y, z, radius, tag=None, seen=None, flat=False):
    """Raise a depth buffer by balls at pixel positions, many at a time."""
    h, w = top.shape
    top = top.reshape(-1)
    x, y, z, radius = (np.asarray(v, np.float32) for v in (x, y, z, radius))
    left, up = np.trunc(x - radius).astype(np.int32), np.trunc(y - radius).astype(int)
    for size in np.unique(np.ceil(2 * radius)).astype(int):
        part = np.flatnonzero(np.ceil(2 * radius) == size)
        for lot in np.array_split(part, max(1, len(part) // 200_000)):
            for i in range(size + 2):
                for j in range(size + 2):
                    px, py = left[lot] + i, up[lot] + j
                    t = radius[lot] ** 2 - (px - x[lot]) ** 2 - (py - y[lot]) ** 2
                    ok = (t > 0) & (px >= 0) & (py >= 0) & (px < w) & (py < h)
                    if not ok.any():
                        continue
                    at = py[ok] * w + px[ok]
                    height = z[lot][ok] + (0 if flat else np.sqrt(t[ok]))
                    height = height.astype(np.float32)
                    before = top[at]
                    np.maximum.at(top, at, height)
                    if seen is not None:
                        won = (top[at] == height) & (height > before)
                        seen.reshape(-1)[at[won]] = (
                            tag if np.isscalar(tag) else tag[lot][ok][won]
                        )


class Plate:
    """A depth buffer for one part. Nothing outside the part can cut into it."""

    def __init__(self, k, bounds):
        self.k = k
        x, y, r, b = bounds
        self.u, self.v = math.floor((x - 6) * k), math.floor((y - 6) * k)
        self.w = max(1, math.ceil((r + 6) * k) - self.u)
        self.h = max(1, math.ceil((b + 6) * k) - self.v)
        self.z = np.full((self.h, self.w), EMPTY, np.float32)
        self.id = np.zeros((self.h, self.w), np.uint8)

    def splat(self, page, depth, radius, tag=1):
        k = self.k
        x, y = (page * k - (self.u, self.v)).T
        radius = np.broadcast_to(np.asarray(radius) * k, len(page))
        stamp(self.z, x, y, depth * k, radius, tag, self.id)

    def blank(self):
        """An empty buffer on the same pixels."""
        other = copy(self)
        other.z = np.full_like(self.z, EMPTY)
        other.id = np.zeros_like(self.id)
        return other

    @property
    def mask(self):
        return self.id > 0

    def grid(self):
        """Page coordinates of the pixel centres."""
        x = (np.arange(self.w, dtype=np.float32) + self.u + 0.5) / self.k
        y = (np.arange(self.h, dtype=np.float32) + self.v + 0.5) / self.k
        return x[None, :], y[:, None]

    def grain(self, seed):
        y = (np.arange(self.h) + self.v) / self.k * 0.5 + seed * 137
        x = (np.arange(self.w) + self.u) / self.k * 0.5 + seed * 71
        field = pigment()
        n = len(field)
        # Bilinear lookup keeps the wash edges the same at every working size.
        xx, yy = np.meshgrid(
            (x % (n - 2)).astype(np.float32), (y % (n - 2)).astype(np.float32)
        )
        return cv2.remap(field, xx, yy, cv2.INTER_LINEAR)


def smooth(field, sigma):
    return cv2.GaussianBlur(field, (0, 0), max(0.35, sigma))


@lru_cache(maxsize=1)
def pigment():
    grain = np.random.default_rng(3424).normal(0, 1, (900, 900)).astype(np.float32)
    return 0.9 * 1.5 * smooth(grain, 1.5) + 0.75 * 5 * smooth(grain, 5)


def relief(plate, soften, reach):
    """Matte light on a depth buffer: facing, open sky and soft recesses."""
    m, k = plate.mask, plate.k
    f = m.astype(np.float32)

    def average(r):
        return smooth(plate.z * f, r * k) / np.maximum(1e-4, smooth(f, r * k))

    depth = np.where(m, average(soften), 0) / k
    gy, gx = np.gradient(depth, 1 / k)
    length = np.sqrt(1 + gx * gx + gy * gy)
    lit = (-gx * SUN[0] + gy * SUN[1] + SUN[2]) / length
    sky = (0.75 * gy + 0.66) / length
    hollow = np.clip((average(reach) / k - depth) / reach, -0.4, 1.2)
    return lit, sky, hollow


def outline(plate, mask, sigma=0.7, least=10.0, step=6.5):
    """Smooth closed curves around a mask, in page units.

    Points crowd where a curve turns and thin out along its straight runs.
    """
    k = plate.k
    field = np.pad(smooth(mask.astype(np.float32), sigma * k), 3)
    found, _ = cv2.findContours(
        (field > 0.5).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE
    )
    loops = []
    for c in found:
        if cv2.contourArea(c) < least * k * k:
            continue
        line = (c[:, 0, :].astype(float) - 3 + 0.5 + (plate.u, plate.v)) / k
        line = gaussian_filter1d(resample(line, 0.6), 1.5, axis=0, mode="wrap")
        heading = np.unwrap(np.arctan2(*np.gradient(line, axis=0).T[::-1]))
        bend = np.abs(np.gradient(gaussian_filter1d(heading, 3))) / 0.6
        weight = gaussian_filter1d(1 + 6 * np.minimum(bend, 0.3), 4, mode="wrap")
        along = np.r_[0, np.cumsum(weight) * 0.6]
        count = max(8, round(along[-1] / step))
        at = np.linspace(0, along[-1], count, endpoint=False)
        ring = np.vstack([line, line[:1]])
        loops.append(np.stack([np.interp(at, along, ring[:, i]) for i in (0, 1)], 1))
    return curves(loops)


def washes(
    plate, name, value, mask, ink, count, sigma=0.7, least=10.0, base=None, step=6.5
):
    """One opaque ground, then lighter tones laid inside it.

    `mask` can be a function of the tone, for a shape that continues in another one.
    """
    marks, within = [], mask if callable(mask) else lambda i: mask
    for i in range(count):
        # The ground covers the whole shape, however dark it gets.
        area = within(i) if i or base is None else base
        if i:
            area = area & (value >= i / count)
        ops = outline(plate, area, sigma, least if i else 2, step)
        if ops:
            marks.append((f"{name} · tone {i + 1}", ops, ramp(ink, i / (count - 1)), 1))
    return marks


class Shadow:
    """Depth of a part seen from the light. World coordinates, in angstroms."""

    def __init__(self, sheet, world, radius, step=1.5):
        self.lamp = sheet.lamp
        p = np.asarray(world) @ self.lamp.T
        self.step, self.lo = step, p[:, :2].min(0) - 40
        size = np.ceil((p[:, :2].max(0) + 40 - self.lo) / step).astype(int)
        self.top = np.full((size[1], size[0]), -1e5, np.float32)
        x, y = ((p[:, :2] - self.lo) / step).T
        radius = np.broadcast_to(np.asarray(radius) / step, len(p))
        stamp(self.top, x, y, p[:, 2], radius, flat=True)

    def on(self, world, soft=3.0, bias=6.0):
        """How much of the light this part keeps from each point, 0 to 1."""
        p = np.asarray(world, np.float32) @ self.lamp.T.astype(np.float32)
        u = ((p[..., 0] - self.lo[0]) / self.step).astype(np.float32)
        v = ((p[..., 1] - self.lo[1]) / self.step).astype(np.float32)
        covered = smooth((self.top > -9e4).astype(np.float32), soft / self.step)
        z = cv2.remap(
            cv2.dilate(self.top, np.ones((5, 5))),
            u,
            v,
            cv2.INTER_NEAREST,
            borderValue=-1e5,
        )
        c = cv2.remap(covered, u, v, cv2.INTER_LINEAR)
        return np.where(z > p[..., 2] + bias, c, 0)
