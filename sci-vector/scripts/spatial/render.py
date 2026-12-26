"""A common light pass, camera depth pass and editable vector paint pass."""

from __future__ import annotations

from contextvars import copy_context
from dataclasses import replace
from types import SimpleNamespace

import cv2
import numpy as np
from exploded.paint import outline, smooth
from harness.jobs import checkpoint
from harness.scene import Box, Layer, Scene, mix

from .depth import EMPTY, Surface, regions, surfaces
from .geometry import View, frame, rim_heads, transform, unit, world_objects
from .visibility import DRAFT_SIZE, inspect_view

MAX_SAMPLE_BYTES = 64 * 1024**2
# Keep the lamp projection's temporary coordinates independent of frame size.
SHADOW_ROWS = 40
MATERIAL_FIELDS = {
    "finish": True,
    "paper": True,
    "items": {"__all__": {"color", "section", "finish"}},
}


class Shadows:
    def __init__(self, recipe, bodies, size):
        self.view = View.lamp(recipe.light, bodies, size)
        self.top = np.full((size, size), EMPTY)
        self.strength = np.zeros_like(self.top, dtype=np.float32)
        for s in surfaces(self.view, bodies, recipe.cuts, True):
            win = s.z > self.top[s.region]
            np.copyto(self.top[s.region], s.z, where=win)
            self.strength[s.region][win] = s.body.item.opacity

    def at(self, p):
        x, y, z = self.view.project(p)
        i, j = np.rint(y).astype(int), np.rint(x).astype(int)
        valid = (i >= 0) & (j >= 0) & (i < self.view.h) & (j < self.view.w)
        if valid.all():
            return self.strength[i, j] * (self.top[i, j] > z + self.view.step * 2)
        shade = np.zeros(len(p), np.float32)
        a, b = i[valid], j[valid]
        shade[valid] = self.strength[a, b] * (
            self.top[a, b] > z[valid] + self.view.step * 2
        )
        return shade


def _occlusion(s, ok, shadow):
    field = np.zeros_like(s.z, dtype=np.float32)
    for start in range(0, len(ok), SHADOW_ROWS):
        checkpoint()
        rows = slice(start, start + SHADOW_ROWS)
        hits = ok[rows]
        if not hits.any():
            continue
        local = np.column_stack((s.x[rows][hits], s.y[rows][hits], s.z[rows][hits]))
        points = transform(local, s.view.basis)
        points += s.view.origin
        field[rows][hits] = shadow.at(points)
    # Blur the full field so shadows are continuous across strip boundaries.
    return smooth(field, max(0.85, s.view.w / 560))[ok]


def lighting(s, recipe, shadow):
    ok = np.isfinite(s.z)
    occlusion = _occlusion(s, ok, shadow) if shadow else None
    n = s.normal[ok]
    eye = s.view.basis[2]
    sun = shadow.view.basis[2] if shadow else frame(recipe.light)[2]
    diffuse = np.maximum(0, n @ sun)
    spec = np.maximum(0, n @ unit(eye + sun))
    facing = np.maximum(0, n @ eye)
    if occlusion is not None:
        diffuse *= 1 - 0.80 * occlusion
    ambient = recipe.light.ambient
    value = ambient * (0.74 + 0.26 * n[:, 2]) + (1 - ambient) * diffuse
    return ok, value, spec, facing


def shade(light, finish):
    ok, value, spec, facing = light
    if finish == "porcelain":
        value = 0.16 + 0.69 * value + 0.34 * spec**30 + 0.12 * (1 - facing) ** 3
    elif finish == "nacre":
        value = 0.12 + 0.64 * value + 0.23 * spec**8 + 0.30 * (1 - facing) ** 2
    elif finish == "gilt":
        value = 0.78 * value + 0.38 * spec**12 + 0.18 * (1 - facing) ** 3
    elif finish == "gouache":
        value = 0.03 + 0.94 * value + 0.07 * spec**8
    elif finish == "halo":
        # Bright silhouettes depend on the view normal, including along section rims.
        value = 0.10 + 0.50 * value + 0.82 * (1 - facing) ** 2 + 0.17 * spec**6
    elif finish == "lacquer":
        value = 0.07 + 0.69 * value**1.45 + 0.62 * spec**54 + 0.28 * (1 - facing) ** 4
    elif finish == "woodcut":
        value = 0.10 + 0.87 * value
    tones = np.zeros_like(ok, np.float32)
    tones[ok] = np.clip(value, 0, 1)
    return tones


