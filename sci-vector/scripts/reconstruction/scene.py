"""Compile the ownership map into a native scene and a JSON review inventory."""

from __future__ import annotations

import numpy as np
from harness.scene import Box, Scene, measure, union
from labels import hexcolor
from scipy.ndimage import find_objects

from .budget import INTERRUPTED, WORK, fit, reduction
from .callout_labels import aligned_names, refine_links, repeated_names
from .checks import bar_candidate
from .geometry import describe, endpoints, occlusions
from .model import MAX_MARKS, MAX_OPS, Reconstruction, part_id
from .paint import compose, dominant, draw_page

MAX_WORK_CANVASES = 48


def _review(method, box, size, kind):
    reasons = []
    if method in ("paint", "neck"):
        reasons.append(
            "touching paint"
            if method == "paint"
            else "estimated boundary between lobes"
        )
    if method in ("split", "color"):
        reasons.append("check extracted boundary")
    if method == "frame":
        reasons.append("check outline and attached strokes")
    if method in (
        "gather",
        "texture",
        "wash",
        "callout",
        "fringe",
        "enclosure",
        "shading",
    ):
        reasons.append("check grouped paint and boundaries")
    if method == "pointer":
        reasons.append("check pointer and estimated backing")
    if method == "leader":
        reasons.append("check leader and estimated backing")
    if kind == "arrow candidate":
        reasons.append("check arrow direction and nearby endpoints")
    if kind == "dot leader":
        reasons.append("check leader and surrounding paint")
    if kind == "compound contour":
        reasons.append("multiple contours or holes")
    if box[0] == 0 or box[1] == 0 or box[2] == size[0] or box[3] == size[1]:
        reasons.append("touches image edge")
    return reasons


def _families(items):
    """Non-destructive, approximate appearance sets for repeated small objects."""
    families = []
    for item in items:
        if item["role"] != "node":
            continue
        x, y, r, b = item["ink_box"]
        w, h = r - x, b - y
        rgb = tuple(bytes.fromhex(item["color"][1:]))
        for kind, u, v, tone, ids in families:
            if (
                item["geometry"] == kind
                and 0.72 <= w / u <= 1.38
                and 0.72 <= h / v <= 1.38
                and max(abs(a - c) for a, c in zip(rgb, tone)) <= 24
            ):
                ids.append(item["id"])
                break
        else:
            families.append((item["geometry"], w, h, rgb, [item["id"]]))
    return [
        {"geometry": k, "color": hexcolor(c), "ids": ids}
        for k, _, _, c, ids in families
        if len(ids) > 1
    ]


def _patterns(families, items):
    """Order regular arrangements of similar objects without changing any layer."""
    patterns = []
    for family in families:
        ids = family["ids"]
        if len(ids) < 3:
            continue
        boxes = np.array([items[key]["ink_box"] for key in ids])
        centers = (boxes[:, :2] + boxes[:, 2:]) / 2
        size = np.median(boxes[:, 2:] - boxes[:, :2], axis=0)

        def add(kind, order, family=family, ids=ids):
            patterns.append(
                dict(family, kind=kind, ids=[ids[i] for i in order], needs_review=True)
            )

        delta = centers - centers.mean(axis=0)
        radii = np.linalg.norm(delta, axis=1)
        if len(ids) >= 5 and radii.min() > 0.85 * radii.max():
            angles = np.arctan2(*delta.T[::-1])
            order = angles.argsort()
            gaps = np.diff(np.r_[angles[order], angles[order[0]] + 2 * np.pi])
            if gaps.min() > 0.70 * gaps.max():
                add("circular", order)
                continue
        # Test rows and columns separately so a grid gives selectable runs
        # in both directions. A lone sloping run uses the principal axis.
        start = len(patterns)
        for axis, kind in enumerate(("row", "column")):
            cross = 1 - axis
            order = centers[:, cross].argsort()
            shift = np.diff(centers[order, cross])
            for group in np.split(
                order, np.flatnonzero(shift > 0.36 * size[cross]) + 1
            ):
                if len(group) < 3 or np.ptp(centers[group, cross]) > 0.55 * size[cross]:
                    continue
                run = group[centers[group, axis].argsort()]
                gaps = np.diff(centers[run, axis])
                if gaps.min() > 0.70 * gaps.max():
                    add(kind, run)
        if len(patterns) == start:
            _, _, directions = np.linalg.svd(delta, full_matrices=False)
            axis, normal = directions
            if min(abs(axis)) < 0.12 or np.ptp(delta @ normal) > 0.45 * size.min():
                continue
            pos = delta @ (axis if axis[0] >= 0 else -axis)
            order = pos.argsort()
            gaps = np.diff(pos[order])
            if gaps.min() > 0.70 * gaps.max():
                add("diagonal", order)
    return patterns


