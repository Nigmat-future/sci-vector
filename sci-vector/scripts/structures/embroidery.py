"""Silk embroidery: every part is filled with rows of satin stitch on linen.

The rows follow the visible outline of a part and the thread tones follow the
light on its smoothed surface. A single stitch does not stand for an atom, a
residue or a bond.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from zlib import crc32

import cv2
import numpy as np
from harness.scene import mix
from scipy.ndimage import find_objects

from .common import add
from .common import layer as new_layer
from .cutout import _UNIT, _contours, _folds, _regions, _settle
from .shapes import area, both, curves, offset, resample, stage, union, without
from .surface import SIDE, blur, blur_inside, dilate, slopes

PAPER = "F6EFE2"
PALETTE = {
    "ink": "2B5291",
    "steel": "6BA3C6",
    "clay": "C4405C",
    "ochre": "DB9F33",
    "sage": "469583",
    "blush": "E8958B",
    "stone": "9A89A6",
}
SHADOW, SILK = "2B1637", "FFF4DC"
LUSTRE = np.deg2rad(-52)  # threads across this heading catch the light

LEAN = np.deg2rad(17)  # threads slant, neighbours to opposite sides
ROW = 13.0  # height of one row of stitches
PITCH = 2.45  # from thread to thread
WIDTH = 2.15
TONES = 9
GAP = 1.8  # cloth between two parts, covered by a cord
REACH = 3.6  # half the width of a crack that the underlay closes
INSET = 0.6  # from the outline to the edge of the underlay
FINE = 2  # pixels per style unit in the coverage raster
BATCH = 30_000  # points sampled in one call


@dataclass
class Patch:
    """One part cut out of the canvas, with the fields that steer its threads."""

    paths: list[np.ndarray]
    corner: np.ndarray
    room: np.ndarray  # distance to the outline, negative outside
    turn: np.ndarray  # cosine and sine of twice the stitch angle
    inward: np.ndarray  # slope of `room`
    span: np.ndarray  # longest thread that may run from edge to edge
    light: np.ndarray

    def at(self, field, points):
        """Bilinear value of a field at canvas points."""
        spot = (np.asarray(points, float) - self.corner - 0.5).astype(np.float32)
        spot, shape = spot.reshape(-1, 1, 2), spot.shape[:-1]
        # OpenCV reads fewer than 32,768 points at once. A large part needs more.
        flat = [
            cv2.remap(
                field,
                spot[i : i + BATCH],
                None,
                cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )
            for i in range(0, len(spot), BATCH)
        ]
        return np.concatenate(flat).reshape(*shape, *field.shape[2:])

    def heading(self, points):
        """Unit vector of the stitch direction, one of the two along the line."""
        turn = self.at(self.turn, points)
        half = np.arctan2(turn[..., 1], turn[..., 0]) / 2
        return np.stack([np.cos(half), np.sin(half)], -1)


def embroidery(scene, subject, box, *, prefix="", tones=None, paper=None):
    """Satin stitch in silk. Far parts are a little closer to the `paper` colour."""
    paper = paper or PAPER
    palette = {**PALETTE, **(tones or {})}
    view = stage(subject)
    outlines = _outlines(view, subject)
    if not outlines:
        return
    low, high = np.percentile(view.front[view.seen], [3, 97])
    order = [i for i in view.order() if i in outlines]
    drawn = np.zeros((SIDE, SIDE), np.uint8)
    nearer = _nearer(outlines, order)
    seams = Seams(outlines)
    for i in order:
        part, mask = subject.parts[i], view.mask(i)
        far = float(
            np.clip((high - view.front[mask].mean()) / max(high - low, 1), 0, 1)
        )
        silk = Silk(mix(palette[part.tone], paper, 0.14 * far))
        patch = _patch(outlines[i], view, nearer[i], 1 if i % 2 else -1)
        cloth = new_layer(scene, part.key, part.label, box, prefix)
        rng = np.random.default_rng(crc32(part.key.encode()))
        add(cloth, "Underlay", _underlay(patch.paths, seams), box, fill=silk.deep)
        threads = _sew(patch, rng)
        _lay(cloth, box, patch, threads, silk, rng)
        _cord(cloth, box, patch, drawn, silk)
        _fill(drawn, patch.paths)


class Silk:
    """Thread tones of one pigment, from its shadow to its sheen."""

    def __init__(self, pigment):
        self.body = _dyeable(pigment)
        self.dark = mix(_dye(self.body, 2), SHADOW, 0.24)
        self.light = mix(_dye(self.body, 0.42), SILK, 0.44)
        self.deep = mix(self.dark, "000000", 0.3)

    def tone(self, t):
        if t < 0.45:
            return mix(self.dark, self.body, t / 0.45)
        return mix(self.body, self.light, (t - 0.45) / 0.55)


def _dye(pigment, strength):
    """More or less dye of one kind. Dark threads stay colourful this way."""
    return "".join(
        f"{round(255 * (int(pigment[k : k + 2], 16) / 255) ** strength):02X}"
        for k in (0, 2, 4)
    )


def _dyeable(pigment, low=0.27, high=0.8):
    """Black and white leave no room for darker or lighter threads beside them."""
    r, g, b = (int(pigment[k : k + 2], 16) / 255 for k in (0, 2, 4))
    value = 0.3 * r + 0.59 * g + 0.11 * b
    if value < low:
        return mix(pigment, SILK, low - value)
    return mix(pigment, SHADOW, max(0.0, value - high))


def _outlines(view, subject):
    """Clean silhouette of every visible part, crumbs settled as in cutout.

    Each part counts as a colour of its own there, so that no chain is melted
    into a neighbour of the same tone.
    """
    labels = _regions(view.owner, view.seen, len(subject.parts))
    cut = np.zeros(labels.shape, bool)
    for i, near in enumerate(find_objects(labels, len(subject.parts))):
        if near is None:
            continue
        crop = tuple(slice(max(0, s.start // 2 - 12), s.stop // 2 + 12) for s in near)
        fine = tuple(slice(2 * s.start, 2 * s.stop) for s in crop)
        cut[fine] |= _folds(
            view.depths[i][crop],
            labels[fine] == i + 1,
            GAP,
            subject.least,
            subject.folds,
        )
    least = max(0.5 * subject.least, 60)
    single = [replace(p, tone=str(i)) for i, p in enumerate(subject.parts)]
    _, rooms = _settle(labels, cut, single, GAP, least)
    found = {}
    for i, room in rooms.items():
        paths = _contours(room, 2.4, 0.7 * least)
        if paths:
            found[i] = [resample(np.array(p, float) / _UNIT, 1.5) for p in paths]
    return found


def _nearer(outlines, order):
    """For each part, the pixels that parts drawn after it will take."""
    above, taken = {}, np.zeros((SIDE, SIDE), np.uint8)
    for i in reversed(order):
        above[i] = taken.copy()
        _fill(taken, outlines[i])
    return above


def _fill(canvas, paths, corner=(0, 0), scale=1):
    shift = 4
    rings = [
        np.round(((p - corner) * scale - 0.5) * 2**shift).astype(np.int32)
        for p in paths
    ]
    cv2.fillPoly(canvas, rings, 1, shift=shift)


def _patch(paths, view, nearer, lean):
    points = np.vstack(paths)
    x0, y0 = np.maximum(np.floor(points.min(0)).astype(int) - 12, 0)
    x1, y1 = np.minimum(np.ceil(points.max(0)).astype(int) + 12, SIDE)
    window, corner = np.s_[y0:y1, x0:x1], np.array([x0, y0], float)
    room = _distance(paths, corner, (y1 - y0, x1 - x0))
    inside = room > 0
    light = _spread(
        blur_inside(view.shade[window], view.seen[window] & inside, 2.2), inside
    )
    if nearer.any():
        away = cv2.distanceTransform(1 - nearer[window], cv2.DIST_L2, 3)
        light = light - 0.38 * np.exp(-away / 8)
    inward = np.stack(slopes(blur(room, 2.0)), -1)
    turn, span = _direction(room, inward, lean)
    return Patch(paths, corner, room, turn, inward, span, light)


def _distance(paths, corner, shape):
    fine = np.zeros((shape[0] * FINE, shape[1] * FINE), np.uint8)
    _fill(fine, paths, corner, FINE)
    gap = [cv2.distanceTransform(m, cv2.DIST_L2, 5) for m in (fine, 1 - fine)]
    return cv2.resize(
        (gap[0] - gap[1]) / FINE, shape[::-1], interpolation=cv2.INTER_AREA
    )


def _direction(room, inward, lean):
    """Across the outline, blended inwards as a line field.

    Opposite sides of a piece then agree in the middle, so threads run on in
    parallel there and do not collapse into a star.
    """
    gx, gy = inward[..., 0], inward[..., 1]
    line = np.stack([gx**2 - gy**2, 2 * gx * gy], -1)
    line /= np.linalg.norm(line, axis=-1, keepdims=True) + 1e-6
    weight = (room > 0) * (np.exp(-np.maximum(room, 0) / (0.7 * ROW)) + 0.004)
    line *= weight[..., None].astype(np.float32)
    turn, before = np.zeros_like(line), np.ones(room.shape, np.float32)
    for sigma, start in ((24, 3.0), (11, 1.2), (3, 0.0)):
        share = before * np.clip(room / ROW - start + 0.5, 0, 1)
        share = before if not start else share
        layer = cv2.GaussianBlur(line, (0, 0), sigma)
        layer /= np.linalg.norm(layer, axis=-1, keepdims=True) + 1e-6
        turn += share[..., None] * layer
        before = before - share
    span = _satin(room, line, turn)
    c, s = np.cos(lean * 2 * LEAN), np.sin(lean * 2 * LEAN)
    return turn @ np.array([[c, s], [-s, c]], np.float32), span


def _satin(room, line, turn):
    """Longest thread that may run from edge to edge, per pixel.

    A compact small piece also gets one direction, across its short axis.
    """
    span = np.full(room.shape, 2.1 * ROW, np.float32)
    count, marks, stats, _ = cv2.connectedComponentsWithStats(
        (room > 0).astype(np.uint8)
    )
    for k in range(1, count):
        here = marks == k
        deep = room[here].max()
        if deep < 1.8 * ROW and stats[k, cv2.CC_STAT_AREA] < 9 * deep**2:
            near = dilate(here, 5)
            way = line[here].sum(0)
            turn[near] = way / (np.linalg.norm(way) + 1e-6)
            span[near] = 4 * ROW
    return span


def _spread(light, inside):
    """Use most of the thread box in every part, but keep dark parts darker."""
    if not inside.any():
        return light
    low, high = np.percentile(light[inside], [4, 97])
    own = (light - low) / max(high - low, 0.2)
    return np.clip(0.62 * own + 0.38 * light, 0, 1)


class Seams:
    """The narrow cloth between and inside parts, which threads would close."""

    def __init__(self, outlines, speck=160):
        whole = union([p for paths in outlines.values() for p in paths])
        closed = offset(offset(whole, REACH), -REACH)
        self.cracks = _plain(without(closed, whole))
        bounds = [[p.min(0), p.max(0)] for p in self.cracks]
        self.bounds = np.array(bounds).reshape(-1, 2, 2)
        # Reversed, because a hole in the whole is a patch of its own here.
        self.specks = [p[::-1] for p in closed if -speck < _signed(p) < 0]

    def around(self, paths):
        """Cloth along one part, and every speck that no earlier part took."""
        points = np.vstack(paths)
        low, high = points.min(0) - REACH, points.max(0) + REACH
        near = (self.bounds[:, 1] > low).all(1) & (self.bounds[:, 0] < high).all(1)
        close = [self.cracks[k] for k in np.flatnonzero(near)]
        found = both(close, offset(_plain(paths), REACH + 0.2))
        left = []
        for speck in self.specks:
            gap = np.linalg.norm(speck[:, None] - points[None], axis=2).min()
            (found if gap < REACH else left).append(speck)
        self.specks = left
        return offset(found, 0.3 + INSET)


def _signed(path):
    """Area of one ring, negative for a hole."""
    x, y = (path - path[0]).T
    return float(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2


def _plain(paths):
    """The same outline with fewer points."""
    lines = [np.asarray(p, np.float32)[:, None] for p in paths]
    return [cv2.approxPolyDP(p, 0.12, True)[:, 0] for p in lines]


def _underlay(paths, seams):
    """Deep thread, a little inside the outline but run on into the seams."""
    whole = union([*paths, *seams.around(paths)])
    return curves(_plain(offset(whole, -INSET)), 0)


def _sew(patch, rng):
    """All threads as (row, start, end), chosen so that none lies on another."""
    cover = np.zeros([n * FINE for n in patch.room.shape], np.uint8)
    threads = []
    count = max(1, int(np.ceil(patch.room.max() / ROW)))
    for row in range(count + 1):
        a, b = _row(patch, row, rng)
        threads += [(row + 1, *pair) for pair in _accept(patch, cover, a, b)]
    for _ in range(3):
        a, b = _bare(patch, cover, rng)
        threads += [(0, *pair) for pair in _accept(patch, cover, a, b, 0.2)]
    return threads


def _row(patch, row, rng):
    """Threads of one row. The outer row starts on the outline itself."""
    inset = 0.5 * WIDTH if not row else row * ROW - 0.18 * ROW
    seeds = [resample(p, PITCH) for p in offset(patch.paths, -inset) if area([p]) > 9]
    if not seeds:
        return np.zeros((0, 2)), np.zeros((0, 2))
    stagger = np.concatenate([np.arange(len(p)) % 2 for p in seeds])
    seeds = np.vstack(seeds)
    way = patch.heading(seeds)
    away = (way * patch.at(patch.inward, seeds)).sum(-1) < 0
    way[away] *= -1
    span = patch.at(patch.span, seeds)
    long = ROW * (1.14 + 0.28 * stagger) + rng.normal(0, 0.8, len(seeds))
    # Where the direction turns quickly, long threads would cross each other.
    agree = np.abs((way * patch.heading(seeds + way * long[:, None])).sum(-1))
    long *= np.clip((agree - 0.55) / 0.35, 0.5, 1)
    if not row:
        across = _reach(patch, seeds, way, span)
        long = np.where(across < span - 0.5, across, long)
        return seeds, seeds + way * np.minimum(long, across)[:, None]
    back = rng.uniform(0.0, 0.3, len(seeds)) * ROW + 0.16 * ROW * stagger
    start = seeds - way * _reach(patch, seeds, -way, back)[:, None]
    return start, seeds + way * _reach(patch, seeds, way, long)[:, None]


def _reach(patch, start, way, long, step=1.5):
    """Free length of a straight thread before its round tip meets the outline."""
    steps = int(np.ceil(long.max() / step)) + 1
    t = np.linspace(0, 1, steps + 1)
    line = start[:, None] + way[:, None] * (long[:, None] * t)[..., None]
    spare = patch.at(patch.room, line) - 0.5 * WIDTH
    spare[:, 0] = np.maximum(spare[:, 0], 1e-3)
    free = spare > 0
    stop = free.argmin(1)
    k = np.arange(len(start))
    before, after = spare[k, stop - 1], spare[k, stop]
    part = np.clip(before / (before - after + 1e-6), 0, 1)
    return long * np.where(free.all(1), 1, (stop - 1 + part) / steps)


def _accept(patch, cover, a, b, fresh=0.42):
    """Lay threads one by one and skip those that would mostly hide others."""
    kept = []
    if not len(a):
        return kept
    t = np.linspace(0.08, 0.92, 9)[:, None]
    line = a[:, None] + (b - a)[:, None] * t
    pixel = ((line - patch.corner) * FINE).astype(int)
    limit = np.array(cover.shape[::-1]) - 1
    pixel = np.clip(pixel, 0, limit)
    ends = np.round((np.stack([a, b], 1) - patch.corner) * FINE - 0.5).astype(int)
    long = np.linalg.norm(b - a, axis=1)
    thick = round(WIDTH * FINE)
    for k in np.flatnonzero(long > 1.2):
        under = cover[pixel[k, :, 1], pixel[k, :, 0]]
        if (under == 0).mean() < fresh:
            continue
        cv2.line(
            cover, tuple(map(int, ends[k, 0])), tuple(map(int, ends[k, 1])), 1, thick
        )
        kept.append((a[k], b[k]))
    return kept


def _bare(patch, cover, rng):
    """Short threads through every spot that the rows left open."""
    free = cv2.distanceTransform(1 - cover, cv2.DIST_L2, 3) / FINE
    room = cv2.resize(patch.room, cover.shape[::-1], interpolation=cv2.INTER_LINEAR)
    spot = np.where(room > 0.5 * WIDTH, free, 0)
    top = cv2.dilate(spot, np.ones((7, 7), np.uint8))
    y, x = np.nonzero((spot >= top) & (spot > 0.55))
    seeds = np.stack([x, y], 1) / FINE + patch.corner + 0.25
    if not len(seeds):
        return seeds, seeds
    way = patch.heading(seeds)
    long = ROW * rng.uniform(0.4, 0.55, len(seeds))
    a, b = (_reach(patch, seeds, turn, long)[:, None] for turn in (-way, way))
    return seeds - way * a, seeds + way * b


def _lay(cloth, box, patch, threads, silk, rng):
    """Draw row by row, dark threads first, so inner rows overlap outer ones."""
    if not threads:
        return
    row = np.array([t[0] for t in threads])
    a, b = np.array([t[1] for t in threads]), np.array([t[2] for t in threads])
    way = (b - a) / np.linalg.norm(b - a, axis=1, keepdims=True)
    sheen = np.abs(way @ [np.cos(LUSTRE), np.sin(LUSTRE)])
    value = patch.at(patch.light, 0.5 * (a + b)) + 0.16 * (sheen - 0.6)
    value = 0.5 * (value + np.sqrt(value**2 + 0.03)) + rng.normal(0, 0.06, len(a))
    tone = np.clip(np.round(value * (TONES - 1)), 0, TONES - 1).astype(int)
    for r in np.unique(row):
        for t in np.unique(tone[row == r]):
            pick = np.flatnonzero((row == r) & (tone == t))
            name = f"Row {r}, thread {t + 1}" if r else f"Filling, thread {t + 1}"
            ink = silk.tone(t / (TONES - 1))
            add(cloth, name, _strokes(a[pick], b[pick]), box, stroke=ink, width=WIDTH)
    _shine(cloth, box, a, b, tone, silk, rng)


def _shine(cloth, box, a, b, tone, silk, rng):
    """A fine bright line along every second thread that lies in the light."""
    glint = (tone >= 3) & (rng.random(len(a)) < 0.55)
    glint &= np.linalg.norm(b - a, axis=1) > 0.6 * ROW
    begin = rng.uniform(0.12, 0.3, (len(a), 1))
    start, end = a + begin * (b - a), a + (begin + 0.5) * (b - a)
    for step, (low, high) in enumerate(((3, 5), (5, 7), (7, TONES))):
        pick = np.flatnonzero(glint & (tone >= low) & (tone < high))
        ink = mix(silk.tone((high - 1) / (TONES - 1)), "FFFBF0", 0.4)
        ops = _strokes(start[pick], end[pick])
        add(cloth, f"Sheen {step + 1}", ops, box, stroke=ink, width=0.3 * WIDTH)


def _strokes(a, b):
    ops = []
    for p, q in zip(a.tolist(), b.tolist(), strict=True):
        ops += [("M", tuple(p)), ("L", tuple(q))]
    return ops


def _cord(cloth, box, patch, drawn, silk):
    """A couched cord where this part lies on one that is already drawn."""
    if not drawn.any():
        return
    away = cv2.distanceTransform(1 - drawn, cv2.DIST_L2, 5)
    lines = []
    for path in offset(patch.paths, 0.6 * GAP):
        line = resample(path, 2.0)
        spot = np.clip(line.astype(int), 0, SIDE - 1)
        near = away[spot[:, 1], spot[:, 0]] < GAP + 1.2
        lines += _runs(line - _tuck(patch, line, near), near)
    base, twist = [], []
    for line in lines:
        base += [("M", tuple(line[0].tolist()))]
        base += [("L", tuple(p)) for p in line[1:].tolist()]
        along = np.gradient(line, axis=0)
        along /= np.linalg.norm(along, axis=1, keepdims=True) + 1e-9
        across = np.stack([-along[:, 1], along[:, 0]], 1)
        a = line[:-1:2] - 0.75 * across[:-1:2]
        b = line[1::2][: len(a)] + 0.75 * across[1::2][: len(a)]
        twist += _strokes(a[: len(b)], b)
    add(cloth, "Cord", base, box, stroke=silk.deep, width=3.7)
    add(cloth, "Cord twist", twist, box, stroke=silk.tone(0.3), width=1.1)


def _tuck(patch, line, near):
    """Bring the free ends of a cord back on to the edge of its own part."""
    loose = np.convolve(np.r_[near[-3:], near, near[:3]], np.ones(7) / 7, "valid")
    out = -patch.at(patch.inward, line)
    out /= np.linalg.norm(out, axis=1, keepdims=True) + 1e-6
    return out * GAP * (1 - loose)[:, None]


def _runs(line, near, least=5, bridge=4):
    """Stretches of a closed line where `near` holds, short breaks closed."""
    if near.all():
        return [np.vstack([line, line[:1]])]
    start = int(np.argmin(near))
    line, near = np.roll(line, -start, 0), np.roll(near, -start)
    edge = np.flatnonzero(np.diff(np.r_[0, near.astype(int), 0]))
    spans = []
    for a, b in zip(edge[::2], edge[1::2], strict=True):
        if spans and a - spans[-1][1] <= bridge:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    return [line[a:b] for a, b in spans if b - a >= least]
