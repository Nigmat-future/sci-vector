"""Reunite paint fragments only where the image supports a common silhouette."""

from __future__ import annotations

import cv2
import numpy as np

from .geometry import arrow, dot_leader, simple, straight_line


def protected_parts(state, owners, regions):
    """Keep uncertain text, routes, and individual symbols out of colour unions."""
    locked = {
        k
        for k, part in state.parts.items()
        if part.lifted or part.method in ("texture", "wash", "frame")
    }
    for word in state.rejected:
        x, y, r, b = word["box"]
        for k in np.unique(owners[max(y, 0) : b, max(x, 0) : r]):
            if k:
                rows, cols = regions[k - 1]
                width, height = cols.stop - cols.start, rows.stop - rows.start
                if height <= 2 * (b - y) and width <= 2 * (r - x):
                    locked.add(int(k))
    budget = 0
    for k, roi in enumerate(regions, 1):
        if roi is None or k in locked:
            continue
        tile = owners[roi]
        budget += tile.size
        if budget > 8 * owners.size:
            locked.add(k)
            continue
        mask = tile == k
        if straight_line(mask) or dot_leader(mask) or arrow(mask):
            locked.add(k)
    return locked


def anchors(state):
    """Distinct targets, including the individual ends of a forked leader."""
    return [
        point
        for part in state.parts.values()
        if part.stroke
        for point in part.stroke.tips
    ] + [
        ((x + r) / 2, (y + b) / 2)
        for word in state.labels
        for x, y, r, b in [word["box"]]
    ]


def inside(points, roi, mask):
    """Count observed anchor points in the silhouette, not its bounding box."""
    rows, cols = roi
    return sum(
        0 <= (i := int(y) - rows.start) < mask.shape[0]
        and 0 <= (j := int(x) - cols.start) < mask.shape[1]
        and bool(mask[i, j])
        for x, y in points
    )


def enclosed_groups(state, owners, counts, regions, points):
    """Find separate painted interiors surrounded on all sides by a dark keyline."""
    dark = (state.rgb.max(2) <= 120) & (owners != 0)
    if not dark.any():
        return
    n, cc, stats, _ = cv2.connectedComponentsWithStats(
        (~dark).astype(np.uint8), connectivity=4
    )
    if n > 4096:
        return
    height, width = owners.shape
    budget = 0
    for k in np.flatnonzero(stats[1:, 4] >= 180) + 1:
        x, y, w, h, area = map(int, stats[k])
        short = min(w, h)
        if (
            min(x, y, width - x - w, height - y - h) <= 0
            or short < 12
            or area < 0.45 * w * h
            or max(w, h) > 4 * short
        ):
            continue
        pad = min(12, max(3, round(short * 0.12)))
        roi = np.s_[max(0, y - pad) : y + h + pad, max(0, x - pad) : x + w + pad]
        budget += owners[roi].size
        if budget > 4 * owners.size:
            break
        opening = cc[roi] == k
        tile = owners[roi]
        support = np.bincount(tile[opening], minlength=len(counts))
        if support[0] > 0.05 * area or inside(points, roi, opening) > 1:
            continue
        # Permit a narrow painted border to belong to either fill. A wide
        # surrounding body or a wire extending beyond the frame must stay out.
        band = cv2.dilate(
            opening.astype(np.uint8), np.ones((2 * pad + 1,) * 2, np.uint8)
        )
        rim = dark[roi] & (band > 0)
        local = support + np.bincount(tile[rim], minlength=len(counts))
        support[0] = 0
        members = np.flatnonzero((support > 0) & (local >= 0.96 * counts)).tolist()
        if not members or support[members].sum() < 0.93 * area:
            continue
        # Keep compact insets independent even for pixelated circles that
        # do not quite fit the renderer's ideal ellipse.
        edge_pixels = cv2.erode(opening.astype(np.uint8), np.ones((3, 3), np.uint8))
        inner = np.bincount(tile[edge_pixels > 0], minlength=len(counts))
        if any(
            support[j] == counts[j]
            and counts[j] < 0.55 * area
            and inner[j] == counts[j]
            and (
                counts[j] > 0.62 * owners[regions[j - 1]].size
                or simple(owners[regions[j - 1]] == j)
            )
            for j in members
        ):
            continue
        # Only a distinct rim that follows most of the opening may join it.
        edge = cv2.dilate(opening.astype(np.uint8), np.ones((3, 3), np.uint8))
        border = tile[(edge > 0) & rim]
        if border.size:
            j = int(np.bincount(border).argmax())
            if not support[j] and local[j] == counts[j] and (border == j).mean() >= 0.8:
                members.append(j)
        if len(members) >= 2:
            yield members, "enclosure"


def shade_seeds(owners, counts, regions, locked):
    """Sample broad interiors, with a bound on total search area in busy scenes."""
    budget = 0
    for k in np.argsort(-counts):
        if counts[k] < 450:
            break
        if not k or k in locked:
            continue
        roi = regions[k - 1]
        tile = owners[roi]
        span = max(tile.shape)
        if min(tile.shape) < 12 or span > 320 or counts[k] < 0.18 * tile.size:
            continue
        radius = min(240, max(64, span + 16))
        budget += (2 * radius + 1) ** 2
        if budget > 8 * owners.size:
            break
        depth = cv2.distanceTransform(
            np.pad((tile == k).astype(np.uint8), 1), cv2.DIST_L2, 5
        )[1:-1, 1:-1]
        y, x = np.unravel_index(depth.argmax(), depth.shape)
        if depth[y, x] >= 6:
            yield k, (x + roi[1].start, y + roi[0].start), radius


def shaded_groups(hsv, owners, counts, regions, points, locked, patch):
    """An unlabelled patch needs strong support from shape as well as shading."""
    used = set()
    for key, seed, radius in shade_seeds(owners, counts, regions, locked):
        if key in used:
            continue
        region = patch(hsv, seed, radius)
        if region is None:
            continue
        roi, mask = region
        if inside(points, roi, mask):
            continue
        tile = owners[roi]
        support = np.bincount(tile[mask], minlength=len(counts))
        keys = np.flatnonzero((support >= 0.8 * counts) & (support > 0)).tolist()
        if (
            key not in keys
            or not 2 <= len(keys) <= 16
            or 0 in keys
            or locked.intersection(keys)
            or support[keys].sum() < 0.90 * mask.sum()
            or support[keys].sum() < 0.94 * counts[keys].sum()
        ):
            continue
        body = np.isin(tile, keys)
        contours, _ = cv2.findContours(
            body.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        if len(contours) != 1:
            continue
        contour = contours[0]
        x, y, w, h = cv2.boundingRect(contour)
        if (
            min(x, y) == 0
            or x + w == body.shape[1]
            or y + h == body.shape[0]
            or body.sum() < 0.52 * w * h
            or cv2.contourArea(contour)
            < 0.86 * cv2.contourArea(cv2.convexHull(contour))
        ):
            continue
        # Never undo a neck split of similar adjacent lobes. The smaller
        # pieces must be irregular, not independent dots or labelled boxes.
        if any(simple(owners[regions[j - 1]] == j) for j in keys):
            continue
        from .partition import necks

        if necks(body[y : y + h, x : x + w]) is None:
            used.update(keys)
            yield keys, "shading"
