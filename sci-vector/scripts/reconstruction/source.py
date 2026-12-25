"""Bounded local input, optional offline OCR and geometric label associations."""

from __future__ import annotations

import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import cv2
import labels
import numpy as np
from harness.scene import font_for
from PIL import Image, ImageOps, UnidentifiedImageError
from scipy.ndimage import find_objects

from .geometry import arrow, continues, dot_leader, endpoints, straight_line
from .grouping import group_paint, lift_pointers
from .leaders import lift_leaders
from .lettering import fit_latin, paragraphs
from .model import (
    MAX_BYTES,
    MAX_LABELS,
    MAX_PIXELS,
    MAX_SIDE,
    Part,
    State,
    clean_line,
    part_id,
)
from .partition import check_surface, partition


def _load(path, detail):
    path = Path(path)
    if str(path).startswith(("\\\\", "//")) or not path.is_file():
        raise ValueError("Choose a local PNG or JPEG file.")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("Choose a single diagram under 32 MiB.")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Image exceeds 32 MiB.")
    try:
        with Image.open(BytesIO(data), formats=("PNG", "JPEG")) as image:
            if image.width * image.height > MAX_PIXELS or max(image.size) > MAX_SIDE:
                raise ValueError("Image exceeds 18 MP or 8192 pixels on one side.")
            if min(image.size) < 8 or max(image.size) > 13.3 * min(image.size):
                raise ValueError(
                    "Tiny image or extreme aspect ratio. Choose a single panel."
                )
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Choose a single frame.")
            jpeg = image.format == "JPEG"
            view = ImageOps.exif_transpose(image)
            size = view.size
            limit = 2048 if detail else 1536
            if view.mode in ("P", "1"):
                view = view.convert("RGBA")
            view.thumbnail((limit, limit), Image.Resampling.LANCZOS)
            original = np.array(view.convert("RGBA"))
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
    ) as exc:
        raise ValueError("Invalid, damaged or oversized PNG/JPEG image.") from exc
    return original, size, jpeg, sha256(data).hexdigest()


def read_label(rgba, entry):
    """Fit in a small tile and validate the native font before replacing any ink."""
    x, y, r, b = labels.box(entry["box"], rgba.shape[1], rgba.shape[0])
    text = clean_line(entry["text"])
    if len(text) > 180 or (r - x) * (b - y) > 640_000:
        raise ValueError("Label too large.")
    tile = rgba[y:b, x:r]
    spec = dict(entry, text=text, box=[0, 0, r - x, b - y])
    cleaned, fitted, rejected = labels.recover(tile, [spec], False)
    if not fitted:
        raise ValueError(rejected[0]["reason"])
    word = fitted[0]
    fit_latin(tile, word, auto=not entry.get("manual"))
    font_for(text, "sans", word["bold"])
    word.update(box=[x, y, r, b], x=x + word["x"], y=y + word["y"])
    return cleaned, word


def lettering(original, enabled, warnings, leader_boxes=None):
    if not enabled:
        return original, [], [], "off"
    try:
        from .recognition import refine

        detected, rejected = labels.detect(original, 0.85)
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        warnings.append(
            f"Local OCR unavailable ({type(exc).__name__}). Lettering stays as outlines."
        )
        return original, [], [], "unavailable"
    if len(detected) + len(rejected) > 2 * MAX_LABELS:
        raise ValueError("Too many text candidates. Crop a single schematic panel.")
    if leader_boxes is not None:
        leader_boxes.extend(
            w["box"]
            for w in detected + rejected
            if sum(c.isalnum() for c in w["text"]) >= 2
        )
    detected, rejected = refine(original, detected, rejected)
    if len(detected) + len(rejected) > 2 * MAX_LABELS:
        raise ValueError("Too many text candidates. Crop a single schematic panel.")
    clean = original.copy()
    accepted = []
    for item in detected:
        try:
            value = "".join(item["text"].split())
            if value in ("O", "0", "o", "l", "I", "1") and not item.get(
                "verified_glyph"
            ):
                raise ValueError("Ambiguous isolated shape or letter.")
            if len(value) >= 3 and len(set(value)) == 1:
                raise ValueError(
                    "Repeated symbol or row of similar objects. Check before replacing ink."
                )
            tile, word = read_label(original, item)
            if "raw_text" in item:
                word["raw_text"] = item["raw_text"]
        except (ValueError, OSError) as exc:
            rejected.append(dict(item, reason=str(exc)))
            continue
        x, y, r, b = word["box"]
        clean[y:b, x:r] = tile
        word.update(id=f"label_{len(accepted) + 1:03d}", method="ocr")
        accepted.append(word)
        if len(accepted) > MAX_LABELS:
            raise ValueError("Too many editable labels. Crop a single panel.")
    if rejected:
        warnings.append(
            "Rejected text candidates remain geometry. Inspect the rejected list."
        )
    paragraphs(accepted)
    return clean, accepted, rejected, "rapidocr"