def _native_word(layer, word, scale):
    sx, sy = scale
    x, _y, r, _b = word["box"]
    # recover() gives a left-aligned baseline. The shared renderer expects
    # centred text and applies its own baseline offset.
    size = word["size"] * sy
    family = word.get("family", "sans")
    width = measure(word["text"], size, family, bold=word["bold"])
    size *= min(1, (r - x) * sx / max(width, 0.001))
    center = (x + r) * sx / 2
    if word["method"] == "ocr" and width <= (r - x) * sx:
        center = word["x"] * sx + width / 2
    layer.text(
        word["text"],
        center,
        word["y"] * sy - size * 0.348,
        size,
        word["fill"][1:],
        family=family,
        bold=word["bold"],
        name=word["id"],
    )


GROUPS = ("merge", "gather", "texture", "wash")


def _order(state):
    """Shading at the back, then outer objects before the ones they contain, strokes on top."""
    size = max(state.parts, default=0) + 1
    regions = [None] * size
    for plane in (state.index, state.under):
        for key, roi in enumerate(find_objects(plane), 1):
            if roi is None:
                continue
            old = regions[key]
            regions[key] = (
                roi
                if old is None
                else tuple(
                    slice(min(a.start, b.start), max(a.stop, b.stop))
                    for a, b in zip(old, roi)
                )
            )

    def rank(key):
        part = state.parts[key]
        plane = {"wash": 0, "gather": 2}.get(part.method, 3 if part.lifted else 1)
        return plane, -part.extent, key

    return [
        (key, regions[key]) for key in sorted(state.parts, key=rank) if regions[key]
    ]


