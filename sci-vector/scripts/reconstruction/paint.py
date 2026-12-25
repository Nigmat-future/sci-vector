"""Translate measured masks into bounded native curves and paint layers."""

from __future__ import annotations

from math import sqrt

import cv2
import numpy as np
from harness.scene import Box, ellipse_ops, line_ops, read_path
from labels import hexcolor
from relief import polygons, tones
from scipy.ndimage import find_objects
from vector import trace

from .budget import FLAT, OUTLINE, SMOOTH, reduce_paths
from .geometry import arrow as fit_arrow
from .geometry import corner_radius, describe, dot_leader, simple, straight_line
from .model import MAX_MARKS, MAX_OPS, MAX_SHAPE_OPS


def _boundary(mask):
    return np.count_nonzero(mask[1:] != mask[:-1]) + np.count_nonzero(
        mask[:, 1:] != mask[:, :-1]
    )


def _tile(layer, mask, offset, scale, fill, alpha, detail, base):
    """Trace a requested region as aligned native pieces with bounded path lengths."""
    h, w = mask.shape
    axis = int(w >= h)
    if max(w, h) < 2 or len(layer.marks) >= MAX_MARKS:
        raise ValueError(
            "The selected region needs too many shapes. Crop it for a separate trace."
        )
    start = 0
    for tile in np.array_split(mask, 2, axis=axis):
        x, y, dx, dy = cv2.boundingRect(tile.astype(np.uint8))
        if dx:
            origin = (
                offset[0] + x + (start if axis else 0),
                offset[1] + y + (0 if axis else start),
            )
            _draw_mask(
                layer,
                tile[y : y + dy, x : x + dx],
                origin,
                scale,
                fill,
                alpha,
                detail,
                base,
                refine=True,
            )
        start += tile.shape[axis]
        if sum(len(m.ops) for m in layer.marks) > MAX_OPS:
            raise ValueError(
                "The selected region exceeds the path budget. Crop it for a separate trace."
            )


