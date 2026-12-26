"""Local geometry and right-handed orthographic frames. Z is up."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial.transform import Rotation

from .model import Ellipsoid, Extrusion, Mesh, Tube


def unit(v):
    return v / np.maximum(1e-12, np.linalg.norm(v, axis=-1, keepdims=True))


def transform(points, basis):
    """Apply a 3×3 matrix to row vectors without starting a nested BLAS job."""
    # Concurrent large N×3 products in Editions can hang or crash Windows
    # OpenBLAS. Keep this direct contraction out of the GEMM dispatch path.
    return np.einsum("...i,ij->...j", points, basis, optimize=False)


def frame(direction):
    a, e = np.radians([direction.azimuth, direction.elevation])
    right = np.array([np.cos(a), np.sin(a), 0])
    near = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
    return np.stack((right, np.cross(near, right), near))


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def extrude(item):
    """Triangulate a simple, possibly concave profile by removing ears."""
    p = np.asarray(item.profile)
    n = len(p)
    area = sum(_cross(a, b) for a, b in zip(p, np.roll(p, -1, axis=0)))
    if area < 0:
        p = p[::-1]
    if abs(area) < 1e-9 or len(set(item.profile)) != n:
        raise ValueError(f"{item.id}: use a simple polygon without repeated vertices.")

    def side(i, j, k):
        return _cross(p[j] - p[i], p[k] - p[i])

    for i in range(n):
        for j in range(i + 1, n):
            b, d = (i + 1) % n, (j + 1) % n
            if b == j or d == i:
                continue
            if (
                side(i, b, j) * side(i, b, d) <= 0
                and side(j, d, i) * side(j, d, b) <= 0
                and np.all(
                    np.maximum(np.minimum(p[i], p[b]), np.minimum(p[j], p[d]))
                    <= np.minimum(np.maximum(p[i], p[b]), np.maximum(p[j], p[d]))
                )
            ):
                raise ValueError(f"{item.id}: profile crosses itself.")
    ring = list(range(n))
    faces = []
    while len(ring) > 2:
        for idx, j in enumerate(ring):
            i, k = ring[idx - 1], ring[(idx + 1) % len(ring)]
            if side(i, j, k) <= 1e-10:
                continue
            if any(
                min(side(i, j, t), side(j, k, t), side(k, i, t)) >= 0
                for t in ring
                if t not in (i, j, k)
            ):
                continue
            faces.extend([(k, j, i), (n + i, n + j, n + k)])
            ring.pop(idx)
            break
        else:
            raise ValueError(f"{item.id}: cannot triangulate this profile.")
    for i in range(n):
        j = (i + 1) % n
        faces.extend([(i, j, j + n), (i, j + n, i + n)])
    z = np.full(n, item.thickness / 2)
    return np.vstack([np.column_stack([p, -z]), np.column_stack([p, z])]), faces


def sweep(item):
    """Transport a circular cross section along the spine without twisting."""
    p = np.asarray(item.points)
    segment = unit(np.diff(p, axis=0))
    tangents = np.vstack([segment[0], unit(segment[:-1] + segment[1:]), segment[-1]])
    if np.any(np.linalg.norm(tangents, axis=1) < 0.99):
        raise ValueError(f"{item.id}: remove reversing bends.")
    n = 18
    angle = np.arange(n)[:, None] * (2 * np.pi / n)
    rings = []
    faces = []
    u = np.eye(3)[np.argmin(abs(tangents[0]))]
    for i, (point, tangent) in enumerate(zip(p, tangents)):
        v = unit(np.cross(tangent, u))
        if np.linalg.norm(v) < 0.99:
            v = unit(np.cross(tangent, np.eye(3)[np.argmin(abs(tangent))]))
        u = np.cross(v, tangent)
        rings.append(point + item.radius * (np.cos(angle) * u + np.sin(angle) * v))
        if i:
            for j in range(n):
                a, b = (i - 1) * n + j, (i - 1) * n + (j + 1) % n
                faces.extend([(a, b, b + n), (a, b + n, a + n)])
    last = (len(p) - 1) * n
    for j in range(1, n - 1):
        faces.extend([(0, j + 1, j), (last, last + j, last + j + 1)])
    return np.vstack(rings), faces


@dataclass
class Body:
    item: object
    vertices: np.ndarray
    rotation: np.ndarray
    faces: np.ndarray | None = None
    normals: np.ndarray | None = None

    @classmethod
    def build(cls, item, rotation=None):
        r = (
            rotation
            if rotation is not None
            else Rotation.from_euler("xyz", item.rotation, degrees=True).as_matrix()
        )
        if isinstance(item, Ellipsoid):
            corners = (
                np.array(np.meshgrid(*[[-a, a] for a in item.radii])).reshape(3, -1).T
            )
            return cls(item, item.center + transform(corners * item.scale, r.T), r)
        if isinstance(item, Extrusion):
            v, faces = extrude(item)
        elif isinstance(item, Tube):
            v, faces = sweep(item)
        else:
            v, faces = np.asarray(item.vertices), item.faces
        v = item.center + transform(v * item.scale, r.T)
        faces = np.asarray(faces)
        a, b, c = v[faces].transpose(1, 0, 2)
        area = np.cross(b - a, c - a)
        if np.any(np.linalg.norm(area, axis=1) < 1e-12):
            raise ValueError(f"{item.id}: degenerate face.")
        normals = None
        if isinstance(item, Tube) or (isinstance(item, Mesh) and item.smooth):
            normals = np.zeros_like(v)
            for i in range(3):
                np.add.at(normals, faces[:, i], area)
            normals = unit(normals)
        return cls(item, v, r, faces, normals)


def world_objects(recipe):
    """Place descendants in their parent's frame and map page drags back to it."""
    frames = {None: (np.zeros(3), np.eye(3), 1, True)}
    view = frame(recipe.camera)[:2]
    for item in recipe.items:
        origin, basis, scale, visible = frames[item.parent]
        center = origin + (np.array(item.center) * scale) @ basis.T
        rotation = (
            basis @ Rotation.from_euler("xyz", item.rotation, degrees=True).as_matrix()
        )
        visible = visible and item.visible
        frames[item.id] = center, rotation, scale * item.scale, visible
        if visible:
            world = item.model_copy(
                update={"center": tuple(center), "scale": scale * item.scale}
            )
            yield Body.build(world, rotation), (view @ basis / scale).tolist()


