"""Place the layers along one axis, order them, paint them and label them."""

from __future__ import annotations

import math
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from multiprocessing import get_context

import cv2
import numpy as np
from harness.scene import Box, Scene, measure, wrap
from scipy.ndimage import maximum_filter1d
from structures.cif import StructureError
from structures.shapes import band, curves

from . import forms
from .forms import Dome, Form, Lump, Membrane, Tubes
from .paint import EMPTY, PAPER, Sheet, stamp

INK, FAINT, HOT = "2B3A42", "66706F", "9C3A24"
TALL, WIDE = 1500, 780  # The largest drawing, in page units.
GAP = 34  # Clear space between neighbours along the axis.
MARGIN = 84


@dataclass
class Note:
    head: str
    text: str
    at: str  # Key of a layer or of one form.
    start: tuple | None = None  # Page position of the leader, found if not given.
    hot: bool = False


@dataclass
class Tier:
    """Forms that move together."""

    key: str
    label: str
    forms: list[Form]
    detail: str = ""
    lift: float | None = None  # Angstroms along the axis when fully apart.


@dataclass
class Stack:
    title: str
    tiers: list[Tier]  # From the top of the page to the bottom.
    notes: list[Note] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    drawn: str = ""  # What is measured and what is illustrative.
    checks: dict = field(default_factory=dict)
    elevation: float = 31.0
    azimuth: float = 12.0
    sheet: Sheet | None = None  # A fixed page, otherwise found from the layers.
    base: float = 0.0  # Page height of the lowest layer on a fixed page.
    order: list[str] | None = None  # A fixed drawing order of the forms.
    guides: list | None = None  # Pairs of layers joined by dashed lines.
    label_x: float | None = None
    bar: tuple | None = None

    def forms(self):
        return [(t, f) for t in self.tiers for f in t.forms]


def source(model, role):
    return dict(
        pdb=model.id,
        title=model.title,
        doi=model.doi,
        source=f"https://files.rcsb.org/download/{model.id}.cif",
        role=role,
    )


def thin(xyz, size, most=9000):
    """A coarse stand-in for a cloud, for layout and drawing order only."""
    size = np.broadcast_to(np.asarray(size, float), len(xyz))
    step = 3.0
    while len(xyz) > most:
        _, keep = np.unique(np.floor(xyz / step), axis=0, return_index=True)
        if len(keep) <= most or step > 60:
            return xyz[keep], np.maximum(size[keep], step * 0.8)
        step *= 1.3
    return xyz, size


# ---------------------------------------------------------------- layout


class Profile:
    """Upper and lower page edge of one layer for every column."""

    def __init__(self, view, tier, lo, hi, count=240):
        self.top, self.low = np.full(count, np.inf), np.full(count, -np.inf)
        step = (hi - lo) / count
        for f in tier.forms:
            for _, xyz, size in f.nodes()[:1]:
                xyz, size = thin(xyz, size, 20000)
                page, _ = view.see(xyz, 0)
                at = np.clip(((page[:, 0] - lo) / step).astype(int), 0, count - 1)
                top, low = np.full(count, np.inf), np.full(count, -np.inf)
                size = size * view.scale
                np.minimum.at(top, at, page[:, 1] - size)
                np.maximum.at(low, at, page[:, 1] + size)
                span = 2 * math.ceil(np.median(size) / step) + 1
                self.top = np.minimum(self.top, -maximum_filter1d(-top, span))
                self.low = np.maximum(self.low, maximum_filter1d(low, span))
        self.used = np.isfinite(self.top)


