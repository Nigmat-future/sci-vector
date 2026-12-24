"""Four scene compositions. The frozen plan is never rewritten or extended."""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import replace
from itertools import pairwise
from typing import Literal

from harness import layout, routing
from harness.design import Design, Override, Route
from harness.gate import geometry
from harness.glyphs import illustrate, palette
from harness.motifs import STYLES, Style
from harness.scene import Box, Scene, fit, line_ops, measure, mix, union
from harness.spec import FigureSpec

from . import edge_copy, editorial, tracks
from .language import (
    ASSOCIATION,
    CHINESE,
    CONTRAST,
    HEDGE,
    INHIBITION,
    NEGATED,
    condition,
    sign,
)
from .mix import split_workflow, strip

_STYLES: dict[str, Literal["folio", "focus", "ledger", "orbit"]] = {
    "flow": "folio",
    "focus": "focus",
    "panels": "ledger",
    "landscape": "orbit",
}


def _split(area, weights, vertical=False, reverse=False):
    """Partition an area into strips, returning cells in reading order."""
    factor = (area.h if vertical else area.w) / sum(weights)
    offset = 0
    cells = []
    for weight in weights:
        size = weight * factor
        x, y = area.x, area.y
        if vertical:
            y += area.h - offset - size if reverse else offset
            cells.append(Box(x, y, area.w, size))
        else:
            x += area.w - offset - size if reverse else offset
            cells.append(Box(x, y, size, area.h))
        offset += size
    return cells


def _grid(area, count, vertical=False, reverse=False):
    """Rows of equally weighted panels, centering the last partial row."""
    ratio = area.h / area.w if vertical else area.w / area.h
    per_row = min(count, max(1, round(math.sqrt(count * ratio / 1.35))))
    if count == 2 and ratio > 1.15:
        per_row = 2
    # Spread a sparse last row across its neighbours, e.g. 2 + 2 over 3 + 1.
    per_row = math.ceil(count / math.ceil(count / per_row))
    rows = _split(area, [1] * math.ceil(count / per_row), not vertical)
    result = []
    for row in rows:
        n = min(per_row, count - len(result))
        result.extend(_split(row, [1] * n, vertical, reverse))
    return result


def _blocks(spec, members):
    """A named group occupies one contiguous region, even with reversed edges."""
    order = [k for tier in layout.ranks(spec, members) for k in tier]
    block = {c.id: c.group or c.id for c in spec.components}
    keys = list(dict.fromkeys([*(block[k] for k in order), *members]))
    nodes = {k: [i for i in order if block[i] == k] for k in keys}
    # Emphasis is an editorial choice. It does not authorize a new edge or claim.
    degree = Counter(x for r in spec.relations for x in (r.source, r.target))
    center = (len(order) - 1) / 2
    focal = next((c.id for c in spec.components if c.emphasis), None)
    if focal is None:
        focal = max(order, key=lambda k: (degree[k], -abs(order.index(k) - center)))
    return nodes, focal, block[focal]


def _focus(body, keys, hub, vertical, reverse):
    satellites = [k for k in keys if k != hub]
    if not satellites:
        return {hub: body}
    if len(satellites) == 1:
        main, side = _split(body, [1.75, 1], vertical, reverse != (keys[0] != hub))
        return {hub: main, satellites[0]: side}
    a, main, b = _split(body, [1, 1.73, 1], vertical, reverse)
    n = keys.index(hub)
    if n in (0, len(keys) - 1):
        n = math.ceil(len(satellites) / 2)
    sides = _split(a, [1] * n, not vertical) + _split(
        b, [1] * (len(satellites) - n), not vertical
    )
    return {hub: main, **dict(zip(satellites, sides))}


def _panels(body, keys, members, vertical, reverse, shared_first):
    named = [k for k in keys if k in members]
    other = [k for k in keys if k not in members]
    # Shared subjects stay out of the supplied cohorts. No phantom control arm.
    if len(named) >= 2 and other:
        panels, shared = _split(body, [1.38, 1], True, shared_first)
        # Allow space for converging arrows, including dashes and qualifiers.
        corridor = body.h * (0.025 if shared_first else 0.073)
        panels = replace(
            panels,
            y=panels.y + (corridor if shared_first else 0),
            h=panels.h - corridor,
        )
        return {
            **dict(zip(named, _grid(panels, len(named), False, reverse))),
            **dict(zip(other, _grid(shared, len(other), False, reverse))),
        }
    return dict(zip(keys, _grid(body, len(keys), vertical, reverse)))