def rim_heads(body, cuts):
    """Intersect a unit sphere with each plane in local space, then undo the scaling."""
    obj = body.item
    if not isinstance(obj, Ellipsoid) or not obj.heads or not obj.cut:
        return
    for cut in cuts:
        axis = frame(cut)[2]
        for inset in [0, obj.wall] if obj.wall else [0]:
            radii = (np.array(obj.radii) - inset) * obj.scale
            normal = (axis @ body.rotation) * radii
            distance = (cut.offset - axis @ obj.center) / np.linalg.norm(normal)
            if abs(distance) >= 1:
                continue
            normal = unit(normal)
            u = unit(np.cross(normal, np.eye(3)[np.argmin(abs(normal))]))
            v = np.cross(normal, u)
            radius = np.sqrt(1 - distance**2)
            bead = min(radii) * radius * min(0.04, 1.55 / obj.heads)
            if obj.wall:
                bead = min(bead, obj.wall * obj.scale * 0.26)
            if bead < 0.0001:
                continue
            for a in np.arange(obj.heads) * 2 * np.pi / obj.heads:
                q = normal * distance + radius * (np.cos(a) * u + np.sin(a) * v)
                pos = obj.center + (q * radii) @ body.rotation.T
                if any(
                    frame(p)[2] @ pos < p.offset - 1e-8 for p in cuts if p is not cut
                ):
                    continue
                yield Body.build(
                    Ellipsoid(
                        id=obj.id,
                        label="Lipid head",
                        kind="ellipsoid",
                        center=tuple(pos),
                        radii=(bead,) * 3,
                        cut=False,
                        finish=obj.finish,
                        opacity=obj.opacity,
                        color="EAB068" if inset else "F5CE8A",
                    )
                )


@dataclass
class View:
    basis: np.ndarray
    origin: np.ndarray
    step: float
    w: int
    h: int

    @classmethod
    def camera(cls, recipe, size):
        k = size / max(recipe.w, recipe.h)
        w, h = round(recipe.w * k), round(recipe.h * k)
        return cls(
            frame(recipe.camera),
            np.array(recipe.camera.target),
            recipe.camera.span / h,
            w,
            h,
        )

    @classmethod
    def lamp(cls, light, bodies, size):
        basis = frame(light)
        points = transform(np.vstack([o.vertices for o in bodies]), basis.T)
        lo, hi = points.min(axis=0), points.max(axis=0)
        return cls(
            basis,
            ((lo + hi) / 2) @ basis,
            max(1e-5, max((hi - lo)[:2])) / (size - 6),
            size,
            size,
        )

    def project(self, world):
        x, y, z = np.moveaxis(transform(world - self.origin, self.basis.T), -1, 0)
        return x / self.step + self.w / 2 - 0.5, self.h / 2 - 0.5 - y / self.step, z

    def bounds(self, body):
        x, y, _ = self.project(body.vertices)
        return (
            max(0, int(np.floor(x.min())) - 2),
            max(0, int(np.floor(y.min())) - 2),
            min(self.w, int(np.ceil(x.max())) + 3),
            min(self.h, int(np.ceil(y.max())) + 3),
        )

    def grid(self, bounds):
        x, y, r, b = bounds
        return np.meshgrid(
            (np.arange(x, r) + 0.5 - self.w / 2) * self.step,
            (self.h / 2 - np.arange(y, b) - 0.5) * self.step,
            copy=False,
        )