def arrange(stack, spread):
    """Choose the scale, the distance between layers and the page."""
    view = Sheet(1, 1, 0.0, 1.0, stack.elevation, stack.azimuth)
    spans = []
    for t, f in stack.forms():
        xyz, size = thin(*f.cloud())
        page, _ = view.see(xyz, 0)
        spans += [page[:, 0].min() - np.max(size), page[:, 0].max() + np.max(size)]
    lo, hi = min(spans), max(spans)
    found = [Profile(view, t, lo, hi) for t in stack.tiers]
    need = np.full((len(found), len(found)), -np.inf)
    for i, a in enumerate(found):
        for j in range(i + 1, len(found)):
            b = found[j]
            both = a.used & b.used
            if both.any():
                need[i, j] = (a.low[both] - b.top[both]).max()

    def levels(scale):
        out = [0.0]
        for j in range(1, len(found)):
            out.append(
                max(max(out[i] + need[i, j] * scale + GAP for i in range(j)), out[-1])
            )
        return np.array(out)

    # The shadow of the lowest layer needs room too.
    xyz = np.vstack([thin(*f.cloud())[0] for f in stack.tiers[-1].forms])
    fall = (xyz[:, 2] - xyz[:, 2].min()) / view.sun[2]
    shade = view.see(xyz - fall[:, None] * view.sun, 0)[0][:, 1].max()

    def extent(at, scale):
        top = min(y + p.top[p.used].min() * scale for y, p in zip(at, found))
        low = max(y + p.low[p.used].max() * scale for y, p in zip(at, found))
        return top, max(low, at[-1] + shade * scale + 16)

    scale = min(WIDE / (hi - lo), 6.0)
    for _ in range(12):
        top, low = extent(levels(scale), scale)
        if low - top <= TALL:
            break
        scale *= max(0.6, (TALL / (low - top)) ** 1.1)
    # Lifts are the distance from the assembled position, so the lowest layer stays.
    at = levels(scale)
    rise = scale * math.cos(math.radians(stack.elevation))
    lifts = [
        t.lift if t.lift is not None else (at[-1] - y) / rise
        for t, y in zip(stack.tiers, at)
    ]
    at = np.array([-v * spread * rise for v in lifts])
    top, low = extent(at, scale)
    height = max(620, round(low - top + 2 * MARGIN + 40))
    base = round(MARGIN - top + max(0, (height - (low - top + 2 * MARGIN + 40)) / 2), 1)
    sheet = Sheet(
        1200,
        height,
        round(MARGIN - lo * scale, 1),
        scale,
        stack.elevation,
        stack.azimuth,
    )
    return sheet, base, lifts


# ---------------------------------------------------------------- order


@dataclass
class Node:
    tier: int
    form: Form
    part: str
    xyz: np.ndarray
    size: np.ndarray
    level: float = 0.0
    over: list = field(default_factory=list)  # (node, page area in front)

    @property
    def key(self):
        return self.form.key + ("-" + self.part if self.part else "")


def seen(sheet, nodes, levels, k):
    """A small depth buffer for every node on the shared page."""
    out, steep = [], math.tan(math.radians(sheet.elevation))
    for n in nodes:
        page, z = sheet.see(n.xyz, levels[n.tier])
        z = z - levels[n.tier] * steep  # A lifted layer also comes nearer.
        x, y, z = page[:, 0] * k, page[:, 1] * k, z * k
        r = np.maximum(n.size * sheet.scale * k, 0.75)
        a, b = int(x.min() - r.max()) - 1, int(y.min() - r.max()) - 1
        w, h = int(x.max() + r.max()) + 2 - a, int(y.max() + r.max()) + 2 - b
        top = np.full((h, w), EMPTY, np.float32)
        keep = np.ones(len(x), bool)
        if n.part:
            turn = n.form.side(sheet, n.xyz)
            keep = turn >= 0 if n.part == "near" else turn < 0
        stamp(top, x[keep] - a, y[keep] - b, z[keep], r[keep])
        out.append((a, b, top))
    return out


