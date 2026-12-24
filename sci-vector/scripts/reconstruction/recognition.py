"""Keep OCR erasure inside whole strokes and retry a few isolated text candidates."""

from __future__ import annotations

import re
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
_ARROWS = "←→↑↓↔⇄⇌⇒⇐"


def _overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def _divider(ids, stats, keep, dropped, a, c, d, e):
    """Locate a crossing wire or a horizontal connector with an end bar or flare."""
    height = e - c
    if height < 6 or d - a < 2 * height:
        return None
    foreign = dropped[c:e, a:d].any(axis=0)
    if foreign.any():
        u, v = np.flatnonzero(foreign)[[0, -1]] + a
        if a + height / 2 < u <= v < d - height / 2 and v - u < height:
            return u, v + 1
    for key in np.flatnonzero(keep):
        x, y, w, h, area = map(int, stats[key])
        if not (3 <= h < 0.6 * height and w >= max(7, 1.3 * h, 0.5 * height)):
            continue
        if area > 0.46 * h * w:
            continue
        stroke = ids[y : y + h, x : x + w] == key
        ends = max(1, w // 4)
        span = stroke.sum(0)
        if (
            stroke.sum(1).max() >= 0.8 * w
            and max(span[:ends].max(), span[-ends:].max()) >= 0.75 * h
            and min(span[:ends].max(), span[-ends:].max()) <= 0.50 * h
            and np.median(span[ends:-ends]) <= 0.5 * h
        ):
            return x, x + w
    return None


def _isolate(image, box, separators=None):
    """Follow ink beyond a detector box, excluding lines that continue outside it."""
    x, y, r, b = box
    pad = min(32, max(5, (b - y) // 3))
    ox, oy = max(x - pad, 0), max(y - pad, 0)
    tile = image[oy : b + pad, ox : r + pad].astype(np.int16)
    core = tile[y - oy : b - oy, x - ox : r - ox]
    edge = np.concatenate((core[0], core[-1], core[:, 0], core[:, -1]))
    background = np.median(edge, axis=0).astype(np.int16)
    contrast = np.max(abs(tile - background), axis=2)
    if background[3] < 16:
        contrast = tile[:, :, 3].copy()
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
        & ((area >= 2) | ((b - y <= 32) & (counts == 1)))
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
    divider = _divider(ids, stats, keep, dropped, a, c, d, e)
    if divider is not None:
        if separators is not None:
            separators.append(tuple(int(i + ox) for i in divider))
        return None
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


def _error(contrast, char):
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
            return 1.0
    ink = cv2.resize(mask.astype(np.float32), (24, 32), interpolation=cv2.INTER_AREA)
    return min(
        (
            abs(ink - template).mean() + 0.18 * abs(np.log(ratio * h / w))
            for template, ratio in _templates(char)
        ),
        default=1.0,
    )


def _matches(contrast, char, tolerance):
    return _error(contrast, char) <= tolerance


def _glyphs(contrast):
    """Use empty columns only. Never guess a cut between touching glyphs."""
    ink = contrast > contrast.max() * 0.38
    runs = np.flatnonzero(np.diff(np.r_[False, ink.any(0), False]))
    if len(runs) > 48:
        return []
    tiles = []
    for start, end in runs.reshape(-1, 2):
        y = np.flatnonzero(ink[:, start:end].any(1))
        tiles.append(contrast[y[0] : y[-1] + 1, start:end])
    return tiles


def _symbols(entry, contrast):
    """Verify a possible mixed-script OCR confusion against the isolated glyph."""
    text = entry["text"]
    compact = "".join(text.split())
    if len(compact) > 24 or contrast.shape[0] > 128:
        return
    alternatives = {"入": "λ", "△": "Δ", "k": "κ", "a": "α", "y": "γ", "u": "μ"}
    if not any(c in alternatives for c in compact):
        return
    if not any(c in "入△" for c in compact) and not (
        len(compact) <= 8 and any(c.isupper() or "α" <= c <= "ω" for c in compact)
    ):
        return
    glyphs = _glyphs(contrast)
    if len(glyphs) != len(compact):
        return
    chars = list(text)
    for i, glyph in zip((i for i, c in enumerate(text) if not c.isspace()), glyphs):
        raw = chars[i]
        if raw not in alternatives or glyph.shape[0] < 8:
            continue
        # CJK and geometric symbols are outside the Latin typeface. Require
        # additional Latin or mathematical context before considering a change.
        if raw in "入△" and not any(c.isascii() and c.isalnum() for c in compact):
            continue
        replacement = alternatives[raw]
        error = _error(glyph, replacement)
        if raw == "k" and glyph.shape[0] > 0.84 * contrast.shape[0]:
            continue
        margin = 0.04 if any("α" <= c <= "ω" for c in compact) else 0.08
        if error <= (0.21 if raw in "ak" else 0.17) and (
            raw in "入△" or error + margin < _error(glyph, raw)
        ):
            chars[i] = replacement
    if "".join(chars) != text:
        entry.setdefault("raw_text", text)
        entry["text"] = "".join(chars)


def _implausible(text, contrast):
    """Reject a lone piece of geometry or a visibly omitted placeholder glyph."""
    compact = "".join(text.split())
    if len(compact) < 2:
        return False
    h, w = contrast.shape
    if w > 2 * len(compact) * h or h > 2 * w:
        return True
    if len(compact) > 24 or not compact.isascii():
        return False
    glyphs = _glyphs(contrast)
    if len(glyphs) <= len(compact):
        return False
    for tile in glyphs:
        if min(tile.shape) < 5:
            continue
        ink = tile > tile.max() * 0.4
        if (
            ink[[0, -1]].mean() > 0.92
            and ink[:, [0, -1]].mean() > 0.92
            and not ink[2:-2, 2:-2].any()
        ):
            return True
    return False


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
    """Find isolated glyphs, short regular rows and lines with a visible word gap."""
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
            3 <= len(line) <= 40
            and 1.25 <= w / h <= 16
            and (
                any(q[0] - p[2] >= 0.28 * h for p, q in pairwise(line))
                or (
                    7 <= h <= 18
                    and len(line) <= 12
                    and all(end - top >= 0.5 * h for _, top, _, end in line)
                    and 0.13 <= dark[y:b, x:r].mean() <= 0.62
                )
            )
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


def _characters(contrast, count=2, level=0.24):
    """Separate disconnected glyphs even when their bounding boxes overlap."""
    n, ids, stats, _ = cv2.connectedComponentsWithStats(
        (contrast >= contrast.max() * level).astype(np.uint8)
    )
    if n != count + 1:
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
    crops = [_crop(contrast) for _, contrast, _ in recheck]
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
    for (entry, contrast, retry), (text, score) in zip(recheck, results):
        raw = entry["text"].strip()
        compact = "".join(text.split())
        if score < 0.95 or not compact or len(text) > 180:
            continue
        if retry:
            # A weak or tilted detector box is never itself evidence of a label.
            # Require the isolated crop to agree or match every glyph individually.
            same = compact == "".join(raw.split())
            trimmed = (
                raw.startswith("-")
                and compact == "".join(raw[1:].split())
                and len(_glyphs(contrast)) == len(compact)
            )
            if not same and not trimmed:
                glyphs = _glyphs(contrast)
                if not (
                    score >= 0.98
                    and 2 <= len(compact) == len(glyphs) <= 12
                    and all(c.isalnum() or c in "+-" for c in compact)
                    and all(_matches(g, c, 0.2) for g, c in zip(glyphs, compact))
                ):
                    continue
            yield (
                dict(entry, text=text, raw_text=raw, confidence=round(float(score), 4)),
                contrast,
            )
        elif compact == "".join(raw[:-1].split()) and (
            unicodedata.category(raw[-1]).startswith("P")
            or (score >= 0.98 and len(_glyphs(contrast)) == len(compact))
        ):
            entry.update(raw_text=raw, text=text)

    start = len(recheck)
    for box, count, parts in candidates:
        predictions = results[start : start + len(parts)]
        start += len(parts)
        text = "".join(t for t, _ in predictions)
        score = min(s for _, s in predictions)
        value = "".join(text.split())
        if not (
            score >= 0.95
            and value.isalnum()
            and all(c.isascii() or "Α" <= c <= "ω" for c in value)
        ):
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
        else:
            if not (0.7 * count <= len(value) <= 1.4 * count and len(set(value)) >= 3):
                continue
            if " " not in text:
                glyphs = _glyphs(parts[0])
                if len(glyphs) != len(value) and len(value) <= 12:
                    glyphs = _characters(parts[0], len(value), level=0.38)
                if (
                    score < 0.975
                    or len(glyphs) != len(value)
                    or not all(_matches(g, c, 0.25) for g, c in zip(glyphs, value))
                ):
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


def _halves(image, entry, divider):
    """Keep both sides of a crossed reading only with two independent safe boxes."""
    x, y, r, b = entry["box"]
    u, v = divider
    raw = entry["text"]
    spans = re.split(r"[←→↔⇌⇒⇐=—–-]+|\s+", raw.strip(_ARROWS + " "))
    spans = [s for s in spans if s]
    if len(spans) != 2 or min(u - x, r - v) < (b - y) / 2:
        return []
    result = []
    for word, seed in zip(spans, ([x, y, u, b], [v, y, r, b])):
        if sum(c.isalnum() for c in word) < 2:
            return []
        found = _isolate(image, seed)
        if found is None:
            return []
        box, contrast = found
        h, w = contrast.shape
        if box[0] < v and box[2] > u or not 0.28 <= w / (h * len(word)) <= 1.25:
            return []
        result.append((dict(entry, text=word, raw_text=raw, box=box), contrast))
    return result


def _safe_crop(contrast):
    h, w = contrast.shape
    return w <= 16 * h and h <= 180


def refine(original, detected, rejected):
    """Return disjoint label boxes, retaining uncertain ink for geometry review."""
    total = len(detected) + len(rejected)
    if total > 2 * MAX_LABELS:
        return detected, rejected
    candidates, occupied, recheck = [], [], []
    rejected = list(rejected)

    def consider(entry, contrast):
        _symbols(entry, contrast)
        text = entry["text"].strip()
        if (
            len(text) == 1
            and (text.isascii() or "Α" <= text <= "ω")
            and not _matches(contrast, text, 0.18 if text in "23456789" else 0.16)
        ):
            rejected.append(
                dict(entry, reason="Ink does not match the recognized character.")
            )
            return
        if any(c in _ARROWS or c in "□�" for c in text) or not any(
            c.isalnum() for c in text
        ):
            rejected.append(dict(entry, reason="Possible connector or missing glyph."))
            return
        if _implausible(text, contrast):
            rejected.append(dict(entry, reason="Ink does not fit the proposed label."))
            return
        candidates.append(entry)
        occupied.append(entry["box"])

    # Detector quadrilaterals can overlap even when the actual glyphs do not.
    # Preserve the order and IDs of primary labels before adding recovered ones.
    extras = [
        w for w in rejected if w.get("reason") == "overlap" and w["confidence"] >= 0.90
    ]
    for index, entry in enumerate([*detected, *extras]):
        extra = index >= len(detected)
        if extra and (
            len(candidates) >= MAX_LABELS
            or len(candidates) + len(rejected) >= 2 * MAX_LABELS
        ):
            break
        x, y, r, b = entry["box"]
        if (
            (r - x) * (b - y) > 640_000
            or not 1 <= len(entry["text"].strip()) <= 180
            or r <= x
            or b <= y
        ):
            if not extra:
                rejected.append(dict(entry, reason="Label too large."))
            continue
        item = entry.copy()
        item.pop("reason", None)
        separators = []
        isolated = _isolate(original, entry["box"], separators)
        if isolated is None:
            remaining = max(0, len(detected) - index - 1)
            reserved = len(candidates) + remaining + 2
            if (
                separators
                and reserved <= MAX_LABELS
                and reserved + len(rejected) <= 2 * MAX_LABELS
            ):
                halves = _halves(original, item, separators[0])
                if halves and not any(
                    _overlap(piece["box"], q) for piece, _ in halves for q in occupied
                ):
                    for piece, contrast in halves:
                        consider(piece, contrast)
                    continue
            if not extra:
                rejected.append(
                    dict(
                        entry, reason="Cannot separate lettering from surrounding ink."
                    )
                )
            continue
        box, contrast = isolated
        if any(_overlap(box, q) for q in occupied):
            if not extra:
                rejected.append(dict(entry, reason="overlap"))
            continue
        item["box"] = box
        text = entry["text"].strip()
        if (text[0] in _ARROWS and box[0] - x >= contrast.shape[0] / 2) or (
            text[-1] in _ARROWS and r - box[2] >= contrast.shape[0] / 2
        ):
            item.update(text=text.strip(_ARROWS + " "), raw_text=text)
            text = item["text"]
            if not text:
                continue
        if (
            len(recheck) < _MAX_RETRIES
            and len(text) >= 4
            and (
                (unicodedata.category(text[-1]).startswith("P") and r > box[2] + 2)
                or (
                    r - box[2] >= max(5, 0.4 * contrast.shape[0])
                    and entry["confidence"] < 0.99
                    and text[-1].isalpha()
                )
            )
            and _safe_crop(contrast)
        ):
            recheck.append((item, contrast, False))
        consider(item, contrast)

    for entry in rejected:
        if len(recheck) >= _MAX_RETRIES:
            break
        if entry.get("reason") not in (
            "weak recognition",
            "vertical, clipped or rotated",
        ):
            continue
        x, y, r, b = entry["box"]
        if (
            entry["confidence"] < 0.75
            or not 2 <= len(entry["text"].strip()) <= 40
            or r - x < b - y
            or not 0 < b - y <= 180
            or any(_overlap(entry["box"], q) for q in occupied)
        ):
            continue
        found = _isolate(original, entry["box"])
        if found is None or not _safe_crop(found[1]):
            continue
        box, contrast = found
        item = dict(entry, box=box)
        item.pop("reason", None)
        recheck.append((item, contrast, True))

    limit = min(
        _MAX_RETRIES,
        MAX_LABELS - len(candidates),
        2 * MAX_LABELS - len(candidates) - len(rejected),
    )
    if limit > 0:
        for entry, contrast in _missed(original, occupied, limit, recheck):
            if limit <= 0:
                break
            if not any(_overlap(entry["box"], q) for q in occupied):
                consider(entry, contrast)
                limit -= 1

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
