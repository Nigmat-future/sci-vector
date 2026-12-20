"""Editorial composition with rank-based, radial, free and poster placements."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .design import Design, Override
from .glyphs import auto_glyph, illustrate, palette
from .scene import Box, Scene, fit, mix, union
from .spec import FigureSpec


@dataclass
class Placement:
    cell: Box
    side: bool = False
    mirror: bool = False


def ranks(spec, members):
    """Longest-path ranks ignoring feedback. Stable input order breaks cycles."""
    keys = [c.id for c in spec.components]
    if not spec.relations:
        return [[n] for n in keys]
    parents = {k: set() for k in keys}
    for r in spec.relations:
        if r.kind == "feedback":
            continue
        for a in members.get(r.source, [r.source]):
            for b in members.get(r.target, [r.target]):
                if a != b:
                    parents[b].add(a)
    remaining = keys.copy()
    layers = []
    while remaining:
        ready = [i for i in remaining if not parents[i].intersection(remaining)]
        if not ready:
            ready = [remaining[0]]
        layers.append(ready)
        remaining = [i for i in remaining if i not in ready]
    return layers


def partition(keys, breaks):
    rows = [[]]
    for k in keys:
        if k in breaks:
            rows.append([])
        rows[-1].append(k)
    return rows


def offset_frames(places, scene, design):
    for key, v in design.nodes.items():
        pos = places[key]
        b = pos.cell
        x, y = (v.at[0] * scene.w, v.at[1] * scene.h) if v.at else b.center
        w, h = (v.size[0] * scene.w, v.size[1] * scene.h) if v.size else (b.w, b.h)
        pos.cell = Box(x - w / 2, y - h / 2, w, h)
    return places


def arrange(scene, spec, design, body, members, unit):
    style = design.style
    direct = spec.reading_direction
    keys = [c.id for c in spec.components]
    n = len(keys)
    vertical = direct in ("top-to-bottom", "bottom-to-top")
    back = direct in ("right-to-left", "bottom-to-top")
    places = {}
    if direct == "radial" and not design.row_breaks and n > 2:
        # Free the center for an explicitly emphasized hub.
        hub = next((c.id for c in spec.components if c.emphasis and n > 3), None)
        ring = [i for i in keys if i != hub]
        count = len(ring)
        w = body.w / (3.65 if hub else 3.1) * min(1, 7 / count)
        h = body.h / (3.28 if hub else 2.65) * min(1, 7 / count)
        if hub:
            places[hub] = Placement(
                Box(body.cx - w * 0.53, body.cy - h * 0.53, w * 1.06, h * 1.06)
            )
        for i, key in enumerate(ring):
            a = math.tau * i / count - math.pi / 2
            if style in ("focus", "ink"):
                a += math.pi / count
            x = body.cx + (body.w - w) / 2 * math.cos(a)
            y = body.cy + (body.h - h) / 2 * math.sin(a)
            places[key] = Placement(Box(x - w / 2, y - h / 2, w, h))
    else:
        layers = ranks(spec, members)
        long, short = (body.h, body.w) if vertical else (body.w, body.h)
        cap = max(3, math.floor(long / (188 * unit)))
        if design.row_breaks:
            layers = partition(keys, design.row_breaks)
            vertical = True
            long, short = body.h, body.w
        elif not vertical and len(layers) > cap and all(len(t) == 1 for t in layers):
            # Lay out a long sequence on successive lines, retaining order.
            k = math.ceil(n / math.ceil(n / cap))
            layers = [keys[i : i + k] for i in range(0, n, k)]
            vertical = True
            long, short = body.h, body.w
        if back:
            layers = list(reversed(layers))
        focal = next((c.id for c in spec.components if c.emphasis), keys[(n - 1) // 2])
        weights = [
            1.45 if (style == "focus" and focal in t and len(layers) > 1) else 1.0
            for t in layers
        ]
        step = long / sum(weights)
        start = body.y if vertical else body.x
        for col, tier in enumerate(layers):
            track = step * weights[col]
            slot = short / len(tier)
            pad = unit * (10 if members else 3)
            for j, key in enumerate(tier):
                cross = (body.x if vertical else body.y) + slot * (j + 0.5)
                if len(tier) == 1 and len(layers) > 1:
                    if style == "current":
                        cross += (
                            math.cos(col * math.pi)
                            * slot
                            * (0.075 if vertical else 0.128)
                        )
                    elif style == "orbit":
                        cross += (
                            math.cos(2 * math.pi * col / max(1, len(layers) - 1))
                            * slot
                            * 0.122
                        )
                    elif style == "focus":
                        cross += (0.046 if key == focal else -0.016) * slot
                side = (
                    vertical
                    and (slot > 1.85 * track)
                    and not (design.row_breaks and len(tier) > 1)
                )
                band = slot * (
                    0.73
                    if style in ("current", "orbit")
                    and len(tier) == 1
                    and len(layers) > 1
                    else 0.97
                )
                if vertical:
                    h = max(1, track - 2 * pad - (28 * unit if members else 0))
                    w = max(1, band - 2 * pad)
                    if side:
                        w = min(w, max(600 * unit, track * 3.65))
                    b = Box(cross - w / 2, start + (track - h) / 2, w, h)
                else:
                    h = max(
                        1,
                        band
                        - 2 * pad
                        - (30 * unit if members and len(tier) > 1 else 0),
                    )
                    w = max(1, track - 2 * pad)
                    b = Box(start + (track - w) / 2, cross - h / 2, w, h)
                places[key] = Placement(
                    b,
                    side,
                    side
                    and (style == "current" or (style == "orbit" and col % 2 == 1)),
                )
            start += track
    return offset_frames(places, scene, design)


def heading(scene, spec, design, p, u):
    w, h = scene.w, scene.h
    margin = w * (0.05 if scene.poster else 0.039)
    working = w - 2 * margin
    middle = design.style in ("focus", "ink")
    align = "center" if middle else "left"
    ax = w / 2 if middle else margin
    face = design.title_face or (
        "serif" if design.style in ("folio", "current", "ink", "orbit") else "sans"
    )
    top = scene.layer("heading", "title", spec.title)
    y = min(0.051 * h, u * (76 if scene.poster else 48))
    if spec.kicker:
        size = (25 if scene.poster else 18) * u
        lines, sz = fit(
            spec.kicker, working - 80 * u, 40 * u, size, size * 0.78, bold=True
        )
        if not middle:
            top.line(
                [(margin, y + sz * 0.54), (margin + 49 * u, y + sz * 0.54)],
                p["accent"],
                4 * u,
                name="Section rule",
            )
        y = (
            top.paragraph(
                lines,
                ax if middle else ax + 67 * u,
                y,
                sz,
                p["accent"],
                True,
                align=align,
                name="Section",
            )
            + 14 * u
        )
    size = (76 if scene.poster else 56) * u
    if len(spec.title) < 42 and not scene.poster:
        size = 61 * u
    if spec.mode == "plate":
        size = 100 * u
    lines, sz = fit(
        spec.title,
        working * 0.997,
        (2.15 if scene.poster or w < h else 1.7) * size,
        size,
        size * 0.57,
        face,
        True,
        1.09,
    )
    y = top.paragraph(lines, ax, y, sz, p["ink"], True, face, align, "Title", 1.09)
    if spec.subtitle:
        sz = (30 if scene.poster else 25) * u
        lines, sz = fit(spec.subtitle, working, sz * 2.5, sz, sz * 0.75)
        y = top.paragraph(
            lines, ax, y + u * 12, sz, p["muted"], align=align, name="Subtitle"
        )
    y += u * (34 if scene.poster else 26)
    if design.style in ("folio", "ledger", "ink") or scene.poster:
        top.line(
            [(margin, y), (w - margin, y)],
            mix(p["paper"], p["ink"], 0.32),
            1.45 * u,
            name="Title rule",
        )
    top.frame = top.bounds
    bottom = h - min(h * 0.052, (68 if scene.poster else 40) * u)
    if spec.footer:
        foot = scene.layer("caption", "legend", spec.footer)
        size = (23 if scene.poster else 19) * u
        ll, fs = fit(spec.footer, working - 32 * u, 2.6 * size, size, size * 0.76)
        bottom -= fs * len(ll) * 1.17
        foot.paragraph(
            ll, margin + 24 * u, bottom, fs, p["muted"], align="left", name="Caption"
        )
        foot.oval(
            margin + 6 * u, bottom + fs * 0.55, 5.2 * u, 5.2 * u, p["warm"], name="Key"
        )
        bottom -= u * 18
        foot.line(
            [(margin, bottom), (w - margin, bottom)],
            mix(p["paper"], p["ink"], 0.24),
            1.2 * u,
            name="Caption rule",
        )
        foot.frame = foot.bounds
        bottom -= 12 * u
    y += u * (44 if spec.groups else 12)
    return Box(margin, y, working, bottom - y)


def poster_rows(scene, spec, design, body, unit):
    keys = [c.id for c in spec.components]
    n = len(keys)
    if design.row_breaks:
        rows = partition(keys, design.row_breaks)
    else:
        count = (
            1 if design.style in ("folio", "ink") and n <= 5 and body.h > body.w else 2
        )
        if body.w > 1.45 * body.h:
            count = 3
        if n >= 7:
            count = max(count, 2)
        if n <= 2 and body.h >= body.w:
            count = 1
        rows = [keys[i : i + count] for i in range(0, n, count)]
        if design.style in ("focus", "orbit") and n >= 3 and n % count == 1:
            rows = [keys[:1]] + [keys[i : i + count] for i in range(1, n, count)]
    places = {}
    gap = 36 * unit
    dy = body.h / len(rows)
    for j, row in enumerate(rows):
        dx = body.w / len(row)
        for i, key in enumerate(row):
            slot = Box(
                body.x + i * dx + gap * 0.5,
                body.y + dy * j + gap * 0.67,
                dx - gap,
                dy - gap * 1.34,
            )
            side = slot.w > 1.46 * slot.h
            places[key] = Placement(
                slot, side, side and (j % 2 == 1 if design.style != "ink" else True)
            )
    return offset_frames(places, scene, design)


def place_node(scene, c, place, p, design, u, owner, hot):
    slot = place.cell
    style = design.style
    node = scene.layer(c.id, "node", c.label, slot, owner=owner)
    subj = design.subject(c)
    option = design.nodes.get(c.id, Override())
    local = {**p, **{k: v.lstrip("#").upper() for k, v in option.colors.items()}}
    has_art = bool(c.plot) or auto_glyph(subj) != "none"
    poster = scene.poster
    side = place.side and has_art
    # A common type scale keeps a row coherent while accommodating long terms.
    title = (42 if poster else 30) * u
    detail = (29 if poster else 22) * u
    if hot and style == "focus":
        title *= 1.12
    if not poster and slot.h < u * 295:
        title *= 0.89
        detail *= 0.89
    gap = u * (32 if poster else 18)
    fraction = 0.39 if poster else 0.34
    maxw = slot.w * (1 - fraction) - gap if side else slot.w * 0.933
    maxh = slot.h * (0.94 if side or not has_art else (0.54 if poster else 0.48))
    ty = title * 0.68
    face = (
        "serif" if poster and style in ("folio", "current", "ink", "orbit") else "sans"
    )
    label, ls = fit(
        c.label,
        maxw,
        min(maxh * (0.55 if c.detail else 1), 2.65 * title),
        title,
        ty,
        face,
        True,
    )
    th = ls * len(label) * 1.16
    mid = (u * (14 if poster else 9)) if c.detail else 0
    copy, cs = fit(
        c.detail,
        maxw,
        maxh - th - mid,
        detail,
        detail * (0.74 if poster else 0.75),
        leading=1.25,
    )
    total = th + mid + len(copy) * cs * 1.25
    if side:
        size = min(slot.h * 0.94, slot.w * fraction) * design.density
        ax = (
            slot.right - slot.w * fraction * 0.5
            if place.mirror
            else slot.x + slot.w * fraction * 0.5
        )
        ay = slot.cy
        x = slot.x if place.mirror else slot.x + slot.w * fraction + gap
        align = "left"
        y = slot.cy - total / 2
    else:
        headroom = slot.h - total - gap
        ratio = 0.84 if poster else (0.815 if hot else 0.72)
        if style == "ink":
            ratio *= 0.91
        size = min(slot.w * ratio, headroom * 0.94) * design.density if has_art else 0
        if not has_art:
            gap = 0
        ax = slot.cx
        ay = slot.cy - (total + gap) / 2
        x = slot.cx
        y = ay + size / 2 + gap
        align = "center"
    art = None
    if has_art:
        if size < 28 * u:
            raise ValueError(
                f"{c.id}: insufficient space for the illustration. Shorten copy or split rows."
            )
        size *= option.scale
        if not side:
            ay = slot.cy - (total + gap) / 2
            y = ay + size / 2 + gap
            if not poster and style in ("folio", "ledger", "ink") and slot.h >= 350 * u:
                # Align adjacent first baselines. Reserve two lines of detail
                # without changing the height of the art when a word wraps.
                reserved = title * 1.16 + (mid + detail * 2.5 if c.detail else 0)
                common = (
                    min(
                        slot.w * (0.655 if style == "ink" else 0.72),
                        max(0, slot.h - reserved - gap) * 0.89,
                    )
                    * design.density
                )
                if total <= reserved + 2 * u and common > 55 * u:
                    y = slot.cy + (common + gap - reserved) / 2
                    if option.scale == 1 and (not hot or common > size * 0.87):
                        size = common
                    ay = y - gap - size * 0.5
        footprint = Box(ax - size / 2, ay - size / 2, size, size)
        if hot and style == "focus":
            node.oval(
                ax,
                ay,
                size * 0.545,
                size * 0.545,
                mix(local["paper"], local["accent"], 0.105),
                name="Spotlight",
            )
            node.oval(
                ax,
                ay,
                size * 0.54,
                size * 0.54,
                None,
                mix(local["paper"], local["accent"], 0.37),
                1.2 * u,
                name="Rim",
            )
        if c.plot:
            from .plots import dots

            width = (slot.w * fraction if side else slot.w * 0.91) * option.scale
            dots(
                node,
                Box(ax - width / 2, ay - size * 0.5, width, size),
                c.plot,
                local,
                u,
                poster,
            )
        else:
            illustrate(subj, node, footprint, local)
        node.rotate_art((ax, ay), option.angle, option.alpha)
        art = node.bounds
    if style == "ledger" and has_art and not side:
        dx = 20 * u
        node.line(
            [(x - dx, y - u * 7), (x + dx, y - u * 7)],
            local["accent"],
            3 * u,
            name="Key",
        )
    tail = node.paragraph(label, x, y, ls, local["ink"], True, face, align, "Label")
    node.paragraph(
        copy,
        x,
        tail + mid,
        cs,
        local["muted"],
        align=align,
        name="Detail",
        leading=1.25,
    )
    node.frame = node.bounds
    # Use the graphic as a port in a horizontal flow. Vertically stacked
    # diagrams and posters route around both the graphic and its caption.
    return art or node.bounds


def group_frames(scene, spec, members, p, u):
    for item in spec.groups:
        block = scene.get(item.id)
        extent = union(scene.get(n).bounds for n in members[item.id])
        top = extent.y - u * 36
        left = extent.x - u * 7
        w = extent.w + 14 * u
        lines, fs = fit(item.label, w, 27 * u, 20 * u, 15 * u, bold=True)
        block.paragraph(
            lines, left, top, fs, p["accent"], True, align="left", name="Group label"
        )
        block.line(
            [(left, top + 26 * u), (left + w, top + 26 * u)],
            mix(p["paper"], p["accent"], 0.54),
            1.5 * u,
            name="Group rule",
        )
        block.frame = union([block.bounds, extent]).grow(3 * u)


def draw(spec: FigureSpec, design: Design):
    from .routing import connect

    design.check(spec)
    w, h = spec.canvas(1600)
    scene = Scene(w, h, spec.title, spec.mode == "poster")
    unit = min(1, h / 740) if not scene.poster else min(1, max(h / 1620, 0.68))
    p = palette(design.theme, design.colors)
    scene.layer("ground", "extra", "").rect(Box(0, 0, w, h), p["paper"])
    if design.atmosphere == "fluid":
        from .sculpt import atmosphere

        atmosphere(scene.get("ground"), w, h, p)
    body = (
        heading(scene, spec, design, p, unit) if spec.print_title else Box(0, 0, w, h)
    )
    if spec.mode == "plate":
        ports = {}
        for c in sorted(spec.components, key=lambda item: design.nodes[item.id].plane):
            opt = design.nodes[c.id]
            x, y = opt.at[0] * w, opt.at[1] * h
            width, height = opt.size[0] * w, opt.size[1] * h
            b = Box(x - width / 2, y - height / 2, width, height)
            if c.print_label:
                ports[c.id] = place_node(
                    scene, c, Placement(b), p, design, unit, "", False
                )
                scene.get(c.id).plane = opt.plane
            else:
                layer = scene.layer(c.id, "node", c.label, b, plane=opt.plane)
                local = {
                    **p,
                    **{k: v.lstrip("#").upper() for k, v in opt.colors.items()},
                }
                s = min(width, height) * opt.scale
                illustrate(
                    design.subject(c), layer, Box(x - s / 2, y - s / 2, s, s), local
                )
                layer.rotate_art((x, y), opt.angle, opt.alpha)
                layer.frame = layer.bounds
                ports[c.id] = layer.frame
        connect(scene, spec, design, p, ports, body, {}, unit)
        return scene
    if body.h < unit * 100:
        raise ValueError(
            "No room below the heading. Shorten copy or change aspect_ratio."
        )
    members, owners = design.members(spec)
    for g in spec.groups:
        scene.layer(g.id, "group", g.label)
    places = (
        poster_rows(scene, spec, design, body, unit)
        if scene.poster
        else arrange(scene, spec, design, body, members, unit)
    )
    arts = {}
    focal = next(
        (c.id for c in spec.components if c.emphasis),
        spec.components[(len(spec.components) - 1) // 2].id,
    )
    for c in spec.components:
        art = place_node(
            scene,
            c,
            places[c.id],
            p,
            design,
            unit,
            owners.get(c.id, ""),
            c.emphasis or (design.style == "focus" and c.id == focal),
        )
        horizontal = spec.reading_direction in ("left-to-right", "right-to-left")
        arts[c.id] = (
            art
            if horizontal and not scene.poster and not design.row_breaks
            else scene.get(c.id).frame
        )
    group_frames(scene, spec, members, p, unit)
    connect(scene, spec, design, p, arts, body, members, unit)
    return scene
