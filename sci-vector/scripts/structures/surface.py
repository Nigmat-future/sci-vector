"""Turn projected atoms into depth fields and depth fields into Bezier outlines.

Everything here works in style units: a square canvas 720 units wide in which
stroke pitch, smoothing and gaps keep the same size for every molecule. A tRNA
and a ribosome therefore share one visual grain, and larger assemblies are
smoothed more in Angstrom. The surfaces are smoothed envelopes of deposited
atoms, never a substitute for a solvent-accessible surface.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter

SIDE = 720
VOXEL = 5.3  # style units, the pitch of the density grid
EMPTY = -1e4


@dataclass
class Part:
    """One selectable object: atoms in style units, x right, y down, z to viewer."""

    key: str
    label: str
    tone: str
    points: np.ndarray
    sigma: float  # style units
    nucleic: bool = False
    fold: tuple[str, ...] = ()  # tones of helices, strands and loops
    chains: list = field(default_factory=list)  # backbones, for the ribbon look
    molecules: list = field(default_factory=list)  # ligands, for the ribbon look
    weight: float = 1.0
    guide: np.ndarray | None = None
    element: np.ndarray | None = None  # chemical element of each point
    overlay: bool = False


@dataclass
class Relief:
    """Depth of one part inside a crop of the canvas."""

    x: int
    y: int
    z: np.ndarray
    hit: np.ndarray

    def place(self, fill=EMPTY):
        """Paste the crop on the full canvas."""
        full = np.full((SIDE, SIDE), fill, np.float32)
        h, w = self.z.shape
        y0, x0 = max(0, self.y), max(0, self.x)
        y1, x1 = min(SIDE, self.y + h), min(SIDE, self.x + w)
        if y1 > y0 and x1 > x0:
            crop = np.s_[y0 - self.y : y1 - self.y, x0 - self.x : x1 - self.x]
            full[y0:y1, x0:x1] = np.where(self.hit[crop], self.z[crop], fill)
        return full


class Density:
    """Gaussian density of a point set on a grid cropped to its own bounds."""

    def __init__(self, points, sigma, scale, level, *, weight=1.0):
        pad = 3.2 * sigma + 2 * VOXEL
        self.origin = np.floor((points.min(0) - pad) / VOXEL)
        count = np.ceil((points.max(0) + pad) / VOXEL) - self.origin
        if not (count <= 2048).all() or np.prod(count) > 18_000_000:
            from .cif import StructureError

            raise StructureError(
                "This view needs too large a density grid. Turn the structure or use ribbon."
            )
        shape = tuple(count[::-1].astype(int))
        index = np.floor(points / VOXEL - self.origin).astype(int)
        flat = np.ravel_multi_index((index[:, 2], index[:, 1], index[:, 0]), shape)
        grid = np.bincount(flat, minlength=int(np.prod(shape))).reshape(shape)
        self.grid = gaussian_filter(
            grid.astype(np.float32), sigma / VOXEL, truncate=3.2, mode="constant"
        )
        # Level is in heavy atoms per cubic Angstrom. Thin features lose density
        # when a large assembly is smoothed, so the level also follows the peak.
        volume = (VOXEL / scale) ** 3 / weight
        dense = self.grid[self.grid > 0.004 * volume]
        peak = float(np.percentile(dense, 99)) if len(dense) else 0
        self.level = max(1e-6, min(level * volume, 0.42 * peak))
        self.x, self.y = (int(np.floor(v * VOXEL)) for v in self.origin[:2])
        self.w = int(np.ceil(shape[2] * VOXEL)) + 1
        self.h = int(np.ceil(shape[1] * VOXEL)) + 1
        yy, xx = np.mgrid[0 : self.h, 0 : self.w].astype(np.float32)
        self._mx = ((xx + self.x + 0.5) / VOXEL - self.origin[0] - 0.5).astype(
            np.float32
        )
        self._my = ((yy + self.y + 0.5) / VOXEL - self.origin[1] - 0.5).astype(
            np.float32
        )

    def section(self, k):
        """One z section, resampled to a unit pixel pitch."""
        return cv2.remap(
            self.grid[k],
            self._mx,
            self._my,
            cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_CONSTANT,
        )

    def sections(self):
        """Depths and indices that hold any density above the level."""
        used = np.flatnonzero((self.grid > self.level).any((1, 2)))
        return [(int(k), (k + 0.5 + self.origin[2]) * VOXEL) for k in used]

    def relief(self):
        z = np.full((self.h, self.w), EMPTY, np.float32)
        hit = np.zeros(z.shape, bool)
        above = np.zeros(z.shape, np.float32)
        for k, depth in reversed(self.sections()):
            here = self.section(k)
            new = (here > self.level) & ~hit
            part = (here - self.level) / np.maximum(here - above, 1e-9)
            z[new] = (depth + VOXEL * np.clip(part, 0, 1))[new]
            hit |= new
            above = here
        return Relief(self.x, self.y, z, hit)


def blur(field, sigma):
    return cv2.GaussianBlur(field.astype(np.float32), (0, 0), sigma)


def blur_inside(field, mask, sigma):
    """Blur without mixing in values from outside the mask."""
    return blur(np.where(mask, field, 0), sigma) / (blur(mask, sigma) + 1e-6)


def slopes(field):
    return (
        cv2.Sobel(field.astype(np.float32), cv2.CV_32F, 1, 0) / 8,
        cv2.Sobel(field.astype(np.float32), cv2.CV_32F, 0, 1) / 8,
    )


def normals(depth, mask, sigma):
    field = blur_inside(depth, mask, sigma)
    gx, gy = slopes(np.where(mask, field, blur(field, sigma)))
    n = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def erode(mask, size):
    return cv2.erode(mask.astype(np.uint8), np.ones((size, size), np.uint8)) > 0


def dilate(mask, size):
    return cv2.dilate(mask.astype(np.uint8), np.ones((size, size), np.uint8)) > 0


def _bezier(points):
    """Closed Catmull-Rom curve with clamped handles."""
    before, after = np.roll(points, 1, 0), np.roll(points, -1, 0)
    tangent = (after - before) / 6
    span = np.linalg.norm(after - points, axis=1)
    out, back = tangent.copy(), np.roll(tangent, -1, 0).copy()
    for handle in (out, back):
        size = np.linalg.norm(handle, axis=1)
        clamp = np.minimum(1, span / 3 / np.maximum(size, 1e-9))
        handle *= clamp[:, None]
    a, b = points + out, after - back
    ops = [("M", tuple(map(float, points[0])))]
    ops += [
        ("C", tuple(map(float, p)), tuple(map(float, q)), tuple(map(float, r)))
        for p, q, r in zip(a, b, after)
    ]
    return ops + [("Z",)]


def trace(field, *, up=2, area=6.0, tolerance=0.18, offset=(0, 0)):
    """Contours of `field > 0` as a list of regions, each with its own holes.

    OpenCV winds holes against their outline, so the ops fill correctly with
    the non-zero rule used by SVG and PDF and the even-odd rule of PowerPoint.
    """
    low = float(field.min())
    padded = np.pad(field.astype(np.float32), 2, constant_values=min(low, -1e-3))
    large = cv2.resize(padded, None, fx=up, fy=up, interpolation=cv2.INTER_LINEAR)
    found, tree = cv2.findContours(
        (large > 0).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE
    )
    regions, index = {}, {}
    for i, contour in enumerate(found):
        if cv2.contourArea(contour) < area * up * up:
            continue
        q = contour[:, 0, :].astype(np.float32)
        if len(q) > 12:
            kernel = np.array([1, 4, 6, 4, 1], np.float32) / 16
            q = np.stack(
                [
                    np.convolve(np.r_[q[-2:, j], q[:, j], q[:2, j]], kernel, "valid")
                    for j in (0, 1)
                ],
                1,
            )
        q = cv2.approxPolyDP(q[:, None].astype(np.float32), tolerance * up, True)[:, 0]
        if len(q) < 3:
            continue
        ops = _bezier((q + 0.5) / up - 2 + np.array(offset))
        parent = tree[0][i][3]
        if parent < 0:
            regions[i] = [ops]
        else:
            index.setdefault(parent, []).append(ops)
    for parent, holes in index.items():
        if parent in regions:
            regions[parent] += holes
    return [[op for path in paths for op in path] for paths in regions.values()]


def outline(mask, sigma=1.0, **options):
    """Smooth the staircase of a pixel mask before tracing it."""
    return trace(blur(mask, sigma) - 0.5, **options)


def merge(regions):
    return [op for region in regions for op in region]
