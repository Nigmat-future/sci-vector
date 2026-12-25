"""Layered paper: every chain is a stack of cut sheets, like a shadow box.

The base sheet is the visible outline of a chain. Each sheet above it keeps the
part of the surface that lies nearer to the viewer and further from the outline,
so the steps are contour lines of a smoothed envelope of the deposited atoms.
Their number and height carry no measurement.
"""

from __future__ import annotations

import cv2
import numpy as np
from harness.scene import mix
from scipy.ndimage import distance_transform_edt

from .common import add, layer
from .cutout import _contours, _curves, _down, _flat, _folds, _regions, _settle
from .shapes import UNIT, area, rings, stage, without
from .surface import EMPTY, blur, blur_inside

PALETTE = {
    "ink": "2A8A86",
    "steel": "93507F",
    "clay": "D9525A",
    "ochre": "F2A23A",
    "sage": "7E9F58",
    "blush": "EE6B3E",
    "stone": "A78B74",
}
NIGHT, CREAM = "1B0A4A", "FFF3C4"  # where the lowest and the highest sheet lean
AMBER = "FFB05A"  # sets neighbours of one tone apart
UP = 2  # outlines are cut on a grid twice as fine as the depth fields
# In style units:
SEAM = 3.0  # page between neighbours
BEND = 4.2  # tightest turn of a base sheet, wider in a crowd
RIM = 4.8  # least step between two sheets of a part with room for it
CRUMB = 180  # square units, the smallest loose piece of a base sheet
FALL = np.array([0.53, 0.85])  # shadows fall to the lower right
STEPS = ((1.0, 0.15), (0.48, 0.22))  # share of the full reach, and opacity


def layered(scene, subject, box, *, prefix="", tones=None, paper=None):
    """Stacked sheets per part, dark at the base and pale on top.

    The page shows only through the seams, so `paper` changes no colour.
    """
    parts, view = subject.parts, stage(subject)
    if not view.seen.any():
        return
    palette = {**PALETTE, **(tones or {})}
    crowd = np.clip((len(np.unique(view.owner[view.seen])) - 10) / 20, 0, 1)
    settled, rooms = _pieces(subject, view, crowd)
    owner = _down(settled)
    height = {i: view.front[(owner == i + 1) & view.seen].mean() for i in rooms}
    low, high = np.percentile(view.front[view.seen], [3, 97])
    for i in sorted(rooms, key=height.get):
        part = parts[i]
        base, window = _base(rooms[i] > 0, settled, i + 1, BEND + 2.6 * crowd)
        relief = _relief(base, view.depths[i][window], view.mask(i)[window])
        sheets, rim = _sheets(base, relief, 6 - 3 * crowd)
        if not sheets:
            continue
        far = np.clip((high - height[i]) / max(high - low, 1), 0, 1)
        twin = sum(p.tone == part.tone for p in parts[:i]) % 2
        # Many small stacks get a shorter range of colour, or they would flicker.
        span = 0.22 * crowd * (1 - far), 1 - (0.1 + 0.2 * crowd) * far
        steps = np.linspace(*span, len(sheets)) if len(sheets) > 1 else [0.45]
        inks = _ramp(mix(palette[part.tone], AMBER, 0.11 * twin), steps)
        shadow = mix(inks[0], NIGHT, 0.55)
        nearer = _nearer(view.front, owner, i + 1)
        group = layer(scene, part.key, part.label, box, prefix)
        for n, (sheet, ink) in enumerate(zip(sheets, inks, strict=True)):
            sheet = _moved(sheet, (window[1].start, window[0].start))
            # The base casts further, on to the page and on parts that lie lower.
            reach = min(4.2, 0.68 * rim) if n else min(6.5, 1.25 * rim)
            for share, opacity in STEPS:
                fallen = _moved(sheet, FALL * reach * share)
                if n == 0:
                    fallen = _spare(fallen, nearer)
                add(group, "Shadow", fallen, box, fill=shadow, opacity=opacity)
            add(group, f"Sheet {n + 1}", sheet, box, fill=ink)


def _pieces(subject, view, crowd):
    """Visible part per fine pixel, and the field to cut out for each part."""
    labels = _regions(view.owner, view.seen, len(subject.parts))
    cut = np.zeros(labels.shape, bool)
    # Creases would break the small stacks of a crowd into crumbs.
    for i, depth in enumerate([] if crowd > 0.5 else view.depths):
        cut |= _folds(depth, labels == i + 1, SEAM, subject.least, subject.folds)
    least = max(subject.least, 110) + 700 * crowd
    return _settle(labels, cut, subject.parts, SEAM, least)


def _base(mask, settled, label, bend):
    """Outline to cut for the lowest sheet, and its window on the depth fields.

    Notches toward the page are filled when they are too tight to cut. Seams to
    other parts and creases within this one stay open.
    """
    window = _window(_down(mask))
    fine = tuple(slice(k.start * UP, k.stop * UP) for k in window)
    mask, settled = mask[fine], settled[fine]
    taken = (settled > 0) & (settled != label)
    crease = (settled == label) & ~mask & (_distance(settled > 0) > SEAM)
    notch = _close(mask, BEND) & (_distance(~(taken | crease)) > SEAM)
    smooth = _open(mask | notch, min(bend, 0.5 * float(_distance(mask).max())))
    return (smooth if smooth.any() else mask), window


