"""Bounded review cues in oriented source pixels. These do not change ownership."""

from __future__ import annotations

import re

import numpy as np

from .model import State

_UNITS = re.compile(
    r"\d(?:[.,]\d+)?\s*(?:[kMGmunpµμ]?(?:mol|Hz|[VWLlmAgNs]|Pa)|°[CF]|℃|%|"
    r"秒|小时|毫米|微米|纳米|千克|米)(?:[/·][\wµμ]+)?(?![A-Za-z])"
)


def check_text(text: str) -> list[str]:
    tests = (
        ("Check value, unit, case and scale", _UNITS.search(text)),
        ("Check Greek letters", re.search(r"[\u0370-\u03ffµ]", text)),
        (
            "Check subscripts and superscripts",
            re.search(r"[⁰-₟²³¹^_]|[A-Za-z]\d", text),
        ),
        (
            "Check mixed Chinese and Latin lettering",
            re.search(r"[\u3400-\u9fff]", text) and re.search(r"[A-Za-z]", text),
        ),
        ("Check terminal and direction", re.search(r"[⊣⊢→←⇒↔]", text)),
    )
    return [message for message, present in tests if present]


def bar_candidate(mask: np.ndarray, x: int, y: int, state: State) -> dict | None:
    """Only axis-aligned, straight T strokes. The author must identify the symbol."""
    tall = mask.shape[0] > mask.shape[1]
    array = mask.T if tall else mask
    h, w = array.shape
    if h < 8 or w < 2 * h or w < 28 or array.mean() > 0.62:
        return None
    profile = array.sum(axis=0)
    peaks = np.flatnonzero(profile >= h * 0.88)
    if not len(peaks) or peaks[-1] - peaks[0] > 0.12 * w:
        return None
    tip = int(peaks.mean())
    if min(tip, w - 1 - tip) > 0.09 * w:
        return None
    stem = array[:, w // 5 : -w // 5]
    rows = np.flatnonzero(stem.mean(axis=1) > 0.92)
    if not 1 <= len(rows) < 0.42 * h or abs(rows.mean() - (h - 1) / 2) > h * 0.1:
        return None

    def coords(col):
        u, v = (rows.mean(), col) if tall else (col, rows.mean())
        sx, sy = state.scale
        return [round(float((x + u) * sx), 2), round(float((y + v) * sy), 2)]

    return {
        "tail": coords(0 if tip > w / 2 else w - 1),
        "tip": coords(tip),
        "kind": "possible inhibition bar",
    }
