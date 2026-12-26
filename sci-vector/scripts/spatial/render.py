"""A common light pass, camera depth pass and editable vector paint pass."""

from __future__ import annotations

from types import SimpleNamespace

import cv2
import numpy as np
from exploded.paint import outline, smooth
from harness.scene import Box, Scene, mix

from .depth import EMPTY, surfaces
from .geometry import View, frame, rim_heads, transform, unit, world_objects
from .visibility import DRAFT_SIZE, inspect_view


class Shadows:
    def __init__(self, recipe, bodies, size):
        self.view = View.lamp(recipe.light, bodies, size)
        self.top = np.full((size, size), EMPTY)
        self.strength = np.zeros_like(self.top, dtype=np.float32)
        for s in surfaces(self.view, bodies, recipe.cuts, True):
            win = s.z > self.top[s.region]
            self.top[s.region][win] = s.z[win]
            self.strength[s.region][win] = s.body.item.opacity

    def at(self, p):
        x, y, z = self.view.project(p)
        i, j = np.rint(y).astype(int), np.rint(x).astype(int)
        valid = (i >= 0) & (j >= 0) & (i < self.view.h) & (j < self.view.w)
        shade = np.zeros(len(p), np.float32)
        a, b = i[valid], j[valid]
        shade[valid] = self.strength[a, b] * (
            self.top[a, b] > z[valid] + self.view.step * 2
        )
        return shade


def shade(s, recipe, shadow):
    ok = np.isfinite(s.z)
    n = s.normal[ok]
    eye = s.view.basis[2]
    sun = frame(recipe.light)[2]
    diffuse = np.maximum(0, n @ sun)
    spec = np.maximum(0, n @ unit(eye + sun))
    facing = np.maximum(0, n @ eye)
    if shadow:
        local = np.column_stack((s.x[ok], s.y[ok], s.z[ok]))
        points = transform(local, s.view.basis) + s.view.origin
        field = np.zeros_like(s.z, dtype=np.float32)
        field[ok] = shadow.at(points)
        diffuse *= 1 - 0.80 * smooth(field, max(0.85, s.view.w / 560))[ok]
    ambient = recipe.light.ambient
    value = ambient * (0.74 + 0.26 * n[:, 2]) + (1 - ambient) * diffuse
    finish = s.body.item.finish or recipe.finish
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
    tones = np.zeros_like(s.z, np.float32)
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


def paint(layer, s, visible, tones, recipe, draft):
    item = s.body.item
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
    level = np.minimum((tones * count).astype(int), count - 1)
    transparent = item.opacity < 1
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
            area = mask & ((level == i) if transparent else (level >= i))
            if not face and i == levels[0] and not transparent:
                area = visible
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
        texture(layer, plate, s, visible, tones, finish)


def texture(layer, plate, s, visible, tones, finish):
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
        ops = path(plate, visible)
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


def ground(scene, recipe, view, shadow, draft):
    floor = recipe.light.ground
    if not shadow or floor is None or view.basis[2, 2] < 0.02:
        return
    # Intersect the camera rays with the horizontal receiver, in strips.
    field = np.zeros((view.h, view.w), np.float32)
    for start in range(0, view.h, 96):
        end = min(view.h, start + 96)
        x, y = view.grid((0, start, view.w, end))
        z = (floor - view.origin[2] - y * view.basis[1, 2]) / view.basis[2, 2]
        local = np.column_stack((x.ravel(), y.ravel(), z.ravel()))
        points = transform(local, view.basis) + view.origin
        field[start:end] = shadow.at(points).reshape(x.shape)
    k = view.w / recipe.w
    field = smooth(field, max(1.0, view.w / 140))
    plate = SimpleNamespace(k=k, u=0, v=0, draft=draft)
    layer = scene.layer("shadow", "extra", "Cast shadow", plane=-1)
    for i in range(1, 6):
        ops = path(plate, field > i / 6)
        if ops:
            layer.path(f"Penumbra {i}", ops, "2C354B", opacity=0.045)
    if layer.marks:
        layer.frame = layer.bounds
    else:
        scene.layers.pop()


def draw(recipe, *, draft=False, coverage=None):
    size = DRAFT_SIZE if draft else min(1600, max(960, recipe.w, recipe.h))
    view = View.camera(recipe, size)
    bodies = []
    axes = {}
    primary = {}
    for body, drag in world_objects(recipe):
        bodies.append(body)
        primary[body.item.id] = body
        axes[body.item.id] = drag
        bodies.extend(rim_heads(body, recipe.cuts))
    bodies.sort(key=lambda b: np.min(b.vertices @ view.basis[2]))
    shadow = (
        Shadows(recipe, bodies, round(size * 0.78)) if recipe.light.shadows else None
    )
    scene = Scene(recipe.w, recipe.h, recipe.title)
    if recipe.paper:
        scene.layer("paper", "ground", "Paper", plane=-2).rect(
            Box(0, 0, scene.w, scene.h), recipe.paper
        )
    ground(scene, recipe, view, shadow, draft)
    z = np.full((view.h, view.w), EMPTY)
    owner = np.zeros(z.shape, dtype=np.int16)
    lookup = {item.id: i for i, item in enumerate(recipe.items, 1)}
    ids = {o.id for o in recipe.items}
    links = {o.id: [] for o in recipe.items}

    def emit(s, mask, tones):
        if not mask.any():
            return
        item = s.body.item
        key = item.id
        if primary[key] is not s.body or key in assigned:
            n = 1
            while f"slice{n}" in ids:
                n += 1
            key = f"slice{n}"
            ids.add(key)
        layer = scene.layer(key, "node", item.label, plane=len(scene.layers))
        paint(layer, s, mask, tones, recipe, draft)
        if not layer.marks:
            scene.layers.pop()
            return
        layer.frame = layer.bounds
        assigned.add(key)
        links[item.id].append(key)

    assigned = set()
    glass = []
    for s in surfaces(view, bodies, recipe.cuts):
        mask = s.z > z[s.region]
        if not mask.any():
            continue
        tones = shade(s, recipe, shadow)
        if s.body.item.opacity == 1:
            owner[s.region][mask] = lookup[s.body.item.id]
            emit(s, mask, tones)
            np.maximum(z[s.region], s.z, out=z[s.region])
        else:
            # Keep only the data needed for depth sorting translucent fragments.
            s.normal = s.x = s.y = None
            glass.append((s, tones))
    # A transparent object can pass through another one. Split only where
    # their relative order changes, then paint the furthest surfaces first.
    ranks = []
    for i, (s, tones) in enumerate(glass):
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
        for (s, tones), rank in zip(glass, ranks):
            if n <= rank.max():
                emit(s, (s.z > z[s.region]) & (rank == n), tones)
    if coverage is None:
        coverage = {}
    counts = np.bincount(owner.ravel(), minlength=len(lookup) + 1)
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
                "drag": axes.get(obj.id),
                "layers": links[obj.id],
            }
            for obj in recipe.items
        ],
    }
