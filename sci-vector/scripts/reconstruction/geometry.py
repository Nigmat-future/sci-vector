"""Shape descriptions and straight-arrow proposals from visible geometry alone."""

from __future__ import annotations

import cv2
import numpy as np


def arrow(mask):
    """Check a level shaft, a single flare and a taper in the principal direction."""
    if max(mask.shape) < 18 or min(mask.shape) < 5 or mask.sum() > 125_000:
        return None
    yy, xx = np.nonzero(mask)
    pts = np.column_stack((xx, yy)).astype(np.float32)
    vx, vy, cx, cy = map(float, cv2.fitLine(pts, cv2.DIST_L2, 0, 0.01, 0.01).ravel())
    along = np.array([vx, vy])
    across = np.array([-vy, vx])
    u, v = ((pts - [cx, cy]) @ np.column_stack((along, across))).T
    length = float(np.ptp(u))
    if length < 16 or length < 1.9 * np.ptp(v):
        return None
    # Estimate the shaft thickness from pixel area per unit distance. A width
    # spike near just one end is necessary, but an arrowhead must taper too.
    norm = (u - u.min()) / length
    mid = (norm > 0.42) & (norm < 0.58)
    if not mid.any():
        return None
    midline = float(np.median(v[mid]))
    left, right = (
        np.max(abs(v[norm < 0.4] - midline)),
        np.max(abs(v[norm > 0.6] - midline)),
    )
    if left > right:
        u, along, norm = -u, -along, 1 - norm
        left, right = right, left
    shaft = (norm > 0.08) & (norm < 0.52)
    if not shaft.any():
        return None
    width = float(shaft.sum() / (length * 0.44))
    if np.percentile(abs(v[shaft] - midline), 95) > max(1.3, 0.68 * width):
        return None
    if right < max(2.2, 0.85 * width, 1.6 * left):
        return None
    head = (norm > 0.51) & (abs(v - midline) >= right * 0.85)
    if not head.any():
        return None
    basal = float(np.min(u[head]))
    depth = float(u.max() - basal)
    if (
        not 2 <= depth <= length * 0.49
        or np.max(abs(v[norm > 0.97] - midline)) > 0.8 * right
    ):
        return None
    shoulder = v[head] - midline
    if shoulder.min() > -0.7 * right or shoulder.max() < 0.7 * right:
        return None
    center = np.array([cx + 0.5, cy + 0.5]) + midline * across
    tail = center + (u.min() - 0.5) * along
    base = center + basal * along
    tip = center + (u.max() + 0.5) * along
    side = (right + 0.5) * across
    return {"tail": tail, "tip": tip, "base": base, "side": side, "width": width}


def endpoints(index, key, shape, offset):
    """Only name a neighbour if it lies just beyond an observed endpoint."""
    tail, tip = shape["tail"] + offset, shape["tip"] + offset
    along = (tip - tail) / np.linalg.norm(tip - tail)
    reach = min(
        90,
        max(16, np.linalg.norm(shape["side"]) * 3.0, np.linalg.norm(tip - tail) * 0.35),
    )

    def probe(point, direction):
        xy = np.floor(point + np.arange(0, reach + 1)[:, None] * direction).astype(int)
        for x, y in xy:
            if not (0 <= y < index.shape[0] and 0 <= x < index.shape[1]):
                return None
            other = int(index[y, x])
            if other and other != key:
                return other
        return None

    a, b = probe(tail, -along), probe(tip, along)
    return (a, b) if a != b else (None, None)


def occlusions(index, parts):
    """Suggest a review of aligned strips. Do not paint the gap or merge them."""
    for vertical in (False, True):
        field = index.T if vertical else index
        strips = []
        for key, part in parts.items():
            if part.method == "merge":
                continue
            x, y, r, b = part.box
            if vertical:
                x, y, r, b = y, x, b, r
            if 3 <= b - y and r - x >= 2.5 * (b - y):
                strips.append(
                    (x, r, (y + b) // 2, b - y, key, bytes.fromhex(part.color[1:]))
                )
        strips.sort()
        for i, (_, end, mid, thickness, key, rgb) in enumerate(strips):
            for start, _, center, width, other, tone in strips[i + 1 :]:
                if start - end > min(6 * thickness, field.shape[1] * 0.25):
                    break
                if (
                    start - end < 3
                    or abs(mid - center) > max(2, thickness * 0.16)
                    or not 0.8 <= width / thickness <= 1.25
                    or max(abs(a - b) for a, b in zip(rgb, tone)) > 20
                ):
                    continue
                gap = field[(mid + center) // 2, end:start]
                counts = np.bincount(gap)
                blocker = int(counts.argmax())
                if blocker and counts[blocker] >= 0.70 * len(gap):
                    yield key, other, blocker
                    break


def simple(mask):
    """A hole or clipped side rules out a complete oval."""
    h, w = mask.shape
    if mask.all():
        return "rectangle" if min(w, h) > 3 else "line"
    if min(h, w) < 5 or not 0.70 < mask.mean() < 0.86:
        return None
    y, x = np.ogrid[:h, :w]
    expect = ((2 * x + 1) / w - 1) ** 2 + ((2 * y + 1) / h - 1) ** 2
    if np.any((expect < 0.80) & ~mask):
        return None
    if np.count_nonzero((expect <= 1) ^ mask) < max(4, 0.035 * mask.size):
        return "circle" if abs(w - h) < 0.065 * max(w, h) else "ellipse"
    return None


def describe(mask):
    kind = simple(mask)
    if kind:
        return kind, None
    candidate = arrow(mask)
    if candidate is not None:
        return "arrow candidate", candidate
    contours, hierarchy = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE
    )
    if len(contours) > 1:
        if len(contours) == 2 and hierarchy[0, 1, 3] == 0:
            return "ring" if cv2.contourArea(
                contours[1]
            ) > 0.25 * mask.size else "contour", None
        return "compound contour", None
    contour = contours[0]
    box = cv2.minAreaRect(contour)[1]
    if max(box) >= max(8, min(box) * 6):
        return "line", None
    hull = cv2.convexHull(contour, returnPoints=False)
    if len(hull) >= 3 and len(contour) > 3 and min(mask.shape) > 10:
        # Raster self-contacts can make the hull indices non-monotone.
        try:
            defects = cv2.convexityDefects(contour, hull)
        except cv2.error:
            defects = None
        if defects is not None:
            deep = (defects.reshape(-1, 4)[:, 3] / 256 > max(mask.shape) * 0.11).sum()
            if deep == 3 and mask.mean() < 0.56:
                return "branched shape", None
    return "contour", None
