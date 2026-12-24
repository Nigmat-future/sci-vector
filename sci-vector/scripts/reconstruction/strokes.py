"""Straight, dark pointers that touch end bars or cross another painted surface."""

from __future__ import annotations

import cv2
import numpy as np

from .geometry import arrow, dot_leader


def _same_fill(zones, rgb, start, center, radius, width):
    """Pair flat paints observed on opposite sides of a measured callout."""
    length = np.linalg.norm(center - start)
    axis = (center - start) / length
    normal = np.array([-axis[1], axis[0]])
    line = start + np.outer(np.arange(length - radius - 2), axis)
    offset = normal * (width / 2 + 2)
    a, b = (np.floor(line + shift).astype(int) for shift in (offset, -offset))
    limits = zones.shape[::-1]
    valid = ((a >= 0) & (a < limits) & (b >= 0) & (b < limits)).all(1)
    left, right = tuple(a[valid].T[::-1]), tuple(b[valid].T[::-1])
    i, j = zones[left], zones[right]
    equal = np.max(abs(rgb[left].astype(np.int16) - rgb[right]), axis=1) <= 8
    take = (i != j) & (i != 0) & (j != 0) & equal & (rgb[left].max(1) > 90)
    if take.sum() < 12:
        return
    pairs, counts = np.unique(
        np.column_stack((i[take], j[take])), axis=0, return_counts=True
    )
    for (u, v), count in zip(pairs, counts):
        if count >= max(12, 5 * width):
            yield int(u), int(v)


def callouts(mask, rgb, zones):
    """Lift dark dot leaders out of fills. Never add ink behind the stroke."""
    if zones.max() < 2 or min(mask.shape) < 10 or max(mask.shape) < 40:
        return zones
    dark = mask & (rgb.max(2) < 48)
    n, parts, stats, _ = cv2.connectedComponentsWithStats(dark.astype(np.uint8))
    if not 2 <= n <= 512:
        return zones
    initial = count = int(zones.max())
    mapping = np.arange(initial + n, dtype=np.uint16)
    budget = 0
    for i in np.flatnonzero(stats[1:, 4] >= 45) + 1:
        x, y, w, h, _ = map(int, stats[i])
        budget += w * h
        if budget > 4 * mask.size:
            break
        roi = np.s_[y : y + h, x : x + w]
        hit = parts[roi] == i
        fitted = dot_leader(hit)
        if fitted is None:
            continue
        p, q, radius, width = fitted
        for u, v in _same_fill(zones, rgb, p + [x, y], q + [x, y], radius, width):
            mapping[mapping == mapping[v]] = mapping[u]
        count += 1
        zones[roi][hit] = count
    if count == initial:
        return zones
    combined = mapping[zones]
    # Whole markers can be absorbed by the recovered stroke. Compact the
    # remaining IDs while keeping zero reserved for outside the component.
    keys = np.flatnonzero(np.bincount(combined.ravel())[1:]) + 1
    return np.searchsorted(np.r_[0, keys], combined).astype(np.uint16)


def _sample(ink, start, along, cross, t, band):
    grid = start + np.outer(t, along)[:, None, :] + np.outer(band, cross)
    return cv2.remap(ink, grid.astype(np.float32), None, cv2.INTER_NEAREST)