def _under_dot(state, dot):
    """The one shape on every side of a dot. A dot may hide most of a small target."""
    x, y, radius = dot
    pad = int(radius + 6)
    top, left = max(0, int(y) - pad), max(0, int(x) - pad)
    tile = state.index[top : int(y) + pad + 1, left : int(x) + pad + 1]
    v, u = np.ogrid[: tile.shape[0], : tile.shape[1]]
    away = np.hypot(u + left + 0.5 - x, v + top + 0.5 - y)
    ring = tile[(away > radius + 1.5) & (away <= radius + 5)]
    ring = ring[~np.isin(ring, [k for k, p in state.parts.items() if p.stroke])]
    if not ring.size:
        return 0
    counts = np.bincount(ring)
    hit = int(counts.argmax())
    return hit if hit and counts[hit] >= 0.85 * ring.size else 0


def _leaders(state, regions):
    """Follow a detached stroke from a label to a unique hit in the ownership map."""
    matches = {}
    paint = state.paint
    for key, roi in enumerate(regions, 1):
        part = state.parts.get(key)
        if part and part.stroke:
            stroke = part.stroke
            x, y, r, b = stroke.label
            words = [
                w
                for w in state.labels
                if x <= (w["box"][0] + w["box"][2]) / 2 <= r
                and y <= (w["box"][1] + w["box"][3]) / 2 <= b
            ]
            if len(words) == 1 and stroke.dots:
                if len(stroke.tips) == 1:
                    target = _under_dot(state, stroke.dots[0])
                    matches.setdefault(words[0]["id"], []).append((target, key))
            elif len(words) == 1 and len(stroke.tips) == 1:
                u, v = map(int, stroke.tips[0])
                tile = paint[max(0, v - 4) : v + 5, max(0, u - 4) : u + 5]
                counts = np.bincount(tile.ravel(), minlength=state.next_key)
                counts[0] = counts[key] = 0
                target = int(counts.argmax())
                # A small inset can lose the window vote to its background.
                # Preserve the unresolved line so a nearby shape cannot take
                # the name by alignment. refine_links checks the centre again.
                h, w = paint.shape
                centre = int(paint[v, u]) if 0 <= u < w and 0 <= v < h else 0
                if (
                    not target
                    or centre not in (0, key, target)
                    or counts[target] < max(9, 0.65 * counts.sum())
                    or state.parts[target].lifted
                ):
                    target = 0
                matches.setdefault(words[0]["id"], []).append((target, key))
            continue
        if (
            roi is None
            or part.lifted
            or part.method in ("merge", "gather", "texture", "wash", "callout")
        ):
            continue
        mask = state.index[roi] == key
        offset = np.array([roi[1].start, roi[0].start])
        segment = straight_line(mask)
        if segment:
            tail, tip, width = segment
            route = {"tail": tail, "tip": tip, "side": [width, 0]}
            a, b = endpoints(state.index, key, route, offset)
        elif callout := dot_leader(mask):
            tail, tip, radius, _ = callout
            # Take a narrow sample around the dot. A nearby patch of paint
            # must dominate this neighbourhood before it may own the text.
            x, y = np.floor(tip + offset).astype(int)
            r = round(radius + 3)
            around = state.index[max(0, y - r) : y + r + 1, max(0, x - r) : x + r + 1]
            counts = np.bincount(around.ravel())
            counts[key] = 0
            a, b = None, int(counts.argmax())
            if counts[b] < counts.sum() * 0.55:
                continue
        elif route := arrow(mask):
            tail, tip = route["tail"], route["tip"]
            a, b = endpoints(state.index, key, route, offset)
        else:
            continue
        if bool(a) == bool(b) or (a and not segment):
            continue
        if a:
            tail, tip = tip, tail
        direction = (tail - tip) / np.linalg.norm(tail - tip)
        candidates = []
        for word in state.labels:
            x, y, r, bottom = word["box"]
            # A leader may approach a label at a corner. Require its
            # continuation to enter the box, not merely pass nearby.
            reach = min(28, max(6, (bottom - y) * 0.85))
            ray = tail + offset + np.arange(0, reach + 1)[:, None] * direction
            u, v = ray.T
            if ((x - 2 <= u) & (u <= r + 2) & (y - 2 <= v) & (v <= bottom + 2)).any():
                candidates.append(word["id"])
        if len(candidates) == 1:
            # A crossing outline is not the target. Leave the text unattached.
            if segment and continues(
                state.rgb, mask, offset, tip + offset, -direction, width
            ):
                matches.setdefault(candidates[0], []).append((0, key))
            else:
                matches.setdefault(candidates[0], []).append((a or b, key))
    return matches


