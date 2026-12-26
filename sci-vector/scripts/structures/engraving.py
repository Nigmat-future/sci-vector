"""Lines that follow the surface and swell in shadow. Ink and one accent.

Every line is a level curve of a ruled field bent by the depth of the surface,
as if the form had been cut by evenly spaced planes. Where the surface turns
away and the curves crowd, every second one tapers out, then every second one of
the rest. Where they spread, finer ones swell in. The spacing on the page stays
nearly even, so shadows darken through line width and never clog.
"""

from __future__ import annotations

import cv2
import numpy as np

from .common import add, occlusion, pieces, stack
from .common import folds as fold_lines
from .common import layer as new_layer
from .surface import EMPTY, SIDE, blur, blur_inside, dilate, normals, slopes

INK, SPOT = "1A1E2B", "C23B26"
LIGHT = np.array([-0.55, -0.6, 0.58]) / np.linalg.norm([-0.55, -0.6, 0.58])
# Direction of the lines per tone, in degrees, so neighbours separate without colour.
HATCH = {
    "ink": 0,
    "steel": 0,
    "clay": 20,
    "ochre": 70,
    "sage": -35,
    "blush": 100,
    "stone": 45,
}
PITCH = 4.2  # preferred distance between lines, in style units
FINE = PITCH / 4  # distance between the finest level curves that may appear
RANKS = 8  # doublings of FINE that cover the steepest slopes
RELIEF = 0.55  # how strongly depth bends the lines
HALO = 1.5  # bare paper on a part that passes behind another, beyond its edge
NARROW = 4  # half-width below which a sliver of a part is left out
HAIR = 0.34  # width of the lightest line


