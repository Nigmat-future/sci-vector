"""Collect whole paint regions inside a rough source-space outline."""

from __future__ import annotations

import cv2
import numpy as np
from scipy.ndimage import find_objects

from .geometry import arrow, dot_leader, straight_line
from .model import MAX_OBJECTS, Part, part_id
from .partition import CROSS, grow_points


def _boundary(rgb, mask, inside, band):
    """Split only if measured paint cores disagree across an edge near the guide."""
    change = cv2.morphologyEx(rgb, cv2.MORPH_GRADIENT, CROSS).max(2)
    edge = (change > 26) & mask & band
    if edge.sum() < 4:
        return None
    n, cc, stats, _ = cv2.connectedComponentsWithStats(
        (mask & ~edge).astype(np.uint8), connectivity=4
    )
    if not 3 <= n <= 1024:
        return None
    size = stats[:, 4]
    hits = np.bincount(cc[inside], minlength=n)
    valid = size >= 5
    valid[0] = False
    take = valid & (hits >= 0.8 * size)
    leave = valid & (hits <= 0.2 * size)
    if not (take.any() and leave.any()):
        return None
    # A tilted or loose outline alone must never become a cut in uniform ink.
    seeds = np.zeros(n, np.uint16)
    seeds[take], seeds[leave] = 1, 2
    if size[take | leave].sum() < 0.65 * mask.sum():
        return None
    division = (grow_points(seeds[cc]) == 1) & mask
    if np.any((division != inside) & mask & ~band):
        return None
    return division


def _trim_islands(selection, area):
    """Exclude detached marginal marks only when a dominant body is evident.

    Use proximity for measurement only. A hole in an outline can contain
    disconnected detail, so keep islands enclosed by the body as well.
    """
    x, y, w, h = cv2.boundingRect(selection.astype(np.uint8))
    if not w or min(w, h) < 12:
        return
    selected = selection[y : y + h, x : x + w]
    reach = min(5, max(1, round(area**0.5 * 0.012)))
    nearby = cv2.dilate(
        selected.astype(np.uint8), np.ones((2 * reach + 1,) * 2, np.uint8)
    )
    n, groups = cv2.connectedComponents(nearby)
    if not 3 <= n <= 4096:
        return
    counts = np.bincount(groups[selected], minlength=n)
    main = int(counts.argmax())
    if counts[main] < max(0.10 * area, 0.60 * counts.sum()):
        return
    windows = find_objects(groups)
    rows, cols = windows[main - 1]
    keep = np.ones(n, bool)
    for key, (ys, xs) in enumerate(windows, 1):
        if key == main or counts[key] >= 0.4 * counts[main]:
            continue
        cx, cy = (xs.start + xs.stop) / 2, (ys.start + ys.stop) / 2
        if not (cols.start <= cx <= cols.stop and rows.start <= cy <= rows.stop):
            keep[key] = False
    selected &= keep[groups]


