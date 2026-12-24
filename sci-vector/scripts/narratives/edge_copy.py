"""Fit live relation text next to its own route, including crowded junctions."""

from __future__ import annotations

import math
from collections import defaultdict

from harness import routing
from harness.scene import Box, measure, mix, union

from .editorial import balanced_lines


def _points(edge):
    """Coalesce consecutive dashes for placement, retaining changes of direction."""
    shaft, tip = edge.marks[:2]
    points = []
    for op in [*shaft.ops, tip.ops[0]]:
        x, y = op[1]
        if len(points) >= 2:
            (a, b), (c, d) = points[-2:]
            if abs((c - a) * (y - d) - (x - c) * (d - b)) < 1e-5:
                points.pop()
        points.append((x, y))
    return points


def _spread(edges, ports, blocks, u, optional):
    """Distribute multiple incoming tips over a side instead of one centre point."""
    fans = defaultdict(list)
    for edge in edges:
        a, b = ports[edge.source], ports[edge.target]
        if abs(a.cx - b.cx) <= (a.w + b.w) / 2 + 42 * u:
            continue
        fans[edge.source, a.cx < b.cx].append((b.cy, edge.id, 0))
        fans[edge.target, b.cx < a.cx].append((a.cy, edge.id, 1))
    candidates, junctions = {}, {}
    for (key, right), fan in fans.items():
        if len(fan) < 2:
            continue
        box = ports[key]
        for index, (_, edge_id, end) in enumerate(sorted(fan)):
            x = box.right + 13 * u if right else box.x - 13 * u
            # Keep the last connector away from the caption under an illustration.
            y = box.cy + (index / (len(fan) - 1) - 0.5) * box.h * 0.8
            candidates[edge_id, end] = (x, y)
            if len(fan) >= 5:
                junctions[edge_id] = end
    prev = []
    for edge in edges:
        pts = _points(edge)
        if len(pts) != 2:
            prev.extend(routing.segments(pts))
            continue
        source, target = ports[edge.source], ports[edge.target]
        trial = [
            candidates.get((edge.id, i), box.grow(12 * u).on_border(other.center))
            for i, (box, other) in enumerate(((source, target), (target, source)))
        ]
        # Keep a straight run at the leaf so every label has its own lane
        # before a dense fan narrows. Check both legs before replacing the route.
        if edge.id in junctions and abs(source.cx - target.cx) > 320 * u:
            end = junctions[edge.id]
            leaf = (source, target)[1 - end]
            x, _ = trial[end]
            sign = 1 if leaf.cx < x else -1
            start = leaf.cx + sign * (leaf.w / 2 + 12 * u)
            if sign * (x - start) > 200 * u:
                trial[1 - end] = (start, leaf.cy)
                trial.insert(1, (start + 0.64 * (x - start), leaf.cy))
        spans = routing.segments(trial)
        if math.dist(trial[0], trial[-1]) > 18 * u and not (
            any(
                routing.hit(a, b, rect.grow(3 * u)) for a, b in spans for rect in blocks
            )
            or any(routing.crossing(a, b, c, d) for a, b in spans for c, d in prev)
        ):
            shaft, _, *copy = edge.marks
            edge.marks = []
            routing.arrow(
                edge, trial, shaft.stroke, shaft.width, u, edge.id in optional
            )
            edge.marks.extend(copy)
            edge.frame = edge.bounds
            pts = trial
        prev.extend(routing.segments(pts))


def _options(text, size, u):
    width = measure(text, size, bold=True)
    seen = set()
    for room in (width + 1, min(width * 0.66, 218 * u), 144 * u, 105 * u):
        if room < 62 * u or (
            room < width
            and any(
                measure(word, size, bold=True) > room
                for word in text.split()
                if word.isascii()
            )
        ):
            continue
        lines = tuple(balanced_lines(text, room, size, bold=True))
        if lines in seen or len(lines) > 4:
            continue
        seen.add(lines)
        yield lines, max(measure(t, size, bold=True) for t in lines)
    if not seen:
        yield (text,), width


