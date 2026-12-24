"""Translate measured masks into bounded native curves and paint layers."""

from __future__ import annotations

from math import sqrt

import cv2
import numpy as np
from harness.scene import Box, line_ops, read_path
from labels import hexcolor
from relief import polygons, tones
from vector import trace

from .geometry import arrow as fit_arrow
from .geometry import simple
from .model import MAX_OPS

COMPLEX = "Contour budget exceeded. Crop one schematic panel or disable detail."


def dominant(samples):
    """Prefer the most represented paint bin over the mean of unrelated colours."""
    data = samples[:: max(1, len(samples) // 12000)].astype(np.int32)
    codes = (data[:, 0] >> 3) * 1024 + (data[:, 1] >> 3) * 32 + (data[:, 2] >> 3)
    mode = int(np.bincount(codes).argmax())
    return np.median(data[codes == mode], axis=0).astype(np.int16)


def _antialiased_arrow(mask, samples, color, paper):
    """One pigment on flat paper projects to one line in RGB space."""
    background = np.array(list(bytes.fromhex(paper)), np.float32)
    direction = background - color
    if direction @ direction < 32**2:
        return None
    delta = samples.astype(np.float32) - color
    coverage = 1 - delta @ direction / (direction @ direction)
    residual = np.max(abs(delta - (1 - coverage[:, None]) * direction), axis=1)
    if (coverage > 0.84).mean() < 0.5 or (residual > 14).mean() > 0.02:
        return None
    half_ink = mask.copy()
    half_ink[mask] = coverage > 0.5
    return fit_arrow(half_ink)


def _bezier(mask, detail):
    # VTracer on a single solid silhouette. Limit the tile and avoid silently
    # closing holes, discarding islands or introducing outlying controls.
    h, w = mask.shape
    if min(w, h) < 12 or not 240 <= mask.size <= 320_000:
        return None
    contours, _ = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )
    if len(contours) != 1 or not 14 <= len(contours[0]) <= 1500:
        return None
    rgba = np.zeros((h + 4, w + 4, 4), np.uint8)
    rgba[2:-2, 2:-2, 3] = mask.astype(np.uint8) * 255
    paths, _ = trace(rgba, "detail" if detail else "balanced", [], False)
    if len(paths) != 1 or paths[0]["d"].count("M") != 1:
        return None
    ops = read_path(paths[0]["d"])
    if any(not (2 <= x <= w + 2 and 2 <= y <= h + 2) for op in ops for x, y in op[1:]):
        return None
    return [(op[0], *((x - 2, y - 2) for x, y in op[1:])) for op in ops]


def _draw_mask(layer, mask, offset, scale, fill, alpha, detail, base, smooth=False):
    x, y = offset
    sx, sy = scale
    h, w = mask.shape

    def point(u, v):
        return ((x + float(u)) * sx, (y + float(v)) * sy)

    name = "Outline" if base else "Paint " + fill
    kind = simple(mask)
    if kind in ("rectangle", "line"):
        layer.rect(Box(*point(0, 0), w * sx, h * sy), fill, alpha, name)
        return
    if kind in ("ellipse", "circle"):
        layer.oval(
            *point(w / 2, h / 2), w * sx / 2, h * sy / 2, fill, opacity=alpha, name=name
        )
        return
    if smooth:
        fitted = _bezier(mask, detail)
        if fitted:
            layer.path(
                name,
                [(op[0], *(point(*p) for p in op[1:])) for op in fitted],
                fill,
                opacity=alpha,
            )
            return
    if (
        np.count_nonzero(mask[1:] != mask[:-1])
        + np.count_nonzero(mask[:, 1:] != mask[:, :-1])
        > MAX_OPS * 2
    ):
        raise ValueError(COMPLEX)
    ops = []
    for island in polygons(mask.astype(np.uint8), detail, base):
        for contour in island:
            if len(ops) + len(contour) > 12000:
                raise ValueError(COMPLEX)
            ops.extend(
                line_ops(
                    [point(a / 2, b / 2) for a, b in contour.tolist()], closed=True
                )
            )
    if ops:
        layer.path(name, ops, fill, opacity=alpha)
    elif base:
        raise ValueError(
            "Empty contour after simplification. Check the selected region."
        )


def draw_page(scene, state):
    if not state.paper:
        return 0
    layer = scene.layer("ground", "background", "Page colour")
    visible = state.original[:, :, 3] >= 16
    if visible.all():
        layer.rect(layer.frame, state.paper)
    else:
        _draw_mask(
            layer, visible, (0, 0), state.scale, state.paper, 1, state.detail, True
        )
    return sum(len(m.ops) for m in layer.marks)


def draw(layer, state, roi, mask, kind, arrow):
    rows, cols = roi
    offset = (cols.start, rows.start)
    sx, sy = state.scale
    rgb = state.rgb[roi]
    samples = rgb[mask]
    color = dominant(samples)
    paint = hexcolor(color)[1:]
    alpha = 1.0
    if state.paper is None:
        alpha = round(float(np.median(state.original[roi][:, :, 3][mask])) / 255, 4)
    # Ignore paper-colour antialiasing only when eroded interiors are uniform.
    variation = np.max(abs(samples.astype(np.int16) - color), axis=1)
    solid = (variation > 20).sum() <= max(2, len(samples) * 0.009)
    if not solid:
        core = (
            cv2.erode(
                mask.astype(np.uint8),
                np.ones((3, 3), np.uint8),
                borderType=cv2.BORDER_CONSTANT,
                borderValue=0,
            )
            > 0
        )
        if core.sum() > 0.25 * len(samples):
            residual = np.max(abs(rgb[core].astype(np.int16) - color), axis=1)
            solid = (residual > 14).mean() < 0.005 and (variation > 20).mean() < 0.18
    if arrow and not solid and state.paper:
        fitted = _antialiased_arrow(mask, samples, color, state.paper)
        if fitted:
            arrow, solid = fitted, True
    if arrow and solid:

        def point(v):
            return float((v[0] + offset[0]) * sx), float((v[1] + offset[1]) * sy)

        tip, base, side = arrow["tip"], arrow["base"], arrow["side"]
        along = tip - arrow["tail"]
        tail = arrow["tail"] + along * (arrow["width"] * 0.5 / np.linalg.norm(along))
        layer.line(
            [point(tail), point(base)],
            paint,
            arrow["width"] * (sx + sy) / 2,
            alpha,
            name="Route",
        )
        layer.path(
            "Arrowhead",
            line_ops([point(tip), point(base + side), point(base - side)], True),
            paint,
            opacity=alpha,
        )
    elif solid:
        _draw_mask(
            layer,
            mask,
            offset,
            state.scale,
            paint,
            alpha,
            state.detail,
            True,
            smooth=kind in ("contour", "branched shape"),
        )
    else:
        limit = min(23 if state.detail else 12, 4 + round(sqrt(len(samples)) / 15))
        codes, layers = tones(samples, limit, state.detail)
        field = np.full(mask.shape, -1, np.int16)
        field[mask] = codes
        for i, (lo, hi, fill) in enumerate(layers):
            area = cv2.inRange(field, lo, hi)
            x, y, w, h = cv2.boundingRect(area)
            if not w or (i and cv2.countNonZero(area) < (3 if state.detail else 6)):
                continue
            _draw_mask(
                layer,
                area[y : y + h, x : x + w] > 0,
                (offset[0] + x, offset[1] + y),
                state.scale,
                fill,
                alpha,
                state.detail,
                i == 0,
            )
    return "#" + paint
