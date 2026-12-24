"""Compare local font silhouettes and visible word gaps without guessing letters."""

from __future__ import annotations

import cv2
import numpy as np
from harness.scene import measure, typeface


def _spaced(text, ink, font):
    """Propose spaces where an unusually wide column gap aligns with a letter break."""
    compact = text.replace(" ", "")
    if len(compact) < 5:
        return text
    blank = ~ink.any(axis=0)
    boundaries = np.flatnonzero(np.diff(np.r_[False, blank, False]))
    spans = boundaries.reshape(-1, 2)
    gaps = spans[(spans[:, 1] - spans[:, 0]) >= max(3, 0.28 * ink.shape[0])]
    if not len(gaps):
        return text
    # Express the observed boundaries in the compact line's coordinates.
    available = ink.shape[1] - sum(end - start for start, end in gaps)
    if available <= 0:
        return text
    advances = np.cumsum([font.getlength(c) for c in compact])
    if advances[-1] <= 0:
        return text
    advances *= available / advances[-1]
    breaks = set()
    skipped = 0
    for start, end in gaps:
        k = int(np.abs(advances - (start - skipped)).argmin()) + 1
        if k < len(compact) and compact[k].isalnum() and compact[k - 1] not in "-+/(":
            breaks.add(k)
        skipped += end - start
    pieces = []
    seen = 0
    for c in text:
        if c != " ":
            if seen in breaks and pieces and pieces[-1] != " ":
                pieces.append(" ")
            seen += 1
        pieces.append(c)
    return "".join(pieces)


def fit_latin(tile, word, *, auto):
    """Select a supported face and weight against the measured ink, keeping raw OCR."""
    text = word["text"]
    if (
        not all(ord(c) < 128 or "Α" <= c <= "ω" or c in "−µ±°" for c in text)
        or len(text) < 3
    ):
        return
    raw = tile.astype(np.int16)
    edge = np.concatenate((raw[0], raw[-1], raw[:, 0], raw[:, -1]))
    delta = np.max(abs(raw - np.median(edge, axis=0)), axis=2)
    mask = (delta >= max(16, 0.25 * np.percentile(delta, 98))) & (raw[:, :, 3] >= 100)
    y, x = np.nonzero(mask)
    if not len(x):
        return
    ink = mask[y.min() : y.max() + 1, x.min() : x.max() + 1]
    h, w = ink.shape
    choices = []
    for family in ("sans", "serif"):
        for bold in (False, True):
            try:
                face = typeface(family, bold)[2].font_variant(size=64)
            except (ValueError, OSError):
                continue
            candidates = [text]
            if auto:
                revised = _spaced(text, ink, face)
                if revised != text and len(revised) <= 180:
                    candidates.append(revised)
            for spelling in candidates:
                glyph, offset = face.getmask2(spelling, mode="L", anchor="ls")
                bounds = glyph.getbbox()
                if bounds is None:
                    continue
                l, t, r, b = bounds
                glyphs = np.asarray(glyph, dtype=np.uint8).reshape(glyph.size[::-1])[
                    t:b, l:r
                ]
                fit = cv2.resize(glyphs, (w, h), interpolation=cv2.INTER_AREA)
                error = float(np.mean(abs(ink - fit / 255)))
                # With weak evidence retain both the original spaces and a sans face.
                penalty = 0.025 if len(spelling.split()[0]) == 1 else 0.01
                error += penalty * (spelling != text) + 0.012 * (family != "sans")
                choices.append((error, family, bold, spelling, offset, bounds))
    if not choices:
        return
    _, family, bold, spelling, (dx, dy), (l, t, r, b) = min(choices)
    size = 64 * min(w / (r - l), h * 1.09 / (b - t))
    if size <= 0 or size > tile.shape[0] * 2:
        return
    if spelling != text:
        word.setdefault("raw_text", text)
    word.update(
        text=spelling,
        family=family,
        bold=bold,
        size=size,
        x=float(x.min() + w / 2 - (r + l + 2 * dx) * size / 128),
        y=float(y.min() + h / 2 - (b + t + 2 * dy) * size / 128),
    )


def paragraphs(words):
    """Share a single fit among consecutive, aligned lines of the same printed text."""
    blocks = []
    for word in sorted(words, key=lambda w: w["box"][1]):
        if len(word["text"]) < 4 or not word["text"].isascii():
            continue
        x, y, r, b = word["box"]
        for block in reversed(blocks):
            prev = block[-1]
            u, v, right, bottom = prev["box"]
            height = max(bottom - v, b - y)
            if (
                0 <= y - bottom < height * 0.52
                and min(bottom - v, b - y) > 0.65 * height
                and min(abs(x - u), abs(x + r - u - right) / 2) < 0.3 * height
                and 0.72 < word["size"] / prev["size"] < 1.38
                and word["fill"] == prev["fill"]
            ):
                block.append(word)
                break
        else:
            blocks.append([word])
    for block in blocks:
        if len(block) < 2 or not any(" " in w["text"] for w in block):
            continue
        styles = [(w.get("family", "sans"), w["bold"]) for w in block]
        family, bold = max(dict.fromkeys(styles), key=styles.count)
        limits = [
            (w["box"][2] - w["box"][0]) / measure(w["text"], 1, family, bold)
            for w in block
        ]
        size = min(*limits, float(np.median([w["size"] for w in block])))
        for w in block:
            w.update(size=size, family=family, bold=bold, x=w["box"][0])