def palette(color, finish, t):
    if finish == "woodcut":
        return (
            "1D2630",
            mix(color, "222035", 0.45),
            mix(color, "FFE1AA", 0.32),
            "FFF4CE",
        )[round(3 * t)]
    if finish == "halo":
        if t < 0.57:
            return mix("0A1230", color, t / 0.57)
        return mix(color, "ABFFFF", (t - 0.57) / 0.43)
    if finish == "lacquer":
        if t < 0.78:
            return mix("140E23", color, (t / 0.78) ** 0.78)
        return mix(color, "FFFBFA", (t - 0.78) / 0.22)
    if finish == "contour":
        return mix(mix(color, "153040", 0.58), "FFEFCA", t**1.4)
    if finish == "cyanotype":
        return mix("092954", "C9F1F0", t**1.6)
    if finish == "etching":
        return mix(mix(color, "122E40", 0.8), "FFF9EC", 0.24 + 0.76 * t)
    if finish == "gilt" and t > 0.84:
        return mix("DFA442", "FFF4B7", (t - 0.84) / 0.16)
    dark = mix(color, "15233F", 0.62)
    light = mix(color, "FFF9E5", 0.78)
    if finish == "nacre":
        dark = mix(color, "724982", 0.65)
        light = mix("FFF0EB", "F5FFF3", 0.5)
        color = mix(color, "88CFDF", 0.4)
    return (
        mix(dark, color, t / 0.56) if t < 0.56 else mix(color, light, (t - 0.56) / 0.44)
    )


def path(plate, mask):
    checkpoint()
    if not mask.any():
        return []
    if plate.draft:
        from structures.shapes import curves

        contours, _ = cv2.findContours(
            mask.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE
        )
        return curves(
            [
                (
                    cv2.approxPolyDP(c, 0.85, True)[:, 0, :]
                    + (plate.u + 0.5, plate.v + 0.5)
                )
                / plate.k
                for c in contours
                if cv2.contourArea(c) >= 2
            ],
            smooth=0.45,
        )
    return outline(
        plate,
        mask,
        sigma=0.6 / plate.k,
        least=2 / plate.k**2,
        step=max(3.5, 3.5 / plate.k),
    )


def paint(layer, s, item, visible, tones, recipe, draft):
    k = s.view.w / recipe.w
    plate = SimpleNamespace(k=k, u=s.bounds[0], v=s.bounds[1], draft=draft)
    finish = item.finish or recipe.finish
    count = {
        "paper": 5,
        "porcelain": 14,
        "nacre": 16,
        "etching": 6,
        "stipple": 6,
        "woodcut": 4,
        "lacquer": 14,
        "halo": 13,
        "contour": 8,
    }.get(finish, 10)
    level = np.minimum((tones * count).astype(np.uint8), count - 1)
    transparent = item.opacity < 1
    silhouette = None
    for face in (False, True):
        mask = visible & (s.section == face)
        if not mask.any():
            continue
        color = item.color
        name = "Surface"
        if face:
            color = item.section or mix(item.color, "FFDA9C", 0.51)
            name = "Section"
        levels = np.unique(level[mask])
        for i in levels:
            # Nested opaque washes prevent seams. Translucent bands cannot be
            # nested since their alpha values would accumulate.
            if not face and i == levels[0] and not transparent:
                silhouette = path(plate, visible)
                ops = silhouette
            else:
                area = mask & ((level == i) if transparent else (level >= i))
                ops = path(plate, area)
            if ops:
                fill = palette(color, finish, i / (count - 1))
                layer.path(f"{name} {i + 1}", ops, fill, opacity=item.opacity)
                if finish == "contour" and not transparent and i > levels[0]:
                    layer.path(
                        f"Tone boundary {i}",
                        ops,
                        stroke="FFF5DD",
                        width=1.25,
                        opacity=0.85,
                    )
    if not transparent and finish in (
        "etching",
        "stipple",
        "gilt",
        "paper",
        "cyanotype",
        "woodcut",
        "contour",
        "halo",
    ):
        texture(layer, plate, visible, tones, finish, silhouette)


