"""Use measured openings and outlines to separate linked and multicolour shapes."""

from __future__ import annotations

import cv2
import numpy as np
from scipy.ndimage import find_objects

from .geometry import simple

CROSS = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))


def measure_frames(mask):
    """Measure thin closed frames even when wires touch their outer edges."""
    h, w = mask.shape
    if min(h, w) < 16 or mask.all():
        return None
    n, holes, stats, _ = cv2.connectedComponentsWithStats((~mask).astype(np.uint8))
    if not 2 <= n <= 512:
        return None
    # Reject non-geometric cavities and junctions without a consistent rim.
    # Padding supplies the outside of this connected component at tight crops.
    lut = np.zeros(n, np.uint16)
    widths = [0.0]
    budget = 0
    for i in np.flatnonzero(stats[1:, 4] >= 100) + 1:
        x, y, dx, dy, area = map(int, stats[i])
        if (
            min(x, y, w - x - dx, h - y - dy) < 1
            or min(dx, dy) < 12
            or area < 0.7 * dx * dy
        ):
            continue
        pad = min(40, min(dx, dy) // 2)
        window = np.s_[max(0, y - pad) : y + dy + pad, max(0, x - pad) : x + dx + pad]
        budget += mask[window].size
        if budget > 8 * mask.size:
            return None
        if not simple(holes[y : y + dy, x : x + dx] == i):
            continue
        opening = holes[window] == i
        rim = opening & (cv2.erode(opening.astype(np.uint8), CROSS) == 0)
        solid = (mask[window] | opening).astype(np.uint8)
        depth = cv2.distanceTransform(np.pad(solid, 1), cv2.DIST_L2, 5)[1:-1, 1:-1]
        samples = depth[rim]
        thickness = float(np.median(samples))
        if (
            thickness >= pad
            or (abs(samples - thickness) <= max(1.25, thickness * 0.20)).mean() < 0.78
        ):
            continue
        lut[i] = len(widths)
        widths.append(thickness + 0.45)
    if len(widths) == 1:
        return None
    seeds = lut[holes]
    distance, labels = cv2.distanceTransformWithLabels(
        (seeds == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_CCOMP
    )
    # The distance transform and connected components may number regions
    # differently. Always use the observed holes as the lookup key.
    keys = np.zeros(int(labels.max()) + 1, np.uint16)
    hit = seeds > 0
    keys[labels[hit]] = seeds[hit]
    zones = keys[labels]
    remaining = mask & (distance > np.asarray(widths)[zones])
    zones[~mask] = 0
    # A small terminal with a single thin stem is useful as one unit. Cut
    # that stem at the first broad body, only when it stays straight and
    # touches exactly one terminal. Large hollow nodes stay independent.
    if (
        remaining.any()
        and max(widths) >= 4
        and np.any((lut > 0) & (stats[:, 2:4].max(1) <= 5 * np.asarray(widths)[lut]))
    ):
        _terminal_stems(mask, zones, remaining, widths, stats, lut)
    return zones, remaining


def _terminal_stems(mask, zones, remaining, widths, stats, lut):
    """Extend compact terminals to include their visible straight stems."""
    radius = round(max(widths))
    disk = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1,) * 2)
    broad = cv2.morphologyEx(
        mask.astype(np.uint8),
        cv2.MORPH_OPEN,
        disk,
        borderType=cv2.BORDER_CONSTANT,
        borderValue=0,
    )
    leads = remaining & (broad == 0)
    n, bits, extents, _ = cv2.connectedComponentsWithStats(leads.astype(np.uint8))
    if 1 < n <= 256:
        for i in np.flatnonzero(extents[1:, 4] >= 32) + 1:
            x, y, dx, dy, area = map(int, extents[i])
            if (
                max(dx, dy) < 4 * min(dx, dy)
                or area < dx * dy * 0.82
                or min(dx, dy) > radius * 1.5
            ):
                continue
            roi = np.s_[max(0, y - 1) : y + dy + 1, max(0, x - 1) : x + dx + 1]
            line = bits[roi] == i
            border = cv2.dilate(line.astype(np.uint8), CROSS) > 0
            adjacent = np.unique(zones[roi][border & ~remaining[roi] & mask[roi]])
            if len(adjacent) != 1 or (len(widths) > 2 and not broad[roi][border].any()):
                continue
            key = int(adjacent[0])
            dims = stats[np.flatnonzero(lut == key)[0], 2:4]
            if max(dims) <= 5 * widths[key]:
                zones[roi][line] = key
                remaining[roi][line] = False


def group_fills(mask, rgb, zones):
    """Keep multiple paints within the same measured, closed silhouette together."""
    if rgb is None or zones.max() <= 1 or min(mask.shape) < 16:
        return zones
    sizes = np.bincount(zones.ravel())
    h, w = mask.shape
    # JPEG can break one outline into many little arcs. Do not make each
    # one an object when a single regular body owns the complete interior.
    main = 1 + int(sizes[1:].argmax())
    if sizes[main] >= 0.80 * mask.sum() and simple(mask):
        depth = cv2.distanceTransform(np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5)
        if (zones[depth[1:-1, 1:-1] > min(12, min(w, h) * 0.12)] == main).all():
            return mask.astype(np.uint16)
    value = rgb.max(2)
    dark = int(value[mask].min())
    if dark > 160 or int(value[mask].max()) - dark < 48:
        return zones
    border = mask & (value <= dark + 24)
    n, holes, stats, _ = cv2.connectedComponentsWithStats((~border).astype(np.uint8))
    if n > 512:
        return zones
    mapping = np.arange(len(sizes), dtype=np.uint16)
    rim_area, ink_area = int(border.sum()), int(mask.sum())
    budget = 0
    for i in np.flatnonzero(stats[1:, 4] >= 120) + 1:
        x, y, dx, dy, area = map(int, stats[i])
        if min(x, y, w - x - dx, h - y - dy) < 1 or min(dx, dy) < 10:
            continue
        budget += dx * dy
        if budget > 6 * mask.size:
            break
        roi = np.s_[y : y + dy, x : x + dx]
        opening = holes[roi] == i
        if mask[roi][opening].mean() < 0.93:
            continue
        kind = simple(opening)
        # One outlined symbol can have a thick, non-rectangular border.
        # The opening must be compact and span the body in both directions.
        counts = np.bincount(zones[roi][opening], minlength=len(sizes))
        members = (
            np.flatnonzero((counts[1:] > 0) & (counts[1:] >= 0.60 * sizes[1:])) + 1
        )
        # A regular inset on a solid panel is independently selectable.
        # Only reunite irregular fragments sharing an enclosing keyline.
        regions = find_objects(zones[roi])
        if any(
            counts[j] == sizes[j]
            and sizes[j] < 0.5 * area
            and simple(zones[roi][regions[j - 1]] == j)
            for j in members
        ):
            continue
        if (
            dx > w * 0.54
            and dy > h * 0.54
            and rim_area >= 0.6 * (ink_area - area)
            and counts[1:].max() >= 0.84 * area
        ):
            if not kind:
                contours, _ = cv2.findContours(
                    opening.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
                )
                if (
                    len(contours) != 1
                    or len(cv2.approxPolyDP(contours[0], 1.5, True)) != 3
                ):
                    continue
            return mask.astype(np.uint16)
        if kind not in ("circle", "ellipse", "rounded rectangle", "rectangle"):
            continue
        if len(members) < 2 or counts[members].sum() < area * 0.92:
            continue
        mapping[members] = members[0]
    if len(np.unique(mapping)) == len(mapping):
        return zones
    return np.searchsorted(np.unique(mapping), mapping)[zones].astype(np.uint16)
