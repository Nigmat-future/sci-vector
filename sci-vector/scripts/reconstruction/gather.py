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
        if take[key] and (
            dot_leader(mask)
            or straight_line(mask)
            or (
                arrow(mask) is not None
                and state.parts[int(paint[roi][mask][0])].method != "callout"
            )
        ):
            selection[roi][mask] = False
            continue
        if hits[key] < 5 or size[key] - hits[key] < 5:
            continue
        cut = _boundary(state.rgb[roi], mask, outline[roi], band[roi])
        if cut is not None:
            selection[roi][mask] = cut[mask]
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