def texture(layer, plate, visible, tones, finish, silhouette):
    if finish in ("etching", "stipple", "cyanotype"):
        # Compact strokes or dots grouped into a single editable compound path.
        period = max(5, round(8 * plate.k))
        if finish == "stipple":
            y, x = np.ogrid[
                plate.v : plate.v + visible.shape[0],
                plate.u : plate.u + visible.shape[1],
            ]
            grid = (x % period == 0) & (y % period == 0)
            rng = np.random.default_rng(17)
            dots = grid & visible
            py, px = np.nonzero(dots)
            keep = rng.random(len(py)) < (1 - tones[dots]) * 0.88
            py, px = py[keep], px[keep]
            lines = []
            for a, b in zip(px[:4500], py[:4500]):
                u, v = (a + plate.u) / plate.k, (b + plate.v) / plate.k
                lines.extend([("M", (u - 0.4, v)), ("L", (u + 0.4, v))])
        else:
            lines = []
            # Parallel runs follow a diagonal in screen space.
            for row in range(-visible.shape[0], visible.shape[1], period):
                h, w = visible.shape
                start = max(0, -row)
                stop = min(h, w - row)
                yy = np.arange(start, stop)
                xx = yy + row
                mask = visible[yy, xx] & (tones[yy, xx] < 0.76)
                edges = np.flatnonzero(np.diff(np.r_[False, mask, False]))
                for a, b in edges.reshape(-1, 2):
                    if b - a < 3:
                        continue
                    for op, j in (("M", a), ("L", b - 1)):
                        lines.append(
                            (
                                op,
                                (
                                    (xx[j] + plate.u) / plate.k,
                                    (yy[j] + plate.v) / plate.k,
                                ),
                            )
                        )
        if lines:
            layer.path(
                "Hatching" if finish != "stipple" else "Ink dots",
                lines,
                stroke="ACF2FF" if finish == "cyanotype" else "19344B",
                width=1.8 if finish == "stipple" else 1.05,
                opacity=0.64,
            )
    if finish != "stipple":
        ops = path(plate, visible) if silhouette is None else silhouette.copy()
        if ops:
            color = {
                "gilt": "EBC575",
                "cyanotype": "AEF5FF",
                "paper": "FFEDCC",
                "halo": "BFFFFF",
                "contour": "203F46",
                "woodcut": "171E25",
            }.get(finish, "213B4C")
            layer.path(
                "Cut edge",
                ops,
                stroke=color,
                width={"woodcut": 3.1, "gilt": 2}.get(finish, 1.3),
            )


def ground(recipe, view, shadow, draft):
    floor = recipe.light.ground
    # Intersect the camera rays with the horizontal receiver, in strips.
    field = np.zeros((view.h, view.w), np.float32)
    right, up, eye = view.basis
    for start in range(0, view.h, SHADOW_ROWS):
        checkpoint()
        end = min(view.h, start + SHADOW_ROWS)
        x, y = view.grid((0, start, view.w, end))
        # Horizontal position varies by column, height only by row.
        vertical = y[:, :1]
        z = (floor - view.origin[2] - vertical * up[2]) / eye[2]
        points = x[:1, :, None] * right + vertical[..., None] * up
        points += z[..., None] * eye
        points += view.origin
        field[start:end] = shadow.at(points.reshape(-1, 3)).reshape(x.shape)
    k = view.w / recipe.w
    field = smooth(field, max(1.0, view.w / 140))
    plate = SimpleNamespace(k=k, u=0, v=0, draft=draft)
    layer = Layer("shadow", "extra", "Cast shadow", Box(0, 0, 0, 0), plane=-1)
    for i in range(1, 6):
        ops = path(plate, field > i / 6)
        if ops:
            layer.path(f"Penumbra {i}", ops, "2C354B", opacity=0.045)
    if layer.marks:
        layer.frame = layer.bounds
        return layer


