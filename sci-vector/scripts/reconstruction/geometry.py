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
    # A tip touching an outline can look blunt after the frame is removed.
    # Only reject a short head as a dot when the disk and stem both fit.
    if depth < 1.7 * right and dot_leader(mask) is not None:
        return None
    # A wire ending in a hollow terminal can have the same width profile
    # as an arrow. Its head is open and must stay a contour.
    contours, hierarchy = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE
    )
    if any(
        row[3] >= 0 and cv2.contourArea(c) > max(6, right * depth * 0.08)
        for c, row in zip(contours, hierarchy[0])
    ):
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


def continues(rgb, mask, offset, tip, along, width):
    """Whether the ink of a cut stroke runs on through the shape that cuts it.

    The piece beside the label then ends at a crossing, not at the thing it names.
    """
    y, x = np.nonzero(mask)
    ink = np.median(rgb[y + offset[1], x + offset[0]], axis=0)
    h, w = rgb.shape[:2]
    across = np.array([-along[1], along[0]])
    steps = np.arange(1, 1 + max(24, 8 * width))
    side = width / 2 + 3

    def tone(shift):
        u, v = np.floor(tip + steps[:, None] * along + shift * across).astype(int).T
        ok = (u >= 0) & (v >= 0) & (u < w) & (v < h)
        near = np.zeros(len(steps), bool)
        near[ok] = np.abs(rgb[v[ok], u[ok]].astype(np.int16) - ink).max(1) <= 48
        return near

    line = tone(0) | tone(1) | tone(-1)
    alone = line & ~tone(side) & ~tone(-side)
    # Start at the crossing. A solid target of the same ink is wide on both sides.
    return bool(alone[:16].sum() >= 10 or alone.sum() >= 0.6 * len(steps))


def straight_line(mask):
    """Return the ends and width of an unbranched narrow stroke, in pixel units."""
    if max(mask.shape) < 16 or not 8 <= mask.sum() <= 32000:
        return None
    y, x = np.nonzero(mask)
    points = np.column_stack((x, y)).astype(np.float32)
    vx, vy, cx, cy = cv2.fitLine(points, cv2.DIST_L2, 0, 0.01, 0.01).ravel()
    center = np.array([cx, cy]) + 0.5
    along = np.array([vx, vy])
    projected, cross = ((points + 0.5 - center) @ [[vx, -vy], [vy, vx]]).T
    length = float(np.ptp(projected)) + 1
    width = len(points) / length
    if (
        length < max(16, 6 * width)
        or width > 12
        or np.max(abs(cross)) > 0.65 * width + 0.75
    ):
        return None
    occupied = np.bincount((projected - projected.min()).astype(int)) > 0
    if np.any(~occupied[1:] & ~occupied[:-1]):
        return None
    return (
        center + along * (projected.min() - 0.5),
        center + along * (projected.max() + 0.5),
        width,
    )


def dot_leader(mask):
    """Detect a straight callout with one solid round end, without a direction."""
    if max(mask.shape) < 28 or min(mask.shape) < 6 or not 45 <= mask.sum() < 15000:
        return None
    depth = cv2.distanceTransform(np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5)[
        1:-1, 1:-1
    ]
    radius = float(depth.max())
    if not 2.8 <= radius <= min(16, max(mask.shape) / 4):
        return None
    y, x = np.nonzero(depth >= radius * 0.87)
    if np.ptp(y) > radius or np.ptp(x) > radius:
        return None
    center = np.array([x.mean(), y.mean()]) + 0.5
    v, u = np.ogrid[: mask.shape[0], : mask.shape[1]]
    radial = np.hypot(u + 0.5 - center[0], v + 0.5 - center[1])
    line = straight_line(mask & (radial > radius + 1.1))
    if line is None:
        return None
    p, q, width = line
    if np.linalg.norm(p - center) < np.linalg.norm(q - center):
        p, q = q, p
    axis = (q - p) / np.linalg.norm(q - p)
    gap = abs((center - q) @ [-axis[1], axis[0]])
    edge = (radial <= radius + 1.1) & (radial > radius)
    if (
        abs(np.linalg.norm(q - center) - radius) > 2.3
        or gap > 1.5
        or width > radius * 0.85
        or not edge.any()
        or mask[edge].mean() > 0.70
    ):
        return None
    return p, center, radius, width


def occlusions(index, parts):
    """Suggest a review of aligned strips. Do not paint the gap or merge them."""
    for vertical in (False, True):
        field = index.T if vertical else index
        strips = []
        for key, part in parts.items():
            if part.method in ("merge", "gather", "texture", "wash") or part.lifted:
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


def corner_radius(mask):
    """Fit a rounded box to the visible corners, rejecting holes and cut sides."""
    h, w = mask.shape
    missing = mask.size - int(mask.sum())
    if min(h, w) < 12 or missing < 8 or missing > (min(w, h) ** 2) * 0.23:
        return None
    # Four square corners minus a disk. The area determines a candidate,
    # but every non-corner pixel and all four arcs must support the fit.
    radius = min(min(h, w) / 2, np.sqrt(missing / (4 - np.pi)))
    margin = min(int(np.ceil(radius)), min(w, h) // 2)
    if not mask[margin : h - margin].all() or not mask[:, margin : w - margin].all():
        return None
    side = np.maximum(0, radius - np.arange(margin) - 0.5)
    dist = np.hypot(side[:, None], side[None, :])
    for corner in (mask, mask[::-1], mask[:, ::-1], mask[::-1, ::-1]):
        measured = corner[:margin, :margin]
        mismatch = (dist <= radius) ^ measured
        if mismatch.sum() > radius or np.any(mismatch & (abs(dist - radius) > 1.2)):
            return None
    return float(radius)


def simple(mask):
    """A hole or clipped side rules out a complete oval."""
    h, w = mask.shape
    if mask.all():
        return "rectangle" if min(w, h) > 3 else "line"
    if (
        min(w, h) >= 12
        and mask.size - int(mask.sum()) <= min(w, h) * 0.10
        and mask[1:-1, 1:-1].all()
    ):
        return "rectangle"
    if mask.mean() > 0.82 and corner_radius(mask) is not None:
        return "rounded rectangle"
    if min(h, w) < 5 or not 0.70 < mask.mean() < 0.86:
        return None
    y, x = np.ogrid[:h, :w]
    expect = ((2 * x + 1) / w - 1) ** 2 + ((2 * y + 1) / h - 1) ** 2
    if np.any((expect < 0.80) & ~mask):
        return None
    if np.count_nonzero((expect <= 1) ^ mask) < max(
        4, 0.5 * (w + h), 0.035 * mask.size
    ):
        return "circle" if abs(w - h) < 0.065 * max(w, h) else "ellipse"
    return None


def describe(mask):
    kind = simple(mask)
    if kind:
        return kind, None
    if dot_leader(mask) is not None:
        return "dot leader", None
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