def _depth(body, keys, hub, vertical, reverse):
    """Place staggered subjects on differently sized near and far planes."""
    if len(keys) > 6:
        return dict(zip(keys, _grid(body, len(keys), vertical, reverse)))
    strips = _split(body, [1.35 if k == hub else 1 for k in keys], vertical, reverse)
    result = {}
    for i, (key, b) in enumerate(zip(keys, strips)):
        near = (i % 2) == (keys.index(hub) % 2)
        start, size = (0.31, 0.68) if near else (0.01, 0.53)
        if len(keys) == 1:
            start, size = 0.05, 0.92
        if vertical:
            result[key] = Box(b.x + b.w * start, b.y, b.w * size, b.h)
        else:
            result[key] = Box(b.x, b.y + b.h * start, b.w, b.h * size)
    return result


def _grounding(layer, art, p, u):
    """A soft, hand-shaped contact shadow stays with each editable subject."""
    x = art.cx
    y = art.bottom - 1.5 * u
    w = min(art.w * 0.47, art.h * 0.58)
    h = min(art.h * 0.045, 9 * u)
    for j, factor in enumerate((1.0, 0.7, 0.43)):

        def pt(dx, dy, factor=factor):
            return (x + w * dx * factor, y + h * dy * factor)

        layer.path(
            "Depth shadow",
            [
                ("M", pt(-1, 0.32)),
                ("C", pt(-0.86, -0.46), pt(-0.25, -0.62), pt(0.37, -0.32)),
                ("C", pt(0.65, -0.26), pt(0.83, 0.14), pt(1, 0.37)),
                ("C", pt(0.39, 1.32), pt(-0.38, 1.23), pt(-1, 0.32)),
                ("Z",),
            ],
            fill=p["muted"],
            opacity=0.075 + j * 0.028,
        )


def _plane(scene, body, p, u):
    """Choose a quiet horizon after routing, never across a line of copy."""
    protected = [
        m.box.grow(5 * u)
        for layer in scene.layers
        for m in layer.marks
        if m.text or m.name == "Group rule"
    ]
    delta = body.h * 0.05
    for position in (0.58, 0.64, 0.52, 0.7, 0.46, 0.76):
        y = body.y + position * body.h
        left, right = (body.x, y + delta), (body.right, y - delta)
        if any(routing.hit(left, right, b) for b in protected):
            continue
        scene.get("ground").path(
            "Scenic wash",
            line_ops(
                [left, right, (body.right, body.bottom), (body.x, body.bottom)], True
            ),
            fill=mix(p["paper"], p["muted"], 0.047),
        )
        return


def _note(scene, spec, key, body, p, u):
    """Visible provenance for layouts that could otherwise imply a study claim."""
    note = None
    if key == "landscape":
        note = (
            "Positions and sizes are illustrative.",
            "空间示意图，位置与大小不代表实测值。",
        )
    elif key == "panels" and not {"control", "treatment"} <= {
        condition(g.label) for g in spec.groups
    }:
        note = (
            "Separate views. No group comparison is implied.",
            "分面仅用于展示，不表示组间比较。",
        )
    elif key == "flow" and not spec.relations:
        note = (
            "Source order only. No sequence or causal link is implied."
            if not spec.groups
            else "Grouped subjects. No sequence or causal link is implied.",
            "仅按原文顺序排列，不表示时序或因果。"
            if not spec.groups
            else "分组展示，不表示时序或因果。",
        )
    elif key == "focus" and not any(c.emphasis for c in spec.components):
        note = ("Central placement is for emphasis only.", "中心位置仅表示视觉重点。")
    if not note or not spec.print_title:
        return body
    text = note[int(bool(CHINESE.search(spec.title + spec.kicker)))]
    layer = scene.layer("narrative-note", "extra", text)
    size = 17 * u
    if spec.footer:
        copy = [m for m in scene.get("caption").marks if m.text]
        space = body.right - max(m.box.right for m in copy) - 40 * u
        if measure(text, size) <= space:
            layer.text(
                text,
                body.right,
                copy[-1].box.cy,
                size,
                p["muted"],
                align="right",
                name="Layout note",
            )
            layer.frame = layer.bounds
            return body
    lines, fs = fit(text, body.w, size * 2.4, size, size * 0.85)
    height = len(lines) * fs * 1.16
    layer.paragraph(
        lines,
        body.right,
        body.bottom - height,
        fs,
        p["muted"],
        align="right",
        name="Layout note",
    )
    layer.frame = layer.bounds
    return Box(body.x, body.y, body.w, body.h - height - 12 * u)