def assemble(state):
    refine_links(state)
    scene = Scene(state.size[0], state.size[1], "Reconstructed schematic")
    items, layers = {}, {}
    arrows, captions, terminals = [], [], []
    sx, sy = state.scale
    titles = {}
    for word in state.labels:
        titles.setdefault(word["layer_id"], []).append(word["text"])
    ops = draw_page(scene, state)
    marks = int(bool(state.paper))
    cost = 0
    interrupted = None
    retracing = any(part.refine for part in state.parts.values())

    def rebalance():
        nonlocal ops, marks
        if marks + len(state.labels) <= MAX_MARKS and ops <= MAX_OPS:
            return
        if retracing:
            raise ValueError(
                f"Retracing this region would exceed the drawing budget "
                f"({ops:,}/{MAX_OPS:,} path commands, {marks + len(state.labels):,}/{MAX_MARKS:,} shapes). "
                "Crop this region for a separate trace. Other layers were left unchanged."
            )
        saved, removed = fit(
            scene.layers,
            ops - MAX_OPS,
            marks + len(state.labels) - MAX_MARKS,
            min(sx, sy),
        )
        ops -= saved
        marks -= removed

    for key, roi in _order(state):
        rows, cols = roi
        cost += state.index[roi].size
        healed = state.under[roi] == key
        mask = (state.index[roi] == key) | healed
        part = state.parts[key]
        part.box = (cols.start, rows.start, cols.stop, rows.stop)
        box = state.input_box(part.box)
        skip = (interrupted or cost > MAX_WORK_CANVASES * state.index.size) and not (
            part.stroke or part.lifted or part.refine or part.art
        )
        members = np.unique(state.atoms[roi][mask])
        if part.method in GROUPS or (len(members) > 1 and not part.lifted):
            kind, arrow = "group", None
        elif part.stroke:
            kind, arrow = "leader", None
        else:
            kind, arrow = describe(mask)
        layer_id = part_id(key)
        if not arrow and kind not in {"leader", "group", "dot leader"}:
            bar = bar_candidate(mask, cols.start, rows.start, state)
            if bar:
                terminals.append({"id": layer_id, **bar})
        texts = titles.get(layer_id, [])
        if part.name:
            name, basis = part.name, part.basis
        elif len(texts) == 1:
            name, basis = texts[0][:100], "label"
        else:
            name, basis = f"{kind.capitalize()} {key:03d}", "geometry"
        role = "node"
        refs = {}
        if arrow:
            offset = np.array([cols.start, rows.start])
            a, b = endpoints(state.index, key, arrow, offset)
            refs = {
                "source": part_id(a) if a else "",
                "target": part_id(b) if b else "",
            }
            role = "edge" if a and b else "arrow"
            arrows.append(
                dict(
                    id=layer_id,
                    **refs,
                    needs_review=True,
                    tail=np.round((arrow["tail"] + offset) * [sx, sy], 2).tolist(),
                    tip=np.round((arrow["tip"] + offset) * [sx, sy], 2).tolist(),
                )
            )
        layer = scene.layer(layer_id, role, name, **refs)
        layers[layer_id] = layer
        if part.art:
            layer.marks.extend(part.art)
            if not part.color:
                part.color = hexcolor(dominant(state.rgb[roi][mask]))
        else:
            if not skip:
                try:
                    part.color = compose(
                        layer, state, part, roi, mask, members, kind, arrow
                    )
                except (MemoryError, TimeoutError):
                    if part.refine:
                        raise ValueError(
                            "The detailed trace ran out of memory or time."
                        ) from None
                    interrupted = interrupted or layer_id
                    layer.marks.clear()
                    skip = True
            if skip:
                part.color = hexcolor(dominant(state.rgb[roi][mask]))
                x, y, right, bottom = box
                layer.rect(
                    Box(x, y, right - x, bottom - y),
                    part.color[1:],
                    name=INTERRUPTED if interrupted else WORK,
                )
            if part.refine and reduction(layer.marks):
                raise ValueError("No more detail available for this region.")
            part.refine = False
        if arrow:
            arrows[-1]["editable_route"] = any(
                m.name == "Route" and m.stroke for m in layer.marks
            )
        marks += len(layer.marks)
        ops += sum(len(mark.ops) for mark in layer.marks)
        # An early pass also caps the live path storage on extreme inputs.
        if marks > MAX_MARKS * 1.25 or ops > MAX_OPS * 1.25:
            rebalance()
        reasons = _review(part.method, box, state.size, kind)
        if terminals and terminals[-1]["id"] == layer_id:
            reasons.append("possible inhibition bar, confirm the symbol and direction")
        confidence = {
            "paint": 0.73,
            "neck": 0.59,
            "frame": 0.75,
            "split": 0.7,
            "color": 0.68,
            "merge": 1.0,
        }.get(part.method, 0.92)
        items[layer_id] = dict(
            id=layer_id,
            role=role,
            geometry=kind,
            name=name,
            name_basis=basis,
            method=part.method,
            ink_box=box,
            box=box.copy(),
            color=part.color,
            index_value=key,
            working_pixels=int(mask.sum()),
            fragments=len(members),
            healed_working_pixels=int(healed.sum()),
            healed_pixels=round(int(healed.sum()) * sx * sy),
            confidence=min(confidence, 0.78) if reasons else confidence,
            reasons=reasons,
            labels=[],
            **refs,
        )
    rebalance()
    for ident, item in items.items():
        layer = layers[ident]
        state.parts[item["index_value"]].art = tuple(layer.marks)
        layer.frame = layer.bounds
    for word in state.labels:
        ref = word["layer_id"]
        box = state.input_box(word["box"])
        if ref not in layers:
            name = word.get("name", word["text"][:100])
            layers[ref] = scene.layer(ref, "label", name)
            items[ref] = {
                "id": ref,
                "name": name,
                "name_basis": "manual" if "name" in word else "label",
                "role": "label",
                "geometry": "text",
                "color": word["fill"],
                "method": word["method"],
                "box": box.copy(),
                "confidence": word["confidence"],
                "reasons": [],
                "labels": [],
            }
        layer, item = layers[ref], items[ref]
        layer_box = item["box"]
        item["box"] = [
            min(box[0], layer_box[0]),
            min(box[1], layer_box[1]),
            max(box[2], layer_box[2]),
            max(box[3], layer_box[3]),
        ]
        _native_word(layer, word, state.scale)
        layer.frame = union(
            [
                layer.bounds,
                Box(
                    item["box"][0],
                    item["box"][1],
                    item["box"][2] - item["box"][0],
                    item["box"][3] - item["box"][1],
                ),
            ]
        )
        item["labels"].append(word["id"])
        item["confidence"] = min(item["confidence"], word["confidence"])
        if word["method"] == "ocr":
            item["reasons"].append("verify OCR, symbols and indices")
        if word["association"] in ("aligned", "inside", "leader"):
            item["reasons"].append("check geometric label association")
        if word["association"] == "leader":
            items[word["leader_id"]]["reasons"].append("check label leader")
        captions.append(
            {
                "id": word["id"],
                "layer_id": ref,
                "text": word["text"],
                "method": word["method"],
                "association": word["association"],
                "confidence": word["confidence"],
                "box": box,
                "color": word["fill"],
                "needs_review": word["method"] == "ocr",
                "raw_text": word.get("raw_text", word["text"]),
                **(
                    {"leader_id": word["leader_id"]}
                    if word["association"] == "leader"
                    else {}
                ),
            }
        )
    gaps = []
    for left, right, blocker in occlusions(state.index, state.parts):
        fragments = [part_id(left), part_id(right)]
        for ref in fragments:
            items[ref]["reasons"].append("possible continuation behind another shape")
            items[ref]["confidence"] = min(0.65, items[ref]["confidence"])
        gaps.append(
            {
                "fragments": fragments,
                "between": part_id(blocker),
                "needs_review": True,
                "inferred_pixels": 0,
            }
        )
    for candidate in state.rejected:
        x, y, r, b = candidate["box"]
        for k in np.unique(state.index[max(0, y) : max(0, b), max(0, x) : max(0, r)]):
            if k:
                item = items[part_id(int(k))]
                item["reasons"].append("rejected OCR or ambiguous repeated shapes")
                item["confidence"] = min(0.72, item["confidence"])
    repeated_names(state, items, layers)
    aligned_names(state, items, layers)
    simplified = []
    for layer in scene.layers:
        if change := reduction(layer.marks):
            method, reason = change
            simplified.append(
                {
                    "id": layer.id,
                    "name": layer.label,
                    "method": method,
                    "reason": reason,
                }
            )
            layer.label += " (simplified)"
            if layer.id in items:
                item = items[layer.id]
                item["reasons"].append(reason)
                item["confidence"] = min(0.5, item["confidence"])
    for key, item in items.items():
        item["reasons"] = list(dict.fromkeys(item["reasons"]))
        item["needs_review"] = bool(item["reasons"])
        item["shapes"] = len(layers[key].marks)
    warnings = state.warnings.copy()
    if interrupted:
        warnings.append(
            f"Tracing stopped at {interrupted} due to memory or time. Remaining regions use flat fills."
        )
    if simplified:
        warnings.append(
            f"Review {len(simplified)} simplified layer(s) against the source before use."
        )
    healed = int(np.count_nonzero(state.under))
    if healed:
        warnings.append(
            "Paint under lifted strokes is estimated from nearby colours. Check the source."
        )
    if not captions:
        warnings.append("No live text. Visible lettering is geometry.")
    families = _families(items.values())
    report = {
        "source": state.source,
        "source_sha256": state.sha256,
        "initial_partition_sha256": state.partition_sha256,
        "canvas": list(state.size),
        "working_canvas": list(state.index.shape[::-1]),
        "detail": state.detail,
        "ocr": state.ocr,
        "coordinates": "EXIF-oriented input pixels, xyxy, right and bottom excluded",
        "objects": list(items.values()),
        "simplified": simplified,
        "families": families,
        "patterns": _patterns(families, items),
        "arrows": arrows,
        "terminals": terminals,
        "leaders": [
            {
                "id": part_id(k),
                "start": np.round(
                    np.array(p.stroke.paths[0][0]) * [sx, sy], 2
                ).tolist(),
                "tips": np.round(np.array(p.stroke.tips) * [sx, sy], 2).tolist(),
                "label_box": state.input_box(p.stroke.label),
            }
            for k, p in state.parts.items()
            if p.stroke
        ],
        "occlusions": gaps,
        "labels": captions,
        "live_text": len(captions),
        "native_shapes": marks + len(captions),
        "pictures": 0,
        "path_commands": ops,
        "dropped_working_pixels": state.dropped,
        "healed_working_pixels": healed,
        "healed_pixels": round(healed * sx * sy),
        "rejected": [dict(s, box=state.input_box(s["box"])) for s in state.rejected],
        "review": [k for k, item in items.items() if item["needs_review"]],
        "warnings": warnings,
        "corrections": state.history.copy(),
        "confidence_basis": "Geometric heuristics and OCR scores for review, not calibrated probabilities.",
        "hidden_regions": "No hidden object contours reconstructed. Page colour, text backing and paint beneath lifted strokes are estimates.",
    }
    return Reconstruction(scene, report, state)
