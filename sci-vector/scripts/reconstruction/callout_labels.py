"""Resolve printed callouts and identify close repeats of labelled artwork."""

from __future__ import annotations

import cv2
import numpy as np

from .model import part_id


def _tip_owner(paint, tip, key):
    """A small foreground detail can occupy less than most of the 9 px window."""
    x, y = map(int, tip)
    h, w = paint.shape
    if not (4 <= x < w - 4 and 4 <= y < h - 4):
        return None
    tile = paint[y - 4 : y + 5, x - 4 : x + 5]
    hit = int(tile[4, 4])
    if not hit or hit == key or (tile[3:6, 3:6] == hit).sum() < 7:
        return None
    counts = np.bincount(tile.ravel(), minlength=key + 1)
    counts[0] = counts[key] = 0
    if counts[hit] >= 0.55 * counts.sum() and (tile[2:7, 2:7] == hit).mean() >= 0.64:
        return hit
    return None


def refine_links(state):
    """Recheck automatic links only. Manual associations and gathered art win."""
    if not state.labels:
        return
    excluded = {
        part_id(k)
        for k, part in state.parts.items()
        if part.lifted or part.method in ("texture", "wash")
    }
    matches = {}
    paint = None
    for k, part in state.parts.items():
        if not part.stroke or len(part.stroke.tips) != 1 or part.stroke.dots:
            continue
        x, y, r, b = part.stroke.label
        words = [
            word
            for word in state.labels
            if x <= (word["box"][0] + word["box"][2]) / 2 <= r
            and y <= (word["box"][1] + word["box"][3]) / 2 <= b
        ]
        if len(words) != 1:
            continue
        if paint is None:
            paint = state.paint
        hit = _tip_owner(paint, part.stroke.tips[0], k)
        matches.setdefault(words[0]["id"], []).append((hit, k))
    for word in state.labels:
        if word["association"] == "manual":
            continue
        if word["layer_id"] in excluded:
            word.update(layer_id=word["id"], association="standalone")
            word.pop("leader_id", None)
        options = matches.get(word["id"], [])
        if len(options) != 1 or word["association"] == "leader":
            continue
        hit, line = options[0]
        if (
            not hit
            or part_id(hit) in excluded
            or state.parts[hit].method in ("split", "color", "gather", "merge")
        ):
            continue
        word.update(
            layer_id=part_id(hit), leader_id=part_id(line), association="leader"
        )


def _signature(state, key):
    """Record the silhouette and spatial distribution of substantial flat paints."""
    x, y, r, b = state.parts[key].box
    roi = np.s_[y:b, x:r]
    mask = (state.index[roi] == key) | (state.under[roi] == key)
    rgb = state.rgb[roi][mask].astype(np.int32)
    code = rgb @ np.array([65536, 256, 1], np.int32)
    _, indices, counts = np.unique(code, return_index=True, return_counts=True)
    rows, cols = np.nonzero(mask)
    # A conventional border around a single fill is not distinctive detail.
    inset = max(2, round(min(mask.shape) * 0.08))
    interior = cv2.erode(
        mask.astype(np.uint8),
        np.ones((2 * inset + 1,) * 2, np.uint8),
        borderType=cv2.BORDER_CONSTANT,
        borderValue=0,
    )[mask]
    fills = []
    for i in np.argsort(-counts)[:6]:
        if counts[i] < 0.06 * len(rgb):
            break
        color = rgb[indices[i]]
        if any(max(abs(color - tone)) <= 24 for tone, _ in fills):
            continue
        hits = abs(rgb - color).max(1) <= 12
        if interior[hits].sum() < 0.02 * len(rgb):
            continue
        grid = np.zeros((8, 8), np.float32)
        np.add.at(grid, (8 * rows[hits] // (b - y), 8 * cols[hits] // (r - x)), 1)
        fills.append((color, grid / grid.sum()))
    silhouette = (
        cv2.resize(mask.astype(np.uint8), (32, 32), interpolation=cv2.INTER_NEAREST) > 0
    )
    return silhouette, fills


def _same_design(a, b):
    """Require a matching outline and co-located internal detail in two paints."""
    left, fills = a
    right, other = b
    if not left.any() or (left & right).sum() < 0.8 * (left | right).sum():
        return False
    agreed = []
    for color, grid in fills:
        for tone, distribution in other:
            if max(abs(color - tone)) <= 10:
                # Overlap of the normalised spatial histograms, allowing small
                # shifts along shaded edges and changes in scale.
                overlap = np.minimum(grid, distribution).sum()
                if overlap >= 0.55:
                    agreed.append(color)
    return any(max(abs(u - v)) >= 48 for u in agreed for v in agreed)


def repeated_names(state, items, layers):
    """Borrow only an unambiguous printed name. Never alias labels or layer IDs."""
    sources = {
        w["layer_id"]
        for w in state.labels
        if w["association"] == "leader"
        and w["confidence"] >= 0.9
        and len(w["text"]) >= 3
        and any(c.isalpha() for c in w["text"])
    }
    if not sources:
        return
    candidates = {}
    for item in items.values():
        if (
            item["role"] != "node"
            or item["method"]
            not in ("enclosure", "callout", "shading", "component", "paint", "neck")
            or item["name_basis"] == "manual"
            or item["working_pixels"] < 250
            or item["working_pixels"] > 100_000
            or any("rejected OCR" in reason for reason in item["reasons"])
        ):
            continue
        x, y, r, b = item["ink_box"]
        candidates[item["id"]] = np.array([r - x, b - y])
    refs = [
        key
        for key in candidates
        if key in sources
        and len(items[key]["labels"]) == 1
        and items[key]["name_basis"] == "label"
    ]
    cache = {}

    def signature(key):
        if key not in cache:
            cache[key] = _signature(state, items[key]["index_value"])
        return cache[key]

    for key, dims in candidates.items():
        item = items[key]
        if item["labels"] or item["name_basis"] != "geometry":
            continue
        matches = []
        for ref in refs:
            scale = dims / candidates[ref]
            if (
                scale.min() < 0.72
                or scale.max() > 1.38
                or scale.max() > scale.min() * 1.25
            ):
                continue
            if _same_design(signature(ref), signature(key)):
                matches.append(ref)
        if matches and len({items[ref]["name"] for ref in matches}) == 1:
            name = items[matches[0]]["name"]
            item.update(name=name, name_basis="repeat", name_source=matches[0])
            item["confidence"] = min(item["confidence"], 0.65)
            item["reasons"].append("verify label inferred from a repeated design")
            layers[key].label = name
