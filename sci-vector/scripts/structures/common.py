"""Tones, page colours and the small helpers shared by every look."""

from __future__ import annotations

import cv2
import numpy as np

from .surface import SIDE, Density, blur, dilate, erode

PAPER = {
    "ribbon": "F7F4EE",
    "cutout": "F7F4EE",
    "layered": "FAF2DF",
    "porcelain": "F2F1EB",
    "facets": "F3F0F8",
    "pattern": "FBF7EF",
    "embroidery": "F6EFE2",
    "atoms": "F4F6F8",
    "mesh": "F6F8FB",
    "bricks": "FFF6DC",
    "engraving": "FBFAF6",
    "darkfield": "0B1220",
}
TONES = {
    "ink": "34507A",
    "steel": "5477A3",
    "clay": "D0705A",
    "ochre": "E9B872",
    "sage": "8FB0A0",
    "blush": "E3B7AE",
    "stone": "B9B2A6",
}


def place(ops, box):
    k = box.w / SIDE
    return [(op[0], *((box.x + x * k, box.y + y * k) for x, y in op[1:])) for op in ops]


def add(layer, name, ops, box, *, fill=None, stroke=None, width=1.0, opacity=1.0):
    if ops:
        layer.path(name, place(ops, box), fill, stroke, width * box.w / SIDE, opacity)


def stack(parts, scale):
    """Depth of every part, the visible owner of each pixel and the front depth."""
    level = 0.021
    depths, owner = [], np.zeros((SIDE, SIDE), np.int32)
    for i, p in enumerate(parts):
        depth = (
            Density(p.points, p.sigma, scale, level, weight=p.weight).relief().place()
        )
        depths.append(depth)
        if not i:
            front = depth.copy()
        else:
            owner[depth > front] = i
            np.maximum(front, depth, out=front)
    return depths, owner, front


def folds(depth, mask, jump=38.0, reach=80):
    """Long edges where a part passes in front of itself. Short nicks are dropped."""
    dx = np.abs(np.diff(depth, axis=1, prepend=depth[:, :1]))
    dy = np.abs(np.diff(depth, axis=0, prepend=depth[:1]))
    edge = dilate(((dx > jump) | (dy > jump)) & erode(mask, 5), 3)
    count, label, stats, _ = cv2.connectedComponentsWithStats(edge.astype(np.uint8))
    size = np.hypot(stats[:, cv2.CC_STAT_WIDTH], stats[:, cv2.CC_STAT_HEIGHT])
    size[0] = 0
    return (size > reach)[label] if count > 1 else np.zeros_like(mask)


def pieces(mask, least):
    """Remove slivers that would print as crumbs."""
    count, label, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    keep = stats[:, cv2.CC_STAT_AREA] >= least
    keep[0] = False
    return keep[label] if count > 1 else np.zeros_like(mask)


def occlusion(front, seen, radius, reach):
    """Darken pixels that sit below their neighbourhood."""
    floor = float(np.percentile(front[seen], 3)) if seen.any() else 0
    around = blur(np.where(seen, front, floor), radius)
    return np.clip((around - front) / reach, 0, 1)


def layer(scene, key, label, box, prefix):
    return scene.layer(prefix + key, "node", label, box)