def votes(plates, k):
    """Page area where node i lies in front of node j."""
    n = len(plates)
    wins = np.zeros((n, n))
    for i in range(n):
        a, b, p = plates[i]
        for j in range(i):
            c, d, q = plates[j]
            x, y = max(a, c), max(b, d)
            r, s = (
                min(a + p.shape[1], c + q.shape[1]),
                min(b + p.shape[0], d + q.shape[0]),
            )
            if x >= r or y >= s:
                continue
            u, v = p[y - b : s - b, x - a : r - a], q[y - d : s - d, x - c : r - c]
            both = (u > EMPTY / 2) & (v > EMPTY / 2)
            wins[i, j] = (both & (u >= v)).sum()
            wins[j, i] = (both & (v > u)).sum()
    return wins / k**2


def sort(wins, depth, tier):
    """Back to front, with the least area drawn against its true depth.

    Parts that do not meet can go in any order, so each layer stays together.
    """
    left, out = sorted(range(len(depth)), key=lambda i: depth[i]), []
    while left:
        wrong = np.array([wins[i, left].sum() for i in left])
        free = [i for i, w in zip(left, wrong) if w <= wrong.min() + 0.5]
        same = [i for i in free if out and tier[i] == tier[out[-1]]]
        best = (same or free)[0]
        out.append(best)
        left.remove(best)
    # Take one part out at a time and put it back where it does the least harm.
    for _ in range(40):
        moved = False
        for i in list(out):
            at = out.index(i)
            rest = out[:at] + out[at + 1 :]
            before = np.r_[0, np.cumsum(wins[rest, i])]
            after = np.r_[np.cumsum(wins[i, rest][::-1])[::-1], 0]
            cost = before + after
            if cost[at] <= cost.min() + 0.5:
                continue
            spots = np.flatnonzero(cost <= cost.min() + 0.5)
            kin = [
                q
                for q in spots
                if (q and tier[rest[q - 1]] == tier[i])
                or (q < len(rest) and tier[rest[q]] == tier[i])
            ]
            q = int(kin[0] if kin else spots[0])
            out = [*rest[:q], i, *rest[q:]]
            moved = True
        if not moved:
            break
    return out


def misplaced(wins, order):
    """Share of the overlaps that one fixed order draws the wrong way round."""
    rank = np.argsort(order)
    wrong = wins[rank[:, None] < rank[None]].sum()
    return round(float(wrong / max(1.0, wins.sum())), 4)


def sequence(stack, sheet, levels, closed):
    """Every node from back to front, with the forms that must show through it."""
    nodes = []
    for t, tier in enumerate(stack.tiers):
        for f in tier.forms:
            for part, xyz, size in f.nodes():
                nodes.append(Node(t, f, part, *thin(xyz, size), levels[t]))
    if len({n.key for n in nodes}) != len(nodes):
        raise StructureError("Two parts share one name.")
    if stack.order:
        rank = {key: i for i, key in enumerate(stack.order)}
        return sorted(nodes, key=lambda n: rank[n.key])
    k = min(0.6, 420 / max(sheet.w, sheet.h))
    now = votes(seen(sheet, nodes, levels, k), k)
    layer = np.array([n.tier for n in nodes])
    apart = layer[:, None] != layer[None]
    wins = now.copy()
    if closed is not None:
        # Layers rarely meet on this page, so their order also has to serve the closed
        # stack. Inside a layer nothing moves, and a wrong overlap is cut away.
        shut = votes(seen(sheet, nodes, closed, k), k) * apart
        wins = np.where(apart, 3 * now + shut, 0.4 * now)
    for i, a in enumerate(nodes):
        for j, b in enumerate(nodes):
            if a.tier != b.tier or not isinstance(b.form, Membrane):
                continue
            if isinstance(a.form, Membrane) or wins[i, j] + wins[j, i] == 0:
                continue
            # Proteins stay whole. The membrane opens where they stand.
            behind = b.form.side(sheet, a.xyz).mean() < 0
            if b.part != "far" or behind:
                wins[j, i] += wins[i, j] + 1
                wins[i, j] = 0
    depth = [(n.tier, float((n.xyz @ sheet.near).mean())) for n in nodes]
    depth = [d - 1e4 * t for t, d in depth]
    out = sort(wins, depth, layer)
    if closed is not None:
        stack.checks["closed area out of order"] = misplaced(shut, out)
    for a, i in enumerate(out):
        for j in out[a + 1 :]:
            if nodes[i].form is not nodes[j].form and now[i, j] > 25:
                nodes[j].over.append((nodes[i], now[i, j]))
    return [nodes[i] for i in out]


