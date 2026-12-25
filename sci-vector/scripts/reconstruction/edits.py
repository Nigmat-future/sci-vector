"""Atomic, deterministic corrections on a copy of the indexed ownership map."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import replace

import cv2
import numpy as np
from harness.scene import font_for
from pydantic import TypeAdapter
from scipy.ndimage import distance_transform_edt, find_objects
from segments import region

from .budget import reduction
from .model import (
    MAX_EDITS,
    MAX_LABELS,
    MAX_OBJECTS,
    Color,
    Correction,
    Part,
    Point,
    Rect,
    part_id,
)
from .partition import grow_points, instances
from .scene import assemble
from .source import attach_labels, read_label


def select(result, *, point=None, box=None, color=None, tolerance=24) -> list[str]:
    """Select a hit, intersecting visible objects, or a set of dominant paint matches."""
    if sum(arg is not None for arg in (point, box, color)) != 1:
        raise ValueError("Select by point, box or colour.")
    state = result._state
    if color is not None:
        target = bytes.fromhex(TypeAdapter(Color).validate_python(color)[1:])
        if type(tolerance) is not int or not 0 <= tolerance <= 100:
            raise ValueError("Use an integer tolerance of 0..100.")
        return [
            row["id"]
            for row in result.report["objects"]
            if row["role"] != "label"
            and max(abs(a - b) for a, b in zip(bytes.fromhex(row["color"][1:]), target))
            <= tolerance
        ]
    if point is not None:
        x, y = state.work_point(TypeAdapter(Point).validate_python(point))
        r, b = x + 1, y + 1
    else:
        x, y, r, b = state.work_box(TypeAdapter(Rect).validate_python(box))
    captions = [
        w["layer_id"]
        for w in state.labels
        if w["box"][0] < r and w["box"][2] > x and w["box"][1] < b and w["box"][3] > y
    ]
    if captions and point is not None:
        return captions[-1:]
    hits = [part_id(int(k)) for k in np.unique(state.index[y:b, x:r]) if k]
    return list(dict.fromkeys([*hits, *captions]))


def _split(state, edit, ids):
    points = [state.work_point(p) for p in edit.points]
    if len(set(points)) < len(points):
        raise ValueError("Use distinct points at the working resolution.")
    selected = np.zeros(state.index.shape, bool)
    if edit.box:
        x, y, r, b = state.work_box(edit.box)
        selected[y:b, x:r] = True
    if edit.ids:
        key = ids[edit.ids[0]]
    elif points:
        key = int(state.index[points[0][1], points[0][0]])
    else:
        matches = np.unique(state.index[selected])
        choices = matches[matches > 0]
        if len(choices) != 1:
            raise ValueError("Specify one layer ID to split within this box.")
        key = int(choices[0])
    if not key or key not in state.parts:
        raise ValueError("Select visible artwork to split.")
    mask = state.index == key
    if any(not mask[y, x] for x, y in points):
        raise ValueError("Every point must hit the chosen object.")
    if len(points) > 1:
        # The approximate distance transform can bend a straight bisector
        # by one pixel. Use exact distances for user-provided centres.
        domain = mask | (state.under == key)
        x0, y0, width, height = cv2.boundingRect(domain.astype(np.uint8))
        seeds = np.zeros((height, width), np.uint16)
        for j, (x, y) in enumerate(points, 1):
            seeds[y - y0, x - x0] = j
        closest = np.empty((2, height, width), dtype=np.int32)
        distance_transform_edt(
            seeds == 0,
            sampling=state.scale[::-1],
            return_distances=False,
            return_indices=True,
            indices=closest,
        )
        zones = np.zeros(state.index.shape, np.uint16)
        zones[y0 : y0 + height, x0 : x0 + width] = seeds[tuple(closest)]
    else:
        if points:
            x, y = points[0]
            shown = state.raw if state.parts[key].lifted else state.rgb
            pixels = shown.astype(np.int16)
            match = (mask | (state.under == key)) & (
                np.max(abs(pixels - pixels[y, x]), axis=2) <= edit.tolerance
            )
            _, connected = cv2.connectedComponents(match.astype(np.uint8))
            selected = connected == connected[y, x]
        visible = selected & mask
        if not visible.any() or visible.sum() == mask.sum():
            raise ValueError(
                "Split must leave two nonempty regions. Use two points or a smaller box."
            )
        zones = np.ones(state.index.shape, np.uint16)
        zones[selected] = 2
    count = int(zones.max())
    lifted = state.parts[key].lifted
    state.parts[key] = Part("split", state.parts[key].name, lifted=lifted)
    mapping = [0, key]
    for j in range(2, count + 1):
        name = edit.name or ""
        if name and count > 2:
            name += f" {j - 1:02d}"
        mapping.append(state.add(Part("split", name, lifted=lifted)))
    state.relabel(key, zones, np.asarray(mapping, np.uint16))
    attach_labels(state)


def _merge(state, edit, ids):
    keys = [ids[k] for k in edit.ids if k in ids]
    head = part_id(keys[0]) if keys else edit.ids[0]
    if keys:
        if any(not state.parts[k].art for k in keys):
            assemble(state)
        # Keep each native paint mark intact, even for a disjoint multicolour union.
        art = tuple(mark for k, p in state.parts.items() if k in keys for mark in p.art)
        state.parts[keys[0]] = Part("merge", edit.name or f"Group {keys[0]:03d}", art)
        for plane in (state.index, state.under):
            plane[np.isin(plane, keys)] = keys[0]
        state.settle()
        for key in keys[1:]:
            del state.parts[key]
    for word in state.labels:
        if word["layer_id"] in edit.ids:
            word.update(layer_id=head, association="manual")
            if not keys and edit.name:
                word["name"] = edit.name
    if any(word.get("leader_id") in edit.ids for word in state.labels):
        attach_labels(state)


def _color(state, edit, ids):
    spec = {"color": edit.color, "tolerance": edit.tolerance}
    if edit.box:
        spec["box"] = state.work_box(edit.box)
    selection = region(spec, state.rgb, None)
    paint = state.paint
    regions = find_objects(paint)
    targets = [ids[k] for k in edit.ids] if edit.ids else list(state.parts)
    chosen = []
    for key in targets:
        # A lifted stroke has no paint of its own in this plane. Leave it whole.
        roi = regions[key - 1] if key <= len(regions) else None
        if roi is None:
            continue
        mask = paint[roi] == key
        match = selection[roi] & mask
        if not match.any():
            continue
        count, cc, stats, _ = cv2.connectedComponentsWithStats(match.astype(np.uint8))
        if count > 10_000:
            raise ValueError(
                "Too many colour islands. Narrow the box or adjust tolerance."
            )
        zones = np.zeros(mask.shape, np.uint16)
        n = 0
        for i in np.flatnonzero(stats[1:, 4] >= min(5, mask.sum())) + 1:
            x, y, w, h = map(int, stats[i, :4])
            window = np.s_[y : y + h, x : x + w]
            inside = cc[window] == i
            tags = instances(inside)
            zones[window][inside] = tags[inside] + n
            n += int(tags.max())
            if n > MAX_OBJECTS:
                raise ValueError("Too many colour islands.")
        if not n:
            continue
        # Keep a matching object's stroke with its fill except under an explicit
        # clipping box. Preserve unrelated paint when extracting a smaller patch.
        complete = (zones > 0).sum() == mask.sum()
        single_paint = not edit.box and (zones > 0).sum() >= 0.60 * mask.sum()
        if single_paint:
            # A sizeable second object can be a minority of a merged layer.
            # Only include unmatched pixels within a narrow observed fringe.
            nearby = cv2.dilate((zones > 0).astype(np.uint8), np.ones((9, 9), np.uint8))
            single_paint = not np.any(mask & (nearby == 0))
        if single_paint:
            complete = True
            if n > 1:
                zones = grow_points(zones)
            else:
                chosen.append(key)
                continue
        main = state.parts[key]
        state.parts[key] = Part("color", main.name)
        mapping = [key]
        for i in range(1, n + 1):
            assigned = key if complete and i == 1 else state.add(Part("color"))
            mapping.append(assigned)
            chosen.append(assigned)
        for plane in (state.index, state.under):
            own = plane[roi] == key
            plane[roi][own] = np.asarray(mapping, np.uint16)[zones[own]]
    if not chosen:
        raise ValueError("No visible colour instances matched.")
    if edit.name:
        for n, k in enumerate(chosen, 1):
            state.parts[k].name = (edit.name or "") + (
                f" {n:02d}" if len(chosen) > 1 else ""
            )
    attach_labels(state)


def _text(state, edit):
    if edit.ids:
        ref = edit.ids[0]
        matches = [w for w in state.labels if w["id"] == ref]
        if not matches:
            matches = [w for w in state.labels if w["layer_id"] == ref]
        if len(matches) != 1:
            raise ValueError("Specify the unique label ID from the labels inventory.")
        word = matches[0]
        font_for(edit.text, "sans", word["bold"])
        word.setdefault("raw_text", word["text"])
        word.update(text=edit.text, method="manual", confidence=1.0)
        return
    if len(state.labels) >= MAX_LABELS:
        raise ValueError("Too many labels.")
    x, y, r, b = state.work_box(edit.box)
    if any(
        w["box"][0] < r and w["box"][2] > x and w["box"][1] < b and w["box"][3] > y
        for w in state.labels
    ):
        raise ValueError("Box overlaps an editable label. Correct its ID instead.")
    tile, word = read_label(
        state.original,
        {"box": [x, y, r, b], "text": edit.text, "confidence": 1.0, "manual": True},
    )
    word.update(id=f"label_{len(state.labels) + 1:03d}", method="manual")
    current = state.index[y:b, x:r]
    edge = np.concatenate((current[0], current[-1], current[:, 0], current[:, -1]))
    owner = int(np.bincount(edge).argmax())
    if (edge == owner).mean() < 0.72:
        raise ValueError("Ambiguous text backing. Tighten the box on flat paper.")
    changed = np.any(tile != state.original[y:b, x:r], axis=2)
    touched = set(map(int, np.unique(current[changed]))) | {owner}
    current[changed] = owner
    state.under[y:b, x:r][changed] = 0
    state.atoms[y:b, x:r][changed] = _backing(state, (x, y, r, b), owner)
    for paint in (state.rgb, state.raw):
        paint[y:b, x:r][changed] = tile[:, :, :3][changed]
    for k in touched - {0}:
        state.parts[k].art = ()
    state.prune()
    state.labels.append(word)
    attach_labels(state)


def _backing(state, box, owner):
    """The paint region that most of the box edge already belongs to."""
    x, y, r, b = box
    atoms, layer = state.atoms[y:b, x:r], state.index[y:b, x:r]
    edge = np.zeros(layer.shape, bool)
    edge[[0, -1]] = edge[:, [0, -1]] = True
    return int(np.bincount(atoms[edge & (layer == owner)]).argmax()) if owner else 0


def _associate(state, edit, ids):
    label = next((item for item in state.labels if item["id"] == edit.ids[0]), None)
    if label is None or (edit.op == "attach" and edit.ids[1] not in ids):
        raise ValueError(
            "Use a label ID from the inventory and a valid graphical target."
        )
    # If this label headed a text-only group, the others must retain an ID.
    others = [w for w in state.labels if w != label and w["layer_id"] == label["id"]]
    for other in others:
        other["layer_id"] = others[0]["id"]
    label.update(layer_id=edit.ids[-1], association="manual")


def correct(result, corrections: list[Correction], *, skipped=None):
    """Apply a validated batch atomically. The original scene and maps are unchanged."""
    before = result._state
    if len(corrections) + len(before.history) > MAX_EDITS:
        raise ValueError(f"Limit reconstruction history to {MAX_EDITS} corrections.")
    edits = [
        Correction.model_validate(c.model_dump() if isinstance(c, Correction) else c)
        for c in corrections
    ]
    state = replace(
        before,
        parts=deepcopy(before.parts),
        index=before.index.copy(),
        atoms=before.atoms.copy(),
        under=before.under.copy(),
        rgb=before.rgb.copy(),
        raw=before.raw.copy(),
        labels=deepcopy(before.labels),
        history=deepcopy(before.history),
    )
    for edit in edits:
        ids = {part_id(k): k for k in state.parts}
        captions = {word["layer_id"] for word in state.labels}
        if (
            edit.op not in ("text", "attach", "detach")
            and set(edit.ids) - set(ids) - captions
        ):
            raise ValueError("Unknown layer ID. Use the current inventory.")
        if edit.op in ("split", "color") and set(edit.ids) - set(ids):
            raise ValueError("Select a graphical layer.")
        if edit.op == "retrace":
            key = ids.get(edit.ids[0])
            if not key:
                raise ValueError("Select a simplified graphical object to retrace.")
            part = state.parts[key]
            if not part.art:
                assemble(state)
            if not reduction(part.art):
                raise ValueError("Only simplified regions need retracing.")
            part.art = ()
            part.refine = True
            # Resolve this step before later corrections so batch replay is identical.
            assemble(state)
        elif edit.op == "gather":
            from .gather import gather

            try:
                gather(state, edit)
            except ValueError as exc:
                if skipped is None:
                    raise
                skipped.append({"name": edit.name, "reason": str(exc)})
                continue
        elif edit.op == "split":
            _split(state, edit, ids)
        elif edit.op == "merge":
            _merge(state, edit, ids)
        elif edit.op == "color":
            _color(state, edit, ids)
        elif edit.op == "text":
            _text(state, edit)
        elif edit.op in ("attach", "detach"):
            _associate(state, edit, ids)
        else:
            for n, k in enumerate(edit.ids, 1):
                name = (edit.name or "") + (f" {n:02d}" if len(edit.ids) > 1 else "")
                if k in ids:
                    state.parts[ids[k]].name = name
                    state.parts[ids[k]].basis = "manual"
                else:
                    for word in state.labels:
                        if word["layer_id"] == k:
                            word["name"] = name
        state.history.append(edit.model_dump(mode="json", exclude_defaults=True))
    return assemble(state)