def _cells(scene, spec, design, body, p, u, key, members, nodes, hub):
    keys = list(nodes)
    vertical = spec.reading_direction in ("top-to-bottom", "bottom-to-top")
    reverse = spec.reading_direction in ("right-to-left", "bottom-to-top")
    mirrored = None
    shared_first = False
    ranked = (
        tracks.columns(spec, key, hub, body, reverse, u)
        if not members
        and not vertical
        and spec.mode == "figure"
        and spec.relations
        and 4 <= len(keys) <= 8
        else None
    )
    if ranked:
        boxes = ranked
    elif key == "focus":
        boxes = _focus(body, keys, hub, vertical, reverse)
    elif key == "landscape":
        boxes = _depth(body, keys, hub, vertical, reverse)
    elif key == "panels":
        # Follow authored direction. A common origin precedes its two
        # branches, while a common outcome belongs below both of them.
        groups = [k for k in keys if k in members]
        if len(groups) == 2 and not vertical:
            sources, targets = [], []
            for group in groups:
                ids = {group, *members[group]}
                sources.append(
                    {
                        r.source
                        for r in spec.relations
                        if r.target in ids and r.source not in ids
                    }
                )
                targets.append(
                    {
                        r.target
                        for r in spec.relations
                        if r.source in ids and r.target not in ids
                    }
                )
            if targets[0] & targets[1]:
                mirrored = groups[-1]
            elif sources[0] & sources[1]:
                mirrored = groups[0]
                shared_first = True
        boxes = _panels(body, keys, members, vertical, reverse, shared_first)
        if (
            not members
            and not vertical
            and len(keys) > 3
            and all(
                any(r.source == a and r.target == b for r in spec.relations)
                for a, b in pairwise(keys)
            )
        ):
            # A chain turns at the row end instead of cutting back across the sheet.
            rows = list(dict.fromkeys(b.y for b in boxes.values()))
            for y in rows[1::2]:
                row = [k for k in keys if boxes[k].y == y]
                boxes.update(zip(row, [boxes[k] for k in reversed(row)], strict=True))
    else:
        # The original ranker preserves parallel process lanes and feedback.
        if (
            all(members.values())
            and spec.mode != "plate"
            and (not members or spec.relations)
        ):
            flow = (
                spec.model_copy(update={"reading_direction": "left-to-right"})
                if spec.reading_direction == "radial"
                else spec
            )
            places = (
                layout.poster_rows(scene, flow, design, body, u)
                if scene.poster
                else layout.arrange(scene, flow, design, body, members, u)
            )
            # If a rank layout would put a different cohort inside a group,
            # keep each named block contiguous instead.
            for ids in members.values():
                extent = union(places[x].cell for x in ids)
                if any(
                    extent.contains(v.cell.center)
                    for x, v in places.items()
                    if x not in ids
                ):
                    break
            else:
                return places, {}
        boxes = dict(
            zip(
                keys,
                _split(body, [max(1, len(nodes[k])) for k in keys], vertical, reverse),
            )
        )
    places, headers = {}, {}
    for k in keys:
        b = boxes[k]
        inset = min((4 if ranked else 12) * u, b.w * 0.04, b.h * 0.04)
        b = b.grow(-inset)
        children = nodes[k]
        if k in members:
            # A shared input needs an open corridor to both inner subjects.
            heading = b
            right = shared_first and b.cx > body.cx
            if shared_first:
                width = min(
                    b.w, max(b.w * 0.54, measure(scene.get(k).label, 22 * u, bold=True))
                )
                heading = Box(b.right - width if right else b.x, b.y, width, b.h)
            top = editorial.group_heading(scene.get(k), heading, p, u, right=right)
            headers[k] = b
            b = Box(b.x, top + 11 * u, b.w, max(1, b.bottom - top - 11 * u))
        elif key == "panels" and len(members) < 2:
            scene.get("ground").line(
                [(b.x, b.y), (b.right, b.y)],
                mix(p["paper"], p["muted"], 0.42),
                1.2 * u,
                name="Panel rule",
            )
            b = b.grow(-inset)
        if not children:
            continue
        if len(children) <= 3:
            stack = b.h > b.w * (0.82 if key == "landscape" else 1.05)
            backwards = (reverse and stack == vertical) != (k == mirrored and not stack)
            parts = _split(b, [1] * len(children), stack, backwards)
        else:
            parts = _grid(b, len(children), vertical, reverse)
        for child, slot in zip(children, parts):
            if key == "focus" and len(children) > 1 and slot.h > 180 * u:
                # Leave a visible shaft below the first caption in a stack.
                slot = slot.grow(-8 * u)
            if slot.w > slot.h * 3.25:
                width = min(slot.w, max(435 * u, slot.h * 2.75))
                slot = Box(slot.cx - width / 2, slot.y, width, slot.h)
            side = slot.w > (1.95 if ranked else 1.68) * slot.h
            if (
                key == "panels"
                and len(members) >= 2
                and k not in members
                and slot.h > 170 * u
            ):
                side = False
            if key == "landscape" and k == hub and not vertical:
                side = slot.w > 2.7 * slot.h
            places[child] = layout.Placement(slot, side)
    return places, headers


