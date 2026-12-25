"""Flat tones without outlines. Paper shows between neighbouring parts."""

from __future__ import annotations

import cv2
import numpy as np
import pyclipper
from harness.scene import mix
from scipy.ndimage import distance_transform_edt, find_objects, gaussian_filter1d

from .common import PAPER, TONES, add, occlusion, stack
from .common import layer as new_layer
from .surface import EMPTY, SIDE, blur, blur_inside, dilate, erode, normals

LIGHT = np.array([-0.5, -0.62, 0.6]) / np.linalg.norm([-0.5, -0.62, 0.6])
SHADOW = "3A2A55"
_UP = 2  # regions are cut on a grid twice as fine as the depth fields
_SOLID = 900  # square units. A visible piece this large always stays itself
_UNIT = 1024  # fixed-point steps per style unit for polygon clipping


def cutout(
    scene,
    subject,
    box,
    *,
    prefix="",
    tones=None,
    paper=None,
    haze=0.0,
    gap=None,
    backing=False,
    inks=None,
):
    """Flat shapes in three tones. `haze` mixes every tone toward the paper.

    Shade is the full silhouette of the visible part. Body and Light are clipped
    to that same silhouette, so no darker rim is left to read as an outline.
    `inks` replaces the mixed tones with a fixed (shade, body, light) per tone.
    """
    parts, scale = subject.parts, subject.scale
    paper = paper or PAPER["cutout"]
    gap = gap or subject.gap
    palette = {**TONES, **(tones or {})}
    if len(parts) > 120:
        from .shell import shell

        shell(scene, subject, box, palette, paper, prefix, haze, inks)
        return
    depths, owner, front = stack(parts, scale)
    seen = front > EMPTY / 2
    low, high = np.percentile(front[seen], [3, 97])
    shade = occlusion(front, seen, 13, 48)
    labels = _regions(owner, seen, len(parts))
    cut = np.zeros(labels.shape, bool)
    for i, depth in enumerate(depths):
        cut |= _folds(depth, labels == i + 1, gap, subject.least, subject.folds)
    least = max(subject.least, 110)
    labels, rooms = _settle(labels, cut, parts, gap, least)
    if backing and rooms:
        # A paper silhouette hides whatever a scene draws behind this object.
        base = new_layer(scene, "ground", "Paper backing", box, prefix)
        art = np.maximum.reduce([room > 0 for room in rooms.values()])
        cover = _contours(1.5 * gap - distance_transform_edt(~art) / _UP, 2.0, _SOLID)
        add(base, "Backing", _curves(cover), box, fill=paper)
    masks = {i: _down(labels == i + 1) for i in rooms}
    # Far parts first, so the Selection Pane lists the nearest part on top.
    order = sorted(
        (i for i in rooms if masks[i].any()), key=lambda i: front[masks[i]].mean()
    )
    for i in order:
        part, mask = parts[i], masks[i]
        silhouette = _contours(rooms[i], 2.6, 0.7 * least)
        if not silhouette:
            continue
        # Clipping to the fitted curve keeps the edges of all three tones together.
        outline = _curves(silhouette)
        silhouette = _flat(outline)
        solid = _largest(rooms[i][_UP // 2 :: _UP, _UP // 2 :: _UP] > 0)
        tone = _tone(depths[i], mask, shade, part, solid)
        far = float(np.clip((high - front) / max(high - low, 1), 0, 1)[mask].mean())
        pigment = palette[part.tone]
        body = mix(mix(pigment, paper, 0.16 * far), paper, haze)
        dark = mix(mix(mix(pigment, SHADOW, 0.36), paper, 0.10 * far), paper, haze)
        bright = mix(body, "FFF6E6", 0.30)
        if inks:
            dark, body, bright = inks[part.tone]
        # Patches scale with the piece, so small proteins keep their highlight.
        patch = float(np.clip(0.055 * solid, 90, 900))
        near = cv2.dilate(mask.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
        lit = _clip(_contours(_patch(tone - 0.22, near), 3.2, patch), silhouette, patch)
        middle = _curves(lit, 24, 24)
        top = _contours(_patch(tone - 0.72, near), 3.2, patch)
        top = _clip(top, _flat(middle), 0.7 * patch)
        group = new_layer(scene, part.key, part.label, box, prefix)
        add(group, "Shade", outline, box, fill=dark)
        add(group, "Body", middle, box, fill=body)
        add(group, "Light", _curves(top, 24, 24), box, fill=bright)


def _largest(mask):
    _, _, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    return int(stats[1:, cv2.CC_STAT_AREA].max(initial=0))


def _down(mask):
    """A fine region mask at the pitch of the depth fields."""
    return mask[_UP // 2 :: _UP, _UP // 2 :: _UP]


def _regions(owner, seen, count):
    """Visible part per fine pixel, counted from 1.

    The nearest surface wins after a short blur, which rounds pixel stairs and
    removes interleaved threads that are thinner than the paper gap.
    """
    size = (SIDE * _UP, SIDE * _UP)
    best = cv2.resize(blur(~seen, 1.7), size, interpolation=cv2.INTER_CUBIC)
    labels = np.zeros(best.shape, np.int32)
    for i in range(count):
        mask = (owner == i) & seen
        if not mask.any():
            continue
        weight = cv2.resize(blur(mask, 1.7), size, interpolation=cv2.INTER_CUBIC)
        wins = weight > best
        labels[wins], best[wins] = i + 1, weight[wins]
    return labels


def _folds(depth, region, gap, least, creases, jump=38.0, reach=70.0, inset=8.0):
    """Creases where a part passes in front of itself, as a mask to cut out.

    A crease counts only when it separates two sizeable pieces. Anything less
    would end as a white worm inside a flat shape. The surface also drops
    steeply along its own limb. Those edges hug the border and are ignored.
    Without `creases` only seams are cut: short edges where smoothing bridged two
    strands of one part with nothing in between.
    """
    cut = np.zeros(region.shape, bool)
    inside = _down(region)
    if not inside.any():
        return cut
    dx = np.abs(np.diff(depth, axis=1, prepend=depth[:, :1]))
    dy = np.abs(np.diff(depth, axis=0, prepend=depth[:1]))
    step = np.maximum(dx, dy)
    edge = ((step > jump) & erode(inside, 5)).astype(np.uint8)
    edge = cv2.morphologyEx(edge, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, marks, stats, _ = cv2.connectedComponentsWithStats(edge)
    border = distance_transform_edt(inside)
    whole = _sizeable(region, gap, 2 * least)
    for k in range(1, count):
        here = marks == k
        long = np.hypot(stats[k, cv2.CC_STAT_WIDTH], stats[k, cv2.CC_STAT_HEIGHT])
        crease = creases and long >= reach and np.median(border[here]) >= inset
        bridge = long >= gap and np.median(step[here]) > -EMPTY / 2
        if not crease and not bridge:
            continue
        # Carry both ends on to the border, where limb pixels were left out.
        here |= dilate(here, 11) & (step > jump) & inside
        line = cv2.resize(
            blur(here, 1.0), region.shape[::-1], interpolation=cv2.INTER_CUBIC
        )
        if _sizeable(region & (line < 0.2), gap, 2 * least) > whole:
            cut |= line >= 0.2
    return cut & region


def _room(region, gap):
    """Distance to the edge of a region, less half the paper gap."""
    far = cv2.distanceTransform(
        region.astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE
    )
    return far / _UP - gap / 2


def _sizeable(region, gap, least):
    drawn = (_room(region, gap) > 0).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(drawn)
    return int((stats[1:, cv2.CC_STAT_AREA] >= least * _UP**2).sum())


def _settle(labels, cut, parts, gap, least):
    """Open the paper gaps piece by piece and clear away crumbs.

    A crumb beside pieces of its own colour joins the nearest of them. One that
    is enclosed by other colours goes to its nearest neighbour, and one that
    borders the page is dropped, which keeps the outer contour calm. A small
    part of a different colour stays, because it is a separate object. Returns
    the visible part per fine pixel and, per part, the distance field to draw.
    """
    kinds = {t: k + 1 for k, t in enumerate(dict.fromkeys(p.tone for p in parts))}
    kind = np.array([0] + [kinds[p.tone] for p in parts], np.int32)[labels]
    pieces = []  # part, window, mask, clearance, area
    for i, window in enumerate(find_objects(np.where(cut, 0, labels), len(parts))):
        if window is None:
            continue
        window = _widen(window, labels.shape)
        room = _room((labels[window] == i + 1) & ~cut[window], gap)
        count, marks, stats, _ = cv2.connectedComponentsWithStats(
            (room > 0).astype(np.uint8)
        )
        for k in range(1, count):
            mask = marks == k
            area = stats[k, cv2.CC_STAT_AREA] / _UP**2
            pieces.append((i, window, mask, float(room[mask].max()), area))
    if not pieces:
        return np.zeros_like(labels), {}
    solid = [p for p in pieces if p[4] >= least] or pieces
    usual = float(np.median([p[3] for p in solid]))
    typical = float(np.median([p[4] for p in solid]))
    main = {}
    for number, (i, _, _, _, area) in enumerate(pieces):
        if i not in main or area > pieces[main[i]][4]:
            main[i] = number
    void = np.zeros(labels.shape, bool)
    kept = np.zeros(labels.shape, np.int32)
    joining = {}
    near = np.ones((round(gap * _UP) + 1,) * 2, np.uint8)
    for number, (i, window, mask, clear, area) in enumerate(pieces):
        zone = cv2.dilate(mask.astype(np.uint8), near) > 0
        ring = cv2.dilate(zone.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        around = kind[window][ring & ~zone]
        tone = kinds[parts[i].tone]
        page = (around == 0).mean()
        if (around == tone).mean() > 0.12:
            share = 0.9 if page > 0.25 else 0.4
            floor = max(least, min(share * typical, _SOLID))
            if area >= floor and clear >= usual / 3:
                kept[window][mask] = number + 1
            else:
                spot = joining.setdefault(tone, np.zeros(labels.shape, bool))
                spot[window] |= zone
            continue
        if main[i] == number:
            sound = area >= least and clear >= 0.9 * gap
        else:
            floor = max(least, _SOLID) if page > 0.4 else least
            sound = area >= floor and clear >= max(0.9 * gap, usual / 3)
        if sound:
            kept[window][mask] = number + 1
        elif page > 0.4:
            void[window] |= zone
    reach = 14 * _UP
    away, at = distance_transform_edt(kept == 0, return_indices=True)
    owner = np.where((labels > 0) & ~void & (away < reach), kept[tuple(at)], 0)
    same = np.array([0] + [kinds[parts[p[0]].tone] for p in pieces], np.int32)
    for tone, spot in joining.items():
        kin = np.where(same[kept] == tone, kept, 0)
        if not kin.any():
            continue
        away, at = distance_transform_edt(kin == 0, return_indices=True)
        spot = spot & (kept == 0) & (kind == tone) & (away < 2 * reach)
        owner[spot] = kin[tuple(at)][spot]
    settled = np.zeros(labels.shape, np.int32)
    rooms = {}
    for number, window in enumerate(find_objects(owner, len(pieces))):
        if window is None:
            continue
        i = pieces[number][0]
        window = _widen(window, labels.shape)
        mask = owner[window] == number + 1
        settled[window][mask] = i + 1
        full = rooms.setdefault(i, np.full(labels.shape, -1, np.float32))
        full[window] = np.maximum(full[window], _rounded(_room(mask, gap)))
    return settled, rooms


def _rounded(room, radius=3.0):
    """Take off thorns: every convex tip gets at least this radius.

    A tip behind a narrow neck comes loose this way and is dropped when small.
    """
    core = room > radius
    if not core.any():
        return room
    away = cv2.distanceTransform(
        (~core).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_PRECISE
    )
    room = np.minimum(room, radius - away / _UP)
    _, marks, stats, _ = cv2.connectedComponentsWithStats((room > 0).astype(np.uint8))
    size = stats[:, cv2.CC_STAT_AREA] / _UP**2
    loose = size < min(_SOLID, 0.3 * size[1:].max())
    loose[0] = False
    return np.where(loose[marks], -1, room)


def _widen(window, shape, pad=8):
    return tuple(
        slice(max(0, s.start - pad), min(n, s.stop + pad))
        for s, n in zip(window, shape, strict=True)
    )


def _tone(depth, mask, shade, part, solid):
    """Lambert light minus occlusion, continued a little past the visible edge.

    Very large pieces get broader light, so ribosomal RNA reads as one body
    and not as camouflage.
    """
    own = depth > EMPTY / 2
    grain = max(1.0, part.sigma / (10.6 if part.nucleic else 13.25))
    grain *= float(np.clip((solid / 26000) ** 0.5, 1, 1.7))
    light = normals(depth, own, 4.2 * grain) @ LIGHT - 0.6 * shade
    field = blur_inside(light, mask & own, 2.8 * grain)
    wide = blur_inside(light, mask & own, 9.0)
    return np.where(
        mask & own, field, np.where(blur(mask & own, 2.8) > 0.02, field, wide)
    )


def _patch(field, near):
    fine = cv2.resize(
        np.where(near, field, -1).astype(np.float32),
        (SIDE * _UP, SIDE * _UP),
        interpolation=cv2.INTER_LINEAR,
    )
    return fine


def _contours(field, sigma, least):
    """Outlines of `field > 0` as smooth closed polylines in fixed point.

    Smoothing runs along the arc, so thin necks survive. The second pass undoes
    the shrinkage of the first.
    """
    found, tree = cv2.findContours(
        (field > 0).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE
    )
    if tree is None:
        return []
    paths = []
    for contour, links in zip(found, tree[0], strict=True):
        hole = links[3] >= 0
        if cv2.contourArea(contour) < least * _UP**2:
            continue
        line = _resample((contour[:, 0, :] + 0.5) / _UP, 0.75)
        width = min(sigma / 0.75, len(line) / 9)
        once = gaussian_filter1d(line, width, axis=0, mode="wrap")
        line = 2 * once - gaussian_filter1d(once, width, axis=0, mode="wrap")
        path = _fixed(line)
        if pyclipper.Orientation(path) == hole:
            path.reverse()
        paths.append(path)
    # Union removes the rare self-crossing left by smoothing.
    return pyclipper.SimplifyPolygons(paths, pyclipper.PFT_NONZERO) if paths else []


def _fixed(line):
    return [(round(x * _UNIT), round(y * _UNIT)) for x, y in line]


def _clip(paths, frame, least):
    """Keep what lies inside `frame`, then drop specks and pinholes."""
    inside = _overlap(paths, frame)
    kept = [path for path in inside if abs(pyclipper.Area(path)) >= least * _UNIT**2]
    if not kept:
        return []
    # The second pass restores the holes of the frame, which show paper.
    kept = _overlap(pyclipper.SimplifyPolygons(kept, pyclipper.PFT_POSITIVE), frame)
    return [path for path in kept if abs(pyclipper.Area(path)) > 4 * _UNIT**2]


def _overlap(paths, frame):
    if not paths or not frame:
        return []
    tool = pyclipper.Pyclipper()
    tool.AddPaths(paths, pyclipper.PT_SUBJECT, True)
    tool.AddPaths(frame, pyclipper.PT_CLIP, True)
    return tool.Execute(
        pyclipper.CT_INTERSECTION, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO
    )


def _resample(points, step):
    """Even spacing along a closed polyline."""
    closed = np.vstack([points, points[:1]]).astype(np.float64)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
    count = max(8, round(along[-1] / step))
    at = np.linspace(0, along[-1], count, endpoint=False)
    return np.stack([np.interp(at, along, closed[:, k]) for k in (0, 1)], 1)


def _curves(paths, bend=32, span=34, step=0.75):
    """Fit closed cubic curves with few nodes. Sharp clip corners stay sharp."""
    ops = []
    for path in paths:
        line = _resample(np.array(path, float) / _UNIT, step)
        n = len(line)
        ahead = np.roll(line, -1, 0) - line
        heading = np.unwrap(np.arctan2(ahead[:, 1], ahead[:, 0]))
        reach = 3
        turn = np.abs(
            np.angle(np.exp(1j * (np.roll(heading, -reach) - np.roll(heading, reach))))
        )
        peak = turn >= np.maximum.reduce([np.roll(turn, k) for k in range(-4, 5)])
        corner = peak & (turn > np.deg2rad(62))
        curl = np.abs(np.angle(np.exp(1j * (heading - np.roll(heading, 1)))))
        start = int(np.argmax(corner)) if corner.any() else 0
        nodes, turned, run = [start], 0.0, 0.0
        for k in range(1, n):
            at = (start + k) % n
            turned, run = turned + curl[at], run + step
            if corner[at] or turned > np.deg2rad(bend) or run > span:
                if run < 2.2 and not corner[at]:
                    continue
                nodes.append(at)
                turned = run = 0.0
        if len(nodes) < 3:
            nodes = [start, (start + n // 3) % n, (start + 2 * n // 3) % n]
        smooth = np.roll(line, -2, 0) - np.roll(line, 2, 0)
        smooth /= np.linalg.norm(smooth, axis=1, keepdims=True) + 1e-9
        leave = np.roll(line, -2, 0) - line
        leave /= np.linalg.norm(leave, axis=1, keepdims=True) + 1e-9
        arrive = line - np.roll(line, 2, 0)
        arrive /= np.linalg.norm(arrive, axis=1, keepdims=True) + 1e-9
        ops.append(("M", tuple(map(float, line[nodes[0]]))))
        for a, b in zip(nodes, nodes[1:] + nodes[:1], strict=True):
            handle = ((b - a) % n or n) * step / 3
            out = leave[a] if corner[a] else smooth[a]
            back = arrive[b] if corner[b] else smooth[b]
            ops.append(
                (
                    "C",
                    tuple(map(float, line[a] + out * handle)),
                    tuple(map(float, line[b] - back * handle)),
                    tuple(map(float, line[b])),
                )
            )
        ops.append(("Z",))
    return ops


def _flat(ops):
    """Points along fitted curves, about one per style unit."""
    t = np.linspace(0, 1, 25)[1:, None]
    paths, line = [], []
    for op in ops:
        if op[0] == "M":
            line = [np.array([op[1]])]
        elif op[0] == "C":
            a, (b, c, d) = line[-1][-1], (np.array(p) for p in op[1:])
            line.append(
                (1 - t) ** 3 * a
                + 3 * (1 - t) ** 2 * t * b
                + 3 * (1 - t) * t**2 * c
                + t**3 * d
            )
        else:
            paths.append(_fixed(np.vstack(line)[:-1]))
    return paths
