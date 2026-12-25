"""Cut gemstones: every part becomes a stone of flat triangles.

The corners of the triangles start on the smoothed envelope of the deposited atoms
and are then moved up or down by a small, fixed pseudo-random amount. The facets
follow the envelope only roughly. Their size, roughness and sparkle are decoration.
"""

from __future__ import annotations

import colorsys
from collections import Counter

import cv2
import numpy as np
from harness.scene import mix
from scipy.ndimage import distance_transform_edt, find_objects, map_coordinates
from scipy.spatial import Delaunay

from .common import add, layer, occlusion
from .cutout import _widen
from .shapes import (
    LIGHT,
    area,
    both,
    curves,
    offset,
    rings,
    shift,
    stage,
    union,
    without,
)
from .surface import EMPTY, blur, blur_inside, dilate, normals

PALETTE = {
    "ink": "FF8A44",
    "steel": "5680E7",
    "clay": "6954E3",
    "ochre": "05B8B6",
    "sage": "1BBF8B",
    "blush": "F0568C",
    "stone": "8C8AB8",
}
STEPS = 12  # tones per stone, the darkest and the lightest are kept for sparkle
SMALL = 0.06  # facets below this share of a square facet side melt into a neighbour


def facets(scene, subject, box, *, prefix="", tones=None, paper=None):
    """Low-poly gems. The seams between them are open, so any `paper` shows through."""
    palette = {**PALETTE, **(tones or {})}
    parts, view = subject.parts, stage(subject)
    form = normals(view.front, view.seen, 32) @ LIGHT
    air = 0.27 * form - 0.45 * occlusion(view.front, view.seen, 13, 48)
    stones = _stones(view, subject)
    turn = _turns(parts)
    for i in view.order():
        if i not in stones:
            continue
        outline, size = stones[i]
        relief, bend = _relief(view.depths[i], outline, size)
        points, triangles, near = _mesh(outline, relief, bend, size, i)
        tone = _light(points, triangles, near, air)
        steps = _steps(points, triangles, near, tone, size)
        ramp = _ramp(palette[parts[i].tone], turn[i])
        group = layer(scene, parts[i].key, parts[i].label, box, prefix)
        # The body stays off the edge, where it would tint the rim of the stone.
        body = curves(offset(outline, -0.5, sharp=True), 0)
        add(group, "Body", body, box, fill=ramp[STEPS // 2 + 1])
        for step in np.unique(steps):
            faces = union(list(points[triangles[steps == step]][..., :2]))
            # Facets overlap a little, or the body would show as a hairline.
            faces = both(offset(faces, 0.35, sharp=True), outline)
            add(group, f"Facets {step + 1}", curves(faces, 0), box, fill=ramp[step])


def _turns(parts):
    """How many earlier parts share the tone of each part, modulo three."""
    count, turn = Counter(), []
    for part in parts:
        turn.append(count[part.tone] % 3)
        count[part.tone] += 1
    return turn


def _stones(view, subject):
    """Straight-cut outline and facet size of every visible part.

    Small parts are cut first and keep their shape. Each later part runs under its
    finished neighbours and is trimmed parallel to them, so all seams are even.
    """
    gap = 0.4 * subject.gap
    labels = np.where(view.seen, view.owner + 1, 0)
    whole = [int((depth > EMPTY / 2).sum()) for depth in view.depths]
    labels = _tidy(labels, [part.tone for part in subject.parts], whole)
    windows = find_objects(labels, len(subject.parts))
    room = np.bincount(labels.ravel(), minlength=len(subject.parts) + 1)[1:]
    done, taken, stones = [], np.zeros(labels.shape, bool), {}
    for i in np.argsort(room, kind="stable"):
        if not room[i]:
            continue
        window = _widen(windows[i], labels.shape, 24)
        mask = labels[window] == i + 1
        size = 29 * max(1, room[i] / 75000, room.sum() / 210000) ** 0.4
        size = min(size, 0.5 * room[i] ** 0.5)
        slack = float(np.clip(0.085 * size, 1.2, 3.0))
        under = dilate(mask, 2 * round(2 * slack + gap) + 1) & taken[window]
        paths = rings(mask | under, sigma=1.6, least=40, step=2)
        paths = union(_simple(shift(paths, window[1].start, window[0].start), slack))
        if done:
            paths = without(paths, offset(done, gap, sharp=True))
        thin = 0.09 * size
        blunt = offset(offset(paths, -thin, sharp=True), thin, sharp=True)
        paths = both(blunt, paths)
        paths = _simple([p for p in paths if area([p]) > 40], 0.9)
        taken[window] |= mask
        if paths:
            stones[int(i)] = paths, size
            done += paths
    return stones


def _tidy(labels, tones, whole):
    """Give threads and crumbs to the nearest sizeable piece.

    The largest piece of a part stays when it is small, unless it is the last chip of
    a hidden part among neighbours of the same colour. Others need more room: an
    island in a neighbour of its own colour reads as a ring drawn on that neighbour,
    and a chip at the page edge only frays the silhouette, so it is dropped.
    """
    labels = labels.copy()
    kept = np.zeros(labels.shape, np.int32)
    kind = np.array([-1] + [tones.index(t) for t in tones])[labels]
    disc = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    for i, window in enumerate(find_objects(labels)):
        if window is None:
            continue
        window = _widen(window, labels.shape)
        solid = cv2.morphologyEx(
            (labels[window] == i + 1).astype(np.uint8), cv2.MORPH_OPEN, disc
        )
        count, marks, stats, _ = cv2.connectedComponentsWithStats(solid)
        room = stats[:, cv2.CC_STAT_AREA]
        for k in range(1, count):
            zone = dilate(marks == k, 9)
            rim = kind[window][zone & (labels[window] != i + 1)]
            kin = (rim == tones.index(tones[i])).sum() > 0.5 * (rim >= 0).sum()
            edge = (rim < 0).sum() > 0.4 * len(rim)
            if room[k] == room[1:].max():
                least = min(900, 0.15 * whole[i]) if kin else 40
            else:
                least = 2000 if kin else 900 if edge else 250
            if room[k] >= least:
                kept[window][marks == k] = i + 1
            elif edge:
                labels[window][zone & (labels[window] == i + 1)] = 0
    away, at = distance_transform_edt(kept == 0, return_indices=True)
    return np.where((labels > 0) & (away < 24), kept[tuple(at)], 0)


def _simple(paths, slack):
    cut = [cv2.approxPolyDP(p.astype(np.float32), slack, True)[:, 0] for p in paths]
    return [p.astype(float) for p in cut if len(p) > 2]


def _relief(depth, outline, size):
    """Smooth depth of one part, continued past its edge, and how much it bends."""
    window = _around(outline, 2 * size)
    own = depth[window] > EMPTY / 2
    sigma = max(2.5, 0.22 * size)
    field = blur_inside(depth[window], own, sigma)
    wide = blur_inside(depth[window], own, 3 * sigma)
    field = np.where(blur(own, sigma) > 0.05, field, wide)
    relief, bend = np.zeros(depth.shape), np.zeros(depth.shape)
    relief[window] = field
    bend[window] = np.abs(field - blur(field, 0.8 * size))
    return relief, bend


def _around(outline, pad):
    """The part of the canvas that holds an outline and some margin."""
    points = np.vstack(outline)
    x0, y0 = np.maximum(points.min(0) - pad, 0).astype(int)
    x1, y1 = np.ceil(points.max(0) + pad).astype(int)
    return np.s_[y0:y1, x0:x1]


def _mesh(outline, relief, bend, size, seed):
    """Corners (x, y, z), triangles inside the outline and their neighbours."""
    edges = [_split(path, 1.4 * size) for path in outline]
    inner = _corners(outline, bend, size, seed)
    for _ in range(6):
        points = np.vstack([*edges, inner])
        net = Delaunay(points)
        a, b = net.simplices[:, [0, 1, 2]], net.simplices[:, [1, 2, 0]]
        lines = set(map(tuple, np.sort(np.stack([a, b], -1).reshape(-1, 2)).tolist()))
        whole, start = True, 0
        for k, path in enumerate(edges):
            index = start + np.arange(len(path))
            pairs = np.sort(np.stack([index, np.roll(index, -1)], 1))
            lost = [
                n for n, pair in enumerate(pairs.tolist()) if tuple(pair) not in lines
            ]
            start += len(path)
            if lost:
                middle = (path[lost] + np.roll(path, -1, 0)[lost]) / 2
                edges[k] = np.insert(path, np.add(lost, 1), middle, axis=0)
                whole = False
        if whole:
            break
    inside = _within(points[net.simplices].mean(1), outline)
    number = np.where(inside, np.cumsum(inside) - 1, -1)
    near = np.where(net.neighbors >= 0, number[net.neighbors], -1)[inside]
    z = map_coordinates(relief, points.T[::-1] - 0.5, order=1, mode="nearest")
    # Uneven corners make neighbours catch the light differently, as in a cut stone.
    lift = np.random.default_rng(seed).uniform(-1, 1, len(points)) * 0.18 * size
    lift[: len(points) - len(inner)] *= 0.4
    return np.column_stack([points, z + lift]), net.simplices[inside], near


def _split(path, longest):
    """Divide long edges, so that no facet runs along a whole side."""
    line = []
    for a, b in zip(path, np.roll(path, -1, 0), strict=True):
        count = max(1, round(np.linalg.norm(b - a) / longest))
        line += [a + (b - a) * k / count for k in range(count)]
    return np.array(line)


def _corners(outline, bend, size, seed):
    """Well-spaced inner corners, first where the relief bends the most."""
    window = _around(outline, 2)
    bend = bend[window]
    corner = np.array([window[1].start, window[0].start]) + 0.5
    paths = [np.rint((p - corner) * 16).astype(np.int32) for p in outline]
    mask = cv2.fillPoly(np.zeros(bend.shape, np.uint8), paths, 1, shift=4)
    depth = cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    y, x = np.nonzero(depth > min(0.55 * size, 0.9 * depth.max()))
    if len(x) > 9:
        x, y = x[::5], y[::5]
    rank = np.argsort(np.argsort(bend[y, x], kind="stable")) / max(1, len(x) - 1)
    rank += np.random.default_rng(seed).uniform(0, 0.5, len(rank))
    order = np.argsort(-rank, kind="stable")
    spots = np.column_stack([x, y])[order] + corner
    reach = size * (1.6 - 0.75 * rank[order])
    found = []
    while len(spots):
        found.append(spots[0])
        free = np.linalg.norm(spots - spots[0], axis=1) > reach[0]
        spots, reach = spots[free], reach[free]
    return np.array(found).reshape(-1, 2)


def _within(spots, outline):
    """Even-odd test of points against closed paths."""
    a = np.vstack(outline)
    b = np.vstack([np.roll(p, -1, 0) for p in outline])
    x, y = spots[:, :1], spots[:, 1:]
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    rise = np.where(a[:, 1] == b[:, 1], 1, b[:, 1] - a[:, 1])
    right = x < a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / rise
    return (cross & right).sum(1) % 2 == 1


def _light(points, triangles, near, air):
    """Light from the tilt of each flat facet and from the form as a whole."""
    a, b, c = (points[triangles[:, k]] for k in range(3))
    normal = np.cross(b - a, c - a)
    normal *= np.where(normal[:, 2:] < 0, -1, 1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True) + 1e-9
    x, y = ((a + b + c) / 3)[:, :2].T
    around = map_coordinates(air, [y - 0.5, x - 0.5], order=1, mode="nearest")
    tone = 0.13 + 0.6 * normal @ LIGHT + around
    # A facet may differ from its neighbours, but it never turns into a hole.
    calm = np.where(near >= 0, tone[near], tone[:, None]).mean(1)
    return calm + np.clip(tone - calm, -0.26, 0.26)


def _steps(points, triangles, near, tone, size):
    """Tone step per facet. Facets that share an edge differ, but slivers melt."""
    corners = points[triangles][..., :2]
    side = np.linalg.norm(corners - np.roll(corners, -1, 1), axis=2)
    u, v = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    room = np.abs(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]) / 2
    sliver = (room < SMALL * size**2) | (2 * room < 0.14 * size * side.max(1))
    around = np.where(near >= 0, tone[near], tone[:, None])
    large = (room > 0.3 * size**2) & (room > 0.22 * side.max(1) ** 2)
    peak = large & (tone >= around.max(1)) & (around.mean(1) > 0.56)
    pit = large & (tone <= around.min(1)) & (around.mean(1) < 0.36)
    level = 1 + np.clip(tone, 0, 1) * (STEPS - 2)
    steps = np.full(len(tone), -1)
    steps[_few(peak, tone, 0.07)] = STEPS - 1
    steps[_few(pit, -tone, 0.06)] = 0
    for k in np.flatnonzero(steps < 0):
        taken = {steps[n] for n in near[k] if n >= 0}
        free = [s for s in range(1, STEPS - 1) if s not in taken]
        steps[k] = min(free, key=lambda s: abs(s + 0.5 - level[k]))
    # Neighbour k lies across the side that starts at corner k + 1.
    shared = np.where(near >= 0, np.roll(side, -1, 1), -1)
    across = near[np.arange(len(near)), shared.argmax(1)]
    melt = sliver & (across >= 0)
    steps[melt] = steps[across[melt]]
    return steps


def _few(mask, score, share):
    """The strongest candidates, at most a small share of all facets."""
    count = max(1, round(share * len(mask)))
    order = np.argsort(np.where(mask, -score, np.inf), kind="stable")[:count]
    return order[mask[order]]


def _ramp(pigment, turn):
    """Tones from deep shade to pale light, cool in shadow and warm in light."""
    shade, light = _toward(pigment, 250, 30, 1.3), _toward(pigment, 55, 34)
    luma = _luma(pigment)
    shade = mix(shade, "000000", 1 - 0.40 * luma / max(_luma(shade), 0.01))
    light = mix(light, "FFFFFF", (0.9 - _luma(light)) / max(1 - _luma(light), 0.01))
    # Stones of one pigment differ a little, so that two neighbours read as two.
    body = (pigment, mix(pigment, light, 0.1), mix(pigment, shade, 0.12))[turn]
    # A near-black or near-white pigment sits close to its own end of the ramp.
    stop = float(np.interp(luma, (0, 0.3, 0.75, 1), (0.15, 0.6, 0.6, 0.95)))
    return [
        mix(shade, body, t / stop)
        if t < stop
        else mix(body, light, (t - stop) / (1 - stop))
        for t in np.linspace(0, 1, STEPS)
    ]


def _toward(color, goal, most, rich=1.0):
    """Turn the hue the short way toward `goal`, by at most `most` degrees."""
    rgb = [int(color[k : k + 2], 16) / 255 for k in (0, 2, 4)]
    hue, light, full = colorsys.rgb_to_hls(*rgb)
    way = (goal - hue * 360 + 180) % 360 - 180
    hue += np.clip(way / 2, -most, most) / 360
    rgb = colorsys.hls_to_rgb(hue % 1, light, min(1, rich * full))
    return "".join(f"{round(v * 255):02X}" for v in rgb)


def _luma(color):
    r, g, b = (int(color[k : k + 2], 16) / 255 for k in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b