def _sample(field, points):
    x, y = (points[:, k].astype(np.float32)[None] for k in (0, 1))
    return cv2.remap(field, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[0]


def _runs(keep, bridge):
    """Index ranges where `keep` holds, joined across short interruptions."""
    edges = np.flatnonzero(np.diff(np.r_[0, keep.astype(np.int8), 0]))
    ranges = [list(r) for r in edges.reshape(-1, 2)]
    joined = ranges[:1]
    for start, stop in ranges[1:]:
        if start - joined[-1][1] <= bridge:
            joined[-1][1] = stop
        else:
            joined.append([start, stop])
    return joined


def _simplify(curve, tolerance):
    """Ramer-Douglas-Peucker in any number of dimensions. Returns kept indices."""
    keep = np.zeros(len(curve), bool)
    keep[[0, -1]] = True
    pending = [(0, len(curve) - 1)]
    while pending:
        a, b = pending.pop()
        if b - a < 2:
            continue
        chord = curve[b] - curve[a]
        inner = curve[a + 1 : b] - curve[a]
        t = np.clip(inner @ chord / max(float(chord @ chord), 1e-9), 0, 1)
        away = np.linalg.norm(inner - t[:, None] * chord, axis=1)
        k = int(away.argmax())
        if away[k] > tolerance:
            k += a + 1
            keep[k] = True
            pending += [(a, k), (k, b)]
    return np.flatnonzero(keep)


def _side(points):
    """Open Catmull-Rom curve as cubic segments with clamped handles."""
    slope = np.empty_like(points)
    slope[1:-1] = (points[2:] - points[:-2]) / 6
    slope[0], slope[-1] = (points[1] - points[0]) / 3, (points[-1] - points[-2]) / 3
    span = np.linalg.norm(np.diff(points, axis=0), axis=1)
    out, back = slope[:-1].copy(), slope[1:].copy()
    for handle in (out, back):
        size = np.linalg.norm(handle, axis=1)
        handle *= np.minimum(1, span / 3 / np.maximum(size, 1e-9))[:, None]
    return [
        ("C", tuple(p), tuple(q), tuple(r))
        for p, q, r in zip(
            (points[:-1] + out).tolist(),
            (points[1:] - back).tolist(),
            points[1:].tolist(),
        )
    ]


def ribbon(points, width, tolerance=0.13):
    """One closed shape around a centre line whose width varies along the way."""
    kept = _simplify(np.column_stack([points, 0.7 * width]), tolerance)
    direction = np.gradient(points, axis=0)
    direction /= np.maximum(np.linalg.norm(direction, axis=1, keepdims=True), 1e-9)
    normal = np.stack([-direction[:, 1], direction[:, 0]], 1)
    p, half = points[kept], (normal * width[:, None] / 2)[kept]
    left, right = p + half, (p - half)[::-1]
    return [
        ("M", tuple(left[0].tolist())),
        *_side(left),
        ("L", tuple(right[0].tolist())),
        *_side(right),
        ("Z",),
    ]


def _relax(points, times=1):
    """Smooth a closed chain of pixels."""
    kernel = np.array([1, 4, 6, 4, 1]) / 16
    for _ in range(times):
        points = np.stack(
            [
                np.convolve(
                    np.r_[points[-2:, k], points[:, k], points[:2, k]], kernel, "valid"
                )
                for k in (0, 1)
            ],
            1,
        )
    return points


def _strokes(points, width, least, *, bridge=5, tip=2.4, rings=False):
    """Cut a closed centre line into tapered strokes. `least` is a length."""
    if width.min() > 0 and len(points) < 90 and not rings:
        return  # a small complete ring reads as an eye, not as relief
    if width.min() <= 0:
        start = int(width.argmin())
        points, width = np.roll(points, -start, 0), np.roll(width, -start)
    else:
        start = int(width.argmin())
        points = np.r_[np.roll(points, -start, 0), points[start : start + 1]]
        width = np.r_[np.roll(width, -start), width[start]]
    for a, b in _runs(width > 0.10, bridge):
        if b - a < 4:
            continue
        p, w = points[a:b], width[a:b]
        along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
        if along[-1] < least:
            continue
        reach = np.linalg.norm(p - p[0], axis=1).max()
        if not rings and along[-1] < 42 and reach < 0.8 * along[-1]:
            continue  # a short hook against the rim, not a line over the form
        w = np.convolve(np.pad(w, 3, mode="edge"), np.ones(7) / 7, "valid")
        # Heavier lines need a longer point, or they end like cut sticks.
        point = min(tip * max(1.0, float(np.median(w))), 0.4 * along[-1])
        ends = np.clip(np.minimum(along, along[-1] - along) / point, 0, 1)
        yield p, np.maximum(w, HAIR) * (0.12 + 0.88 * np.sin(ends * np.pi / 2))


def _broad(mask):
    """Drop slivers and thorns too narrow to hold a contour on both sides."""
    disc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * NARROW + 1,) * 2)
    return cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, disc) > 0


def _largest(mask):
    count, label, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    if count < 2:
        return np.zeros_like(mask)
    return label == 1 + int(stats[1:, cv2.CC_STAT_AREA].argmax())


def _patches(mask, cut, least):
    """The parts of a mask worth drawing. Chips broken off by a fold must be larger."""
    region = pieces(_broad(mask & ~cut), least)
    if not cut.any():
        return region
    near = dilate(cut, 9)
    count, label, stats, _ = cv2.connectedComponentsWithStats(region.astype(np.uint8))
    keep = stats[:, cv2.CC_STAT_AREA] >= 3 * least
    keep[np.setdiff1d(np.arange(count), np.unique(label[near & region]))] = True
    keep[0] = False
    return keep[label]


def _seams(regions, front):
    """Decide once per shared edge which part is in front.

    Returns the pixels where a part is behind a neighbour. Only the front part
    draws the contour there, and the one behind stops short of it.
    """
    behind = [np.zeros((SIDE, SIDE), bool) for _ in regions]
    grown, bounds = [], []
    for region in regions:
        ys, xs = np.nonzero(region)
        near = dilate(region, 5)
        grown.append(near)
        bounds.append((xs.min() - 6, ys.min() - 6, xs.max() + 7, ys.max() + 7))
    for i in range(len(regions)):
        for j in range(i + 1, len(regions)):
            a, b = bounds[i], bounds[j]
            x0, y0 = max(a[0], b[0], 0), max(a[1], b[1], 0)
            x1, y1 = min(a[2], b[2]), min(a[3], b[3])
            if x0 >= x1 or y0 >= y1:
                continue
            crop = np.s_[y0:y1, x0:x1]
            seam = grown[i][crop] & grown[j][crop]
            if not seam.any():
                continue
            count, label = cv2.connectedComponents(seam.astype(np.uint8))
            for k in range(1, count):
                edge = label == k
                wide = dilate(edge, 9)
                sides = [front[crop][wide & regions[m][crop]] for m in (i, j)]
                if not all(len(s) for s in sides):
                    continue
                rear = j if np.median(sides[0]) >= np.median(sides[1]) else i
                behind[rear][crop] |= edge
    return behind