def _caption(edge, spans, blocks, lines, body, u):
    """Try nearby clear positions first, then reduce type or widen the search."""
    best, score = None, math.inf
    longest = max(math.dist(a, b) for a, b in spans)
    for factor in (1.0, 0.90, 0.80):
        size = 19.5 * u * factor
        for copy, width in _options(edge.label, size, u):
            height = len(copy) * size * 1.18
            base = (1 - factor) * 130 + (len(copy) - 1) * 9
            if base >= score:
                continue
            for a, b in spans:
                length = math.dist(a, b)
                if length < u:
                    continue
                dx, dy = b[0] - a[0], b[1] - a[1]
                nx, ny = -dy / length, dx / length
                radius = (abs(nx) * width + abs(ny) * height) / 2
                cost = base + 22 * (1 - length / longest) + radius / (5 * u)
                # Prefer compact lines to copy spanning several subjects.
                cost += max(0, (width if abs(dx) > abs(dy) else height) - length) / (
                    6 * u
                )
                for gap in (10, 25, 48, 78):
                    if cost + gap >= score:
                        break
                    for t in (0.5, 0.34, 0.66, 0.20, 0.80, 0.08, 0.92):
                        offset = cost + gap + 42 * abs(t - 0.5)
                        if offset >= score:
                            break
                        for sign in (-1, 1):
                            dist = sign * (radius + u * gap)
                            x = a[0] + t * dx + nx * dist
                            y = a[1] + t * dy + ny * dist
                            box = Box(x - width / 2, y - height / 2, width, height)
                            pad = box.grow(5 * u)
                            if pad.outside(body) or any(pad.overlap(r) for r in blocks):
                                continue
                            if any(routing.hit(c, d, pad) for c, d in lines):
                                continue
                            score = offset
                            best = box, copy, size
                            break
    return best


def arrange(scene, ports, body, p, u, relations):
    edges = [layer for layer in scene.layers if layer.role == "edge"]
    blocks, rules = [], []
    anchors = ports.copy()
    for layer in scene.layers:
        if layer.role == "edge":
            continue
        if layer.role == "node":
            art = [m.box for m in layer.marks if m.ops]
            if art:
                ink = union(art)
                blocks.append(ink)
                # A long caption can leave large empty corners on a tall frame.
                if layer.id in ports and abs(ink.cx - layer.frame.cx) < ink.w * 0.25:
                    anchors[layer.id] = ink
        blocks.extend(m.box for m in layer.marks if m.text)
        rules.extend(m.box for m in layer.marks if m.name.endswith(" rule"))
    if all(k in ports for e in edges for k in (e.source, e.target)):
        optional = {
            f"edge-{i}" for i, r in enumerate(relations, 1) if r.kind == "optional"
        }
        _spread(edges, anchors, blocks, u, optional)
    blocks.extend(rules)
    spans = {e.id: routing.segments(_points(e)) for e in edges}
    lines = [pair for parts in spans.values() for pair in parts]
    blocks.extend(e.marks[1].box.grow(4 * u) for e in edges)

    # Short routes have few places for text. Reserve their captions first.
    def room(e):
        length = max(math.dist(a, b) for a, b in spans[e.id])
        return length / max(1, measure(e.label, 19.5 * u, bold=True))

    for edge in sorted((e for e in edges if e.label), key=room):
        choice = _caption(edge, spans[edge.id], blocks, lines, body, u)
        if choice:
            box, copy, size = choice
            edge.marks = edge.marks[:2]
            edge.paragraph(
                copy,
                box.cx,
                box.y,
                size,
                mix(p["ink"], p["muted"], 0.38),
                True,
                name="Edge label",
                leading=1.18,
            )
            edge.frame = edge.bounds
            blocks.append(box.grow(2 * u))
        else:
            blocks.extend(m.box for m in edge.marks if m.text)