class Projection:
    """One camera and lamp, shared only by material variants of this recipe."""

    def __init__(self, recipe, *, draft=False, reuse=False):
        self.recipe = recipe
        self.draft = draft
        size = DRAFT_SIZE if draft else min(1600, max(960, recipe.w, recipe.h))
        self.view = View.camera(recipe, size)
        bodies = []
        self.axes = {}
        self.primary = {}
        for body, drag in world_objects(recipe):
            checkpoint()
            bodies.append(body)
            self.primary[body.item.id] = body
            self.axes[body.item.id] = drag
            bodies.extend(rim_heads(body, recipe.cuts))
        bodies.sort(key=lambda b: np.min(b.vertices @ self.view.basis[2]))
        self.shadow = (
            Shadows(recipe, bodies, round(size * 0.78))
            if recipe.light.shadows
            else None
        )
        self.regions = list(regions(self.view, bodies))
        self.samples = {}
        self.ground = None
        if (
            self.shadow is not None
            and recipe.light.ground is not None
            and self.view.basis[2, 2] >= 0.02
        ):
            if draft or reuse:
                self.ground = ground(recipe, self.view, self.shadow, draft)
            else:
                # Both passes only read the lamp. Keep the worker local to this draw.
                from concurrent.futures import ThreadPoolExecutor

                with ThreadPoolExecutor(max_workers=1) as pool:
                    pending = pool.submit(
                        copy_context().run, ground, recipe, self.view, self.shadow, draft
                    )
                    self._prepare(pending)
                    self.ground = pending.result()
        if reuse:
            self._prepare()

    def _prepare(self, pending=None):
        # Cache only depth, section flags and the finish-independent light terms.
        # Oversized scenes still share world geometry, the lamp and ground.
        budget = MAX_SAMPLE_BYTES
        for i, (body, bounds) in enumerate(self.regions):
            x, y, r, b = bounds
            # Depth and two masks take 10 bytes per pixel. Three light terms
            # add up to 24 more. Never risk recomputing a single-view surface.
            pixels = (r - x) * (b - y)
            if pending is not None and (pending.done() or pixels * 34 > budget):
                break
            if pixels * 10 > budget:
                continue
            s = Surface(self.view, body, self.recipe.cuts, bounds)
            light = lighting(s, self.recipe, self.shadow)
            s.normal = s.x = s.y = None
            cost = s.z.nbytes + s.section.nbytes + sum(a.nbytes for a in light)
            if cost <= budget:
                self.samples[i] = s, light
                budget -= cost
        if len(self.samples) == len(self.regions):
            self.shadow = None

    def camera(self):
        for i, (body, bounds) in enumerate(self.regions):
            if i in self.samples:
                yield self.samples[i]
            else:
                yield Surface(self.view, body, self.recipe.cuts, bounds), None


def draw(recipe, *, draft=False, coverage=None):
    return paint_view(Projection(recipe, draft=draft), recipe, coverage)