def _contour(region, front, behind, own_folds):
    """The rim of a region, heavier away from the light, open where it is hidden."""
    soft = blur(region, 1.5)
    gx, gy = slopes(blur(region, 2.2))
    found, _ = cv2.findContours(
        (soft > 0.5).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE
    )
    solid = region.astype(np.float32)
    hidden = dilate(behind, 3).astype(np.float32)
    for chain in found:
        if len(chain) < 14:
            continue
        points = chain[:, 0].astype(np.float64)
        for _ in range(2):
            grade = np.stack([_sample(gx, points), _sample(gy, points)], 1)
            size = np.maximum((grade**2).sum(1, keepdims=True), 4e-3)
            points = points - np.clip(
                (_sample(soft, points) - 0.5)[:, None] * grade / size, -0.7, 0.7
            )
        points = _relax(points, 2)
        inward = np.stack([_sample(gx, points), _sample(gy, points)], 1)
        inward /= np.maximum(np.linalg.norm(inward, axis=1, keepdims=True), 1e-6)
        away = np.clip(inward @ LIGHT[:2] / np.linalg.norm(LIGHT[:2]), -1, 1)
        width = 1.30 + 0.50 * away
        covered = _sample(hidden, points) > 0.5
        if own_folds is not None:
            # Along a fold only the near side carries the line.
            fold = _sample(own_folds, points) > 0.5
            here = _sample(front, points + 3 * inward)
            there = _sample(front, points - 6 * inward)
            drawn = _sample(solid, points - 6 * inward) > 0.5
            covered |= fold & drawn & (there > here + 4)
        size = 5
        vote = np.convolve(
            np.r_[covered[-size:], covered, covered[:size]], np.ones(11), "valid"
        )
        yield points, np.where(vote > 5, 0, width)


def _tone(depth, own, shade, grain):
    lit = np.clip(normals(depth, own, 3.4 * grain) @ LIGHT, 0, 1)
    dark = blur(np.clip(1.0 - lit + 0.40 * shade, 0, 1.2), 3.2 * grain)
    # Paper stays open in the light. Full shadow keeps a third of the page.
    cover = 0.10 + 0.54 * np.clip((dark - 0.14) / 0.80, 0, 1) ** 1.15
    return cover * np.clip((dark - 0.13) / 0.05, 0, 1)


