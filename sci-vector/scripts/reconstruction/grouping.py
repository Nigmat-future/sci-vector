"""Conservative grouping of paint on dense illustrated surfaces."""

from __future__ import annotations

import cv2
import numpy as np
from scipy.ndimage import find_objects

from .healing import heal
from .model import MAX_OBJECTS, Part
from .ownership import anchors, enclosed_groups, inside, protected_parts, shaded_groups


def lift_pointers(state):
    """Lift thin, separately drawn dark pointers embedded in a larger coloured fill."""
    dark = (state.rgb.max(2) < 110) & (state.original[:, :, 3] > 48)
    n, cc, stats, _ = cv2.connectedComponentsWithStats(dark.astype(np.uint8))
    if n > 4096:
        return
    counts = np.bincount(state.index.ravel(), minlength=state.next_key)
    cuts = np.zeros_like(state.index)
    budget = 0
    for k in np.flatnonzero(stats[1:, 4] >= 50) + 1:
        x, y, w, h, area = map(int, stats[k])
        if min(w, h) < 5 or max(w, h) < 30 or area > 4 * max(w, h) + 20:
            continue
        budget += w * h
        if budget > 4 * dark.size or len(state.parts) >= MAX_OBJECTS:
            break
        roi = np.s_[y : y + h, x : x + w]
        mask = cc[roi] == k
        owners = np.unique(state.index[roi][mask])
        if len(owners) != 1 or not owners[0] or counts[owners[0]] < 8 * area:
            continue
        if state.parts[int(owners[0])].lifted:
            continue
        depth = cv2.distanceTransform(np.pad(mask.astype(np.uint8), 1), cv2.DIST_L2, 5)[
            1:-1, 1:-1
        ]
        peak = float(depth.max())
        if not 2.1 <= peak <= 5:
            continue
        # A compact flare near one end distinguishes a pointer from an outline.
        rows, cols = np.nonzero(depth >= max(2, 0.76 * peak))
        if max(np.ptp(rows), np.ptp(cols)) > 4 * peak:
            continue
        pos, length = (cols.mean(), w) if w >= h else (rows.mean(), h)
        if min(pos, length - pos) > max(3.5 * peak, 0.22 * length):
            continue
        cuts[roi][mask] = state.add(Part("pointer", lifted=True))
    hit = cuts > 0
    if hit.any():
        state.rgb = heal(state.rgb, hit)
        state.under[hit] = state.index[hit]
        state.index[hit] = cuts[hit]


def _patch(hsv, point, radius, tolerance=20):
    """A bounded colour neighbourhood at a measured leader tip. No name by colour."""
    h, w = hsv.shape[:2]
    x, y = map(int, point)
    if not (0 <= x < w and 0 <= y < h):
        return None
    x0, y0 = max(0, x - radius), max(0, y - radius)
    roi = np.s_[y0 : y + radius + 1, x0 : x + radius + 1]
    tile = hsv[roi].astype(np.int16)
    hue, sat, value = hsv[y, x]
    if sat < 40 or value < 65:
        return None
    gap = abs(tile[:, :, 0] - hue)
    same = (np.minimum(gap, 180 - gap) <= tolerance) & (tile[:, :, 1] > 27)
    if tolerance < 20:
        same &= abs(tile[:, :, 1] - sat) <= 72
    joined = cv2.morphologyEx(
        same.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)
    )
    _, cc, stats, _ = cv2.connectedComponentsWithStats(joined)
    k = cc[y - y0, x - x0]
    u, v, dx, dy, area = stats[k]
    if (
        not k
        or area < 50
        or min(u, v) == 0
        or u + dx >= tile.shape[1]
        or v + dy >= tile.shape[0]
        or area < 0.30 * dx * dy
    ):
        return None
    return roi, cc == k