def paint_view(projection, recipe, coverage=None):
    """Repaint only material changes. Spatial edits require a fresh projection."""
    if recipe is not projection.recipe and recipe.model_dump(
        exclude=MATERIAL_FIELDS
    ) != projection.recipe.model_dump(exclude=MATERIAL_FIELDS):
        raise ValueError("Project the updated geometry, camera or lighting again.")
    view = projection.view
    primary = projection.primary
    items = {obj.id: obj for obj in recipe.items}
    scene = Scene(recipe.w, recipe.h, recipe.title)
    if recipe.paper:
        scene.layer("paper", "ground", "Paper", plane=-2).rect(
            Box(0, 0, scene.w, scene.h), recipe.paper
        )
    if projection.ground:
        marks = [replace(m, ops=m.ops.copy()) for m in projection.ground.marks]
        scene.layers.append(replace(projection.ground, marks=marks))
    z = np.full((view.h, view.w), EMPTY)
    owner = np.zeros(z.shape, dtype=np.int16)
    lookup = {item.id: i for i, item in enumerate(recipe.items, 1)}
    ids = set(items)
    links = {o.id: [] for o in recipe.items}

    def emit(s, mask, tones):
        if not mask.any():
            return
        item = items[s.body.item.id]
        key = item.id
        rim = primary[key] is not s.body
        if rim:
            # Lipid heads inherit the finish, but have their own colours.
            item = s.body.item.model_copy(update={"finish": item.finish})
        if rim or key in assigned:
            n = 1
            while f"slice{n}" in ids:
                n += 1
            key = f"slice{n}"
            ids.add(key)
        layer = scene.layer(key, "node", item.label, plane=len(scene.layers))
        paint(layer, s, item, mask, tones, recipe, projection.draft)
        if not layer.marks:
            scene.layers.pop()
            return
        layer.frame = layer.bounds
        assigned.add(key)
        links[item.id].append(key)

    assigned = set()
    glass = []
    for s, light in projection.camera():
        checkpoint()
        mask = s.z > z[s.region]
        if not mask.any():
            continue
        finish = items[s.body.item.id].finish or recipe.finish
        tones = shade(light or lighting(s, recipe, projection.shadow), finish)
        if light is None:
            s.normal = s.x = s.y = None
        if s.body.item.opacity == 1:
            owner[s.region][mask] = lookup[s.body.item.id]
            emit(s, mask, tones)
            np.maximum(z[s.region], s.z, out=z[s.region])
        else:
            # Keep only the data needed for depth sorting translucent fragments.
            glass.append((s, tones))
    # A transparent object can pass through another one. Split only where
    # their relative order changes, then paint the furthest surfaces first.
    ranks = []
    for i, (s, tones) in enumerate(glass):
        checkpoint()
        rank = np.zeros(s.z.shape, np.uint8)
        x, y, r, b = s.bounds
        for j, (other, _) in enumerate(glass):
            if i == j:
                continue
            u, v, p, q = other.bounds
            left, top, right, bottom = max(x, u), max(y, v), min(r, p), min(b, q)
            if left >= right or top >= bottom:
                continue
            area = np.s_[top - y : bottom - y, left - x : right - x]
            a = s.z[area]
            c = other.z[top - v : bottom - v, left - u : right - u]
            rank[area] += (c > z[s.region][area]) & ((c < a) if j > i else (c <= a))
        ranks.append(rank)
    for n in range(len(glass)):
        checkpoint()
        for (s, tones), rank in zip(glass, ranks):
            if n <= rank.max():
                emit(s, (s.z > z[s.region]) & (rank == n), tones)
    if coverage is None:
        coverage = {}
    # bincount converts the int16 ownership map to platform-width integers.
    # Only expand a small strip at a time.
    counts = np.zeros(len(lookup) + 1, dtype=np.intp)
    for start in range(0, len(owner), 64):
        counts += np.bincount(owner[start : start + 64].ravel(), minlength=len(counts))
    for key, idx in lookup.items():
        coverage[key] = int(counts[idx])
    for s, _ in glass:
        # A translucent surface and whatever is behind it are both visible.
        coverage[s.body.item.id] += int(np.count_nonzero(s.z > z[s.region]))
    if not any(links.values()):
        raise ValueError(
            "Nothing is visible. Check the camera, object size and section planes."
        )
    return scene, {
        "title": recipe.title,
        "origin": "schematic",
        "visibility": inspect_view(recipe, view, primary, coverage, links),
        "note": "Illustrative geometry, colours and dimensions. Each object shows its nearest surface. "
        "Rebuild from scene.json after spatial edits. Exported paths retain the current lighting and clipping.",
        "items": [
            {
                "item": obj.id,
                "label": obj.label,
                "kind": obj.kind,
                "drag": [row.copy() for row in projection.axes[obj.id]]
                if obj.id in projection.axes
                else None,
                "layers": links[obj.id],
            }
            for obj in recipe.items
        ],
    }
