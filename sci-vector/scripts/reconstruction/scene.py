"""Compile the ownership map into a native scene and a JSON review inventory."""

from __future__ import annotations

import numpy as np
from harness.scene import Box, Scene, measure, union
from labels import hexcolor
from scipy.ndimage import find_objects

from .geometry import describe, endpoints, occlusions
from .model import MAX_MARKS, MAX_OPS, Reconstruction, part_id
from .paint import COMPLEX, dominant, draw, draw_page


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
    if kind == "arrow candidate":
        reasons.append("check arrow direction and nearby endpoints")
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


def assemble(state):
    scene = Scene(state.size[0], state.size[1], "Reconstructed schematic")
    items, layers = {}, {}
    arrows, captions = [], []
    sx, sy = state.scale
    ops = draw_page(scene, state)
    marks = int(bool(state.paper))
    cost = 0
    for key, roi in enumerate(find_objects(state.index), 1):
        if roi is None:
            continue
        rows, cols = roi
        cost += state.index[roi].size
        if cost > 12 * state.index.size:
            raise ValueError(COMPLEX)
        mask = state.index[roi] == key
        part = state.parts[key]
        part.box = (cols.start, rows.start, cols.stop, rows.stop)
        box = state.input_box(part.box)
        kind, arrow = ("group", None) if part.method == "merge" else describe(mask)
        layer_id = part_id(key)
        name = part.name or f"{kind.capitalize()} {key:03d}"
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
            part.color = draw(layer, state, roi, mask, kind, arrow)
            part.art = tuple(layer.marks)
        if arrow:
            arrows[-1]["editable_route"] = any(
                m.name == "Route" and m.stroke for m in layer.marks
            )
        layer.frame = layer.bounds
        marks += len(layer.marks)
        ops += sum(len(mark.ops) for mark in layer.marks)
        if marks + len(state.labels) > MAX_MARKS or ops > MAX_OPS:
            raise ValueError(COMPLEX)
        reasons = _review(part.method, box, state.size, kind)
        confidence = {
            "paint": 0.73,
            "neck": 0.59,
            "split": 0.7,
            "color": 0.68,
            "merge": 1.0,
        }.get(part.method, 0.92)
        items[layer_id] = dict(
            id=layer_id,
            role=role,
            geometry=kind,
            name=name,
            method=part.method,
            ink_box=box,
            box=box.copy(),
            color=part.color,
            index_value=key,
            working_pixels=int(mask.sum()),
            confidence=min(confidence, 0.78) if reasons else confidence,
            reasons=reasons,
            labels=[],
            **refs,
        )
    for word in state.labels:
        ref = word["layer_id"]
        box = state.input_box(word["box"])
        if ref not in layers:
            name = word.get("name", word["text"][:100])
            layers[ref] = scene.layer(ref, "label", name)
            items[ref] = {
                "id": ref,
                "name": name,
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
        if word["association"] in ("aligned", "inside"):
            item["reasons"].append("check geometric label association")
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
    for key, item in items.items():
        item["reasons"] = list(dict.fromkeys(item["reasons"]))
        item["needs_review"] = bool(item["reasons"])
        item["shapes"] = len(layers[key].marks)
    warnings = state.warnings.copy()
    if not captions:
        warnings.append("No live text. Visible lettering is geometry.")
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
        "families": _families(items.values()),
        "arrows": arrows,
        "occlusions": gaps,
        "labels": captions,
        "live_text": len(captions),
        "native_shapes": marks + len(captions),
        "pictures": 0,
        "path_commands": ops,
        "dropped_working_pixels": state.dropped,
        "rejected": [dict(s, box=state.input_box(s["box"])) for s in state.rejected],
        "review": [k for k, item in items.items() if item["needs_review"]],
        "warnings": warnings,
        "corrections": state.history.copy(),
        "confidence_basis": "Geometric heuristics and OCR scores for review, not calibrated probabilities.",
        "hidden_regions": "No hidden object contours reconstructed. Page colour and text backing are estimates.",
    }
    return Reconstruction(scene, report, state)