def _callouts(state, owners, counts, hsv, points, locked):
    """Collect all fragments in a distinct patch pointed to by one printed label."""
    radius = min(240, max(64, round(max(owners.shape) * 0.16)))
    tips = [
        s.stroke.tips[0]
        for s in state.parts.values()
        if s.stroke and len(s.stroke.tips) == 1
    ]
    for point in tips:
        competing = False
        # Nearby objects can share a hue. Require separation from competing tips.
        for tolerance in (20, 13):
            region = _patch(hsv, point, radius, tolerance)
            if region is None:
                continue
            roi, mask = region
            if inside(points, roi, mask) == 1:
                break
            competing = True
        else:
            continue
        support = np.bincount(owners[roi][mask], minlength=len(counts))
        # In a crowded patch keep large neighbours only when almost all of
        # their paint agrees with the narrower range around the selected tip.
        required = np.where(competing & (counts > mask.sum() * 0.2), 0.80, 0.60)
        keys = np.flatnonzero((support >= required * counts) & (support > 0))
        keys = [int(k) for k in keys if k and k not in locked]
        if len(keys) >= 2 and support[keys].sum() >= 0.70 * mask.sum():
            yield keys, "callout"


def _washes(state, owners, counts, regions):
    """A pale gradient spanning adjacent regions can be edited as one backing."""
    if not state.paper:
        return
    paper = np.array(list(bytes.fromhex(state.paper)), dtype=np.int16)
    if paper.min() < 225:
        return
    washes = []
    for key in np.flatnonzero(counts >= owners.size * 0.015):
        if not key or state.parts[key].lifted:
            continue
        roi = regions[key - 1]
        mask = owners[roi] == key
        rgb = state.rgb[roi]
        grad = cv2.morphologyEx(rgb, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
        samples = rgb[mask & (grad.max(2) <= 4)]
        if len(samples) < 0.8 * counts[key]:
            continue
        lo, hi = np.percentile(samples[::5], [10, 90], axis=0)
        if lo.min() < 175 or max(hi - lo) < 6 or max(abs(hi - paper)) > 46:
            continue
        colour = paper - lo
        for tone, keys in washes:
            if tone @ colour > 0.94 * np.linalg.norm(tone) * np.linalg.norm(colour):
                keys.append(int(key))
                break
        else:
            washes.append((colour, [int(key)]))
    for _, keys in washes:
        if len(keys) > 1:
            yield keys, "wash"


def _slivers(state, owners, counts, regions):
    """A short fringe can join an adjacent, larger patch of the same pigment."""
    for k in np.flatnonzero((counts > 0) & (counts <= 120)):
        if not k or state.parts[k].method not in ("neck", "paint"):
            continue
        row, col = regions[k - 1]
        if max(row.stop - row.start, col.stop - col.start) < 0.32 * counts[k]:
            continue
        roi = np.s_[
            max(0, row.start - 1) : row.stop + 1, max(0, col.start - 1) : col.stop + 1
        ]
        tile = owners[roi]
        hit = tile == k
        rim = (cv2.dilate(hit.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0) & ~hit
        neighbours = np.bincount(tile[rim])
        if not neighbours.size:
            continue
        target = int(neighbours.argmax())
        if (
            not target
            or counts[target] < 5 * counts[k]
            or neighbours[target] < 0.6 * rim.sum()
        ):
            continue
        rgb = state.rgb[roi]
        delta = np.median(rgb[hit], axis=0) - np.median(
            rgb[rim & (tile == target)], axis=0
        )
        if max(abs(delta)) <= 25:
            yield [target, int(k)], "fringe"


def group_paint(state):
    """Keep the fine partition for later correction and for native paint paths."""
    if len(state.parts) < 2:
        return
    owners = state.paint
    regions = find_objects(owners)
    counts = np.bincount(owners.ravel(), minlength=state.next_key)
    mapping = np.arange(len(counts), dtype=np.uint16)
    points = anchors(state)
    locked = protected_parts(state, owners, regions)

    def proposals():
        yield from enclosed_groups(state, owners, counts, regions, points)
        if len(state.parts) >= 32 or any(p.stroke for p in state.parts.values()):
            hsv = cv2.cvtColor(state.rgb, cv2.COLOR_RGB2HSV)
            yield from _callouts(state, owners, counts, hsv, points, locked)
            yield from shaded_groups(
                hsv, owners, counts, regions, points, locked, _patch
            )
            yield from _washes(state, owners, counts, regions)
            yield from _slivers(state, owners, counts, regions)

    groups = list(proposals())
    for keys, method in groups:
        if locked.intersection(keys):
            continue
        locked.update(keys)
        main = max(keys, key=counts.__getitem__)
        state.parts[main] = Part(method)
        mapping[keys] = main
        for key in keys:
            if key != main:
                del state.parts[key]
    if groups:
        state.index = mapping[state.index]
        state.under = mapping[state.under]
