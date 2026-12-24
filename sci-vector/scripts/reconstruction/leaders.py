"""Lift the thin lines that join a printed label to the artwork it names.

A leader drawn across a cell cuts every region it crosses in two. It is found
before the picture is divided, kept as its own live stroke, and the paint on
either side is joined beneath it. That joined paint is an estimate and is
counted as such.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .healing import footprint, heal
from .model import Stroke

REACH = 9  # half the width of the strip sampled across a stroke
MAX_SEGMENTS = 6


class _Pointer(Exception):
    """This stroke carries an arrowhead, so it is a connection and not a leader."""


@dataclass
class _Run:
    start: np.ndarray
    end: np.ndarray
    width: float


def paper_colour(rgb, visible):
    """A flat page is needed to see where a leader starts. Otherwise lift nothing."""
    edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(np.int16)
    paper = np.median(edge, axis=0)
    if (np.max(abs(edge - paper), axis=1) <= 14).mean() < 0.5:
        return None
    return paper


def _strip(rgb, start, along, length, half=REACH):
    """Sample colours along a line, with rows for distance and columns across it."""
    across = np.array([-along[1], along[0]])
    t = np.arange(int(length))[:, None, None]
    v = np.arange(-half, half + 0.5, 0.5)[None, :, None]
    grid = (start - 0.5 + t * along + v * across).astype(np.float32)
    return cv2.remap(
        rgb, grid, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    ).astype(np.float32)


def _coverage(strip, ink, width):
    """How much of each sample is stroke, judged against the paint on both sides."""
    middle = strip.shape[1] // 2
    side = min(middle, round((width / 2 + 2) * 2))
    result = []
    contrast = []
    for sign in (-1, 1):
        ground = strip[:, middle + sign * side]
        step = ink - ground
        power = np.maximum((step**2).sum(1), 1)
        delta = strip - ground[:, None]
        part = (delta * step[:, None]).sum(2) / power[:, None]
        # Colour off the line between ink and ground is some other object.
        miss = np.abs(delta - part[..., None] * step[:, None]).max(2)
        part[miss > 60] = 0
        result.append(part)
        contrast.append(np.abs(step).max(1))
    return result, np.minimum(*contrast)


def _length(hit, unclear):
    """Follow matches from the start. Same-coloured ground may hide a short piece."""
    missed = hidden = 0
    last = -1
    for t, (ok, blind) in enumerate(zip(hit.tolist(), unclear.tolist())):
        if ok:
            last, missed, hidden = t, 0, 0
        elif blind:
            hidden += 1
        else:
            missed += 1
        if missed > 3 or hidden > 16:
            break
    return last + 1


def _head(rgb, end, along, ink, width):
    """An arrowhead or a dot widens a stroke by the same amount on both sides.

    A leader that stops among outlines also meets dark ink, but never as evenly.
    """
    half = int(max(REACH, 3.5 * width + 4))
    behind = 6 * width + 16
    strip = _strip(rgb, end - behind * along, along, 1.5 * behind, half)
    middle = strip.shape[1] // 2
    reach = []
    for side in (strip[:, middle::-1], strip[:, middle:]):
        ground = side[:, -1:]
        step = ink - ground
        part = ((side - ground) * step).sum(2) / np.maximum((step**2).sum(2), 1)
        part[np.abs(step).max(2)[:, 0] < 45] = 0
        solid = np.cumprod(part > 0.25, axis=1) * part.clip(0, 1)
        reach.append(solid.sum(1) / 2)
    small, large = np.minimum(*reach), np.maximum(*reach)
    even = (
        (small >= width / 2 + 0.7)
        & (large < half - 1.5)
        & (large - small <= np.maximum(0.9, 0.22 * large))
    )
    runs = np.flatnonzero(np.diff(np.r_[False, even, False])).reshape(-1, 2)
    return any(b - a >= 4 and small[a:b].max() >= width / 2 + 1.5 for a, b in runs)


def _follow(rgb, start, along, ink, width):
    """Extend a straight stroke, refining its direction from the pixels it covers."""
    span = int(np.hypot(*rgb.shape[:2]))
    length = 14
    offsets = np.arange(-REACH, REACH + 0.5, 0.5)
    near = abs(offsets) <= 2
    for _ in range(9):
        reach = min(span, max(28, length * 2))
        strip = _strip(rgb, start, along, reach)
        (left, right), contrast = _coverage(strip, ink, width)
        middle = strip.shape[1] // 2
        window = np.s_[:, middle - 2 : middle + 3]
        a, b = left[window].max(1), right[window].max(1)
        hit = (np.maximum(a, b) >= 0.55) & (np.minimum(a, b) >= 0.35)
        # Both sides of a stroke are clear of ink within a few pixels.
        found = _length(hit & (contrast >= 45), contrast < 45)
        if found < 8:
            return None
        weight = np.clip(np.minimum(left, right)[:found, near], 0, 1)
        weight[~hit[:found]] = 0
        total = weight.sum(1)
        use = total > 0.4
        if use.sum() < 6:
            return None
        rows = np.arange(found)[use]
        centre = (weight[use] * offsets[near]).sum(1) / total[use]
        slope, shift = np.polyfit(rows, centre, 1)
        full = np.clip(np.minimum(left, right)[:found][use], 0, 1)
        body = np.median(full[:, abs(offsets) <= max(3, width)].sum(1)) / 2
        width = float(np.clip(body, 0.8, 7))
        across = np.array([-along[1], along[0]])
        start = start + shift * across
        along = along + slope * across
        along = along / np.linalg.norm(along)
        if found <= length and abs(slope) < 1e-3:
            break
        length = found
    end = start + (found - 1) * along
    return _Run(start, end, width), along


def _rays(rgb, centre, ink, width, paper):
    """Directions in which a thin stroke of this colour leaves a point."""
    angles = np.arange(0, 360, 2)
    circle = np.column_stack((np.cos(np.radians(angles)), np.sin(np.radians(angles))))
    votes = np.ones(len(angles), bool)
    for radius in (7 + width, 11 + width):
        grid = (centre - 0.5 + circle * radius).astype(np.float32)[None]
        tone = cv2.remap(rgb, grid, None, cv2.INTER_LINEAR, borderValue=paper.tolist())
        tone = tone[0].astype(np.float32)
        power = max(1.0, float(((ink - paper) ** 2).sum()))
        part = ((tone - paper) @ (ink - paper)) / power
        miss = np.abs(tone - paper - part[:, None] * (ink - paper)).max(1)
        votes &= (part > 0.45) & (miss < 45)
    if votes.all() or not votes.any():
        return []
    turn = int(np.flatnonzero(~votes)[0])
    rolled = np.roll(votes, -turn)
    runs = np.flatnonzero(np.diff(np.r_[False, rolled, False])).reshape(-1, 2)
    limit = np.degrees((2.2 * width + 5) / (9 + width)) / 2
    return [
        np.radians(float(2 * (turn + (a + b - 1) / 2)))
        for a, b in runs
        if b - a <= limit
    ]


def _ring(rgb, end, along, ink, width):
    """An open circle of the same stroke marks a place rather than an arrowhead."""
    angles = np.radians(np.arange(0, 360, 6))
    circle = np.column_stack((np.cos(angles), np.sin(angles)))
    best = None
    for radius in np.arange(4, 24, 0.5):
        for slack in (-1, 0, 1, 2):
            centre = end + (radius + slack) * along
            ring = (centre - 0.5 + circle * radius).astype(np.float32)[None]
            inner = (centre - 0.5 + circle * radius * 0.5).astype(np.float32)[None]
            tone = cv2.remap(rgb, ring, None, cv2.INTER_LINEAR).astype(np.float32)[0]
            core = cv2.remap(rgb, inner, None, cv2.INTER_LINEAR).astype(np.float32)[0]
            gap = np.abs(tone - ink).max(1)
            if (gap < 95).mean() < 0.9 or (np.abs(core - ink).max(1) < 95).mean() > 0.3:
                continue
            error = float(gap.mean())
            if best is None or error < best[0]:
                best = error, centre, float(radius)
    return None if best is None or best[0] > 70 else best[1:]


def _dot(rgb, end, along, ink, width):
    """A solid round terminal marks a place. An arrowhead has corners and a point."""
    angles = np.radians(np.arange(0, 360, 10))
    circle = np.column_stack((np.cos(angles), np.sin(angles)))
    reach = np.arange(0, 28, 0.5)
    best = None
    # The stroke may be measured up to either side of the dot.
    for shift in np.arange(-14, 14.5, 0.5):
        centre = end + shift * along
        grid = centre + reach[:, None, None] * circle
        tone = cv2.remap(
            rgb, (grid - 0.5).astype(np.float32), None, cv2.INTER_LINEAR
        ).astype(np.float32)
        solid = np.cumprod(np.abs(tone - ink).max(2) < 60, axis=0).sum(0) / 2
        radius = float(np.median(solid))
        # A blunt end or a touch of similar paint is never this much wider.
        if not max(2.5, 1.2 * width) <= radius <= 13:
            continue
        # Leave out the sector where the stroke itself arrives.
        free = circle @ -along < np.cos(min(1.4, (width / 2 + 2.5) / radius))
        spread = float(np.ptp(solid[free]))
        if spread > max(1.5, 0.25 * radius):
            continue
        if best is None or spread < best[0]:
            best = spread, centre, radius
    return None if best is None else best[1:]


def _seeds(ink_map, rgb, boxes):
    """The free end of a thin stroke that starts beside a label, with its colour."""
    _h, _w = ink_map.shape
    # Letters belong to their own label and never start a neighbour's leader.
    strokes = ink_map.astype(np.uint8)
    _, marks, stats, _ = cv2.connectedComponentsWithStats(strokes)
    for x, y, r, b in boxes:
        inside, count = np.unique(marks[y:b, x:r], return_counts=True)
        letters = inside[(inside > 0) & (count >= 0.8 * stats[inside, 4])]
        view = strokes[max(0, y - 6) : b + 6, max(0, x - 6) : r + 6]
        view[np.isin(marks[max(0, y - 6) : b + 6, max(0, x - 6) : r + 6], letters)] = 0
    for number, (x, y, r, b) in enumerate(boxes):
        size = b - y
        pad = int(np.clip(1.3 * size, 14, 44))
        reach = max(6, 0.7 * size)
        ox, oy = max(0, x - pad), max(0, y - pad)
        tile = strokes[oy : b + pad, ox : r + pad]
        n, marks, stats, _ = cv2.connectedComponentsWithStats(tile)
        for i in range(1, n):
            _a, _c, dx, dy, area = map(int, stats[i])
            if max(dx, dy) < 9 or area > 9 * max(dx, dy):
                continue
            ys, xs = np.nonzero(marks == i)
            xs, ys = xs + ox + 0.5, ys + oy + 0.5
            away = np.maximum(np.maximum(x - xs, xs - r), np.maximum(y - ys, ys - b))
            if (away > 1).mean() < 0.4:
                continue
            k = int(away.argmin())
            if away[k] <= reach:
                close = np.hypot(xs - xs[k], ys - ys[k]) < 12
                u, v = xs[close].astype(int), ys[close].astype(int)
                tone = rgb[v, u].astype(np.float32)
                yield number, float(max(away[k], 0)), np.array([xs[k], ys[k]]), tone


def _back(rgb, run, along, ink):
    """Recover the few pixels between the seed and the true end of the stroke."""
    strip = _strip(rgb, run.start, -along, 40)
    (left, right), _ = _coverage(strip, ink, run.width)
    middle = strip.shape[1] // 2
    window = np.s_[:, middle - 2 : middle + 3]
    hit = np.minimum(left[window].max(1), right[window].max(1)) >= 0.5
    count = _length(hit, np.zeros(len(hit), bool))
    return run.start - max(0, count - 1) * along


def _branches(rgb, depth, run, along, ink):
    """Places on blank paper where a second line of the same stroke joins this one."""
    across = np.array([-along[1], along[0]])
    length = int(np.linalg.norm(run.end - run.start))
    t = np.arange(8, length - 8)
    if not len(t):
        return
    h, w = depth.shape
    side = {}
    for sign in (-1, 1):
        points = run.start + t[:, None] * along + sign * (run.width / 2 + 5) * across
        u, v = np.floor(points).astype(int).T
        ok = (u >= 0) & (v >= 0) & (u < w) & (v < h)
        tone = np.full((len(t), 3), 255.0)
        tone[ok] = rgb[v[ok], u[ok]]
        blank = np.zeros(len(t), bool)
        blank[ok] = depth[v[ok], u[ok]] <= 14
        side[sign] = np.abs(tone - ink).max(1) < 90, blank
    for sign, (same, blank) in side.items():
        opposite = side[-sign][1]
        runs = np.flatnonzero(np.diff(np.r_[False, same, False])).reshape(-1, 2)
        for a, b in runs:
            around = np.r_[blank[max(0, a - 9) : max(0, a - 3)], blank[b + 3 : b + 9]]
            if (
                b - a <= 3 * run.width + 4
                and len(around) >= 6
                and around.mean() > 0.9
                and opposite[a:b].mean() > 0.9
            ):
                yield run.start + (t[0] + (a + b - 1) / 2) * along


def _trace(rgb, depth, painted, boxes, number, seed, tone):
    """Follow one stroke from a label through bends and forks to artwork."""
    _h, _w = painted.shape
    paper = np.median(np.concatenate((rgb[0], rgb[-1])), axis=0).astype(np.float32)
    away = np.abs(tone - paper).max(1)
    if away.max() < 70:
        return None
    ink = np.median(tone[away >= 0.85 * away.max()], axis=0)
    own = boxes[number]
    size = own[3] - own[1]
    inset = min(5.0, 0.25 * size)  # detector boxes are looser than the letters
    width = 2.0
    paths, tips, widths, rings, dots = [], [], [], [], []
    pending = [(np.array(seed), None, False)]
    while pending:
        node, arrived, fork = pending.pop()
        rays = [
            a
            for a in _rays(rgb, node, ink, width, paper)
            if not _within(node + 10 * np.array([np.cos(a), np.sin(a)]), own, -inset)
        ]
        if arrived is None and any(
            abs(abs((a - b + np.pi) % (2 * np.pi) - np.pi) - np.pi) < 0.3
            for a in rays
            for b in rays
        ):
            return None  # The label sits beside the middle of a rule or an outline.
        grown = False
        for angle in rays:
            along = np.array([np.cos(angle), np.sin(angle)])
            turn = None if arrived is None else float(along @ arrived)
            if turn is not None and (turn < -0.9 or (fork and turn > 0.9)):
                continue
            found = _follow(rgb, node, along, ink, width)
            if found is None:
                continue
            run, along = found
            if arrived is None:
                run.start = _back(rgb, run, along, ink)
            else:
                run.start = (
                    run.start + min(0.0, float((node - run.start) @ along)) * along
                )
            if np.linalg.norm(run.end - run.start) < 10:
                continue
            if any(_beside((run.start + run.end) / 2, a, b) for a, b in paths):
                continue
            # A run of short, slightly turned pieces is a curve, not a leader.
            if len(paths) >= MAX_SEGMENTS or (turn is not None and turn > 0.9):
                return None
            grown = True
            widths.append(run.width)
            circle = _ring(rgb, run.end, along, ink, run.width)
            if circle is not None:
                centre, radius = circle
                if not _touches(painted, centre, 2, 0.5):
                    return None  # An open terminal on paper belongs to a circuit.
                paths.append((run.start, centre - radius * along))
                rings.append((*centre, radius))
                tips.append((centre, along))
                continue
            dot = _dot(rgb, run.end, along, ink, run.width)
            if dot is not None:
                centre, radius = dot
                if not _surrounded(painted, centre, radius + 3):
                    return None  # A terminal on blank paper names nothing.
                if arrived is None and _curves(rgb, run.start, -along, ink, run.width):
                    return None
                paths.append((run.start, centre))
                dots.append((*centre, radius))
                tips.append((centre, along))
                continue
            if _head(rgb, run.end, along, ink, run.width) or _head(
                rgb, run.start, -along, ink, run.width
            ):
                raise _Pointer
            if _curves(rgb, run.end, along, ink, run.width) or (
                arrived is None and _curves(rgb, run.start, -along, ink, run.width)
            ):
                return None
            paths.append((run.start, run.end))
            pending.extend(
                (p, along, True) for p in _branches(rgb, depth, run, along, ink)
            )
            if _touches(painted, run.end + 2.5 * along, 2, 0.5):
                tips.append((run.end, along))
            else:
                pending.append((run.end, along, False))
        if not grown and not fork:
            if arrived is None:
                return None
            tips.append((node, arrived))
        if widths:
            width = float(np.median(widths))
    if not tips or max(widths) > 2.2 * min(widths) + 1 or width > 0.35 * size:
        return None
    # Anything no larger than a letter may well be one that OCR missed.
    # No letter is a level stroke with a round terminal, so those may be shorter.
    points = np.array(paths).reshape(-1, 2)
    least = (0.8 if dots else 1.4) * size
    if np.linalg.norm(np.ptp(points, axis=0)) < max(5 * width, least):
        return None
    # A line between two labels is a connection in a pathway, not a leader.
    block = [own]
    for box in boxes:
        if any(_near(box, other, 0.5 * size) for other in block):
            block.append(box)
    if any(
        box not in block and _within(tip, box, 0.7 * (box[3] - box[1]))
        for tip, _ in tips
        for box in boxes
    ):
        return None
    stroke = Stroke(
        [[tuple(map(float, a)), tuple(map(float, b))] for a, b in paths],
        width,
        "#" + "".join(f"{round(float(c)):02X}" for c in ink),
        [tuple(map(float, ring)) for ring in rings],
        dots=[tuple(map(float, dot)) for dot in dots],
    )
    stroke.casing = _casing(rgb, paper, paths, width)
    artwork = painted & ~footprint(painted.shape, stroke)
    # A leader may stop just short of the thing it names.
    marked = {(x, y) for x, y, _ in stroke.dots}
    aimed = [
        tip
        if tuple(map(float, tip)) in marked
        else next(
            (
                tip + k * along
                for k in np.arange(1.5, 11)
                if _touches(artwork, tip + k * along)
            ),
            None,
        )
        for tip, along in tips
    ]
    ends = [t for t in aimed if t is not None]
    if not ends and not _crosses(artwork, paths, width):
        return None
    if _attached(rgb, depth, ink, stroke) or _outlines(rgb, paths, width):
        return None
    stroke.tips = [tuple(map(float, t)) for t in ends or [t for t, _ in tips]]
    return stroke


def _attached(rgb, depth, ink, stroke):
    """Whether other lines of the same ink hug this one, as in a ring or a circuit."""
    core = footprint(depth.shape, stroke)
    x, y, w, h = cv2.boundingRect(core.astype(np.uint8))
    roi = np.s_[max(0, y - 9) : y + h + 9, max(0, x - 9) : x + w + 9]
    core = core[roi].astype(np.uint8)
    same = (np.abs(rgb[roi].astype(np.float32) - ink).max(2) < 70).astype(np.uint8)
    near = cv2.dilate(core, np.ones((13, 13), np.uint8)) > 0
    # Only judge blank paper. Artwork beside a leader may be outlined in the same ink.
    paint = cv2.dilate(
        (depth[roi] > 14).astype(np.uint8) & ~same & 1, np.ones((5, 5), np.uint8)
    )
    rest = near & (core == 0) & (same > 0) & (paint == 0)
    return rest.sum() > 0.35 * core.sum()


def _outlines(rgb, paths, width):
    """An outline separates two paints. A leader has the same paint on both sides."""
    h, w = rgb.shape[:2]
    same = total = 0
    for a, b in paths:
        length = max(1.0, float(np.linalg.norm(b - a)))
        side = np.array([a[1] - b[1], b[0] - a[0]]) / length
        steps = np.linspace(a, b, max(2, int(length)))
        tones = []
        for offset in (width / 2 + 3, -width / 2 - 3):
            u, v = np.floor(steps + offset * side).astype(int).T
            tones.append(rgb[v.clip(0, h - 1), u.clip(0, w - 1)].astype(np.int16))
        same += int((np.abs(tones[0] - tones[1]).max(1) <= 40).sum())
        total += len(steps)
    return same < 0.5 * total


def _family(strokes):
    """Leaders in one figure share a pen. Odd ones out are usually artwork."""

    def alike(a, b):
        tones = [np.array(list(bytes.fromhex(s.color[1:]))) for s in (a, b)]
        return np.abs(tones[0] - tones[1]).max() <= 60 and max(
            a.width, b.width
        ) <= 1.35 * min(a.width, b.width)

    groups = [[b for b in strokes if alike(a, b)] for a in strokes]
    best = max(groups, key=len)
    return strokes if len(best) < 3 else best


def _curves(rgb, end, along, ink, width):
    """Whether the same thin line goes on beyond its straight part, bending away."""
    base = np.arctan2(along[1], along[0])
    spread = np.radians(np.arange(-60, 61, 3))
    seen = []
    for radius in (6.0, 9.0, 12.0):
        angles = base + spread
        ring = np.column_stack((np.cos(angles), np.sin(angles))) * radius
        grid = (end - 0.5 + ring).astype(np.float32)[None]
        tone = cv2.remap(rgb, grid, None, cv2.INTER_LINEAR).astype(np.float32)[0]
        same = np.abs(tone - ink).max(1) < 80
        runs = np.flatnonzero(np.diff(np.r_[False, same, False])).reshape(-1, 2)
        fits = [
            np.degrees(spread[(a + b - 1) // 2])
            for a, b in runs
            if (b - a) * np.radians(3) * radius <= width + 3
        ]
        seen.append(fits)
    return any(
        abs(a) <= 24 and abs(a - b) <= 12 and abs(b - c) <= 12
        for a in seen[0]
        for b in seen[1]
        for c in seen[2]
    )


def _casing(rgb, paper, paths, width):
    """Measure a blank margin that separates the line from the paint it crosses."""
    h, w = rgb.shape[:2]
    margins = []
    for a, b in paths:
        a, b = np.array(a), np.array(b)
        length = max(1.0, float(np.linalg.norm(b - a)))
        side = np.array([a[1] - b[1], b[0] - a[0]]) / length
        steps = np.linspace(a, b, max(2, int(length)))
        reach = np.arange(1.5, 12)
        for sign in (-1, 1):
            grid = steps[:, None] + sign * (width / 2 + reach)[None, :, None] * side
            u = np.floor(grid[..., 0]).astype(int).clip(0, w - 1)
            v = np.floor(grid[..., 1]).astype(int).clip(0, h - 1)
            blank = np.abs(rgb[v, u] - paper).max(2) <= 24
            clear = np.cumprod(blank, axis=1).sum(1)
            margins.extend(clear[clear < len(reach)].tolist())
    if len(margins) < 30:
        return 0.0
    middle = float(np.median(margins))
    return middle + 1.5 if middle >= 2 and np.percentile(margins, 25) >= 1 else 0.0


def _beside(point, a, b):
    step = b - a
    t = np.clip((point - a) @ step / (step @ step), 0, 1)
    return np.linalg.norm(point - a - t * step) < 3


def _within(point, box, pad):
    x, y, r, b = box
    return x - pad <= point[0] <= r + pad and y - pad <= point[1] <= b + pad


def _near(a, b, pad):
    return min(a[2], b[2]) + pad > max(a[0], b[0]) and min(a[3], b[3]) + pad > max(
        a[1], b[1]
    )


def _crosses(painted, paths, width):
    """A leader may stop in a pale gap after passing over artwork. A rule may not."""
    h, w = painted.shape
    hits = total = 0
    for a, b in paths:
        a, b = np.array(a), np.array(b)
        length = np.linalg.norm(b - a)
        if length > 0.45 * max(h, w) or min(abs(b - a)) < 0.03 * length:
            return False
        side = np.array([a[1] - b[1], b[0] - a[0]]) / length
        steps = np.linspace(a, b, max(2, int(length)))
        for offset in (width / 2 + 3, -width / 2 - 3):
            u, v = np.floor(steps + offset * side).astype(int).T
            ok = (u >= 0) & (v >= 0) & (u < w) & (v < h)
            hits += int(painted[v[ok], u[ok]].sum())
            total += len(steps)
    return hits >= max(16, 0.12 * total)


def _surrounded(painted, centre, radius):
    """Whether artwork lies on most sides of a terminal rather than along one edge."""
    angles = np.radians(np.arange(0, 360, 15))
    ring = centre + radius * np.column_stack((np.cos(angles), np.sin(angles)))
    u, v = np.floor(ring).astype(int).T
    h, w = painted.shape
    ok = (u >= 0) & (v >= 0) & (u < w) & (v < h)
    return bool(ok.all() and painted[v, u].mean() >= 0.25)


def _touches(painted, point, radius=3, share=0.12):
    x, y = np.floor(point).astype(int)
    if x < 0 or y < 0:
        return False
    tile = painted[
        max(0, y - radius) : y + radius + 1, max(0, x - radius) : x + radius + 1
    ]
    return bool(tile.size and tile.mean() > share)


def lift_leaders(original, boxes):
    """Return the picture without its label leaders, the leaders and their pixels."""
    visible = original[:, :, 3] >= 16
    rgb = original[:, :, :3]
    if not visible.all():
        alpha = original[:, :, 3:].astype(np.uint16)
        rgb = (255 - (255 - rgb.astype(np.uint16)) * alpha // 255).astype(np.uint8)
    rgb = np.ascontiguousarray(rgb)
    paper = paper_colour(rgb, visible)
    if paper is None or not boxes:
        return original, [], np.zeros(visible.shape, np.uint16)
    depth = np.max(abs(rgb.astype(np.int16) - paper), axis=2)
    # Thin marks only. A fill that a leader happens to touch is not part of it.
    thin = cv2.morphologyEx(rgb, cv2.MORPH_BLACKHAT, np.ones((9, 9), np.uint8)).max(2)
    ink = (thin > 60) & (depth > 60)
    painted = depth > 14
    # Lettering is ink but never the end of a leader.
    for x, y, r, b in boxes:
        painted[y:b, x:r] = False
    found, taken = [], np.zeros(visible.shape, np.uint16)
    pointers = 0
    options = sorted(_seeds(ink, rgb, boxes), key=lambda item: (item[1], item[0]))
    for number, _, seed, tone in options:
        x, y = np.floor(seed).astype(int)
        if taken[y, x]:
            continue
        try:
            stroke = _trace(rgb, depth, painted, boxes, number, seed, tone)
        except _Pointer:
            pointers += 1
            continue
        if stroke is None:
            continue
        mask = footprint(visible.shape, stroke)
        if (taken[mask] == 0).sum() < 0.6 * mask.sum():
            continue
        stroke.label = tuple(map(int, boxes[number]))
        found.append(stroke)
        taken[mask] = len(found)
    # Where most lines beside labels are arrows, the plain ones are connections too.
    if len(found) <= pointers:
        return original, [], np.zeros_like(taken)
    found = _family(found)
    taken[:] = 0
    for number, stroke in enumerate(found, 1):
        taken[footprint(visible.shape, stroke) & (taken == 0)] = number
    return heal(original, taken > 0), found, taken