def _center_side_copy(layer, slot, art):
    """Center actual ink in a wide cell, not the empty end of its text frame."""
    dx = slot.cell.cx - layer.frame.cx
    for mark in layer.marks:
        mark.box = replace(mark.box, x=mark.box.x + dx)
        if mark.ops:
            mark.ops = [(op[0], *((x + dx, y) for x, y in op[1:])) for op in mark.ops]
    layer.frame = layer.bounds
    return replace(art, x=art.x + dx)


def _clear_edge_labels(scene, body, u, *, panels=False):
    """Keep converging captions apart and avoid drawing through other labels."""
    edges = [layer for layer in scene.layers if layer.role == "edge"]
    if not any(e.label for e in edges):
        return
    art = [
        union(m.box for m in layer.marks if m.ops)
        for layer in scene.layers
        if layer.role == "node" and any(m.ops for m in layer.marks)
    ]
    texts = [m for layer in scene.layers for m in layer.marks if m.text]
    lines = []
    incoming = Counter(edge.target for edge in edges)
    for edge in edges:
        route, tip = edge.marks[:2]
        lines.extend(routing.segments([op[1] for op in route.ops] + [tip.ops[0][1]]))

    def place(edge, label, x, y, scale=1):
        width, height = label.box.w * scale, label.box.h * scale
        candidate = Box(x - width / 2, y - height / 2, width, height)
        pad = candidate.grow(4 * u)
        if (
            pad.outside(body)
            or any(pad.overlap(m.box) for m in texts if m is not label)
            or any(pad.overlap(rect) for rect in art)
            or any(routing.hit(p, q, pad) for p, q in lines)
        ):
            return False
        label.box = candidate
        label.size *= scale
        edge.frame = edge.bounds
        return True

    for edge in edges:
        if not edge.label:
            continue
        route, tip, label = edge.marks[:3]
        box = label.box
        a, b = route.ops[0][1], tip.ops[0][1]
        length = math.dist(a, b)
        if length < 1:
            continue

        # When parallel panels converge below their frames, put each caption
        # on the outer side of its own connector, clear of the shared subject.
        if panels and incoming[edge.target] > 1 and a[0] != b[0] and b[1] > a[1]:
            # Routing can shrink one caption before the reserved corridor
            # is available. Try the full caption size again on both sides.
            scale = (26 if scene.poster else 19.5) * u / label.size
            y = a[1] + 0.7 * (b[1] - a[1])
            x = a[0] + math.copysign(box.w * scale / 2 + 7 * u, a[0] - b[0])
            if place(edge, label, x, y, scale):
                continue
            x = a[0] + math.copysign(box.w / 2 + 7 * u, a[0] - b[0])
            if scale > 1 and place(edge, label, x, y):
                continue
        if not any(routing.hit(p, q, box.grow(2 * u)) for p, q in lines):
            continue
        nx, ny = (a[1] - b[1]) / length, (b[0] - a[0]) / length
        gap = (abs(nx) * box.w + abs(ny) * box.h) / 2 + 9 * u
        for t in (0.5, 0.36, 0.64, 0.23, 0.77):
            for d in (-gap, gap):
                x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                if place(edge, label, x + nx * d, y + ny * d):
                    break
            else:
                continue
            break