# ---------------------------------------------------------------- scene


def workers_pool(count):
    """Fresh processes on every system, since OpenCV does not survive a fork."""
    return ProcessPoolExecutor(count, mp_context=get_context("spawn"))


def paint(job):
    form, sheet, level, k, options = job
    cv2.setNumThreads(1)
    shade = options.pop("shade", None)
    if shade:
        membrane, at, points, lift = shade
        options["shades"] = membrane.cast(sheet, at, k, points, lift)
    return form.draw(sheet, level, k, **options)


def bulk(tier):
    """Everything in a layer that can throw a shadow on the one below."""
    parts = [f.cloud() for f in tier.forms if isinstance(f, (Lump, Tubes))]
    if not parts:
        return None
    xyz = np.vstack([p for p, _ in parts])
    size = np.concatenate([np.broadcast_to(r, len(p)) for p, r in parts])
    xyz, size = thin(xyz, size, 60000)
    return xyz, np.maximum(size, 5.0)


def build(stack, *, spread=1.0, k=1.5, workers=4, labels=True, frame=None):
    """Draw the stack. `spread` 0 closes it and 1 opens it fully.

    `frame` holds a sheet, the page height of the lowest layer and the lift of every
    layer, so a closed drawing can lie on the page of an open one.
    """
    if frame:
        sheet, base, lifts = frame
    elif stack.sheet:
        sheet, base = stack.sheet, stack.base
        lifts = [t.lift for t in stack.tiers]
    else:
        sheet, base, lifts = arrange(stack, spread)
    levels = [base - sheet.rise * v * spread for v in lifts]
    closed = [base] * len(levels) if spread > 0 else None
    nodes = sequence(stack, sheet, levels, closed)
    where = {f.key: (i, f) for i, t in enumerate(stack.tiers) for f in t.forms}
    jobs, clouds = [], [bulk(t) for t in stack.tiers]
    for n in nodes:
        options = {}
        if n.part:
            options["part"] = n.part
        if n.over:
            options["over"] = []
            for o, _ in n.over:
                xyz, size = thin(*o.form.cloud(), 60000)
                lift = (lifts[o.tier] - lifts[n.tier]) * spread
                options["over"].append((xyz + [0, 0, lift], size))
        if isinstance(n.form, (Dome, Membrane)) and n.tier and clouds[n.tier - 1]:
            lift = (lifts[n.tier - 1] - lifts[n.tier]) * spread
            options["above"] = (*clouds[n.tier - 1], lift)
        on = getattr(n.form, "on", "")
        if on and spread > 0:
            t, membrane = where[on]
            lift = (lifts[n.tier] - lifts[t]) * spread
            options["shade"] = (membrane, levels[t], n.form.cloud()[0], lift)
        jobs.append((n.form, sheet, levels[n.tier], k, options))
    with workers_pool(workers) as pool:
        shadow = pool.submit(ground, sheet, levels[-1], k, stack.tiers[-1])
        done = list(pool.map(paint, jobs))
        shadow = shadow.result()
    scene = Scene(sheet.w, sheet.h, stack.title)
    scene.layer("ground", "ground", "Paper").rect(Box(0, 0, sheet.w, sheet.h), PAPER)
    scene.sheet, scene.levels, scene.lifts = sheet, levels, lifts
    scene.tier = {}
    put(scene, shadow, "", len(levels) - 1)
    if labels and spread > 0.5:
        guide(scene, stack, nodes)
    for n, groups in zip(nodes, done):
        put(scene, groups, n.part, n.tier)
    if labels:
        notes(scene, stack, nodes, spread)
    return scene


