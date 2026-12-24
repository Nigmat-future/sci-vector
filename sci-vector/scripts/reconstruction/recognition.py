"""Keep OCR erasure inside whole strokes and retry a few isolated text candidates."""

from __future__ import annotations

import unicodedata
from functools import lru_cache
from itertools import pairwise

import cv2
import numpy as np
from harness.scene import typeface
from PIL import ImageFont
from scipy.ndimage import find_objects

from .model import MAX_LABELS

_MAX_RETRIES = 24


def _overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _isolate(image, box):
    """Follow ink beyond a detector box, excluding lines that continue outside it."""
    x, y, r, b = box
    pad = min(32, max(5, (b - y) // 3))
    ox, oy = max(x - pad, 0), max(y - pad, 0)
    tile = image[oy : b + pad, ox : r + pad].astype(np.int16)
    core = tile[y - oy : b - oy, x - ox : r - ox]
    edge = np.concatenate((core[0], core[-1], core[:, 0], core[:, -1]))
    background = np.median(edge, axis=0).astype(np.int16)
    contrast = np.max(abs(tile - background), axis=2)
    contrast[tile[:, :, 3] < 100] = 0
    peak = int(contrast[y - oy : b - oy, x - ox : r - ox].max())
    ink = contrast >= max(20, peak // 5)
    n, ids, stats, _ = cv2.connectedComponentsWithStats(ink.astype(np.uint8))
    if n < 2 or n > 1024:
        return None
    inside = ids[y - oy : b - oy, x - ox : r - ox]
    counts = np.bincount(inside.ravel(), minlength=n)
    left, top, w, h, area = stats.T
    # A clipped glyph may have missing tips or descenders. A wire, leader or
    # frame usually reaches the outer window or has most of its ink elsewhere.
    keep = (
        (counts >= area * 0.55)
        & (area >= 2)
        & (left > 0)
        & (top > 0)
        & (left + w < tile.shape[1])
        & (top + h < tile.shape[0])
        & ~((w > 2 * (b - y)) & (h < (b - y) / 3))
    )
    keep[0] = False
    if not keep.any():
        return None
    a, c = int(left[keep].min()), int(top[keep].min())
    d, e = int((left + w)[keep].max()), int((top + h)[keep].max())
    dropped = ink & ~keep[ids]
    if dropped[y - oy : b - oy, x - ox : r - ox].any() and d - a < 0.55 * (r - x):
        return None
    # labels.recover dilates its erasure by one pixel. Leave a clean margin
    # around the entire rectangle, including between the recognized letters.
    for margin in (2, 1):
        i, j = max(0, a - margin), max(0, c - margin)
        right, bottom = min(tile.shape[1], d + margin), min(tile.shape[0], e + margin)
        if not dropped[j:bottom, i:right].any():
            return [i + ox, j + oy, right + ox, bottom + oy], contrast[c:e, a:d]
    return None


@lru_cache(maxsize=1)
def _fonts():
    faces = []
    for family in ("sans", "serif"):
        for bold in (False, True):
            try:
                faces.append(typeface(family, bold)[2])
            except (OSError, ValueError):
                pass
    # Include the conventional italic serif face used in mathematical notation.
    for file in ("times.ttf", "timesi.ttf", "ariali.ttf", "LiberationSerif-Italic.ttf"):
        try:
            faces.append(ImageFont.truetype(file, 64))
        except OSError:
            pass
    return faces


@lru_cache(maxsize=64)
def _templates(char):
    """Cache small silhouettes for the proposed character only."""
    result = []
    for font in _fonts():
        glyph = font.getmask(char, mode="L")
        pixels = np.asarray(glyph, dtype=np.uint8).reshape(glyph.size[::-1])
        x, y, w, h = cv2.boundingRect((pixels > 110).astype(np.uint8))
        if h:
            shape = cv2.resize(
                pixels[y : y + h, x : x + w], (24, 32), interpolation=cv2.INTER_AREA
            )
            result.append((shape / 255, w / h))
    return result


def _matches(contrast, char, tolerance):
    h, w = contrast.shape
    mask = (contrast > contrast.max() * 0.4).astype(np.uint8)
    if char == "0":
        # An ellipse fills pi/4 of its bounding rectangle. Only accept zeros
        # with discernibly flatter sides, even on a page with other digits.
        outer, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if (
            len(outer) != 1
            or h < 16
            or cv2.contourArea(outer[0]) <= 0.81 * (h - 1) * (w - 1)
        ):
            return False
    ink = cv2.resize(mask.astype(np.float32), (24, 32), interpolation=cv2.INTER_AREA)
    return any(
        abs(ink - mask).mean() + 0.18 * abs(np.log(ratio * h / w)) <= tolerance
        for mask, ratio in _templates(char)
    )


def _lowered(base, following):
    """Two separate characters with the second one at the lower right."""
    x, y, r, b = base
    u, v, end, bottom = following
    h = b - y
    return (
        0.4 * h <= bottom - v <= 1.05 * h
        and 0.2 * h <= bottom - b <= 0.6 * h
        and -0.4 * h <= u - r <= 0.5 * h
        and (u <= r or v <= b - 0.08 * h)
        and u > (x + r) / 2
        and end > r
    )


def _proposals(image, occupied):
    """Find dark, disconnected glyphs and short lines with a visible word gap."""
    gray = cv2.cvtColor(image, cv2.COLOR_RGBA2GRAY)
    dark = (255 - gray.astype(np.uint16)) * image[:, :, 3] > 95 * 255
    n, ids = cv2.connectedComponents(dark.astype(np.uint8))
    if n > 5000:
        return
    pieces = []
    for rows, cols in find_objects(ids):
        x, y, r, b = cols.start, rows.start, cols.stop, rows.stop
        w, h = r - x, b - y
        if (
            6 <= h <= 100
            and w <= 3 * h
            and not any(_overlap((x, y, r, b), box) for box in occupied)
        ):
            pieces.append((x, y, r, b))
            if len(pieces) > 384:
                return

    lines = []
    for box in sorted(pieces):
        x, y, r, b = box
        for line in lines:
            _, top, right, bottom = line[-1]
            span = max(b - y, bottom - top)
            if (
                -0.15 * span <= x - right <= 0.8 * span
                and min(b, bottom) - max(y, top) >= 0.5 * span
            ) or _lowered(line[-1], box):
                line.append(box)
                break
        else:
            lines.append([box])

    for line in sorted(lines, key=len, reverse=True):
        x, y = line[0][0], min(t for _, t, _, _ in line)
        r, b = (
            max(right for _, _, right, _ in line),
            max(bottom for _, _, _, bottom in line),
        )
        h, w = b - y, r - x
        if len(line) == 1:
            if (
                h < 14
                or not 0.23 <= w / h <= 1.4
                or not 0.13 <= dark[y:b, x:r].mean() <= 0.63
            ):
                continue
        elif len(line) == 2:
            if not _lowered(*line):
                continue
        elif not (
            4 <= len(line) <= 40
            and 2.0 <= w / h <= 16
            and any(q[0] - p[2] >= 0.28 * h for p, q in pairwise(line))
            and not dark[y:b, max(0, x - 4) : x].any()
            and not dark[y:b, r : r + 4].any()
        ):
            continue
        box = [x - 2, y - 2, r + 2, b + 2]
        if x < 2 or y < 2 or r + 2 > image.shape[1] or b + 2 > image.shape[0]:
            continue
        if not any(_overlap(box, other) for other in occupied):
            yield box, len(line)


def _recognize(crops):
    """One bounded recognition-only batch, without per-crop text detection."""
    from rapidocr_onnxruntime import RapidOCR
    from rapidocr_onnxruntime.utils.infer_engine import ONNXRuntimeError

    try:
        engine = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1)
        return engine.text_rec(crops)[0]
    except ONNXRuntimeError:
        return []


def _characters(contrast):
    """Mask each character separately when a lowered glyph overlaps its neighbour's box."""
    n, ids, stats, _ = cv2.connectedComponentsWithStats(
        (contrast >= contrast.max() * 0.24).astype(np.uint8)
    )
    if n != 3:
        return []
    pieces = []
    for i, (x, y, w, h, _) in sorted(
        enumerate(stats[1:], 1), key=lambda pair: pair[1][0]
    ):
        tile = contrast[y : y + h, x : x + w].copy()
        tile[ids[y : y + h, x : x + w] != i] = 0
        pieces.append(tile)
    return pieces


def _crop(contrast):
    pad = max(2, round(contrast.shape[0] * 0.10))
    gray = 255 - (contrast * (255 / contrast.max())).astype(np.uint8)
    return cv2.cvtColor(np.pad(gray, pad, constant_values=255), cv2.COLOR_GRAY2BGR)


def _missed(image, occupied, limit, recheck):
    recheck = recheck[:_MAX_RETRIES]
    candidates = []
    crops = [_crop(contrast) for _, contrast in recheck]
    for seed, count in _proposals(image, occupied):
        if len(candidates) >= limit or len(crops) >= _MAX_RETRIES:
            break
        isolated = _isolate(image, seed)
        if isolated is None:
            continue
        box, contrast = isolated
        if any(_overlap(box, q) for q in occupied):
            continue
        parts = _characters(contrast) if count == 2 else [contrast]
        if (
            not parts
            or len(crops) + len(parts) > _MAX_RETRIES
            or any(p.shape[1] > 16 * p.shape[0] for p in parts)
        ):
            continue
        candidates.append((box, count, parts))
        crops.extend(map(_crop, parts))
    if not crops:
        return
    try:
        results = _recognize(crops)
    except (ImportError, OSError, RuntimeError, ValueError):
        return
    if len(results) != len(crops):
        return
    # A terminal punctuation mark may have come from a nearby leader line.
    # Correct it only if recognition on the isolated ink agrees on every letter.
    for (entry, _), (text, score) in zip(recheck, results):
        raw = entry["text"]
        if score >= 0.95 and text.replace(" ", "") == raw[:-1].replace(" ", ""):
            entry.update(raw_text=raw, text=text)

    start = len(recheck)
    for box, count, parts in candidates:
        predictions = results[start : start + len(parts)]
        start += len(parts)
        text = "".join(t for t, _ in predictions)
        score = min(s for _, s in predictions)
        value = "".join(text.split())
        if not (score >= 0.95 and value.isascii() and value.isalnum()):
            continue
        if count <= 2:
            if len(value) != count or any(len(t) != 1 for t, _ in predictions):
                continue
            if count == 2 and (
                not value[0].isalpha()
                or any(
                    not _matches(tile, char, 0.19) for tile, char in zip(parts, value)
                )
            ):
                continue
        elif not (0.7 * count <= len(value) <= 1.4 * count and len(set(value)) >= 3):
            continue
        yield {"text": text, "box": box, "confidence": round(float(score), 4)}, parts[0]


def _repeated(entry, candidates):
    """Apply the repeated-symbol safeguard even when OCR split a row into boxes."""
    x, y, r, b = entry["box"]
    tolerance = max(2, 0.1 * (b - y))
    row = column = 0
    for peer in candidates:
        if peer["text"] != entry["text"]:
            continue
        i, j, right, bottom = peer["box"]
        if max(abs(right - i - (r - x)), abs(bottom - j - (b - y))) <= tolerance:
            row += abs(j - y) <= tolerance
            column += abs(i - x) <= tolerance
    return max(row, column) >= 3


def refine(original, detected, rejected):
    """Return disjoint label boxes, retaining uncertain ink for geometry review."""
    total = len(detected) + len(rejected)
    if total > 2 * MAX_LABELS:
        return detected, rejected
    candidates, occupied, recheck = [], [], []
    rejected = list(rejected)

    def consider(entry, contrast):
        text = entry["text"].strip()
        if (
            len(text) == 1
            and text.isascii()
            and text.isalnum()
            and not _matches(contrast, text, 0.16)
        ):
            rejected.append(
                dict(entry, reason="Ink does not match the recognized character.")
            )
            return
        candidates.append(entry)
        occupied.append(entry["box"])

    for entry in detected:
        x, y, r, b = entry["box"]
        if (r - x) * (b - y) > 640_000 or len(entry["text"]) > 180:
            rejected.append(dict(entry, reason="Label too large."))
            continue
        isolated = _isolate(original, entry["box"])
        if isolated is None:
            rejected.append(
                dict(entry, reason="Cannot separate lettering from surrounding ink.")
            )
            continue
        box, contrast = isolated
        if any(_overlap(box, q) for q in occupied):
            rejected.append(dict(entry, reason="overlap"))
            continue
        item = {**entry, "box": box}
        text = entry["text"].strip()
        if (
            len(text) >= 4
            and unicodedata.category(text[-1]).startswith("P")
            and r > box[2] + 2
            and contrast.shape[1] <= 16 * contrast.shape[0]
        ):
            recheck.append((item, contrast))
        consider(item, contrast)

    limit = min(_MAX_RETRIES, MAX_LABELS - len(detected), 2 * MAX_LABELS - total)
    if limit > 0:
        for entry, contrast in _missed(original, occupied, limit, recheck):
            if not any(_overlap(entry["box"], q) for q in occupied):
                consider(entry, contrast)

    # A plain ring or bar is insufficient evidence for a number. Require a
    # matching silhouette and independent numeric labels at a comparable scale.
    numeric = [
        a["box"][3] - a["box"][1]
        for a in candidates
        if a["text"].isdigit()
        and a["text"] not in ("0", "1")
        and (len(a["text"]) < 3 or len(set(a["text"])) > 1)
    ]
    accepted = []
    for entry in candidates:
        char = entry["text"].strip()
        x, y, r, b = entry["box"]
        h, w = b - y, r - x
        if len(char) == 1 and _repeated(entry, candidates):
            rejected.append(
                dict(entry, reason="Repeated symbol or row of similar objects.")
            )
        elif char not in ("O", "o", "l", "I", "1", "0"):
            accepted.append(entry)
        elif (
            entry["confidence"] >= 0.90
            and any(0.65 * h <= k <= 1.6 * h for k in numeric)
            and (char == "1" or (char == "0" and w < 0.8 * h))
        ):
            accepted.append(dict(entry, verified_glyph=True))
        else:
            rejected.append(dict(entry, reason="Ambiguous isolated shape or letter."))
    # A former weak reading may now be confirmed by the cropped recognizer.
    # Keep conflicting readings visible for review.
    confirmed = {}
    for entry in accepted:
        confirmed.setdefault(entry["text"], []).append(entry["box"])
    rejected = [
        item
        for item in rejected
        if not any(_overlap(item["box"], q) for q in confirmed.get(item["text"], ()))
    ]
    return accepted, rejected