def _enclosing_shape(index, regions, box, outlines):
    """Choose the innermost closed outline around a central label on paper."""
    x, y, r, b = box
    cx, cy = (x + r) / 2, (y + b) / 2
    candidates = []
    for key, roi in enumerate(regions, 1):
        if roi is None:
            continue
        rows, cols = roi
        if not (cols.start <= x < r <= cols.stop and rows.start <= y < b <= rows.stop):
            continue
        w, h = cols.stop - cols.start, rows.stop - rows.start
        if (
            abs(cx - cols.start - w / 2) > 0.30 * w
            or abs(cy - rows.start - h / 2) > 0.30 * h
            or (h > 7 * (b - y) and abs(cy - rows.start - h / 2) > h * 0.10)
            or h > 15 * (b - y)
        ):
            continue
        if key not in outlines:
            contours, hierarchy = cv2.findContours(
                (index[roi] == key).astype(np.uint8),
                cv2.RETR_CCOMP,
                cv2.CHAIN_APPROX_SIMPLE,
            )
            outlines[key] = [
                contour for contour, rel in zip(contours, hierarchy[0]) if rel[3] >= 0
            ]
        point = (cx - cols.start, cy - rows.start)
        if any(
            cv2.pointPolygonTest(contour, point, False) > 0 for contour in outlines[key]
        ):
            candidates.append((w * h, key))
    return min(candidates)[1] if candidates else None


def attach_labels(state):
    """Prefer a visible enclosure or single leader over nearest-box alignment."""
    if not state.labels:
        return
    regions = find_objects(state.index)
    areas = np.bincount(state.index.ravel())
    outlines = {}
    leaders = _leaders(state, regions)
    valid_layers = {part_id(k) for k in state.parts} | {w["id"] for w in state.labels}
    for word in state.labels:
        if word.get("association") == "manual" and word["layer_id"] in valid_layers:
            continue
        x, y, r, b = word["box"]
        word.pop("leader_id", None)
        word.update(layer_id=word["id"], association="standalone")
        tile = state.index[y:b, x:r]
        key = int(np.bincount(tile.ravel()).argmax())
        if not key or (tile == key).mean() <= 0.65:
            key = _enclosing_shape(state.index, regions, word["box"], outlines)
        if key and not state.parts[key].lifted and state.parts[key].method != "wash":
            word.update(layer_id=part_id(key), association="inside")
            continue
        if leader := leaders.get(word["id"]):
            if len(leader) == 1:
                key, line = leader[0]
                if (
                    not key
                    or state.parts[key].method == "wash"
                    or state.parts[key].lifted
                ):
                    continue
                word.update(
                    layer_id=part_id(key), leader_id=part_id(line), association="leader"
                )
            continue
        choices = []
        for key, roi in enumerate(regions, 1):
            if roi is None:
                continue
            rows, cols = roi
            if state.parts[key].lifted or state.parts[key].method == "wash":
                continue
            width = cols.stop - cols.start
            height = rows.stop - rows.start
            if min(width, height) < 0.58 * (b - y):
                continue
            gap = max(rows.start - b, y - rows.stop)
            dx = abs(x + r - cols.start - cols.stop) / 2
            dy = abs(y + b - rows.start - rows.stop) / 2
            side = max(x - cols.stop, cols.start - r)
            if width * height > 6 * tile.size and areas[key] < 0.06 * width * height:
                continue
            if (
                0 <= gap <= (b - y) * 1.25
                and dx < max(width, r - x) * 0.24
                and 0.22 * (r - x) <= width <= 4.5 * (r - x)
            ):
                choices.append((gap + 0.4 * dx, key))
            elif (
                0 <= side <= (b - y) * 1.1
                and dy < 0.35 * max(b - y, height)
                and height <= 4.5 * (b - y)
                and width <= max(3 * height, 2 * (r - x))
            ):
                choices.append((side + 0.6 * dy, key))
        choices.sort()
        if choices and (
            len(choices) == 1 or choices[1][0] - choices[0][0] > (b - y) * 0.5
        ):
            word.update(layer_id=part_id(choices[0][1]), association="aligned")