def _terminals(scene, spec, u):
    """Reuse the native connector's endpoint slot for a bar or paired round caps."""
    for i, edge in enumerate(spec.relations, 1):
        neutral = (
            ASSOCIATION.search(edge.label)
            or NEGATED.search(edge.label)
            or CONTRAST.search(edge.label)
        )
        if not neutral and (
            sign(edge.label) != "down" or not INHIBITION.search(edge.label)
        ):
            continue
        set_terminal(scene.get(f"edge-{i}"), bool(neutral), u)


def set_terminal(layer, neutral, u):
    """Replace a freshly routed triangular tip while retaining editable text."""
    shaft, tip, *copy = layer.marks
    x, y = tip.ops[0][1]
    start = shaft.ops[0][1]
    # The connector was routed with space for a triangular marker. Fill
    # only this last segment and keep the route and native text together.
    a, b = shaft.ops[-1][1]
    angle = math.atan2(y - b, x - a)
    color = shaft.stroke
    layer.marks = [shaft]
    if neutral:
        for (cx, cy), name in [((x, y), "Arrowhead"), (start, "Source terminal")]:
            layer.oval(cx, cy, 3.8 * u, 3.8 * u, color, name=name)
    else:
        dx, dy = math.sin(angle) * 11 * u, -math.cos(angle) * 11 * u
        layer.path(
            "Arrowhead",
            line_ops([(x, y), (x + dx, y + dy), (x - dx, y - dy)]),
            stroke=color,
            width=4.6 * u,
        )
    layer.line([(a, b), (x, y)], color, shaft.width, name="Terminal stem")
    layer.marks.extend(copy)
    layer.frame = layer.bounds