def _window(mask, pad=8):
    rows, columns = np.flatnonzero(mask.any(1)), np.flatnonzero(mask.any(0))
    return tuple(
        slice(max(0, k[0] - pad), min(n, k[-1] + 1 + pad))
        for k, n in zip((rows, columns), mask.shape, strict=True)
    )


def _relief(base, depth, mask):
    """Height of the paper: surface depth blended with distance to the outline."""
    room = _down(_distance(base))
    radius = max(float(room.max()), 1)
    soft = float(np.clip(0.13 * radius, 2.5, 11))
    own = mask & (depth > EMPTY / 2)
    near = blur_inside(depth, own, soft)
    near = np.where(blur(own, soft) > 0.05, near, blur_inside(depth, own, 5 * soft))
    low, high = np.percentile(near[_down(base)], [3, 97])
    lift = np.clip((near - low) / max(high - low, 1.2 * radius), 0, 1)
    edge = np.clip(blur(room, soft) / radius, 0, 1)
    field = (0.45 * lift + 0.55 * edge).astype(np.float32)
    return cv2.resize(field, None, fx=UP, fy=UP, interpolation=cv2.INTER_LINEAR)


def _sheets(room, relief, most):
    """Outlines of the stack from the base up, and the least step between them."""
    radius = float(_distance(room).max())
    count = int(np.clip(round(1.3 + radius / 11), 2, most))
    rim = float(np.clip(0.09 * radius, min(RIM, 0.36 * radius), 7))
    tip = float(np.clip(0.1 * radius, min(4, 0.3 * radius), 9))
    calm = float(np.clip(radius / 60, 1, 2))
    ground = relief[room]
    found = []
    for n in range(count):
        if n:
            # Shares of the area and not fixed heights, so no step comes out empty.
            level = np.quantile(ground, 0.72 * n / (count - 0.6))
            high = _close(relief > level, tip)
            room = _open(high & (_distance(room) > rim), tip)
        least = min(90 if n else CRUMB, 0.8 * radius**2)
        # Higher sheets drop the ripples of the outline, as a paper cutter would.
        paths = _contours(room, 3 + n * calm if n else 2.6, least)
        if not paths:
            break
        found.append(_curves(paths))
    return found, rim


def _distance(mask):
    """Style units from each fine pixel to the nearest one outside the mask."""
    exact = cv2.DIST_MASK_PRECISE
    return cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, exact) / UP


def _open(mask, radius):
    """Round every tip and drop tongues that scissors could not follow."""
    core = _distance(mask) > radius
    return _distance(~core) < radius if core.any() else core


def _close(mask, radius):
    """Fill slits that scissors could not follow."""
    return _distance(_distance(~mask) < radius) > radius


def _nearer(front, owner, label, width=9):
    """Neighbouring ground that lies nearer to the viewer than this part.

    Chains interlock, so this is decided along the border and not per part.
    """
    window = _window(owner == label, 2 * width)
    front, owner = front[window], owner[window]
    away, at = distance_transform_edt(owner != label, return_indices=True)
    beside = (owner > 0) & (owner != label) & (away < width) & (front > EMPTY / 2)
    step = np.where(beside, front - front[tuple(at)], 0)
    above = beside & (blur_inside(step, beside, 4) > 0)
    paths = rings(above, sigma=0.8, least=12, step=2) if above.any() else []
    return [path + (window[1].start, window[0].start) for path in paths]


def _spare(ops, nearer):
    """Take a shadow off the neighbours that it cannot fall on."""
    if not nearer:
        return ops
    flat = [np.array(path) / UNIT for path in _flat(ops)]
    left = [path for path in without(flat, nearer) if area([path]) > 4]
    return _curves([path * UNIT for path in left])


def _ramp(pigment, steps):
    """One colour of paper from its shaded base at 0 to the lit top at 1."""
    light = _light(pigment)
    if light < 0.36:
        pigment = mix(pigment, CREAM, (0.36 - light) / (_light(CREAM) - light))
    elif light > 0.72:
        pigment = mix(pigment, NIGHT, (light - 0.72) / (light - _light(NIGHT)))
    light, channels = _light(pigment), _channels(pigment)
    # Ink over ink deepens the hue. Night cools it, more so for dark pigments.
    double = _hex(channels**2)
    base = mix(mix(pigment, double, 0.5), NIGHT, np.clip(1.2 - 1.55 * light, 0.1, 0.45))
    top = mix(_hex(channels / channels.max() ** 0.8), CREAM, 0.1 + 0.95 * light)
    low = [mix(base, pigment, t / 0.45) for t in steps]
    high = [mix(pigment, top, (t - 0.45) / 0.55) for t in steps]
    return [a if t < 0.45 else b for t, a, b in zip(steps, low, high, strict=True)]


def _channels(color):
    return np.array([int(color[i : i + 2], 16) for i in (0, 2, 4)]) / 255


def _hex(channels):
    return "".join(f"{round(255 * float(v)):02X}" for v in channels)


def _light(color):
    return float(_channels(color) @ [0.299, 0.587, 0.114])


def _moved(ops, by):
    return [(op[0], *((x + by[0], y + by[1]) for x, y in op[1:])) for op in ops]
