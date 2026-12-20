"""Resolve visible connectors against ink, including live text and other labels."""

from __future__ import annotations

import math

from .design import Route
from .glyphs import pigment
from .scene import Box, line_ops, measure, mix, union


def hit(a, b, box):
    """Liang-Barsky intersection with a rectangle."""
    lo, hi = 0.0, 1.0
    for x, y, z, t in [(a[0], b[0], box.x, box.right), (a[1], b[1], box.y, box.bottom)]:
        if abs(y - x) < 1e-7:
            if not z <= x <= t:
                return False
        else:
            p, q = (z - x) / (y - x), (t - x) / (y - x)
            lo = max(lo, min(p, q))
            hi = min(hi, max(p, q))
            if lo > hi:
                return False
    return True


def crossing(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return (
        orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0
    )


def segments(points):
    return list(zip(points, points[1:]))


def route(source, target, obstacles, prev, area, u, manual, back):
    a, b = source.grow(8 * u), target.grow(10 * u)
    if manual:
        return [a.on_border(manual[0]), *manual, b.on_border(manual[-1])]
    choices = []

    def try_path(points, extra=0):
        seq = [points[0]]
        for p in points[1:]:
            if math.dist(seq[-1], p) > u * 2:
                seq.append(p)
        if len(seq) < 2:
            return
        spans = segments(seq)
        penalty = (
            sum(math.dist(x, y) for x, y in spans) + extra * u + u * 30 * (len(seq) - 2)
        )
        penalty += sum(
            10000
            for obstacle in obstacles
            if any(hit(x, y, obstacle) for x, y in spans)
        )
        penalty += sum(130 for x, y in spans for c, d in prev if crossing(x, y, c, d))
        penalty += sum(3000 for pt in seq[1:-1] if not area.contains(pt))
        penalty += sum(8000 for x, y in spans if hit(x, y, source) or hit(x, y, target))
        if math.dist(*spans[-1]) < 13 * u:
            penalty += 240
        choices.append((penalty, seq))

    direct = [a.on_border(b.center), b.on_border(a.center)]
    try_path(direct, 10000 if back else 0)
    if abs(a.cx - b.cx) > u * 12 and abs(a.cy - b.cy) > u * 12:
        sx = a.right if a.cx < b.cx else a.x
        tx = b.x if a.cx < b.cx else b.right
        sy = a.bottom if a.cy < b.cy else a.y
        ty = b.y if a.cy < b.cy else b.bottom
        if (tx - sx) * (b.cx - a.cx) > 0:
            v = (sx + tx) * 0.5
            try_path([(sx, a.cy), (v, a.cy), (v, b.cy), (tx, b.cy)], 280 if back else 0)
        if (ty - sy) * (b.cy - a.cy) > 0:
            v = (sy + ty) * 0.5
            try_path([(a.cx, sy), (a.cx, v), (b.cx, v), (b.cx, ty)], 280 if back else 0)
    # Candidate corridors above, below and on both sides of the graph.
    for y in (
        min(a.y, b.y) - u * 46,
        max(a.bottom, b.bottom) + u * 46,
        area.y + u * 12,
        area.bottom - u * 12,
    ):
        if a.y <= y <= a.bottom or b.y <= y <= b.bottom:
            continue
        try_path(
            [
                (a.cx, a.y if y < a.cy else a.bottom),
                (a.cx, y),
                (b.cx, y),
                (b.cx, b.y if y < b.cy else b.bottom),
            ]
        )
    for x in (
        min(a.x, b.x) - u * 46,
        max(a.right, b.right) + u * 46,
        area.x + u * 12,
        area.right - u * 12,
    ):
        if a.x <= x <= a.right or b.x <= x <= b.right:
            continue
        try_path(
            [
                (a.x if x < a.cx else a.right, a.cy),
                (x, a.cy),
                (x, b.cy),
                (b.x if x < b.cx else b.right, b.cy),
            ]
        )
    if not choices:
        raise ValueError("Coincident connector endpoints. Move the two nodes apart.")
    return min(choices, key=lambda p: p[0])[1]


def shift(q, d, amount):
    return q[0] + d[0] * amount, q[1] + d[1] * amount


def arrow(layer, pts, c, w, u, optional=False):
    *start, a, b = pts
    a1 = math.atan2(b[1] - a[1], b[0] - a[0])
    dx, dy = math.cos(a1), math.sin(a1)
    m = min(max(12 * u, 4.1 * w), math.dist(a, b) * 0.52)
    stem = shift(b, (dx, dy), -m * 0.81)
    shaft = [*start, a, stem]
    if optional:
        ops = []
        for x, y in segments(shaft):
            distance = math.dist(x, y)
            if distance <= 1e-5:
                continue
            vec = ((y[0] - x[0]) / distance, (y[1] - x[1]) / distance)
            for i in range(math.ceil(distance / (13 * u))):
                k = i * 13 * u
                ops += [
                    ("M", shift(x, vec, k)),
                    ("L", shift(x, vec, min(k + 6.8 * u, distance))),
                ]
        layer.path("Route", ops, stroke=c, width=w)
    else:
        layer.line(shaft, c, w, name="Route")
    base = shift(b, (dx, dy), -m)
    wing = (dy, -dx)
    layer.path(
        "Arrowhead",
        line_ops([b, shift(base, wing, 0.5 * m), shift(base, wing, -0.5 * m)], True),
        fill=c,
        stroke=c,
        width=max(0.7, u),
    )


def caption(label, pts, blocked, lines, body, point, size):
    choices = []
    for f in (1.0, 0.9, 0.8):
        fs = size * f
        w = measure(label, fs, "sans", True)

        def check(x, y, extra):
            area = Box(x - w / 2 - 5, y - fs * 0.63, w + 10, fs * 1.26)
            cost = extra + sum(
                1e5 + area.overlap(b) for b in blocked if area.overlap(b) > 0
            )
            if area.outside(body, 3):
                cost += 1e5
            cost += sum(1e4 for p, q in lines if hit(p, q, area))
            choices.append((cost + (1 - f) * 80, area.x, area.y, fs, area))

        if point:
            check(*point, 0)
            break
        for a, b in segments(pts):
            x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            dx, dy = b[0] - a[0], b[1] - a[1]
            for sign in (-1, 1):
                for delta in (1.04, 1.56, 2.12, 2.9, 3.8):
                    bias = (sign + 1) * 2 + delta * 5
                    if abs(dx) >= abs(dy) * 0.78:
                        check(x, y + sign * fs * delta, bias)
                    else:
                        check(x + sign * (w / 2 + delta * fs * 0.82), y, bias)
    if not choices:
        raise ValueError("An edge needs a visible shaft.")
    _, _, _, fs, box = min(choices, key=lambda t: t[0])
    return fs, box


def connect(scene, spec, design, p, ports, body, members, u):
    blocks = []
    for layer in scene.layers:
        if layer.role == "node":
            # Real ink is often narrower than the node caption.
            art = [m.box for m in layer.marks if not m.text]
            if art:
                blocks.append((layer.id, union(art).grow(3 * u)))
        if layer.role in ("node", "group", "title", "legend"):
            blocks.extend(
                (layer.id + "-copy", m.box.grow(2 * u)) for m in layer.marks if m.text
            )
    all_lines = []
    jobs = []
    for i, r in enumerate(spec.relations, 1):
        key = f"edge-{i}"
        cfg = design.edges.get(key, Route())
        owner = scene.layer(key, "edge", r.label, source=r.source, target=r.target)

        def absolute(xy):
            return xy[0] * scene.w, xy[1] * scene.h

        a, b = [ports.get(k, scene.get(k).frame) for k in (r.source, r.target)]
        ignore = {
            r.source,
            r.target,
            *members.get(r.source, []),
            *members.get(r.target, []),
        }
        avoid = [
            box
            for k, box in blocks
            if k not in ignore
            and not (k.endswith("-copy") and k[:-5] in ignore and k[:-5] not in ports)
        ]
        pts = route(
            a,
            b,
            avoid,
            all_lines,
            body,
            u,
            [absolute(pt) for pt in cfg.via],
            r.kind == "feedback",
        )
        w = 3.35 * u * cfg.width
        c = (
            pigment(p, cfg.color)
            if cfg.color
            else (
                p["warm"] if r.kind == "feedback" else mix(p["ink"], p["accent"], 0.45)
            )
        )
        if not c:
            raise ValueError(f"{key}: connectors must be visible.")
        arrow(owner, pts, c, w, u, r.kind == "optional")
        owner.frame = owner.bounds
        all_lines.extend(segments(pts))
        if r.label:
            jobs.append((owner, pts, absolute(cfg.label_at) if cfg.label_at else None))
    for layer, pts, point in jobs:
        fs, b = caption(
            layer.label,
            pts,
            [v for _, v in blocks],
            all_lines,
            body,
            point,
            (26 if scene.poster else 19.5) * u,
        )
        layer.text(layer.label, b.cx, b.cy, fs, p["ink"], True, name="Edge label")
        layer.frame = layer.bounds
        blocks.append((layer.id, b))
