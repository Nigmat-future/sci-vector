"""A wire net over every chain with its backbone as a bold line inside.

The net is the smoothed envelope of the deposited atoms, not experimental
density. The backbone is a smoothed line through the CA or P positions, and the
sticks of a ligand join atoms that are close enough to be bonded. Large
assemblies get more smoothing, and of a crowded chain only the nearest
stretches of the backbone are drawn.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
import pyclipper
from harness.scene import mix
from scipy.fft import dctn, idctn
from scipy.ndimage import distance_transform_edt, find_objects, gaussian_filter1d
from scipy.spatial import cKDTree

from .common import add, layer
from .shapes import (
    LIGHT,
    UNIT,
    area,
    both,
    capsule,
    curves,
    disc,
    offset,
    resample,
    rings,
    stage,
)
from .surface import EMPTY, blur, blur_inside

PAGE = "F6F8FB"
PALETTE = {
    "ink": "24427C",
    "steel": "2F7FB5",
    "clay": "D6452B",
    "ochre": "DE9415",
    "sage": "1E8C74",
    "blush": "B8487F",
    "stone": "66707F",
}
INK = "1B2A4A"  # cools every line a little
SEAM = 2.4  # page between neighbours, style units
TONGUE = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))  # thinnest visible piece
STEEP = 3.0  # steepest wall the net follows, as rise over run
LOCAL = 9  # stretches of backbone that count as one bend
BREAK = 9.5  # Angstrom between residues that are not joined
# From back to front: name, how far it fades into the page, width of a wire.
NET = (("Net, back", 0.62, 0.45), ("Net", 0.5, 0.6), ("Net, front", 0.36, 0.75))
# The first two lie behind the net, the others before it.
BACKBONE = (
    ("Backbone, far", 0.5),
    ("Backbone, back", 0.36),
    ("Backbone", 0.14),
    ("Backbone, front", 0.0),
)
BLEND = np.array([[1, 4, 1, 0], [-3, 0, 3, 0], [3, -6, 3, 0], [-1, 3, -3, 1]]) / 6


def mesh(scene, subject, box, *, prefix="", tones=None, paper=None):
    """One layer per part: pale fill, net, backbone and contour together."""
    palette = {**PALETTE, **(tones or {})}
    page = paper or PAGE
    view = stage(subject)
    labels = _tidy(view, max(subject.least, 150))
    windows = find_objects(labels + 1, len(subject.parts))
    rim = min(1.2, 0.55 * _weight(subject.scale))
    pitch = float(np.clip(10 * (3.4 / subject.scale) ** 0.6, 10, 14))
    span = np.percentile(view.front[view.seen], [2, 98])
    for i in view.order():
        shape = _outline(labels == i, windows[i]) if windows[i] else []
        if not shape:
            continue
        part = subject.parts[i]
        pigment = palette[part.tone]
        tint, ink = mix(pigment, page, 0.9), mix(pigment, INK, 0.14)
        sheet = _sheet(view.depths[i], labels == i, shape, span)
        back, front, halo = _inside(part, subject.scale, shape, sheet)
        group = layer(scene, part.key, part.label, box, prefix)
        add(group, "Fill", curves(shape), box, fill=tint)
        for name, fade, paths in back:
            add(group, name, _lines(paths), box, fill=mix(pigment, page, fade))
        for name, fade, width, ops in _net(sheet, shape, pitch):
            add(group, name, ops, box, stroke=mix(ink, page, fade), width=width)
        add(group, "Halo", _lines(halo), box, fill=tint)
        for name, fade, paths in front:
            add(group, name, _lines(paths), box, fill=mix(pigment, page, fade))
        add(group, "Contour", curves(shape), box, stroke=ink, width=rim)


def _outline(mask, window, pad=8):
    """Visible outline of a part, pulled in by half the seam."""
    y, x = (max(0, s.start - pad) for s in window)
    crop = mask[y : window[0].stop + pad, x : window[1].stop + pad]
    paths = offset(rings(crop, sigma=1.8, least=25, step=3), -SEAM / 2)
    return [resample(p, 4) + (x, y) for p in paths if area([p]) > 12]


def _tidy(view, least):
    """Owner of every pixel, -1 on the page, without crumbs and thin tongues.

    What is lost goes to the nearest neighbour, or to the page at its edge, so
    no holes open between parts. The largest piece of a part stays.
    """
    labels = np.where(view.seen, view.owner, -1)
    sound = ~view.seen
    for i in np.unique(labels[view.seen]):
        mask = (labels == i).astype(np.uint8)
        core = cv2.morphologyEx(mask, cv2.MORPH_OPEN, TONGUE)
        if not core.any() and mask.sum() >= least:
            core = mask
        count, marks, stats, _ = cv2.connectedComponentsWithStats(core, connectivity=4)
        if count > 1:
            size = stats[:, cv2.CC_STAT_AREA]
            size[0] = 0
            sound |= ((size >= least) | (size == size.max()))[marks] & (core > 0)
    at = distance_transform_edt(~sound, return_distances=False, return_indices=True)
    return labels[tuple(at)]


@dataclass
class Sheet:
    """The visible surface of one part in a crop of the canvas."""

    x: int
    y: int
    inside: np.ndarray
    lift: np.ndarray  # depth with steep walls made gentler, for even spacing
    strength: np.ndarray  # of a wire, 0 to 1. More at the front and in shade

    def at(self, field, points):
        col = np.clip((points[:, 0] - self.x).astype(int), 0, field.shape[1] - 1)
        row = np.clip((points[:, 1] - self.y).astype(int), 0, field.shape[0] - 1)
        return field[row, col]

    def raised(self, points):
        """The same points in space, on the visible surface."""
        return np.c_[points, self.at(self.lift, points)]

    def cells(self):
        """Centres of all pixels inside the outline."""
        row, col = np.nonzero(self.inside)
        return np.stack([col + self.x + 0.5, row + self.y + 0.5], 1)


def _sheet(depth, mask, shape, span):
    points = np.vstack(shape)
    x, y = np.maximum(0, np.floor(points.min(0)).astype(int) - 3)
    right, bottom = np.ceil(points.max(0)).astype(int) + 3
    depth, mask = depth[y:bottom, x:right], mask[y:bottom, x:right]
    inside = np.zeros(depth.shape, np.uint8)
    outline = [np.round((p - (x + 0.5, y + 0.5)) * 16).astype(np.int32) for p in shape]
    cv2.fillPoly(inside, outline, 1, shift=4)
    own = mask & (depth > EMPTY / 2)
    # The outline runs a little past the atoms. The wide blur continues them.
    z = np.where(
        blur(own, 2.4) > 0.02, blur_inside(depth, own, 2.4), blur_inside(depth, own, 14)
    )
    lift = _ease(z, inside)
    gy, gx = np.gradient(lift)
    light = (LIGHT[2] - LIGHT[0] * gx - LIGHT[1] * gy) / np.sqrt(1 + gx**2 + gy**2)
    near = np.clip((z - span[0]) / max(span[1] - span[0], 1), 0, 1)
    strength = 0.6 * near + 0.4 * (1 - np.clip(light, 0, 1))
    return Sheet(x, y, inside > 0, lift, strength)


def _ease(z, inside):
    """Limit the slope: scale the gradient, then integrate it again."""
    gx = np.diff(z, axis=1, append=z[:, -1:]) * inside
    gy = np.diff(z, axis=0, append=z[-1:]) * inside
    k = STEEP / np.maximum(STEEP, np.hypot(gx, gy))
    gx, gy = gx * k, gy * k
    slope = gx - np.roll(gx, 1, 1) + gy - np.roll(gy, 1, 0)
    down, across = (2 * np.cos(np.pi * np.arange(n) / n) - 2 for n in z.shape)
    wave = down[:, None] + across
    wave[0, 0] = 1
    return idctn(dctn(slope, norm="ortho") / wave, norm="ortho")


def _net(sheet, shape, pitch):
    """Wires by strength. Each comes with its name, fade and width."""
    points, fixed = _vertices(sheet, shape, pitch)
    edges = _edges(sheet, points, fixed, pitch)
    if not len(edges):
        return []
    middle = points[edges].mean(1)
    grade = np.digitize(sheet.at(sheet.strength, middle), [0.36, 0.58])
    threads = _threads(points, edges, grade)
    return [(*style, ops) for style, ops in zip(NET, threads, strict=True)]


def _vertices(sheet, shape, pitch):
    """Points spread evenly on the surface. The first ones lie on the contour."""
    rim = np.vstack([resample(p, 0.92 * pitch, least=3) for p in shape])
    fixed = len(rim)
    flat = sheet.cells()
    flat = flat[(flat @ (2, 1) - 1.5).astype(int) % 5 == 0]
    cloud = sheet.raised(flat)
    gy, gx = np.gradient(sheet.lift)
    weight = sheet.at(np.sqrt(1 + gx**2 + gy**2), flat)
    # Seeds keep their distance from each other, then Lloyd steps even them out.
    space = cKDTree(cloud)
    free = np.ones(len(cloud), bool)
    for hit in space.query_ball_point(sheet.raised(rim), 0.6 * pitch):
        free[hit] = False
    seeds = []
    for k in np.random.default_rng(7).permutation(len(cloud)):
        if free[k]:
            seeds.append(k)
            free[space.query_ball_point(cloud[k], 0.8 * pitch)] = False
    points = np.vstack([rim, flat[seeds]])
    for _ in range(6):
        _, nearest = cKDTree(sheet.raised(points)).query(cloud)
        total = np.bincount(nearest, weight, len(points))
        moved = fixed + np.flatnonzero(total[fixed:])
        for axis in (0, 1):
            pull = np.bincount(nearest, weight * flat[:, axis], len(points))
            points[moved, axis] = pull[moved] / total[moved]
    return points, fixed


def _edges(sheet, points, fixed, pitch):
    """Join two vertices when they are the closest pair of some surface point.

    This gives the Delaunay triangles of the curved surface, foreshortened
    toward the limb.
    """
    raised = sheet.raised(points)
    _, pair = cKDTree(raised).query(sheet.raised(sheet.cells()), k=2)
    pair.sort(axis=1)
    code = np.unique(pair @ (len(points), 1))
    edges = np.stack([code // len(points), code % len(points)], 1)
    a, b = raised[edges[:, 0]], raised[edges[:, 1]]
    keep = np.linalg.norm(a - b, axis=1) < 2.1 * pitch
    # Of the pairs on the contour only those across a neck or a tongue count.
    room = cv2.distanceTransform(sheet.inside.astype(np.uint8), cv2.DIST_L2, 3)
    keep &= (edges >= fixed).any(1) | (sheet.at(room, (a + b) / 2) > 2)
    for t in (0.2, 0.35, 0.5, 0.65, 0.8):
        keep &= sheet.at(sheet.inside, a * (1 - t) + b * t)
    return edges[keep]


def _threads(points, edges, grade):
    """Chain edges straight through their vertices and draw them as curves.

    Every edge counts twice, once per direction. At a vertex two edges join
    when each is the best continuation of the other.
    """
    count = len(edges)
    tail, head = np.r_[edges[:, 0], edges[:, 1]], np.r_[edges[:, 1], edges[:, 0]]
    order = np.argsort(tail, kind="stable")
    start = np.searchsorted(tail[order], np.arange(len(points)))
    slot = np.arange(2 * count) - start[tail[order]]
    leaving = np.full((len(points), slot.max() + 1), -1)
    leaving[tail[order], slot] = order
    way = points[head] - points[tail]
    way /= np.linalg.norm(way, axis=1, keepdims=True) + 1e-9
    fan = np.where(leaving[..., None] >= 0, way[leaving], np.nan)
    facing = np.nan_to_num(np.einsum("vki,vli->vkl", fan, fan), nan=2)
    best = facing.argmin(2)
    mutual = np.take_along_axis(best, best, 1) == np.arange(best.shape[1])
    joined = (leaving >= 0) & mutual & (facing.min(2) < -0.72)
    mate = np.full(2 * count, -1)
    mate[leaving[joined]] = np.take_along_axis(leaving, best, 1)[joined]
    ahead = np.roll(mate, count).tolist()
    used = np.zeros(count, bool)
    ops = [[] for _ in NET]
    for first in [*np.flatnonzero(mate < 0).tolist(), *range(count)]:
        run, step = [], first
        while step >= 0 and not used[step % count]:
            used[step % count] = True
            run.append(step)
            step = ahead[step]
        if run:
            line = points[[tail[first], *head[run]]]
            _bend(line, grade[np.array(run) % count].tolist(), ops)
    return ops


def _bend(line, grade, ops):
    """Append one thread as cubic curves to the paths of its grades."""
    turn = np.zeros_like(line)
    turn[1:-1] = (line[2:] - line[:-2]) / 6
    leave, arrive = (line + turn).tolist(), (line - turn).tolist()
    spots = line.tolist()
    last = None
    for k, level in enumerate(grade):
        if level != last:
            ops[level].append(("M", tuple(spots[k])))
            last = level
        ends = leave[k], arrive[k + 1], spots[k + 1]
        ops[level].append(("C", *map(tuple, ends)))


def _inside(part, scale, shape, sheet):
    """Backbone or sticks: shapes behind the net, shapes before it and a halo."""
    frame = [_whole(p) for p in shape]
    runs = _backbone(part.guide, scale)
    if runs:
        return _strand(_Line(runs, _weight(scale), sheet), frame, area(shape))
    sticks = _loose(_clip(pyclipper.CT_INTERSECTION, _sticks(part, scale), frame))
    return [], [("Sticks", 0, sticks)], both(offset(sticks, 1.2), shape)


def _strand(line, frame, room):
    """The backbone in four tones. A strand that passes below is cut free."""
    if not line.first:
        return [], [], []
    gap = 0.2 * line.width + 0.6
    level = line.levels(line.width + 2 * gap, 0.6 * room)
    solid, wide = line.bands(line.width), line.bands(line.width + 2 * gap)
    under = line.crossings(level, line.width + gap)
    drawn = [[] for _ in BACKBONE]
    for k in np.flatnonzero(level >= 0).tolist():
        paths = [solid[k], *line.tips[k]]
        cuts = [wide[j] for j in under.get(k, ())]
        drawn[level[k]] += (
            _clip(pyclipper.CT_DIFFERENCE, paths, cuts) if cuts else paths
        )
    speck = 1.2 * (line.width * UNIT) ** 2
    marks = []
    for (name, fade), paths in zip(BACKBONE, drawn, strict=True):
        found = _clip(pyclipper.CT_INTERSECTION, paths, frame)
        # Holes have a negative area.
        size = [pyclipper.Area(p) for p in found]
        kept = [
            p for p, a in zip(found, size, strict=True) if a > speck or a < -speck / 8
        ]
        marks.append((name, fade, _loose(kept)))
    # Square ends: a round halo would nick the strand where it goes on below.
    above = [wide[k] for k in np.flatnonzero(level >= 2)]
    halo = _loose(_clip(pyclipper.CT_INTERSECTION, above, frame))
    return marks[:2], marks[2:], halo


def _weight(scale):
    """Width of the backbone."""
    return float(np.clip(0.62 * scale, 1.7, 7.0))


def _whole(path):
    return np.rint(np.asarray(path) * UNIT).astype(np.int64).tolist()


def _loose(paths):
    return [np.array(p, float) / UNIT for p in paths]


def _clip(kind, paths, frame):
    if not paths:
        return []
    tool = pyclipper.Pyclipper()
    tool.AddPaths(paths, pyclipper.PT_SUBJECT, True)
    tool.AddPaths(frame, pyclipper.PT_CLIP, True)
    return tool.Execute(kind, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)


class _Line:
    """The backbone of one part, cut into short stretches that overlap a little."""

    def __init__(self, runs, width, sheet):
        self.width = width
        self.points = np.vstack(runs)[:, :2]
        self.side = np.empty_like(self.points)
        self.first, self.last, self.tips = [], [], []
        order, heading, height = [], [], []
        grown = cv2.dilate(sheet.inside.astype(np.uint8), np.ones((9, 9), np.uint8))
        at = place = 0
        for run in runs:
            along = np.gradient(run[:, :2], axis=0)
            pace = np.linalg.norm(along, axis=1)
            step = max(2, round(max(1.6 * width, 7) / max(pace.mean(), 1e-6)))
            along /= pace[:, None] + 1e-9
            stop = at + len(run)
            self.side[at:stop] = np.stack([-along[:, 1], along[:, 0]], 1)
            turn = np.unwrap(np.arctan2(along[:, 1], along[:, 0]))
            depth = gaussian_filter1d(run[:, 2], step, mode="nearest")
            seen = sheet.at(grown, run)
            for k in range(0, len(run) - 1, step):
                place += 1
                if not seen[k : k + step + 1].any():
                    continue
                ends = [run[0, :2]] * (k == 0) + [run[-1, :2]] * (
                    k + step >= len(run) - 1
                )
                self.tips.append([_whole(disc(p, width / 2)) for p in ends])
                self.first.append(at + max(0, k - 1))
                self.last.append(min(stop, at + k + step + 2))
                order.append(place)
                heading.append(turn[k : k + step].mean())
                height.append(depth[k : k + step].mean())
            at, place = stop, place + LOCAL
        self.order, self.heading = np.array(order), np.array(heading)
        self.height = np.array(height)

    def bands(self, width):
        """One closed path per stretch, all with the same winding."""
        left = _whole(self.points + self.side * width / 2)
        right = _whole(self.points - self.side * width / 2)
        return [
            right[a:b] + left[a:b][::-1]
            for a, b in zip(self.first, self.last, strict=True)
        ]

    def levels(self, width, room):
        """Depth class of each stretch, 0 to 3 from back to front, -1 for hidden.

        A long chain in a small area would end as a blot, so only its nearest
        stretches are drawn, as many as fit into `room`.
        """
        reach = self.points[np.array(self.last) - 1] - self.points[self.first]
        order = np.argsort(-self.height, kind="stable")
        covered = np.empty(len(order))
        covered[order] = np.cumsum(np.hypot(*reach[order].T) * width)
        low, high = np.percentile(self.height, [4, 96])
        # A flat or short stretch counts as near, never as far.
        near = 1 - (high - self.height) / max(high - low, 16 * self.width)
        level = np.digitize(near, [0.25, 0.48, 0.72])
        return np.where(covered > max(room, covered.min()), -1, level)

    def crossings(self, level, reach):
        """For each stretch those that cross over it and share its paint stage."""
        count = np.subtract(self.last, self.first)
        owner = np.repeat(np.arange(len(count)), count)
        spots = np.concatenate(
            [np.arange(a, b) for a, b in zip(self.first, self.last, strict=True)]
        )
        near = cKDTree(self.points[spots]).query_pairs(reach, output_type="ndarray")
        code = np.unique(owner[near] @ (len(count), 1))
        a, b = code // len(count), code % len(count)
        # A line has to turn by half a circle before it can cross itself. Without
        # this test every sharp bend would cut its own arms.
        bend = np.abs(self.order[a] - self.order[b]) < LOCAL
        bend &= np.abs(self.heading[a] - self.heading[b]) < 2.5
        keep = (a != b) & ~bend & (level[a] // 2 == level[b] // 2)
        found = {}
        for low, high in zip(a[keep].tolist(), b[keep].tolist(), strict=True):
            if self.height[low] > self.height[high]:
                low, high = high, low
            found.setdefault(low, []).append(high)
        return found


def _backbone(guide, scale):
    """Smooth lines through the guide, split where residues are missing."""
    if guide is None or len(guide) < 2:
        return []
    reach = np.linalg.norm(np.diff(guide, axis=0), axis=1)
    lines = np.split(guide, np.flatnonzero(reach > BREAK * scale) + 1)
    soften = float(np.clip(10 / scale - 1.6, 0, 4))
    found = []
    for line in lines:
        if len(line) < 2:
            continue
        if soften > 0.3 and len(line) > 3:
            line = gaussian_filter1d(line, soften, axis=0, mode="nearest")
        ends = np.vstack([2 * line[0] - line[1], line, 2 * line[-1] - line[-2]])
        fine = max(2, round(float(np.median(reach)) / 2.2))
        t = np.arange(fine) / fine
        spans = np.stack([ends[k : len(ends) - 3 + k] for k in range(4)], 1)
        curve = np.einsum("tk,skd->std", np.vander(t, 4, True) @ BLEND, spans)
        found.append(np.vstack([curve.reshape(-1, 3), line[-1:]]))
    return found


def _sticks(part, scale):
    """Bonds of a small ligand from the distances between its atoms.

    A large part has too many for a picture, and points that lie denser than
    four bonds per atom are not a molecule. Both get a net only.
    """
    atoms = part.points
    if len(atoms) > 400:
        return []
    width = float(np.clip(0.5 * scale, 1.6, 5))
    if part.weight > 1:
        return [_whole(disc(p[:2], width)) for p in atoms]
    pairs = cKDTree(atoms).query_pairs(1.95 * scale, output_type="ndarray")
    if len(pairs) > 2 * len(atoms):
        return []
    shapes = [capsule(atoms[i, :2], atoms[j, :2], width / 2) for i, j in pairs]
    alone = np.setdiff1d(np.arange(len(atoms)), pairs)
    shapes += [disc(atoms[k, :2], width) for k in alone]
    return [_whole(p) for p in shapes]


def _lines(paths):
    """Closed polygons with only the points that matter."""
    ops = []
    for path in paths:
        slim = cv2.approxPolyDP(path.astype(np.float32)[:, None], 0.1, True)[:, 0]
        if len(slim) > 2:
            spots = [tuple(map(float, p)) for p in slim]
            ops += [("M", spots[0]), *(("L", p) for p in spots[1:]), ("Z",)]
    return ops