def dominant(samples):
    """Prefer the most represented paint bin over the mean of unrelated colours."""
    data = samples[:: max(1, len(samples) // 12000)].astype(np.int32)
    codes = (data[:, 0] >> 3) * 1024 + (data[:, 1] >> 3) * 32 + (data[:, 2] >> 3)
    mode = int(np.bincount(codes).argmax())
    return np.median(data[codes == mode], axis=0).astype(np.int16)


def _half_ink(mask, samples, color, paper):
    """One pigment on flat paper projects to one line in RGB space."""
    background = np.array(list(bytes.fromhex(paper)), np.float32)
    direction = background - color
    if direction @ direction < 32**2:
        return None
    delta = samples.astype(np.float32) - color
    coverage = 1 - delta @ direction / (direction @ direction)
    residual = np.max(abs(delta - (1 - coverage[:, None]) * direction), axis=1)
    if (coverage > 0.84).mean() < 0.5 or (
        (residual > 14) | (coverage > 1.12)
    ).mean() > 0.02:
        return None
    half_ink = mask.copy()
    half_ink[mask] = coverage > 0.5
    return half_ink


def _rounded(w, h, r):
    """Straight sides and four tangent quarter circles in local coordinates."""
    t = r * (1 - 0.55228474983)
    return [
        ("M", (r, 0)),
        ("L", (w - r, 0)),
        ("C", (w - t, 0), (w, t), (w, r)),
        ("L", (w, h - r)),
        ("C", (w, h - t), (w - t, h), (w - r, h)),
        ("L", (r, h)),
        ("C", (t, h), (0, h - t), (0, h - r)),
        ("L", (0, r)),
        ("C", (0, t), (t, 0), (r, 0)),
        ("Z",),
    ]


def _regular(mask, reverse=False):
    """Fit only complete, axis-aligned silhouettes. Return local path coordinates."""
    x, y, w, h = cv2.boundingRect(mask.astype(np.uint8))
    if min(w, h) < 5:
        return None
    cropped = mask[y : y + h, x : x + w]
    kind = simple(cropped)
    if kind in ("circle", "ellipse"):
        ops = ellipse_ops(w / 2, h / 2, w / 2, h / 2)
    elif kind == "rectangle":
        ops = line_ops([(0, 0), (w, 0), (w, h), (0, h)], closed=True)
    elif kind == "rounded rectangle":
        ops = _rounded(w, h, corner_radius(cropped))
    else:
        return None
    # Reflect the symmetric hole to reverse winding for nonzero-fill renderers.
    return [
        (op, *((x + (w - u if reverse else u), y + v) for u, v in points))
        for op, *points in ops
    ]


def _ring(mask):
    """Retain both contours of a hollow shape, including a transparent centre."""
    h, w = mask.shape
    _, holes, stats, _ = cv2.connectedComponentsWithStats((~mask).astype(np.uint8))
    x, y, dx, dy, _ = stats.T
    inside = np.flatnonzero((x > 0) & (y > 0) & (x + dx < w) & (y + dy < h))
    inside = inside[inside > 0]
    if len(inside) != 1:
        return None
    opening = holes == inside[0]
    outer = _regular(mask | opening)
    inner = _regular(opening, reverse=True)
    return outer + inner if outer and inner else None


def _outlined(mask, rgb, color, variation, paper):
    """Separate two observed flat paints with a uniform inset boundary."""
    if min(mask.shape) < 15 or not 0.03 < (variation > 32).mean() < 0.48:
        return None
    samples = rgb[mask]
    edge = dominant(samples[variation > 32])
    background = np.array(list(bytes.fromhex(paper)), np.int16)
    if np.max(abs(edge - background)) < 40:
        return None
    stroke = np.max(abs(samples.astype(np.int16) - edge), axis=1)
    ground = np.max(abs(samples.astype(np.int16) - background), axis=1)
    centre = mask.copy()
    centre[mask] = (variation < stroke) & (variation < 35)
    # Ignore isolated edge pixels that resemble the fill, but require one
    # intact inner silhouette and measured stroke pigment all around it.
    n, patches, stats, _ = cv2.connectedComponentsWithStats(centre.astype(np.uint8))
    if n < 2 or n > 256:
        return None
    centre = patches == 1 + stats[1:, 4].argmax()
    outside = mask.copy()
    outside[mask] = (stroke < ground) | centre[mask]
    x, y, w, h = cv2.boundingRect(centre.astype(np.uint8))
    l, t, dx, dy = cv2.boundingRect(outside.astype(np.uint8))
    margins = [x - l, y - t, l + dx - x - w, t + dy - y - h]
    if min(margins) < 1 or np.ptp(margins) > 2:
        return None
    fill = _regular(centre)
    rim = _regular(outside)
    if not fill or not rim:
        return None
    return [(rim, hexcolor(edge)[1:]), (fill, hexcolor(color)[1:])]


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


def _flat_region(layer, mask, point, fill, alpha):
    """Keep a coarse silhouette instead of covering neighbours with the bounding box."""
    h, w = mask.shape
    scale = min(1, 64 / max(w, h))
    dx, dy = max(1, round(w * scale)), max(1, round(h * scale))
    tile = cv2.resize(
        mask.astype(np.uint8) * 255, (dx, dy), interpolation=cv2.INTER_AREA
    )
    visible = (tile > tile.max() * 0.5).astype(np.uint8)
    visible = cv2.morphologyEx(visible, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    ops = []
    for island in polygons(visible, False, True):
        for contour in island:
            ops.extend(
                line_ops(
                    [
                        point(x * w / (2 * dx), y * h / (2 * dy))
                        for x, y in contour.tolist()
                    ],
                    closed=True,
                )
            )
    if 0 < len(ops) <= min(MAX_SHAPE_OPS, 512):
        layer.path(FLAT, ops, fill, opacity=alpha)
    else:
        x, y = point(0, 0)
        r, b = point(w, h)
        layer.rect(Box(x, y, r - x, b - y), fill, alpha, FLAT)


def _draw_mask(
    layer, mask, offset, scale, fill, alpha, detail, base, smooth=False, *, refine=False
):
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
    if kind == "rounded rectangle":
        fitted = _rounded(w, h, corner_radius(mask))
        layer.path(
            name,
            [(op, *(point(*p) for p in pts)) for op, *pts in fitted],
            fill,
            opacity=alpha,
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
    binary = mask.astype(np.uint8)
    if _boundary(mask) > MAX_OPS * 2:
        if refine:
            return _tile(layer, mask, offset, scale, fill, alpha, detail, base)
        binary = cv2.medianBlur(binary, 3)
        if not binary.any() or _boundary(binary) > MAX_OPS * 2:
            return _flat_region(layer, mask, point, fill, alpha)
        name = SMOOTH

    paths = []
    count = 0
    for island in polygons(binary, detail, base):
        count += sum(len(c) + 1 for c in island)
        if count > MAX_SHAPE_OPS and refine:
            return _tile(layer, mask, offset, scale, fill, alpha, detail, base)
        if count > MAX_SHAPE_OPS * 4:
            # Bound temporary storage before converting points to Python tuples.
            return _flat_region(layer, mask, point, fill, alpha)
        paths.extend(island)
    if count > MAX_SHAPE_OPS:
        paths, count = reduce_paths(paths, MAX_SHAPE_OPS, unit=2)
        if count > MAX_SHAPE_OPS:
            return _flat_region(layer, mask, point, fill, alpha)
        name = OUTLINE
    if paths:
        ops = []
        for contour in paths:
            ops.extend(
                line_ops(
                    [point(a / 2, b / 2) for a, b in contour.tolist()], closed=True
                )
            )
        layer.path(name, ops, fill, opacity=alpha)
    elif base:
        _flat_region(layer, mask, point, fill, alpha)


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


def _stroke(layer, state, stroke):
    """A measured leader stays a live line, with an optional ring or dot at its tip."""
    sx, sy = state.scale
    fill = stroke.color[1:]
    width = stroke.width * (sx + sy) / 2
    paths = [[(x * sx, y * sy) for x, y in path] for path in stroke.paths]
    if stroke.casing:
        margin = width + stroke.casing * (sx + sy)
        for path in paths:
            layer.line(path, state.paper or "FFFFFF", margin, name="Casing")
    for path in paths:
        layer.line(path, fill, width, name="Leader")
    for x, y, radius in stroke.rings:
        layer.path(
            "Ring",
            ellipse_ops(x * sx, y * sy, radius * sx, radius * sy),
            stroke=fill,
            width=width,
        )
    for x, y, radius in stroke.dots:
        layer.path("Dot", ellipse_ops(x * sx, y * sy, radius * sx, radius * sy), fill)
    return stroke.color


def compose(layer, state, part, roi, mask, members, kind, arrow):
    """Draw a layer region by region, so grouping never flattens its paint."""
    if part.stroke:
        return _stroke(layer, state, part.stroke)
    if part.lifted or len(members) < 2:
        rgb = (state.raw if part.lifted else state.rgb)[roi]
        if kind == "group":
            kind, arrow = describe(mask)
        return draw(
            layer,
            state,
            rgb,
            roi,
            mask,
            kind,
            arrow,
            texture=part.method == "texture",
            refine=part.refine,
        )
    rows, cols = roi
    atoms = np.where(mask, state.atoms[roi].astype(np.int32) + 1, 0)
    for key, window in enumerate(find_objects(atoms), 1):
        if window is None:
            continue
        a, b = window
        cell = np.s_[
            rows.start + a.start : rows.start + a.stop,
            cols.start + b.start : cols.start + b.stop,
        ]
        piece = atoms[window] == key
        kind, arrow = describe(piece)
        draw(
            layer, state, state.rgb[cell], cell, piece, kind, arrow, refine=part.refine
        )
    return hexcolor(dominant(state.rgb[roi][mask]))


def draw(layer, state, rgb, roi, mask, kind, arrow, *, texture=False, refine=False):
    rows, cols = roi
    offset = (cols.start, rows.start)
    sx, sy = state.scale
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

    def point(v):
        return float((v[0] + offset[0]) * sx), float((v[1] + offset[1]) * sy)

    half = None
    regular = kind in ("circle", "ellipse", "rectangle", "rounded rectangle")
    # A grey keyline around black paint also lies on the RGB segment to
    # white paper. A measured inset takes precedence over antialiasing.
    if regular and not solid and state.paper:
        paints = _outlined(mask, rgb, color, variation, state.paper)
        if paints:
            for index, (ops, tone) in enumerate(paints):
                layer.path(
                    "Fill" if index else "Outline",
                    [(op, *(point(p) for p in pts)) for op, *pts in ops],
                    tone,
                )
            return "#" + paint
    if state.paper and (regular or kind in ("ring", "line") or arrow):
        if (variation > 20).any():
            half = _half_ink(mask, samples, color, state.paper)
        if arrow and not solid and half is not None and (fitted := fit_arrow(half)):
            arrow, solid = fitted, True
    measured = mask if half is None else half
    if kind == "dot leader" and (segment := dot_leader(mask)):
        start, center, radius, width = segment
        if (variation < 42).mean() > 0.80:
            layer.line(
                [point(start), point(center)],
                paint,
                width * (sx + sy) / 2,
                alpha,
                name="Leader",
            )
            layer.oval(
                *point(center),
                radius * sx,
                radius * sy,
                paint,
                opacity=alpha,
                name="Dot",
            )
            return "#" + paint
    if solid or half is not None:
        if kind == "line" and (segment := straight_line(measured)):
            start, end, width = segment
            along = (end - start) / np.linalg.norm(end - start)
            layer.line(
                [point(start + width * 0.5 * along), point(end - width * 0.5 * along)],
                paint,
                width * (sx + sy) / 2,
                alpha,
                name="Line",
            )
            return "#" + paint
        if kind == "ring":
            fitted = _ring(measured)
        elif regular:
            fitted = _regular(measured)
        else:
            fitted = None
        if fitted:
            layer.path(
                "Outline",
                [(op, *(point(p) for p in pts)) for op, *pts in fitted],
                paint,
                opacity=alpha,
            )
            return "#" + paint
    if arrow and solid:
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
            refine=refine,
        )
    else:
        limit = min(23 if state.detail else 12, 4 + round(sqrt(len(samples)) / 15))
        if texture:
            limit = min(limit, 4)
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
                refine=refine,
            )
    return "#" + paint