def _profiles(ink):
    """Measure transverse runs of actual pigment along plausible straight shafts."""
    segments = cv2.createLineSegmentDetector().detect(ink * 255)[0]
    if segments is None:
        return
    # LSD supplies one side of a stroke. Measure both sides and centre the
    # sampling line on the stable run, ignoring short junctions along it.
    budget = 0
    for segment in segments[:128]:
        x, y, u, v = segment.ravel()
        start = np.array([x, y])
        delta = np.array([u - x, v - y])
        length = np.linalg.norm(delta)
        if length < 26:
            continue
        along = delta / length
        cross = np.array([-along[1], along[0]])
        n = round(float(length))

        band = np.arange(-15, 16)
        sample = _sample(ink, start, along, cross, np.arange(n // 5, 4 * n // 5), band)
        stable = sample.mean(0) > 0.78
        runs = np.flatnonzero(np.diff(np.r_[False, stable, False])).reshape(-1, 2)
        choices = [
            (band[l], band[r - 1])
            for l, r in runs
            if band[l] <= 1 and band[r - 1] >= -1 and 2 <= r - l <= 11
        ]
        if len(choices) != 1:
            continue
        low, high = choices[0]
        width = high - low + 1
        start = start + (low + high) / 2 * cross
        reach = min(int(np.hypot(*ink.shape)), n * 6)
        extent = min(32, max(12, 5 * width))
        t = np.arange(-reach, reach + n)
        budget += len(t) * (2 * extent + 1)
        if budget > 4_000_000:
            break
        strip = _sample(ink, start, along, cross, t, np.arange(-extent, extent + 1))
        center = strip[:, extent]
        # Close sampling gaps only to measure the run. Selection below is
        # always intersected with the original foreground.
        connected = cv2.morphologyEx(
            center[None], cv2.MORPH_CLOSE, np.ones((1, 3), np.uint8)
        )[0]
        mid = reach + n // 2
        left = int(np.flatnonzero(np.r_[True, connected[:mid] == 0])[-1])
        right = mid + int(np.flatnonzero(np.r_[connected[mid:] == 0, True])[0])
        if right - left < 36:
            continue
        support = strip[left:right]
        negative = np.cumprod(support[:, extent::-1], axis=1).sum(1)
        positive = np.cumprod(support[:, extent:], axis=1).sum(1)
        thickness = np.minimum(negative, positive)
        # Stop a transverse rule at the ends, keeping a taper before it.
        inside = np.flatnonzero(thickness < max(9, width * 3))
        if len(inside) < 32:
            continue
        a, b = inside[0], inside[-1]
        profile = thickness[a : b + 1]
        yield start + t[left + a] * along, along, width, profile
        yield start + t[left + b] * along, -along, width, profile[::-1]


def _heads(profile, width):
    """Require a sustained, bilateral flare followed by a roughly linear taper."""
    wide = profile >= max(3.5, 1.25 * width)
    runs = np.flatnonzero(np.diff(np.r_[False, wide, False])).reshape(-1, 2)
    for base, end in runs:
        depth = len(profile) - base
        if end - base < 3 or not 7 <= depth <= min(len(profile) * 0.50, width * 14):
            continue
        flare = np.percentile(profile[base:end], 80)
        if not 0.9 * flare <= depth <= 6.5 * flare or flare > width * 4:
            continue
        taper = flare * np.linspace(1, 0, depth)
        miss = abs(profile[base:] - taper) > max(1.6, flare * 0.33)
        if miss.mean() <= 0.35 and (profile[:base] > width * 0.75 + 1).mean() <= 0.15:
            yield base, flare


def pointers(mask, rgb):
    """Claim only observed stroke pixels, never a continuation through a gap."""
    if min(mask.shape) < 8 or max(mask.shape) < 40 or mask.mean() > 0.72:
        return
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    tone = int(gray[mask].min())
    if tone > 125:
        return
    ink = (mask & (gray <= tone + 50)).astype(np.uint8)
    occupied = np.zeros_like(mask)
    budget = 0
    for start, along, width, profile in _profiles(ink):
        n = len(profile)
        for base, flare in _heads(profile, width):
            tip = start + (n - 1) * along
            x, y = np.floor(np.minimum(start, tip) - flare - 3).astype(int).clip(min=0)
            r, b = np.ceil(np.maximum(start, tip) + flare + 4).astype(int)
            roi = np.s_[y:b, x:r]
            tile = mask[roi]
            budget += tile.size
            if budget > 8 * mask.size:
                return
            sy, sx = np.ogrid[: tile.shape[0], : tile.shape[1]]
            dx, dy = sx + x - start[0], sy + y - start[1]
            u = dx * along[0] + dy * along[1]
            v = abs(dx * along[1] - dy * along[0])
            side = np.where(
                u < base - 1, width / 2 + 1, flare * (n - u) / (n - base) + 1.5
            )
            inside = (u >= -0.5) & (u <= n + 1.5) & (v <= side)
            fringe = cv2.erode(tile.astype(np.uint8), np.ones((3, 3), np.uint8)) == 0
            candidate = tile & inside & ((gray[roi] <= tone + 150) | fringe)
            # On a coloured surface, dark neutral ink may be surrounded by
            # equally dark chromatic paint. Leave that paint on its own layer.
            chroma = np.ptp(rgb[roi], axis=2)
            if np.count_nonzero(candidate & (chroma <= 12)) > 0.65 * candidate.sum():
                candidate &= chroma <= 30
            if not candidate.any() or occupied[roi][candidate].any():
                continue
            # A bent shaft can run off the sampling line. Do not slice an
            # apparently straight end off a longer curved stroke.
            behind = (u < -1) & (u >= -5) & (v <= width * 1.5)
            if (
                ink[roi][behind].sum() > width * 1.5
                and not (profile[:4] > width).any()
                and ink[roi][behind].mean() < 0.68
            ):
                continue
            i, j, w, h = cv2.boundingRect(candidate.astype(np.uint8))
            if arrow(candidate[j : j + h, i : i + w]) is None:
                continue
            occupied[roi] |= candidate
            yield roi, candidate
