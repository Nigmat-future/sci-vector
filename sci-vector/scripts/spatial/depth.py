"""Nearest surface per ray. Count boundary crossings to fill exposed sections."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from harness.jobs import checked, checkpoint

from .geometry import frame, transform, unit
from .model import Ellipsoid

EMPTY = -np.inf
FULL = np.s_[:, :]


@dataclass
class Plane:
    normal: np.ndarray
    side: np.ndarray
    slope: float
    inside: np.ndarray


class Surface:
    def __init__(self, view, body, cuts, bounds, depth_only=False):
        checkpoint()
        self.view, self.body, self.bounds = view, body, bounds
        self.x, self.y = view.grid(bounds)
        self.z = np.full(self.x.shape, EMPTY)
        self.normal = None if depth_only else np.zeros((*self.x.shape, 3), np.float32)
        self.section = np.zeros_like(self.x, dtype=bool)
        self.planes = []
        for cut in cuts if body.item.cut else ():
            normal = frame(cut)[2]
            a, b, c = view.basis @ normal
            side = (
                self.x[:1] * a + self.y[:, :1] * b + view.origin @ normal - cut.offset
            )
            self.planes.append(Plane(normal, side, c, np.zeros_like(side, dtype=bool)))
        if isinstance(body.item, Ellipsoid):
            self.round_shell()
        else:
            self.triangles()
        # Remove the intersection of the positive half-spaces. A cut cap exists
        # only inside the original solid and within every other half-space.
        for plane in self.planes:
            if abs(plane.slope) < 1e-9:
                continue
            z = -plane.side / plane.slope
            win = plane.inside & (z >= self.z)
            for other in self.planes:
                if other is not plane:
                    win &= other.side + other.slope * z >= -1e-9
            np.copyto(self.z, z, where=win)
            self.section[win] = True
            if self.normal is not None:
                self.normal[win] = plane.normal
        self.planes.clear()

    @property
    def region(self):
        x, y, r, b = self.bounds
        return np.s_[y:b, x:r]

    def hit(self, z, valid, region=FULL):
        kept = valid
        if self.planes:
            removed = valid.copy()
            for plane in self.planes:
                side = plane.side[region] + z * plane.slope
                removed &= side > 0
                if abs(plane.slope) > 1e-9:
                    plane.inside[region] ^= valid & (side * plane.slope > 0)
            kept = valid & ~removed
        win = kept & (z > self.z[region])
        np.copyto(self.z[region], z, where=win)
        return win

    def round_shell(self):
        body = self.body
        item = body.item
        basis = self.view.basis @ body.rotation
        delta = (self.view.origin - item.center) @ body.rotation
        # Broadcast the two screen axes and keep ray scratch space to one strip.
        x = delta + self.x[:1, :, None] * basis[0]
        y = self.y[:, :1, None] * basis[1]
        insets = (0, item.wall) if item.wall and self.planes else (0,)
        for top in range(0, len(y), 48):
            checkpoint()
            rows = slice(top, top + 48)
            origin = x + y[rows]
            for inset in insets:
                radii = (np.array(item.radii) - inset) * item.scale
                start = origin / radii
                direction = basis[2] / radii
                a = direction @ direction
                b = np.einsum("ijk,k->ij", start, direction)
                d = b * b - a * (np.einsum("ijk,ijk->ij", start, start) - 1)
                extent = np.sqrt(np.maximum(d, 0))
                valid = d >= 0
                win = self.hit((-b + extent) / a, valid, rows)
                if self.planes:
                    win |= self.hit((-b - extent) / a, valid, rows)
                if self.normal is not None and win.any():
                    z = self.z[rows]
                    local = unit((start[win] + z[win, None] * direction) / radii)
                    normal = transform(local, body.rotation.T)
                    self.normal[rows][win] = -normal if inset else normal

    def triangles(self):
        body = self.body
        x, y, z = self.view.project(body.vertices)
        x = x - self.bounds[0]
        y = y - self.bounds[1]
        height, width = self.x.shape
        rows, cols = np.ogrid[:height, :width]
        u, v = x[body.faces], y[body.faces]
        lefts = np.clip(np.ceil(u.min(axis=1)), 0, width).astype(int)
        rights = np.clip(np.floor(u.max(axis=1)) + 1, 0, width).astype(int)
        tops = np.clip(np.ceil(v.min(axis=1)), 0, height).astype(int)
        bottoms = np.clip(np.floor(v.max(axis=1)) + 1, 0, height).astype(int)
        work = 0
        faces = zip(body.faces, lefts, rights, tops, bottoms)
        for ids, left, right, top, bottom in checked(faces, 128):
            i, j, k = ids
            if left >= right or top >= bottom:
                continue
            area = (x[j] - x[i]) * (y[k] - y[i]) - (y[j] - y[i]) * (x[k] - x[i])
            if abs(area) < 1e-10:
                continue
            work += (bottom - top) * (right - left)
            if work > 32_000_000:
                raise ValueError("Simplify the overlapping triangles.")
            py, px = rows[top:bottom], cols[:, left:right]
            weights = []
            valid = np.ones((bottom - top, right - left), bool)
            # A shared edge belongs to exactly one triangle, also on cut rays.
            for a, b in ((j, k), (k, i), (i, j)):
                dx, dy = x[b] - x[a], y[b] - y[a]
                weight = (dx * (py - y[a]) - dy * (px - x[a])) / area
                inclusive = dy * area > 0 or (dy == 0 and dx * area < 0)
                valid &= weight >= -1e-11 if inclusive else weight > 1e-11
                weights.append(weight)
            if not valid.any():
                continue
            region = np.s_[top:bottom, left:right]
            distance = sum(w * z[id_] for w, id_ in zip(weights, ids))
            win = self.hit(distance, valid, region)
            if self.normal is None or not win.any():
                continue
            if body.normals is None:
                a, b, c = body.vertices[ids]
                normal = unit(np.cross(b - a, c - a))
            else:
                normal = unit(
                    sum(
                        w[win, None] * body.normals[id_] for w, id_ in zip(weights, ids)
                    )
                )
            self.normal[region][win] = normal


def regions(view, bodies):
    budget = 16_000_000
    for body in bodies:
        bounds = view.bounds(body)
        x, y, r, b = bounds
        if r <= x or b <= y:
            continue
        budget -= (r - x) * (b - y)
        if budget < 0:
            raise ValueError("Too many overlapping surfaces. Use a wider camera span.")
        yield body, bounds


def surfaces(view, bodies, cuts, depth_only=False):
    for body, bounds in regions(view, bodies):
        surface = Surface(view, body, cuts, bounds, depth_only)
        if np.isfinite(surface.z).any():
            yield surface