def _hatch(region, depth, own, cover, angle, least, grain):
    """Evenly spaced level curves of the bent ruling, as tapered strokes."""
    ys, xs = np.nonzero(region)
    x0, y0 = max(0, xs.min() - 4), max(0, ys.min() - 4)
    crop = np.s_[y0 : ys.max() + 5, x0 : xs.max() + 5]
    yy, xx = np.mgrid[0:SIDE, 0:SIDE].astype(np.float32)
    bent = blur_inside(depth, own, 4.5 * grain)
    bent = np.where(blur(own, 4.5 * grain) > 1e-3, bent, float(np.median(depth[own])))
    phase = (np.cos(angle) * yy + np.sin(angle) * xx - RELIEF * bent) / FINE
    phase = phase.astype(np.float32)[crop]
    gx, gy = slopes(phase)
    steep = np.maximum(blur(np.hypot(gx, gy), 2.0), 0.05)
    inside = region[crop]
    edge = cv2.distanceTransform(inside.astype(np.uint8), cv2.DIST_L2, 3)
    # A line that runs along the rim would double the contour, so it fades there.
    ex, ey = slopes(blur(edge, 1.5))
    along = np.abs(ex * gx + ey * gy) / np.maximum(
        np.hypot(ex, ey) * np.hypot(gx, gy), 1e-6
    )
    margin = 1.5 + 3.5 * np.clip((blur(along, 1.5) - 0.70) / 0.25, 0, 1)
    cover = cover[crop] * np.clip((edge - margin + 1.5) / 1.5, 0, 1)
    # Octave of the finest visible curves and how far they have swelled in.
    octave = [np.log2(2.0**r / steep / PITCH) + 0.5 for r in range(RANKS)]
    grown = [np.clip(o, 0, 1) for o in octave]
    ink = np.zeros_like(steep)
    for r in reversed(range(RANKS)):
        visible = grown[r] > 0
        spacing = 2.0**r / steep
        ink = np.where(visible, 2 * cover * spacing / (1 + grown[r]), ink)
    for rank in range(RANKS):
        width = (ink * grown[rank]).astype(np.float32)
        used = np.unique(np.round(phase[width > 0.10]).astype(int))
        step = 2**rank
        used = used[
            (used % step == 0) & ((used % (2 * step) != 0) | (rank == RANKS - 1))
        ]
        for level in used:
            found, _ = cv2.findContours(
                (phase > level).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE
            )
            for chain in found:
                if len(chain) < 8:
                    continue
                points = chain[:, 0].astype(np.float64)
                for _ in range(2):
                    grade = np.stack([_sample(gx, points), _sample(gy, points)], 1)
                    size = np.maximum((grade**2).sum(1, keepdims=True), 0.02)
                    error = (_sample(phase, points) - level)[:, None]
                    points = points - np.clip(error * grade / size, -0.8, 0.8)
                points = _relax(points, 2)
                for p, w in _strokes(points, _sample(width, points), least):
                    yield p + [x0 + 0.5, y0 + 0.5], w


def engraving(scene, subject, box, *, prefix="", ink=INK, spot=SPOT):
    """One filled shape per engraved stroke, grouped by part."""
    parts, scale = subject.parts, subject.scale
    depths, owner, front = stack(parts, scale)
    seen = front > EMPTY / 2
    shade = occlusion(front, seen, 12, 53)
    kept = []
    for i in range(len(parts)):
        mask = (owner == i) & seen
        cut = fold_lines(depths[i], mask, jump=34, reach=30)
        region = _patches(mask, cut, subject.least)
        if region.any():
            kept.append((i, region, cut))
    hidden = _seams([region for _, region, _ in kept], front)
    paper = np.where(seen, front, -500).astype(np.float32)
    for (i, region, cut), behind in zip(kept, hidden):
        part = parts[i]
        grain = max(1.0, part.sigma / (10.6 if part.nucleic else 13.25))
        color = spot if part.key in subject.accent else ink
        group = new_layer(scene, part.key, part.label, box, prefix)
        wide = dilate(cut, 7).astype(np.float32) if cut.any() else None
        for chain, width in _contour(region, paper, behind, wide):
            for p, w in _strokes(chain, width, 15, bridge=7, rings=True):
                add(group, "Contour", ribbon(p + 0.5, w), box, fill=color)
        own = depths[i] > EMPTY / 2
        cover = _tone(depths[i], own, shade, grain)
        bare = region & ~dilate(behind, round(2 * HALO))
        # Crumbs of a part go, unless they are all that shows of it.
        open_ = pieces(bare, 120)
        if not open_.any() and not group.marks:
            open_ = _largest(bare)
            for chain, width in _contour(open_, paper, np.zeros_like(open_), None):
                for p, w in _strokes(chain, width, 15, bridge=7, rings=True):
                    add(group, "Contour", ribbon(p + 0.5, w), box, fill=color)
        if open_.any():
            least = min(13.0, 0.35 * np.sqrt(open_.sum()))
            angle = np.deg2rad(HATCH[part.tone])
            for p, w in _hatch(open_, depths[i], own, cover, angle, least, grain):
                add(group, "Stroke", ribbon(p, w), box, fill=color)
        if not group.marks:
            scene.layers.remove(group)