def _crossings(rgb, outline, selection, radius):
    """Keep narrow dark strokes that enter a fill from beyond the guide.

    Segmentation can attach a bent shaft to adjacent paint. Only release
    measured ink with a sustained run on both sides of the boundary.
    """
    x, y, w, h = cv2.boundingRect(outline.astype(np.uint8))
    if min(w, h) < 16:
        return
    margin = radius * 2
    roi = np.s_[
        max(0, y - margin) : y + h + margin, max(0, x - margin) : x + w + margin
    ]
    dark = cv2.inRange(rgb[roi], (0, 0, 0), (95, 95, 95))
    target = selection[roi]
    if not np.any((dark != 0) & target):
        return
    n, ids = cv2.connectedComponents(dark)
    if not 2 <= n <= 2048:
        return
    inside = outline[roi]
    take = np.bincount(ids[target & inside], minlength=n)
    outside = np.bincount(ids[~inside], minlength=n)
    sizes = np.bincount(ids.ravel(), minlength=n)
    windows = find_objects(ids)
    protect = np.zeros(n, bool)
    budget = 0
    for key in np.flatnonzero((take[1:] >= 12) & (outside[1:] >= 6)) + 1:
        window = windows[key - 1]
        tile = ids[window]
        length = max(tile.shape)
        if length < max(32, 0.28 * min(w, h)) or sizes[key] > 8 * length:
            continue
        budget += tile.size
        if budget > 3 * ids.size:
            break
        mask = tile == key
        # A frame or a closed contour around the target is not a crossing.
        contours, _ = cv2.findContours(
            mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        if cv2.contourArea(contours[0]) > 1.2 * sizes[key]:
            continue
        # A single thin path is long compared with its width. Reject compact
        # patches, lettering and branching art with a large convex hull.
        hull = cv2.convexHull(contours[0])
        if cv2.contourArea(hull) <= 0.22 * length**2:
            protect[key] = True
    if protect.any():
        target[protect[ids]] = False


def _select(state, outline, area):
    """Measure coverage on the fine regions, even after an earlier gather."""
    paint = state.paint
    eligible = np.zeros(state.next_key, bool)
    leaders = {w.get("leader_id") for w in state.labels}
    for key, part in state.parts.items():
        if part.lifted or part_id(key) in leaders:
            continue
        if part.method == "gather" and part.extent <= area:
            continue
        eligible[key] = True
    atoms = np.where(eligible[paint], state.atoms, 0)
    size = np.bincount(atoms.ravel())
    hits = np.bincount(atoms[outline], minlength=len(size))
    take = (hits > 0) & (hits >= 0.60 * size)
    take[0] = False
    selection = take[atoms]
    regions = find_objects(atoms)
    radius = min(14, max(3, round(area**0.5 * 0.075)))
    kernel = np.ones((2 * radius + 1,) * 2, np.uint8)
    band = cv2.morphologyEx(outline.astype(np.uint8), cv2.MORPH_GRADIENT, kernel) > 0
    budget = 0
    for key in np.flatnonzero(hits[1:]) + 1:
        roi = regions[key - 1]
        budget += atoms[roi].size
        if budget > 12 * atoms.size:
            raise ValueError("Too many overlapping regions. Use a smaller outline.")
        mask = atoms[roi] == key
        if dot_leader(mask) or straight_line(mask):
            selection[roi][mask] = False
            continue
        if route := arrow(mask):
            # A lobe cut from shaded paint can taper like a short arrow.
            # Require that it be compact, almost enclosed, and visibly shaded.
            length = np.linalg.norm(route["tip"] - route["tail"])
            owner = state.parts[int(paint[roi][mask][0])]
            fragment = (
                owner.method in ("neck", "callout")
                and length < 8 * route["width"]
                and hits[key] >= 0.85 * size[key]
                and size[key] < 0.12 * area
            )
            if fragment:
                lo, hi = np.percentile(state.rgb[roi][mask], [10, 90], axis=0)
                fragment = max(hi - lo) > 20
            if not fragment:
                selection[roi][mask] = False
                continue
        if hits[key] < 5 or size[key] - hits[key] < 5:
            continue
        cut = _boundary(state.rgb[roi], mask, outline[roi], band[roi])
        if cut is not None:
            selection[roi][mask] = cut[mask]
        elif take[key] and hits[key] < 0.86 * size[key]:
            # A rough edge can graze the centre of an adjacent object. Do not
            # pull that object across the guide unless its core is well inside.
            central = mask & outline[roi] & ~band[roi]
            if central.sum() < 0.5 * size[key]:
                selection[roi][mask] = False
    _crossings(state.rgb, outline, selection, radius)
    _trim_islands(selection, area)
    return selection, paint


def gather(state, edit):
    """Reuse an absorbed ID if possible. Only commit once all checks have passed."""
    xy = np.asarray(edit.outline)
    if np.any(xy > state.size):
        raise ValueError("Outline outside the source image.")
    polygon = np.rint(xy / state.scale).astype(np.int32)
    if cv2.contourArea(polygon) < 2:
        raise ValueError("Empty outline at working resolution.")
    mask = np.zeros(state.index.shape, np.uint8)
    cv2.fillPoly(mask, [polygon], 1)
    area = int(mask.sum())
    selected, paint = _select(state, mask > 0, area)
    totals = np.bincount(paint.ravel(), minlength=state.next_key)
    counts = np.bincount(paint[selected], minlength=state.next_key)
    touched = np.flatnonzero(counts).tolist()
    if not touched or not np.any(selected & (state.under == 0)):
        raise ValueError("No visible paint regions match this outline.")
    absorbed = [k for k in touched if counts[k] == totals[k]]
    if not absorbed and len(state.parts) >= MAX_OBJECTS:
        raise ValueError("Too many objects. Merge parts before gathering.")
    part = Part("gather", edit.name, extent=area)
    if absorbed:
        key = max(absorbed, key=counts.__getitem__)
        for old in absorbed:
            del state.parts[old]
        state.parts[key] = part
    else:
        key = state.add(part)
    for old in touched:
        if old not in absorbed:
            state.parts[old].art = ()
    under = state.under > 0
    state.index[selected & ~under] = key
    state.under[selected & under] = key
    replaced = {part_id(k) for k in absorbed}
    tips = {
        part_id(k): p.stroke.tips[0]
        for k, p in state.parts.items()
        if p.stroke and len(p.stroke.tips) == 1
    }
    for label in state.labels:
        if label["layer_id"] in replaced:
            label["layer_id"] = part_id(key)
        elif label["association"] == "leader" and label["leader_id"] in tips:
            x, y = map(int, tips[label["leader_id"]])
            if (
                0 <= y < selected.shape[0]
                and 0 <= x < selected.shape[1]
                and selected[y, x]
            ):
                label["layer_id"] = part_id(key)
    return key
