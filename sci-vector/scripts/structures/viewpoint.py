"""Choose a camera by comparing coarse depth projections, without moving atoms."""

from __future__ import annotations

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from .selection import group_mask


def scan(model, groups, reference):
    """Sample 48 views. Prefer seeing all parts, especially smaller partners."""
    # Masking every part against an entire capsid would be quadratic.
    if len(groups) < 2 or len(groups) > 24 or len(model.xyz) > 150_000:
        return reference, 0
    picked = []
    for group in groups:
        indices = np.flatnonzero(group_mask(model, group))
        if not len(indices):
            return reference, 0
        picked.append(indices[:: max(1, (len(indices) + 2499) // 2500)])
    parts = np.repeat(np.arange(len(groups)), list(map(len, picked)))
    coords = reference.apply(model.xyz[np.concatenate(picked)])
    coords -= coords.mean(axis=0)
    scale = 59 / max(float(np.linalg.norm(coords, axis=1).max()), 1)
    brush = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    depth = np.empty((len(groups), 128, 128), dtype=np.float32)

    def score(rotation):
        x, y, z = (rotation.apply(coords) * scale).T
        depth.fill(-200)
        np.maximum.at(depth, (parts, (y + 64).astype(int), (x + 64).astype(int)), z)
        for grid in depth:
            cv2.dilate(grid, brush, dst=grid)
        owner = depth.argmax(0)
        occupied = depth.max(0) > -200
        area = np.bincount(owner[occupied], minlength=len(groups))
        fraction = area / np.maximum(1, (depth > -200).sum(axis=(1, 2)))
        # A buried ligand can stay occluded at every angle. Do not let it
        # cancel improvements for the rest of the structure.
        return int((area >= 16).sum()), float(np.log1p(area).sum() + 2 * fraction.sum())

    candidates = [Rotation.identity()] + [
        Rotation.from_euler("yx", [yaw, tilt], degrees=True)
        for yaw in range(0, 360, 45)
        for tilt in (-70, -35, 0, 25, 50, 75)
        if yaw or tilt
    ]
    return max(candidates, key=score) * reference, len(candidates)
