"""Glazed ceramic under a broad window light.

Each part is a stack of nested flat tones: level sets of one calm light field
over the smoothed envelope of its deposited atoms. Reflections, bounce, contact
darkness and shadow are studio light on that envelope and carry no data.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import cv2
import numpy as np
from harness.scene import mix
from scipy.ndimage import distance_transform_edt, find_objects, gaussian_filter1d
from scipy.special import ndtr

from .common import add, layer, occlusion
from .shapes import band, stage, union
from .surface import EMPTY, SIDE, blur, blur_inside, dilate, erode, slopes

PAGE = "F2F1EB"
PALETTE = {
    "ink": "5FB0AE",
    "steel": "86B7CB",
    "clay": "E97F5E",
    "ochre": "F2B25C",
    "sage": "93C6AC",
    "blush": "E7A79F",
    "stone": "CDBFA8",
}
SOFT = 1.8  # style units, rounding of every outline
UNDER = 8  # how far a part continues below the parts drawn on top of it
MARGIN = 48  # room around a part for its shadow


def _unit(*v):
    return np.array(v, np.float32) / np.linalg.norm(v)


KEY = _unit(-0.54, -0.80, 0.60)
TABLE = _unit(0.62, 0.74, 0.12)
PANE = _unit(-0.33, -0.47, 0.83)


@dataclass
class Form:
    """Light on one part, on its own window of the canvas."""

    window: tuple
    wide: tuple  # window with room for the shadow
    fall: np.ndarray  # shadow on the wide window
    edge: np.ndarray  # above 0 inside the outline
    tone: np.ndarray
    warm: np.ndarray
    rim: np.ndarray
    dark: np.ndarray
    gleams: list  # centre line, width and free width of each reflection
    size: float  # square root of the visible area
    grain: float  # scale of the light, about 1 on a wide body


def porcelain(scene, subject, box, *, prefix="", tones=None, paper=None):
    """Nested glaze tones per part. `paper` is the table mirrored in the glaze."""
    palette = {**PALETTE, **(tones or {})}
    view = stage(subject)
    labels = _territories(view, max(subject.least, 110))
    order = [i for i in view.order() if (labels == i + 1).any()]
    rank = np.zeros(len(subject.parts) + 1, np.int32)
    rank[[i + 1 for i in order]] = np.arange(1, len(order) + 1)
    turn = rank[labels]  # place in the drawing order per pixel, 0 on the page
    ambient = occlusion(view.front, view.seen, 13, 48)
    pigments = _pigments(subject.parts, palette)
    windows = find_objects(labels, len(subject.parts))
    forms = {i: _form(view, i, windows[i], turn, rank[i + 1], ambient) for i in order}
    covered = np.full((SIDE, SIDE), -0.5, np.float32)
    # Large assemblies draw every part with fewer steps.
    cuts = np.linspace(0.17, 0.85, 9 if len(forms) < 16 else 6) ** 1.6
    most = max(6, 900 // max(1, len(forms)))
    for i, form in forms.items():
        part = subject.parts[i]
        body = _trace(form.edge, form.window, least=30)
        if not body:
            continue
        group = layer(scene, part.key, part.label, box, prefix)
        _shadow(group, form, turn, covered, cuts, box)
        _glaze(group, form, body, pigments[i], most, box)
        _reflections(group, form, pigments[i], paper or PAGE, most, box)


def _widen(window, room):
    """More room, on even pixels so that half-size fields line up."""
    return tuple(
        slice(max(0, s.start - room) // 2 * 2, min(SIDE, s.stop + room + 1) // 2 * 2)
        for s in window
    )


def _territories(view, least):
    """Visible part per pixel, counted from 1, without threads and crumbs."""
    best = blur(~view.seen, SOFT)
    labels = np.zeros(best.shape, np.int32)
    for i in range(len(view.depths)):
        mask = view.mask(i)
        if mask.any():
            weight = blur(mask, SOFT)
            wins = weight > best
            labels[wins], best[wins] = i + 1, weight[wins]
    count, marks, stats, _ = cv2.connectedComponentsWithStats(
        (labels == 0).astype(np.uint8)
    )
    pinholes = stats[:, cv2.CC_STAT_AREA] < 60
    pinholes[0] = False
    crumbs = pinholes[marks]
    for i, window in enumerate(find_objects(labels)):
        if window is None:
            continue
        mask = labels[window] == i + 1
        room = cv2.distanceTransform(
            np.pad(mask, 1).astype(np.uint8), cv2.DIST_L2, cv2.DIST_MASK_5
        )[1:-1, 1:-1]
        count, marks, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
        size = stats[1:, cv2.CC_STAT_AREA]
        for k in range(1, count):
            # The main piece keeps a small part selectable.
            floor = 45 if size[k - 1] == size.max() else least
            here = marks == k
            if size[k - 1] < floor or room[here].max() < 3.2:
                crumbs[window] |= here
    if not (crumbs.any() and labels[~crumbs].any()):
        return labels
    kept = np.where(crumbs, 0, labels)
    # A crumb melts into whatever it touches most closely, page included.
    at = distance_transform_edt(crumbs, return_indices=True, return_distances=False)
    return np.where(crumbs, kept[tuple(at)], labels)


def _pigments(parts, palette):
    """Neighbours of one tone differ a little in lightness."""
    met, found = Counter(), []
    for part in parts:
        color, turn = palette[part.tone], met[part.tone] % 3
        met[part.tone] += 1
        found.append((color, _richer(color), mix(color, "FFE9B8", 0.15))[turn])
    return found


def _richer(color):
    """Deeper within its own hue: a darker ink would turn coral to meat."""
    deep = 242 * (_rgb(color) / 255) ** 1.2  # below 255, so white shifts too
    return "".join(f"{round(x):02X}" for x in deep)


def _half(field):
    """Broad light needs only every second pixel."""
    return cv2.resize(
        field.astype(np.float32), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA
    )


def _full(field):
    return cv2.resize(
        field.astype(np.float32), None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC
    )


@dataclass
class Relief:
    """Depth of one part on the half-size grid, blown up a little like a cushion."""

    z: np.ndarray
    hit: np.ndarray
    d: np.ndarray  # distance to its own limb, hidden stretches included
    grain: float  # scale of the light, about 1 on a wide body

    def __post_init__(self):
        self.level = blur(self.d, 2.2 * self.grain)
        self.cushion = np.sqrt(1 + self.level) * 4.8 * self.grain

    def spread(self, field, sigma):
        return _spread(field, self.hit, sigma * self.grain)

    def normals(self, height, reach=13):
        (dx, dy), (tx, ty) = slopes(height), slopes(self.level)
        lean = 1.45 * np.exp(-self.d / (reach * self.grain))
        n = np.stack([-dx - lean * tx, -dy - lean * ty, np.full_like(dx, 2)], -1)
        return n / np.linalg.norm(n, axis=-1, keepdims=True)


def _spread(field, mask, sigma):
    """Blur inside a mask and carry the values on beyond its border."""
    near = blur_inside(field, mask, sigma / 2)
    wide = blur_inside(field, mask, 2 * sigma)
    return np.where(blur(mask, sigma / 2) > 0.03, near, wide)


def _fall(mask):
    """A shadow to the lower right, tight at the foot and wide around it."""
    foot = _half(mask)
    wide, tight = blur(_moved(foot, 4.5, 7.5), 6.5), blur(_moved(foot, 2, 3.5), 2.5)
    return _full(0.55 * wide + 0.45 * tight)


def _relief(depth):
    solid = depth > EMPTY / 2
    d = np.minimum(cv2.distanceTransform(solid.astype(np.uint8), cv2.DIST_L2, 5), 90)
    # Wide bodies get broad light and thin strands get narrow light.
    grain = np.sqrt(np.sqrt(solid.sum()) / 260 * d[solid].mean() / 38)
    share = _half(solid)
    z = _half(np.where(solid, depth, 0)) / np.maximum(share, 1e-6)
    return Relief(z, share > 0.4, _half(d), float(np.clip(grain, 0.4, 1.8)))


def _form(view, i, bounds, turn, own, ambient):
    window, room = _widen(bounds, 16), _widen(bounds, MARGIN)
    place = turn[window]
    mine = place == own
    inland = erode(np.pad(place > 0, 2, constant_values=True), 5)[2:-2, 2:-2]
    below = dilate(mine, 2 * UNDER + 1) & (place > own) & inland
    edge = blur(mine | below, SOFT) - 0.5
    body = _relief(view.depths[i][window])
    grain, d = body.grain, body.d
    soft = body.spread(body.z, 7.5)
    fine = body.normals(0.74 * soft + body.cushion)
    calm = body.normals(0.74 * body.spread(body.z, 15) + body.cushion)
    low, high = np.percentile(soft[_half(mine) > 0.5], [1, 99])
    lift = np.clip((soft - low) / max(high - low, 1), 0, 1)
    lift += np.clip(body.level / (49 * grain), 0, 1)
    light = np.clip((0.5 * (fine + calm) @ KEY + 0.4) / 1.4, 0, 1)
    tone = 0.09 + 0.69 * light + 0.11 * lift - 0.42 * _half(ambient[window])
    warm = np.clip(calm @ TABLE, 0, 1) ** 2 * np.exp(-d / (30 * grain))
    rim = np.clip(1 - fine[..., 2], 0, 1) ** 1.8 + 0.5 * np.exp(-d / 5)
    # Only what is nearer than this part darkens it, a little to the lower right.
    front, others = view.front[window][::2, ::2], (place * ~mine)[::2, ::2] > 0
    dark = blur(_moved((others & (front > soft + 3)).astype(np.float32), 0.8, 1.2), 2.5)
    mirror = body.normals(0.62 * body.spread(body.z, 26) + 1.4 * body.cushion, 18)
    size = float(np.sqrt(mine.sum()))
    count = cv2.connectedComponents((edge > 0).astype(np.uint8))[0] - 1
    return Form(
        window=window,
        wide=room,
        fall=_fall(turn[room] == own),
        edge=edge,
        tone=_full(body.spread(tone, 3.2)),
        warm=_full(body.spread(warm, 4)),
        rim=_full(_spread(rim, body.hit, 1.6)),
        dark=_full(dark),
        gleams=_gleams(mirror, _half(edge), dark, grain, size, count),
        size=size,
        grain=grain,
    )


def _moved(field, dx, dy):
    to = np.float32([[1, 0, dx], [0, 1, dy]])
    return cv2.warpAffine(field, to, field.shape[::-1])


def _gleams(n, edge, dark, grain, size, count):
    """Strokes where the glaze mirrors the window, on the half-size grid.

    Each starts where the surface faces the window best and follows the
    direction in which it bends least, as a reflection on a real glaze does.
    """
    clear = cv2.distanceTransform(
        ((edge > 0) & (dark < 0.22)).astype(np.uint8), cv2.DIST_L2, 5
    )
    (ax, ay), (bx, by) = slopes(n[..., 0]), slopes(n[..., 1])
    bend = [
        blur(m, 5 * grain) for m in (ax**2 + bx**2, ay**2 + by**2, ax * ay + bx * by)
    ]
    heading = 0.5 * np.arctan2(2 * bend[2], bend[0] - bend[1]) + np.pi / 2
    steep = np.sqrt(
        (bend[0] + bend[1]) / 2 + np.hypot(bend[0] - bend[1], 2 * bend[2]) / 2
    )
    facing = n @ PANE
    score = np.where(clear > 2.5 * grain + 1, facing, 0) + 0.004 * np.minimum(clear, 12)
    strokes = []
    most = min(7, count + sum(size > limit for limit in (60, 130, 240)))
    for _ in range(2 * most):
        y, x = np.unravel_index(int(score.argmax()), score.shape)
        if facing[y, x] < (0.92 if strokes else 0.80) or score[y, x] < 0.5:
            break
        line = _follow((x, y), heading, facing, clear, grain)
        at = np.rint(line).astype(np.int32)
        room = 1.7 * (clear[at[:, 1], at[:, 0]] - 1)
        room = gaussian_filter1d(room, 4, mode="nearest")
        # Reflections never cross, so each keeps the next one at a distance.
        for field in (score, clear):
            cv2.polylines(field, [at], False, 0, round(32 * grain) + 1)
            cv2.circle(field, (int(x), int(y)), round(14 * grain), 0, -1)
        if len(line) > 9 * grain + 3:
            width = np.clip(0.24 / steep[y, x], 3.4 * grain, 8.5 * grain)
            width = min(width, len(line) / 3.6)
            strokes.append((2 * line, 2 * width, 2 * room))
        if len(strokes) == most:
            break
    return strokes


def _follow(start, heading, facing, clear, grain):
    """Walk both ways from `start` while the surface still faces the window."""
    height, width = facing.shape
    limit = facing[start[1], start[0]] - 0.075
    halves = []
    for sign in (1, -1):
        p, before, path = np.array(start, float), None, []
        for _ in range(int(22 * grain) + 4):
            x, y = int(p[0] + 0.5), int(p[1] + 0.5)
            if not (0 <= x < width and 0 <= y < height):
                break
            if facing[y, x] < limit or clear[y, x] < 2:
                break
            path.append(p.copy())
            way = np.array([np.cos(heading[y, x]), np.sin(heading[y, x])])
            way *= sign if before is None else np.sign(way @ before) or 1
            before = way if before is None else 0.7 * before + 0.3 * way
            p += before / np.linalg.norm(before)
        halves.append(path)
    line = np.array(halves[1][:0:-1] + halves[0])
    if line[0, 1] > line[-1, 1]:
        line = line[::-1]
    return gaussian_filter1d(line, min(4.0, len(line) / 6), axis=0, mode="nearest")


def _inset(distance):
    """Value of `edge` this far inside a straight outline."""
    return float(ndtr(distance / SOFT)) - 0.5


def _shadow(group, form, turn, covered, cuts, box):
    """Stacked shadow steps on the page, cut away over the parts drawn before.

    Darkness is linear in the blurred outline, so the shadows of parts that lie
    side by side add up to the shadow of the whole, without a crease between.
    """
    w = form.wide
    limit = _inset(0.8) - covered[w]
    for k, step in enumerate(np.diff(cuts, prepend=0)):
        field = form.fall - cuts[k]
        if ((np.minimum(field, limit) > 0) & (turn[w] == 0)).sum() > 25:
            ops = _trace(field, w, limit, least=25, span=44)
            opacity = round(0.36 * float(step), 4)
            add(group, f"Shadow {k + 1}", ops, box, fill="16243A", opacity=opacity)
    w = form.window
    covered[w] = np.maximum(covered[w], form.edge)


def _warmth(pigment):
    red, _, blue = _rgb(pigment)
    return float(np.clip(0.5 + (red - blue) / 160, 0, 1))


def _ramp(pigment):
    """Shadow turns cool, light turns warm and pale."""
    # Navy turns orange glazes to mud, so warm pigments darken toward wine.
    lean = _warmth(pigment)
    stops = (0, 0.25, 0.52, 0.78, 1)
    inks = (
        mix(pigment, mix("1D3757", "52233C", lean), 0.60),
        mix(pigment, mix("27486B", "8A2C44", lean), 0.32),
        pigment,
        mix(pigment, mix("EFF8E2", "FFE9BC", lean), 0.42),
        mix(pigment, "FFFBEC", 0.82),
    )

    def color(t):
        k = int(np.clip(np.searchsorted(stops, t) - 1, 0, 3))
        return mix(inks[k], inks[k + 1], (t - stops[k]) / (stops[k + 1] - stops[k]))

    return color


def _rgb(color):
    return np.array([int(color[i : i + 2], 16) for i in (0, 2, 4)], float)


def _glaze(group, form, body, pigment, most, box):
    """Tones nested upward and downward from the pure pigment."""
    color = _ramp(pigment)
    low, high = np.percentile(form.tone[form.edge > 0], [1, 99])
    t = np.linspace(low, high, 65)
    way = np.array([_rgb(color(x)) for x in t])
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(way, axis=0), axis=1))]
    count = int(np.clip(along[-1] / 6.5, 3, min(most, 5 + form.size / 13)))
    cuts = np.interp(np.linspace(0, along[-1], count + 1), along, t)
    middle = (cuts[1:] + cuts[:-1]) / 2
    base = int(np.argmin(np.abs(middle - 0.5)))
    add(group, "Glaze", body, box, fill=color(middle[base]))
    least = np.clip(0.008 * form.size**2, 14, 400)
    for name, way in (("Shade", -1), ("Light", 1)):
        steps = range(base + way, count if way > 0 else -1, way)
        for step, k in enumerate(steps, 1):
            cut = cuts[k] if way > 0 else cuts[k + 1]
            ops = _trace(
                way * (form.tone - cut) * 8,
                form.window,
                form.edge - _inset(0.22 * step),
                least=least,
                smooth=3.2,
                span=48,
            )
            add(group, f"{name} {step}", ops, box, fill=color(middle[k]))


def _reflections(group, form, pigment, paper, most, box):
    glow = mix(pigment, mix("FFE6D2", paper, 0.2), 0.52)
    deep = mix(pigment, "14233A", 0.8)
    sky = mix(mix("EDFFFA", "FFE0C0", 0.8 * _warmth(pigment)), pigment, 0.2)
    more = 2 * int(form.size > 110) - int(most < 12)
    for name, field, cuts, fill, strength, inset in (
        ("Bounce", form.warm, np.linspace(0.18, 0.5, 3 + more), glow, 0.4, 1.6),
        ("Rim", form.rim, np.linspace(0.42, 0.8, max(2, 2 + more)), sky, 0.30, 0.6),
        ("Contact", form.dark, np.linspace(0.06, 0.5, 4 + more), deep, 0.5, 0),
    ):
        weights = np.arange(2, len(cuts) + 2)
        for k, cut in enumerate(cuts):
            frame = form.edge - _inset(inset + 0.2 * k)
            ops = _trace((field - cut) * 4, form.window, frame, smooth=2.0)
            # Faint at the border of the zone, so no step reads as a line.
            opacity = round(1 - (1 - strength) ** float(weights[k] / weights.sum()), 3)
            add(group, f"{name} {k + 1}", ops, box, fill=fill, opacity=opacity)
    _gloss(group, form, box)


def _gloss(group, form, box):
    """Crisp window light: a long stroke, a thin one beside it and a soft halo."""
    corner = np.array([form.window[1].start, form.window[0].start]) + 1.0
    marks = {"Halo": [], "Reflection": [], "Second reflection": []}
    for line, width, room in form.gleams:
        u = np.linspace(-1, 1, len(line))
        # Fuller toward the top, drawn out to a fine lower end.
        full = (1 - u**2) ** 0.55 * (1 - 0.35 * u) * width
        along = np.gradient(line, axis=0)
        along /= np.linalg.norm(along, axis=1, keepdims=True) + 1e-9
        across = np.stack([-along[:, 1], along[:, 0]], 1)
        across *= np.sign(across[len(line) // 2] @ (0.8, 0.6)) or 1
        glow = np.minimum(full + 5 * form.grain * (1 - u**8), room)
        marks["Halo"].append(band(line, glow))
        marks["Reflection"].append(band(line, np.minimum(full, 0.8 * room)))
        beside = line + across * (0.62 * full + 3.4 * form.grain)[:, None]
        part = slice(len(line) // 4, max(len(line) // 4 + 5, 4 * len(line) // 5))
        v = np.linspace(-1, 1, len(line[part]))
        thin = (1 - v**2) ** 0.55 * 0.3 * width
        if (room[part] > 2 * width).all():
            marks["Second reflection"].append(band(beside[part], thin))
    for name, opacity in (
        ("Halo", 0.30),
        ("Reflection", 0.90),
        ("Second reflection", 0.62),
    ):
        ops = []
        for path in union(marks[name]):
            if len(path) > 5:
                ops += _curve(_calm(path + corner, 0.8 + 0.8 * form.grain), 26)
        add(group, name, ops, box, fill="FFFFFF", opacity=opacity)


def _trace(field, window, frame=None, *, least=20.0, span=34.0, smooth=1.6):
    """Closed curves round `field > 0`, with few nodes and no pixel stairs.

    With a `frame` they cover only what also lies in `frame > 0`.
    """
    if frame is not None:
        frame = np.pad(frame.astype(np.float32), 2, mode="edge")
        field = np.minimum(field, frame[2:-2, 2:-2])
    field = np.pad(field.astype(np.float32), 2, constant_values=-1)
    found, _ = cv2.findContours(
        (field > 0).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE
    )
    corner = np.array([window[1].start - 1.5, window[0].start - 1.5])
    ops = []
    for contour in found:
        if cv2.contourArea(contour) >= least:
            line = _calm(_exact(field, contour[:, 0].astype(np.float32)), smooth)
            if frame is not None:
                line = _exact(frame, line, outside=True)
            ops += _curve(line + corner, span)
    return ops


def _sample(field, p):
    return cv2.remap(field, p[:, :1], p[:, 1:], cv2.INTER_LINEAR)[:, 0]


def _exact(field, line, *, outside=False):
    """Move points on to the zero line, or only those that lie outside it."""
    line = line.astype(np.float32)
    for _ in range(2):
        value = _sample(field, line)
        if outside:
            value = np.minimum(value, 0)
        slope = np.stack(
            [
                _sample(field, line + e) - _sample(field, line - e)
                for e in np.eye(2, dtype=np.float32) / 2
            ],
            1,
        )
        steep = (slope**2).sum(1)
        move = -value[:, None] * slope / np.maximum(steep, 1e-8)[:, None]
        far = np.linalg.norm(move, axis=1, keepdims=True)
        line = line + move * np.minimum(1, 0.9 / np.maximum(far, 1e-6))
    return line


def _calm(line, sigma):
    """Even spacing, then smoothing along the arc that keeps the enclosed size."""
    closed = np.vstack([line, line[:1]]).astype(float)
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(closed, axis=0), axis=1))]
    count = max(12, round(along[-1]))
    at = np.linspace(0, along[-1], count, endpoint=False)
    line = np.stack([np.interp(at, along, closed[:, k]) for k in (0, 1)], 1)
    width = min(sigma, count / 12)
    once = gaussian_filter1d(line, width, axis=0, mode="wrap")
    return 2 * once - gaussian_filter1d(once, width, axis=0, mode="wrap")


def _curve(line, span, bend=1.0):
    """One closed cubic path. Nodes gather where the line turns."""
    count = len(line)
    ahead = np.roll(line, -1, 0) - line
    reach = np.linalg.norm(ahead, axis=1)
    way = np.arctan2(ahead[:, 1], ahead[:, 0])
    turn = np.abs(np.angle(np.exp(1j * (way - np.roll(way, 1)))))
    # Spread a bend over its approach, so that nodes stand on both sides of it.
    turn = gaussian_filter1d(turn, 2.0, mode="wrap")
    effort = np.cumsum(reach / span + turn / bend)
    nodes = max(4, int(np.ceil(effort[-1])))
    at = np.unique(np.searchsorted(effort, np.arange(nodes) * effort[-1] / nodes))
    along = np.r_[0, np.cumsum(reach)]
    tangent = np.roll(line, -1, 0) - np.roll(line, 1, 0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True) + 1e-9
    to = np.roll(at, -1)
    gap = (along[to] - along[at]) + np.where(to <= at, along[count], 0)
    # A long handle that leaves from inside a bend would overshoot the outline.
    tight = 0.36 * reach / np.maximum(turn, 1e-6)
    a = line[at] + tangent[at] * np.minimum(gap / 3, tight[at])[:, None]
    b = line[to] - tangent[to] * np.minimum(gap / 3, tight[to])[:, None]
    line, a, b = (np.clip(p, 0, SIDE) for p in (line, a, b))
    path = [("M", tuple(line[at[0]].tolist()))]
    path += [
        ("C", tuple(p), tuple(q), tuple(r))
        for p, q, r in zip(a.tolist(), b.tolist(), line[to].tolist(), strict=True)
    ]
    return path + [("Z",)]
