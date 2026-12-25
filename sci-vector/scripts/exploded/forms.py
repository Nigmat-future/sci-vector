"""What a layer can hold. Each form paints itself from its own depth buffer."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import cached_property

import cv2
import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter1d
from scipy.spatial import cKDTree
from structures.shapes import resample

from .paint import (
    AXIS,
    DARK,
    EMPTY,
    SHADE,
    Plate,
    Shadow,
    outline,
    ramp,
    relief,
    washes,
)
from .paint import smooth as blur

HEAD = 5.0  # Radius of a lipid head, in angstroms.
THICK = 42.0
AIR = "D9DFD8"


@dataclass
class Piece:
    """A few chains in one ink. Positions belong to the assembled structure."""

    name: str
    xyz: np.ndarray
    ink: object = "slate"
    radius: float = 3.6


@dataclass
class Form:
    key: str
    label: str

    def nodes(self):
        """Pieces of the drawing order: (part of the form, sample points, radius)."""
        return [("", *self.cloud())]


@dataclass
class Lump(Form):
    """Proteins from their atoms, as one soft shape for each piece."""

    pieces: list[Piece] = field(default_factory=list)
    soften: float = 4.0  # Angstroms.
    seed: int = 1
    haze: float = 0.0
    tones: int = 6
    split: bool = False  # Paint the far and near walls of a shell as two groups.
    on: str = ""  # Key of the membrane that catches the shadow of this form.
    accent: bool = False
    base: tuple = (0.16, 0.54, 0.18, 0.36, 0.04)  # Floor, sun, sky, recess, grain.

    def cloud(self):
        xyz = np.vstack([p.xyz for p in self.pieces])
        size = np.concatenate([np.full(len(p.xyz), p.radius) for p in self.pieces])
        return xyz, size

    def nodes(self):
        xyz, size = self.cloud()
        if not self.split:
            return [("", xyz, size)]
        return [("far", xyz, size), ("near", xyz, size)]

    def side(self, sheet, xyz):
        """Which wall of a shell a point lies on. The near wall shows its outside."""
        return xyz @ sheet.near

    def draw(self, sheet, level, k, part="", over=(), shades=(), **_):
        s = sheet.scale
        page, z = sheet.see(self.cloud()[0], level)
        size = self.cloud()[1]
        tags = np.concatenate(
            [np.full(len(p.xyz), i + 1) for i, p in enumerate(self.pieces)]
        )
        plate = Plate(k, sheet.around(page, 9))
        if part == "far":
            keep = self.side(sheet, self.cloud()[0]) < 12 / max(s, 0.3)
            page, z, size, tags = page[keep], z[keep], size[keep], tags[keep]
        plate.splat(page, z, size * s, tags.astype(np.uint8))
        lit, sky, hollow = relief(plate, self.soften * s, max(4.0, 10 * s))
        floor, sun, up, dark, grain = self.base
        value = floor + sun * lit + up * sky - dark * hollow
        value += grain * plate.grain(self.seed)
        ids = plate.id.copy()
        if part == "near":
            keep = self.side(sheet, self.cloud()[0]) >= 0
            near = plate.blank()
            near.splat(page[keep], z[keep], size[keep] * s)
            ids[near.z < plate.z - 0.5] = 0
        bite = np.zeros(ids.shape, bool)
        for xyz, r in over:
            other = plate.blank()
            p, q = sheet.see(xyz, level)
            other.splat(p, q, r * s)
            bite |= other.z > plate.z + 1.5 * s * k
        if over:
            # Keep a narrow overlap, or the paper shines through the joint.
            size = 2 * round(1.1 * k) + 1
            ids[cv2.erode(bite.astype(np.uint8), np.ones((size, size))) > 0] = 0
        plate.id = ids
        marks = list(shades)
        tones = self.tones + 2 * (s > 1.8)  # Broad forms carry more steps.
        ground = outline(plate, plate.mask, 0.6, 4)
        if not ground:
            return []
        inks = [(p.ink, "far", self.haze) if self.haze else p.ink for p in self.pieces]
        # A ground under every chain closes the seams between them.
        marks.append(("Ground", ground, ramp(inks[0], 0), 1))
        for i, p in enumerate(self.pieces):
            mask = plate.id == i + 1
            if mask.any():
                marks += washes(plate, p.name, value, mask, inks[i], tones, 0.6, 5)
        return [(self.key, "node", self.label, marks)]


def trace(x, spacing=2.5, sigma=20):
    """A smooth line through a chain, evenly spaced in space."""
    core = gaussian_filter1d(x, sigma, axis=0, mode="nearest")
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(core, axis=0), axis=1))]
    at = np.linspace(0, along[-1], max(2, int(along[-1] / spacing)))
    return np.stack([np.interp(at, along, core[:, i]) for i in range(3)], 1)


@dataclass
class Tubes(Form):
    """Long helical chains as even tubes. A globular head keeps its own shape."""

    legs: list = field(default_factory=list)
    head: int = 0  # Residues of the globular head.
    joint: int = 0  # Residue where the pale inner stretch begins.
    ink: object = "slate"
    haze: float = 0.0
    inner: float = 0.0
    air: str = AIR
    seed: int = 1
    accent: bool = False

    def cloud(self):
        lines = [trace(x, 5) for x in self.legs]
        return np.vstack(lines), np.full(sum(map(len, lines)), 10.0)

    def draw(self, sheet, level, k, **_):
        s = sheet.scale
        page, _ = sheet.see(np.vstack(self.legs), level)
        plate = Plate(k, sheet.around(page, 16))
        for x in self.legs:
            if self.head:
                page, z = sheet.see(x[: self.head], level)
                plate.splat(page, z, 7.0 * s, 1)
            line = trace(x[max(0, self.head - 12) :])
            split = np.linalg.norm(line - x[self.joint], axis=1).argmin()
            # Short steps carry the pale inner stretch into the outer lattice.
            tag = 1 + np.searchsorted(
                split + np.array([-18, 0, 18]), np.arange(len(line))
            )
            page, z = sheet.see(line, level)
            radius = 9.0 + 2.6 * np.sqrt(np.linspace(0, 1, len(line)))
            plate.splat(page, z, radius * s, tag.astype(np.uint8))
        lit, sky, hollow = relief(plate, 2.0, 10)
        value = 0.12 + 0.56 * lit + 0.17 * sky - 0.34 * hollow
        value += 0.05 * plate.grain(self.seed)
        ink = (self.ink, "far", self.haze)
        marks = washes(plate, "Leg", value, plate.mask, ink, 6, 0.65, 9, step=8.5)
        # Thin veils of air lie over the stretch that turns inward.
        share = (self.inner - self.haze) / (1 - self.haze)
        if share > 0:
            each = 1 - (1 - share) ** (1 / 3)
            for i in range(1, 4):
                ops = outline(plate, plate.mask & (plate.id <= i), 0.65, 9, 8.5)
                if ops:
                    marks.append((f"Air {i}", ops, self.air, each))
        return [(self.key, "node", self.label, marks)]


# ---------------------------------------------------------------- vesicle


def ball(sheet, plate, level, radius, far=False):
    """World position on a sphere for each pixel, and where the sphere is."""
    x, y = plate.grid()
    x, y = (x - sheet.cx) / sheet.scale, (level - y) / sheet.scale
    x, y = np.broadcast_arrays(x, y)
    r2 = x * x + y * y
    z = np.sqrt(np.maximum(0, radius**2 - r2)) * (-1 if far else 1)
    v = sheet.view
    world = x[..., None] * v[0] + y[..., None] * v[1] + z[..., None] * v[2]
    return world.astype(np.float32), r2 < radius**2


def lambert(sheet, normal):
    return tuple(
        normal @ np.asarray(d, np.float32) for d in (sheet.sun, AXIS, sheet.near)
    )


def rim(sheet, rng, radius, turn=0.0):
    count = round(math.tau * radius / (2.02 * HEAD))
    t = (np.arange(count) + turn) / count * math.tau
    t += rng.normal(0, 0.1, count) / count
    p = radius * (np.cos(t)[:, None] * sheet.right + np.sin(t)[:, None] * sheet.front)
    return p, t, HEAD * rng.uniform(0.9, 1.08, count)


def shades(plate, mask, dark, cuts, colour, sigma=1.0, least=20):
    marks = []
    for i, (cut, alpha) in enumerate(cuts):
        ops = outline(plate, mask & (dark > cut), sigma, least)
        if ops:
            marks.append((f"Shade {i + 1}", ops, colour, alpha))
    return marks


def beads(plate, name, ink, count, soften):
    lit, sky, hollow = relief(plate, soften, 4)
    value = 0.22 + 0.62 * lit + 0.12 * sky - 0.35 * hollow
    return washes(plate, name, value, plate.mask, ink, count, 0.32, 1.6, step=5.0)


@dataclass
class Dome(Form):
    """The upper half of a vesicle membrane."""

    radius: float = 158.0

    def disc(self, sheet, level, k):
        r = self.radius * sheet.scale
        return Plate(k, (sheet.cx - r, level - r, sheet.cx + r, level + r))

    def cloud(self):
        p = sphere(self.radius - HEAD)
        return p[p[:, 2] >= 0], HEAD

    def cast(self, sheet, level, k, points, lift=0.0):
        """The shadow of a form that stands on this membrane. It travels with it."""
        plate = self.disc(sheet, level, k)
        world, inside = ball(sheet, plate, level, self.radius)
        dark = Shadow(sheet, points, 5.0).on(world, 4)
        ops = outline(plate, inside & (world[..., 2] >= 0) & (dark > 0.45), 0.9, 12)
        return [("Cast shadow", ops, DARK, 0.30)] if ops else []

    def draw(self, sheet, level, k, above=None, **_):
        plate = self.disc(sheet, level, k)
        world, inside = ball(sheet, plate, level, self.radius)
        mask = inside & (world[..., 2] >= 0)
        lit, sky, face = lambert(sheet, world / self.radius)
        value = 0.30 + 0.52 * lit + 0.12 * sky - 0.10 * (1 - face) ** 3
        value += 0.075 * plate.grain(1)
        marks = washes(plate, "Membrane", value, mask, "skin", 11, 0.7, 7)
        rng = np.random.default_rng(11)
        p, t, size = rim(sheet, rng, self.radius - HEAD * 0.9)
        q = p @ sheet.front > -8
        page, z = sheet.see(p[q] - [0, 0, 2.2], level)
        lip = Plate(k, sheet.around(page, 9))
        lip.splat(page, z, size[q] * sheet.scale)
        lit, sky, hollow = relief(lip, 0.6, 4)
        edge = washes(
            lip,
            "Heads",
            0.16 + 0.60 * lit + 0.10 * sky - 0.3 * hollow,
            lip.mask,
            "head",
            5,
            0.32,
            1.6,
            step=5.0,
        )
        dark = []
        if above:
            points, radius, lift = above
            cover = Shadow(sheet, points + [0, 0, lift], radius).on(world, 5)
            dark = shades(plate, mask, cover, ((0.38, 0.17), (0.72, 0.17)), DARK)
        return [
            ("lip", "surface", "Lipid heads, upper edge", edge),
            ("cap", "surface", self.label, marks),
            ("shade", "surface", "Shadow of the layer above", dark),
        ]


def sphere(radius, spacing=6.0):
    n = max(200, int(4 * math.pi * radius**2 / spacing**2))
    i = np.arange(n) + 0.5
    z, a = 1 - 2 * i / n, i * math.pi * (1 + math.sqrt(5))
    r = np.sqrt(1 - z * z)
    return radius * np.stack([r * np.cos(a), r * np.sin(a), z], 1)


@dataclass
class Bowl(Form):
    """The lower half of a vesicle membrane, open at the cut."""

    radius: float = 158.0
    thick: float = THICK

    disc = Dome.disc

    def cloud(self):
        p = np.vstack([sphere(self.radius - HEAD), sphere(self.radius - self.thick)])
        return p[p[:, 2] <= 0], HEAD

    def cast(self, sheet, level, k, points, lift=0.0):
        plate = self.disc(sheet, level, k)
        inside = self.radius - self.thick
        world, _ = ball(sheet, plate, level, inside, far=True)
        dark = Shadow(sheet, points + [0, 0, lift], 5.0).on(world, 5)
        mouth = self.flat(sheet, plate, level) < inside - 2 * HEAD
        ops = outline(plate, mouth & (dark > 0.45), 0.9, 12)
        return [("Cast shadow", ops, "6B3F26", 0.30)] if ops else []

    def flat(self, sheet, plate, level):
        """Distance from the axis on the plane of the cut."""
        x, y = plate.grid()
        s = sheet.scale
        up = (level - y) / s / math.sin(math.radians(sheet.elevation))
        return np.hypot((x - sheet.cx) / s, up)

    def draw(self, sheet, level, k, **_):
        r, s = self.radius * sheet.scale, sheet.scale
        plate = self.disc(sheet, level, k)
        outer, near = ball(sheet, plate, level, self.radius)
        skin = near & (outer[..., 2] < 0)
        radius = self.radius - self.thick
        inner, _ = ball(sheet, plate, level, radius, far=True)
        flat = self.flat(sheet, plate, level)
        face = (flat <= self.radius) & (flat >= radius)
        lumen = flat < radius  # Only the open mouth shows the inner wall.
        lit, sky, front = lambert(sheet, outer / self.radius)
        value = 0.36 + 0.50 * lit + 0.10 * sky - 0.12 * (1 - front) ** 3
        value += 0.075 * plate.grain(2)
        body = washes(plate, "Membrane", value, skin | face, "skin", 11, 0.7, 7)
        # A point is lit when its ray to the sun leaves through the mouth.
        lit, sky, _ = lambert(sheet, -inner / radius)
        open_ = np.zeros(lumen.shape, np.float32)
        rng = np.random.default_rng(8)
        for _ in range(18):
            d = sheet.sun + rng.normal(0, 0.055, 3)
            d /= np.linalg.norm(d)
            t = -2 * (inner @ d.astype(np.float32))
            open_ += (inner[..., 2] + t * d[2] > 0) / 18
        value = 0.22 + 0.10 * sky + open_ * (0.20 + 0.42 * np.maximum(lit, 0))
        value += 0.17 * np.clip(-inner[..., 2] / self.radius, 0, 1) * open_
        value += 0.06 * plate.grain(3)
        inside = washes(plate, "Lumen", value, lumen, "lumen", 11, 0.7, 7)
        # The bilayer, seen on the flat of the cut.
        rng = np.random.default_rng(5)
        bounds = (sheet.cx - r - 8, level - r / 2 - 14, sheet.cx + r + 8)
        bounds += (level + r / 2 + 14,)
        tails, heads = Plate(k, bounds), Plate(k, bounds)
        for ring, inwards in ((self.radius - HEAD, -1), (radius + HEAD, 1)):
            p, t, size = rim(sheet, rng, ring, 0.5 * (inwards > 0))
            page, z = sheet.see(p, level)
            heads.splat(page, z, size * s)
            out = p / ring
            across = (
                -np.sin(t)[:, None] * sheet.right + np.cos(t)[:, None] * sheet.front
            )
            strands(sheet, tails, level, rng, p, inwards * out, across)
        ground = [("Bilayer core", outline(plate, face, 0.5, 4, 5), "A97F42", 1)]
        return [
            ("bowl", "surface", self.label, body),
            ("lumen", "surface", "Lumen", inside),
            (
                "tails",
                "surface",
                "Acyl chains",
                ground + beads(tails, "Tails", "tail", 4, 0.5),
            ),
            ("heads", "surface", "Lipid heads", beads(heads, "Heads", "head", 5, 0.6)),
        ]


def strands(sheet, plate, level, rng, heads, inward, across):
    """Two swaying tails from every lipid head toward the middle of the bilayer."""
    for q, d, a in zip(heads, inward, across):
        for s in (-1, 1):
            reach = rng.uniform(13.2, 15.6)
            along = np.linspace(2, reach, 9)
            sway = s * 2.1 + np.sin(along / 5 + rng.uniform(0, 6)) * 0.7
            page, z = sheet.see(q + along[:, None] * d + sway[:, None] * a, level)
            plate.splat(page, z, 1.75 * sheet.scale)


# ---------------------------------------------------------------- sheet


@dataclass
class Membrane(Form):
    """A round patch of bilayer, or a double membrane that turns through a pore.

    A patch is flat and lies at `middle`. A pore is the turn of a half ellipse around
    the axis: `pore` is the radius at the waist, `bend` how far the turn reaches out
    and `gap` the distance between the middles of the two flat bilayers. `half` keeps
    the part above or below the waist. Lipids that touch the atoms in `clear` are
    left out.
    """

    radius: float = 90.0
    middle: float = 0.0
    centre: tuple = (0.0, 0.0)
    thick: float = THICK
    pore: float = 0.0
    bend: float = 0.0
    gap: float = 0.0
    half: str = ""
    clear: np.ndarray | None = None

    @property
    def reach(self):
        """Lowest and highest point, from the middle."""
        tall = (self.gap + self.thick) / 2
        return (0 if self.half == "upper" else -tall), (
            0 if self.half == "lower" else tall
        )

    @cached_property
    def table(self):
        """Signed distance to the turning bilayer over radius and height."""
        h, step = self.gap / 2, 1.0
        x = np.arange(0, self.radius + 40, step)
        z = np.arange(-h - 40, h + 40, step)
        u = np.clip((self.pore + self.bend - x) / self.bend, 0, 1)
        room = np.where(x < self.pore, 0, h * np.sqrt(1 - u * u))
        inside = np.abs(z)[:, None] < room[None]
        inside[:, x < self.pore] = False
        d = distance_transform_edt(~inside) - distance_transform_edt(inside)
        return blur(d.astype(np.float32) * step, 2.0)

    def field(self, p):
        """Signed distance to the middle of the bilayer, and distance to the axis."""
        x, y, z = p[..., 0] - self.centre[0], p[..., 1] - self.centre[1], p[..., 2]
        z, flat = z - self.middle, np.hypot(x, y)
        if not self.pore:
            return z, flat
        return look(self.table, flat, z + self.gap / 2 + 40, 60), flat

    @cached_property
    def holes(self):
        """Distance to the space that proteins take, on the plane of the patch."""
        r = self.radius + 20
        n = int(2 * r)
        grid = np.zeros((n, n), np.uint8)
        c = self.clear[np.abs(self.clear[:, 2] - self.middle) < self.thick / 2 + 2]
        at = (c[:, :2] - self.centre + r).astype(int)
        at = at[((at > 0) & (at < n)).all(1)]
        grid[at[:, 1], at[:, 0]] = 1

        def round_(size):
            return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))

        grid = cv2.dilate(grid, round_(11))
        # Fill the pockets that no lipid would reach.
        grid = cv2.morphologyEx(grid, cv2.MORPH_CLOSE, round_(17))
        inside = cv2.distanceTransform(grid, cv2.DIST_L2, 5)
        outside = cv2.distanceTransform(1 - grid, cv2.DIST_L2, 5)
        return blur((outside - inside).astype(np.float32), 1.5)

    def hole(self, p):
        r = self.radius + 20
        return look(
            self.holes,
            p[..., 0] - self.centre[0] + r,
            p[..., 1] - self.centre[1] + r,
            30,
        )

    def solid(self, p):
        """Distances to the faces and to each kind of cut. Inside is negative."""
        d, flat = self.field(p)
        out = [np.abs(d) - self.thick / 2, flat - self.radius]
        if self.half:
            out.append((self.middle - p[..., 2]) * (1 if self.half == "upper" else -1))
        if self.clear is not None:
            out.append(-self.hole(p))
        return out, d

    def cloud(self):
        step = max(4.0, self.radius / 60)
        a = np.arange(-self.radius, self.radius, step)
        lo, hi = self.reach
        x, y, z = np.meshgrid(a, a, np.arange(lo, hi + step, step), indexing="ij")
        p = np.stack([x.ravel(), y.ravel(), z.ravel()], 1) + [*self.centre, self.middle]
        return p[np.max(self.solid(p)[0], 0) < -step * 0.45], step * 0.75

    def nodes(self):
        # What stands in the opening goes between the far and the near side.
        xyz, size = self.cloud()
        return [("far", xyz, size), ("near", xyz, size)]

    def side(self, sheet, xyz):
        """Distance in front of the upright plane through the axis."""
        return xyz @ sheet.front

    def march(self, sheet, plate, level):
        """Follow every line of sight to the first lipid."""
        s = sheet.scale
        x, y = plate.grid()
        x, y = np.broadcast_arrays((x - sheet.cx) / s, (level - y) / s)
        v = sheet.view.astype(np.float32)
        lo, hi = (self.middle + r for r in self.reach)
        start = x[..., None] * v[0] + y[..., None] * v[1]
        far = (hi + 1 - start[..., 2]) / v[2, 2]
        p = (start + far[..., None] * v[2]).reshape(-1, 3).astype(np.float32)
        kind = np.zeros(len(p), np.uint8)
        side = np.zeros(len(p), np.float32)
        live = np.arange(len(p))
        for _ in range(400):
            parts, d = self.solid(p[live])
            each = np.stack(parts)
            reach = each.max(0)
            hit = reach < 0.25
            kind[live[hit]] = 1 + each[:, hit].argmax(0)
            side[live[hit]] = d[hit]
            keep = ~hit & (p[live, 2] > lo - 1)
            live, reach = live[keep], reach[keep]
            if not len(live):
                break
            p[live] -= np.maximum(0.9 * reach, 0.3)[:, None] * v[2]
        return p.reshape(*x.shape, 3), kind.reshape(x.shape), side.reshape(x.shape)

    def normal(self, p):
        """Direction in which the signed distance grows."""
        grad = []
        for i in range(3):
            step = np.zeros(3, np.float32)
            step[i] = 1.5
            grad.append(self.field(p + step)[0] - self.field(p - step)[0])
        n = np.stack(grad, -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-6
        return n.astype(np.float32)

    def edges(self):
        """Every cut line: middle of the bilayer, way out of the cut, way across it."""
        up = np.array([0, 0, 1.0])

        def ring(radius, height, across):
            n = round(math.tau * radius / (2.02 * HEAD))
            t = np.arange(n) / n * math.tau
            out = np.stack([np.cos(t), np.sin(t), 0 * t], 1)
            p = out * radius + [*self.centre, self.middle + height]
            if across is None:
                return p, np.tile(up, (n, 1)), out
            return p, out, np.tile(across, (n, 1))

        lines = []
        sides = (
            dict(upper=(1,), lower=(-1,)).get(self.half, (1, -1)) if self.pore else (0,)
        )
        for z in sides:
            lines.append(ring(self.radius - HEAD * 0.9, z * self.gap / 2, up))
        if self.half == "lower":
            lines.append(ring(self.pore, -HEAD * 0.9, None))
        if self.clear is None:
            return lines
        r = self.radius + 20
        found, _ = cv2.findContours(
            (self.holes < HEAD).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE
        )
        for c in found:
            line = gaussian_filter1d(c[:, 0].astype(float) - r, 3, axis=0, mode="wrap")
            n = round(
                np.linalg.norm(np.diff(line, axis=0), axis=1).sum() / (2.02 * HEAD)
            )
            if n < 8:
                continue
            q = resample(line, 2.02 * HEAD)
            w = np.gradient(q, axis=0)
            out = np.stack([w[:, 1], -w[:, 0]], 1)
            out /= np.linalg.norm(out, axis=1, keepdims=True) + 1e-6
            p = np.c_[q + self.centre, np.full(len(q), self.middle)]
            out = np.c_[out, 0 * out[:, :1]]
            out[self.hole(p + 3 * out) > HEAD] *= -1  # Toward the hole.
            keep = np.hypot(*q.T) < self.radius - 2 * HEAD
            lines.append((p[keep], out[keep], np.tile(up, (keep.sum(), 1))))
        return lines

    def disc(self, sheet, level, k):
        t = np.linspace(0, math.tau, 90)
        ring = np.stack([np.cos(t), np.sin(t)], 1) * self.radius + self.centre
        p = [np.c_[ring, np.full(90, self.middle + z)] for z in self.reach]
        return Plate(k, sheet.around(sheet.see(np.vstack(p), level)[0], 4))

    def cast(self, sheet, level, k, points, lift=0.0):
        """The shadow of a form that stands on this membrane. It travels with it."""
        plate = self.disc(sheet, level, k)
        world, kind, side = self.march(sheet, plate, level)
        dark = Shadow(sheet, points + [0, 0, lift], 4.5).on(world, 4)
        ops = outline(plate, (kind == 1) & (side > 0) & (dark > 0.45), 0.9, 12)
        return [("Cast shadow", ops, DARK, 0.28)] if ops else []

    def draw(self, sheet, level, k, part="", above=None, over=(), **_):
        s = sheet.scale
        plate = self.disc(sheet, level, k)
        world, kind, side = self.march(sheet, plate, level)
        ahead = (world @ sheet.front.astype(np.float32)) * s  # In page units.
        # The far side runs on below the near side. Every tone of the near side reaches
        # a little further than the one before, so no line shows where the two meet.
        own = {"far": ahead < 9, "near": ahead > 0}.get(part, kind > 0)
        wide = ahead > -5 if part == "near" else own

        def within(area):
            if part != "near":
                return area
            return lambda i: area & (ahead > -1 - 0.3 * i)

        depth = (world @ sheet.near.astype(np.float32)) * s * k
        hidden = np.zeros(kind.shape, bool)
        for xyz, r in over:
            other = plate.blank()
            p, q = sheet.see(xyz, level)
            other.splat(p, q, r * s)
            hidden |= other.z > depth
        if over:
            size = 2 * round(1.1 * k) + 1
            hidden = cv2.erode(hidden.astype(np.uint8), np.ones((size, size))) > 0
        kind = np.where(hidden | ~wide, 0, kind)
        plate.id = ((kind > 0) & own).astype(np.uint8)
        n = self.normal(world) * np.where(side < 0, -1, 1)[..., None]
        n = cv2.GaussianBlur(n, (0, 0), max(0.4, 2.0 * s * k)) if self.pore else n
        lit, sky, face = lambert(sheet, n)
        grain = plate.grain(4)
        value = 0.36 + 0.46 * lit + 0.12 * sky - 0.10 * (1 - face) ** 3
        value += 0.075 * grain
        outer, inner = (kind == 1) & (side >= 0), (kind == 1) & (side < 0)
        groups = [
            (
                self.key,
                "surface",
                self.label,
                washes(
                    plate,
                    "Membrane",
                    value,
                    within(outer),
                    "skin",
                    11,
                    0.7,
                    7,
                    plate.mask,
                ),
            )
        ]
        if inner.sum() > 40 * k * k:
            value = 0.24 + 0.46 * lit + 0.14 * sky + 0.06 * grain
            marks = washes(plate, "Lumen", value, within(inner), "lumen", 9, 0.7, 7)
            groups.append(
                (self.key + "-lumen", "surface", "Side facing the lumen", marks)
            )
        # The cut shows the bilayer as heads and tails.
        cut = (kind > 1) & own
        marks = []
        for name, area, colour in (
            ("Cut edge", cut, "8FB0A4"),
            ("Bilayer core", cut & (np.abs(side) < self.thick / 2 - HEAD), "A97F42"),
        ):
            ops = outline(plate, area, 0.5, 4, 5)
            if ops:
                marks.append((name, ops, colour, 1))
        rng = np.random.default_rng(5)
        tails, heads = plate.blank(), plate.blank()
        for p, out, across in self.edges():
            q = out @ sheet.near > 0.05
            if part:
                q &= (p @ sheet.front >= 0) == (part == "near")
            p, out, across = p[q], out[q], across[q]
            if not len(p):
                continue
            along = np.cross(across, out)
            for way in (1, -1):
                at = p + way * across * (self.thick / 2 - HEAD)
                at = at + rng.normal(0, 0.35, p.shape)
                page, d = sheet.see(at, level)
                heads.splat(page, d, HEAD * rng.uniform(0.9, 1.08, len(p)) * s)
                strands(sheet, tails, level, rng, at, -way * across, along)
        limit = np.where(kind > 0, depth, EMPTY) - 8 * s * k
        for item in (tails, heads):
            # Lipids behind a face, or behind another part, stay out of sight.
            item.id[(item.z < limit) | hidden] = 0
        marks += beads(tails, "Tails", "tail", 4, 0.5)
        if marks:
            groups.append((self.key + "-core", "surface", "Acyl chains", marks))
        marks = beads(heads, "Heads", "head", 5, 0.6)
        groups.append((self.key + "-heads", "surface", "Lipid heads", marks))
        if above:
            points, radius, lift = above
            cover = Shadow(sheet, points + [0, 0, lift], radius).on(world, 5)
            dark = shades(
                plate,
                (outer | inner) & (ahead > -3.8 if part == "near" else own),
                cover,
                ((0.38, 0.12), (0.72, 0.12)),
                DARK,
            )
            groups.append(
                (self.key + "-shade", "surface", "Shadow of the layer above", dark)
            )
        return groups


def look(table, x, y, outside):
    """Bilinear lookup for any shape of input."""
    x, y = (np.asarray(v, np.float32) for v in (x, y))
    # OpenCV limits each side of an image, so long lists go in as a block.
    wide = 4096
    size = (-(-x.size // wide), wide)
    u, v = (np.resize(a.ravel(), size) if a.size else a for a in (x, y))
    if not x.size:
        return np.zeros(x.shape, np.float32)
    found = cv2.remap(table, u, v, cv2.INTER_LINEAR, borderValue=float(outside))
    return found.ravel()[: x.size].reshape(x.shape)


# ---------------------------------------------------------------- floor


def floor(sheet, level, k, casters, ground):
    """One shadow of the lowest layer on the sheet it stands on."""
    clouds, total = [], None
    for world, radius, soft in casters:
        far = (world[:, 2] - ground) / sheet.sun[2]
        clouds.append(
            (sheet.see(world - far[:, None] * sheet.sun, level)[0], radius, soft)
        )
    lo = np.min([page.min(0) for page, _, _ in clouds], 0) - 40
    for page, radius, soft in clouds:
        plate = Plate(k, (max(0, lo[0]), max(0, lo[1]), sheet.w, sheet.h))
        plate.splat(page, np.zeros(len(page)), np.asarray(radius) * sheet.scale)
        part = blur(plate.mask.astype(np.float32), soft * k)
        total = part if total is None else np.maximum(total, part)
    marks = []
    for i, cut in enumerate((0.34, 0.5, 0.66)):
        ops = outline(plate, total > cut, 0.8, 24, 5)
        if ops:
            marks.append((f"Shadow {i + 1}", ops, SHADE, 0.075))
    return [("floor", "surface", "Shadow on the sheet", marks)]


def clash(a, b, reach=3.0):
    """Share of the smaller set of atoms that lies within reach of the other one."""
    if len(a) > len(b):
        a, b = b, a
    return float(np.mean(cKDTree(b).query(a, distance_upper_bound=reach)[0] < reach))