def _draw(spec, key, theme, scale, steps):
    p = palette(theme)
    w, h = spec.canvas(1600)
    scene = Scene(w, h, spec.title, spec.mode == "poster")
    u = (min(1, max(h / 1620, 0.68)) if scene.poster else min(1, h / 740)) * scale
    members = {
        g.id: [c.id for c in spec.components if c.group == g.id] for g in spec.groups
    }
    nodes, focal, hub = _blocks(spec, members)
    design = Design(style=_STYLES[key], theme=theme, density=max(0.65, scale))
    sheet = Box(0, 0, w, h)
    scene.layer("ground", "extra", "").rect(sheet, p["paper"])
    body = (
        editorial.heading(scene, spec, p, u)
        if spec.print_title
        else sheet.grow(-35 * u)
    )
    body = _note(scene, spec, key, body, p, u)
    if steps:
        body = strip(scene, body, steps, p, u)
    if body.h <= 50 * u:
        raise ValueError(
            "No room for subjects. Shorten the heading or increase the figure height."
        )
    for g in spec.groups:
        scene.layer(g.id, "group", g.label)
    slots, headers = _cells(scene, spec, design, body, p, u, key, members, nodes, hub)
    if spec.mode == "plate":
        for k, slot in slots.items():
            b = slot.cell
            design.nodes[k] = Override(at=(b.cx / w, b.cy / h), size=(b.w / w, b.h / h))
    design.check(
        spec.model_copy(update={"groups": [g for g in spec.groups if members[g.id]]})
    )
    ports = {}
    # Emphasis comes from scale and position. Keep frames, titles and
    # scientific endpoints independent of the harness's ornamental styles.
    design = design.model_copy(update={"style": "current"})
    for c in spec.components:
        slot = slots[c.id]
        if not c.print_label:
            layer = scene.layer(c.id, "node", c.label)
            illustrate(c, layer, slot.cell.grow(-6 * u), p)
            layer.frame = art = layer.bounds
        else:
            if c.plot:
                slot.side = False
            hot = (c.id == focal if key == "focus" else c.emphasis) and not c.plot
            text_scale = 1
            if c.glyph == "none" and len(c.label) <= 12 and not c.detail:
                text_scale = (2.5 if hot else 1.8) if len(c.label) <= 5 else 1.35
            art = editorial.specimen(scene, c, slot, p, u, hot)
            if art is None:
                art = layout.place_node(
                    scene, c, slot, p, design, u * text_scale, c.group or "", hot
                )
        layer = scene.get(c.id)
        if slot.side and (key != "flow" or not members) and c.print_label:
            art = _center_side_copy(layer, slot, art)
        if key == "landscape" and not c.plot and any(m.ops for m in layer.marks):
            original = layer.marks
            layer.marks = []
            _grounding(layer, art, p, u)
            layer.marks.extend(original)
            layer.frame = layer.bounds
            art = union(m.box for m in layer.marks if m.ops)
        shared_output = (
            key == "panels"
            and not c.group
            and len(members) >= 2
            and not any(r.source == c.id for r in spec.relations)
        )
        anchor_art = (
            (key in ("flow", "landscape") or shared_output)
            and not slot.side
            and not scene.poster
            and spec.reading_direction in ("left-to-right", "right-to-left")
        )
        ports[c.id] = art if anchor_art else layer.frame
    if not headers:
        editorial.group_frames(scene, spec, members, p, u)
    else:
        for k, box in headers.items():
            scene.get(k).frame = box
    # A qualified label stays visible and receives a dashed shaft. Its stored
    # endpoints always follow the author. Never synthesize a relationship.
    edges = [
        r.model_copy(update={"kind": "optional"})
        if HEDGE.search(r.label) and r.kind == "flow"
        else r
        for r in spec.relations
    ]
    for i, edge in enumerate(edges, 1):
        color = (
            p["warm"] if edge.kind == "feedback" else mix(p["ink"], p["muted"], 0.64)
        )
        design.edges[f"edge-{i}"] = Route(
            color=color, width=0.72 if edge.kind == "optional" else 0.6
        )
    routing.connect(
        scene,
        spec.model_copy(update={"relations": edges}),
        design,
        p,
        ports,
        body,
        members,
        u,
    )
    if (
        spec.mode == "figure"
        and spec.relations
        and (
            (not members and len(nodes) >= 4)
            or any(measure(r.label, 19.5 * u, bold=True) > 150 * u for r in edges)
        )
    ):
        edge_copy.arrange(scene, ports, body, p, u, edges)
    else:
        _clear_edge_labels(scene, body, u, panels=key == "panels")
    _terminals(scene, spec, u)
    if key == "landscape":
        _plane(scene, body, p, u)
    return scene


def compose(
    spec: FigureSpec,
    layout_name: str,
    *,
    theme: str | None = None,
    style: Style | None = None,
    workflow: bool = False,
) -> Scene:
    """Compose just one view. Use the same default palette for all geometries."""
    if layout_name not in _STYLES:
        raise ValueError(
            f"Unknown layout {layout_name!r}. Choose from {', '.join(_STYLES)}."
        )
    theme = theme or "estuary"
    palette(theme)
    if style is not None:
        if style not in STYLES:
            raise ValueError(f"Unknown drawing style {style!r}.")
        spec = spec.model_copy(
            update={
                "components": [
                    c.model_copy(update={"glyph_style": style}) for c in spec.components
                ]
            }
        )
    spec, steps = split_workflow(spec)
    if workflow and not steps:
        raise ValueError("No cited workflow is available. Supply methods in the plan.")
    best, problem = None, None
    for scale in (1.0, 0.88, 0.74):
        try:
            scene = _draw(spec, layout_name, theme, scale, steps if workflow else [])
        except ValueError as exc:
            problem = exc
            continue
        errors = []
        metrics = geometry(scene, spec, errors, [])
        score = len(errors), metrics["crossings"]
        if score == (0, 0):
            return scene
        if best is None or score < best[0]:
            best = score, scene
    if best:
        # Keep an editable blocked draft. CLI records the exact geometry errors.
        return best[1]
    raise ValueError(f"{layout_name}: {problem}") from problem