def ground(sheet, level, k, tier):
    cv2.setNumThreads(1)
    casters, low = [], []
    for f in tier.forms:
        xyz, size = f.cloud()
        low.append((xyz[:, 2] - (0 if isinstance(f, Tubes) else size)).min())
        size = 8.5 if isinstance(f, Tubes) else np.maximum(size, 5.0)
        casters.append((xyz, size, 2.2))
    drop = 14 if isinstance(tier.forms[0], Tubes) else 12 / sheet.scale
    return forms.floor(sheet, level, k, casters, min(low) - drop)


def put(scene, groups, part, tier):
    for key, role, label, marks in groups:
        if marks:
            key = "node-" + key + ("-" + part if part else "")
            if part:
                label += f", {part} side"
            layer = scene.layer(key, role, label, plane=len(scene.layers))
            for name, ops, fill, alpha in marks:
                layer.path(name, ops, fill, opacity=alpha)
            layer.frame = layer.bounds
            scene.tier[key] = tier


# ---------------------------------------------------------------- labels


def rule(layer, line, width=0.9, colour="8A8F88", name="Leader"):
    """A hairline as a filled shape, so it keeps its weight when a group is resized."""
    layer.path(name, curves([band(np.array(line, float), width)], 0), colour)


def guide(scene, stack, nodes):
    """Dashed lines join the edges of neighbours that fit into each other."""
    layer = scene.layer(
        "node-guides", "surface", "Assembly guides", plane=len(scene.layers)
    )
    if stack.guides is not None:
        lines = stack.guides
    else:
        sheet, lines = scene.sheet, []
        box = [Profile(sheet, t, 0, sheet.w, 400) for t in stack.tiers]
        step = sheet.w / 400
        for i, (a, b) in enumerate(zip(box, box[1:])):
            both = np.flatnonzero(a.used & b.used)
            if len(both) < 8:
                continue
            inset = max(2, len(both) // 24)
            for c in (both[inset], both[-1 - inset]):
                top, end = scene.levels[i] + a.low[c], scene.levels[i + 1] + b.top[c]
                lines.append(((c + 0.5) * step, top + 7, end - 7))
    for x, y, end in lines:
        while y < end - 3:
            rule(layer, ((x, y), (x, min(y + 9, end))), 1.0, "A9A696", "Guide")
            y += 15
    if layer.marks:
        layer.frame = layer.bounds
    else:
        scene.layers.remove(layer)


def visible(scene, nodes, k):
    """Which node shows at every point of the page."""
    ids = np.zeros((math.ceil(scene.h * k), math.ceil(scene.w * k)), np.int32)
    for i, (a, b, top) in enumerate(seen(scene.sheet, nodes, scene.levels, k)):
        x, y = max(a, 0), max(b, 0)
        part = top[y - b : ids.shape[0] - b, x - a : ids.shape[1] - a] > EMPTY / 2
        ids[y : y + part.shape[0], x : x + part.shape[1]][part] = i + 1
    return ids


def notes(scene, stack, nodes, spread):
    k = 0.5
    ids = visible(scene, nodes, k)
    right = np.where((ids > 0).any(1), ids.shape[1] - (ids > 0)[:, ::-1].argmax(1), 0)
    want = stack.notes or [Note(t.label, t.detail, t.key) for t in stack.tiers]
    if spread < 0.5:
        want = []
    rows = []
    for n in want:
        own = {
            i + 1
            for i, node in enumerate(nodes)
            if n.at in (node.form.key, stack.tiers[node.tier].key)
        }
        mask = np.isin(ids, list(own))
        if n.start:
            rows.append([n, n.start[1], n.start, None])
        elif mask.any():
            rows.append([n, None, None, mask])
    spots = []
    for n, y, start, mask in rows:
        if start is None:
            # A level line from the edge of the part must not cross another part.
            free = np.flatnonzero(
                mask.any(1) & (mask.shape[1] - mask[:, ::-1].argmax(1) == right)
            )
            lines = np.flatnonzero(mask.any(1))
            middle = (np.arange(mask.shape[0]) * mask.sum(1)).sum() / mask.sum()
            pool = free if len(free) else lines
            # Stay off the thin top and bottom edges of a part.
            thick = mask.sum(1)[pool] > 0.3 * mask.sum(1).max()
            pool = pool[thick] if thick.any() else pool
            y = pool[np.abs(pool - middle).argmin()]
            x = mask.shape[1] - mask[y, ::-1].argmax() - 1
            start = (x / k - 7, (y + 0.5) / k)
            y = start[1]
        spots.append([n, y, start])
    spots.sort(key=lambda s: s[1])
    fixed = bool(stack.sheet)
    text = []
    for n, y, start in spots:
        heads = wrap(n.head, 292, 20, "serif")
        lines = wrap(n.text, 292, 13.5) if n.text else []
        text.append((heads, lines, 12 + 23.2 * (len(heads) - 1) + 17 * len(lines)))
    at = [y for _, y, _ in spots]
    if not fixed:
        for _ in range(200):  # Push crowded labels apart, and keep them on the page.
            for i in range(len(at) - 1):
                over = at[i] + text[i][2] + 30 - at[i + 1]
                if over > 0:
                    at[i] -= over / 2
                    at[i + 1] += over / 2
            at = [min(max(y, 30), scene.h - 30 - t[2]) for y, t in zip(at, text)]
    x = stack.label_x
    if x is None:
        reach = [0.0]
        for y, t, (_, _, start) in zip(at, text, spots):
            a, b = sorted((y, start[1]))
            reach.append(
                right[int(max(0, a - 16) * k) : int((b + t[2] + 8) * k) + 1].max() / k
            )
        x = max(reach) + 48
    for i, ((n, _, start), y, (heads, lines, _)) in enumerate(zip(spots, at, text)):
        key = "node-note-" + (
            n.at if [s[0].at for s in spots].count(n.at) == 1 else f"{n.at}-{i}"
        )
        layer = scene.layer(key, "note", n.head, plane=len(scene.layers))
        tone = HOT if n.hot else INK
        end = (x - 12, y)
        if abs(y - start[1]) < 1.5:
            rule(layer, (start, end), 1.0, tone)
        else:
            bend = (x - 30, start[1])
            rule(layer, (start, bend), 1.0, tone)
            rule(layer, (bend, end), 1.0, tone)
        layer.oval(*start, 2.6, 2.6, tone, name="Leader end")
        for j, line in enumerate(heads):
            layer.text(line, x, y + 23.2 * j, 20, tone, family="serif", align="left")
        y += 23.2 * (len(heads) - 1)
        for j, line in enumerate(lines):
            layer.text(line, x, y + 23 + 17 * j, 13.5, FAINT, align="left")
        layer.frame = layer.bounds
    if not fixed:
        width = max(
            [measure(s, 20, "serif") for h, _, _ in text for s in h]
            + [measure(s, 13.5) for _, d, _ in text for s in d]
            + [0]
        )
        full = x + width + 60 if spots else right.max() / k + MARGIN
        scene.w = round(max(full, scene.h / 2.95, 520))
        page = scene.layers[0]
        page.marks.clear()
        page.rect(Box(0, 0, scene.w, scene.h), PAPER)
    scale(scene, stack)


def scale(scene, stack):
    s = scene.sheet.scale
    if stack.bar:
        x, y, long = stack.bar
    else:
        long = next(v for v in (1000, 500, 200, 100, 50, 20, 10) if v * s < 150)
        x, y = MARGIN - 20, scene.h - 64
    name = f"{long / 10:g} nm"
    bar = scene.layer("node-scale", "note", name, plane=len(scene.layers))
    rule(bar, ((x, y), (x + long * s, y)), 2.2, INK, "Scale")
    bar.text(name, x, y + 20, 13.5, FAINT, align="left")
    bar.frame = bar.bounds