def read_source(path, ocr, detail):
    original, size, jpeg, digest = _load(path, detail)
    warnings = [
        "Schematic geometry only. No measurements, biological identities or hidden contours inferred.",
        "Check occlusions, small marks, inferred groups, text, indices and arrow direction against the original.",
    ]
    if size != original.shape[1::-1]:
        warnings.append(
            "Working raster reduced. All public coordinates remain oriented source pixels."
        )
    visible_input = original[:, :, 3] >= 16
    if not visible_input.any():
        raise ValueError("No visible content.")
    # Hidden RGB noise in fully transparent PNG pixels has no visual evidence.
    original[~visible_input, :3] = 255
    if check_surface(original[:, :, :3]) and visible_input.all() and not jpeg:
        jpeg = True
        warnings.append(
            "Compression-like fringes detected. Check small or pale objects."
        )
    boxes = []
    clean, words, rejected, engine = lettering(original, ocr, warnings, boxes)
    healed, strokes, lifted = lift_leaders(clean, boxes)
    raw = np.ascontiguousarray(clean[:, :, :3])
    clean = healed
    alpha = clean[:, :, 3]
    visible = alpha >= 16
    rgb = np.ascontiguousarray(clean[:, :, :3])
    if not np.all(alpha == 255):
        warnings.append(
            "Transparent pixels omitted. Partial alpha and page edges are approximated."
        )
        if visible.mean() >= 0.95:
            rgb = 255 - (
                (255 - rgb.astype(np.uint16)) * alpha[:, :, None] // 255
            ).astype(np.uint8)
    index, parts, paper, dropped = partition(rgb, visible, jpeg, detail, warnings)
    atoms = index.copy()
    under = np.zeros_like(index)
    if strokes:
        from .model import MAX_OBJECTS

        if len(parts) + len(strokes) > MAX_OBJECTS:
            raise ValueError("Too many objects and leaders. Crop a schematic panel.")
        offset = len(parts)
        hit = lifted > 0
        under[hit] = index[hit]
        index[hit] = lifted[hit] + offset
        for n, stroke in enumerate(strokes, 1):
            parts[offset + n] = Part("leader", stroke=stroke, lifted=True)
    if not parts and not words:
        raise ValueError("No independent visible foreground on the page.")
    partition_digest = sha256(index.astype("<u2", copy=False).tobytes())
    if strokes:
        partition_digest.update(under.astype("<u2", copy=False).tobytes())
    partition_digest.update(
        json.dumps([(w["id"], w["box"], w["text"]) for w in words]).encode()
    )
    state = State(
        size,
        Path(path).name,
        digest,
        partition_digest.hexdigest(),
        original,
        raw if strokes else rgb,
        rgb,
        index,
        atoms,
        under,
        paper,
        parts,
        words,
        rejected,
        warnings,
        engine,
        detail,
        len(parts) + 1,
        dropped,
    )
    group_paint(state)
    if len(state.parts) > 32:
        lift_pointers(state)
    if not np.array_equal(index, state.index):
        partition_digest.update(state.index.astype("<u2", copy=False).tobytes())
        state.partition_sha256 = partition_digest.hexdigest()
    attach_labels(state)
    return state
