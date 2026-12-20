"""Procedural molecular studies, never an inference of atomic coordinates.

Project a cloud of overlapping spheres onto a depth field. Quantized contour
bands describe the lit surface as ordinary editable compound Bezier paths. The
field is only an intermediate computation. No picture or texture is embedded.
"""

from __future__ import annotations

import math
import random

import cv2
import numpy as np

from .scene import mix


def cloud(seed, parts):
    """Sample irregular, twisted lobes bounded by ellipsoids in local space."""
    rng = random.Random(seed)
    beads = []
    for i, (cx, cy, cz, u, v, t, angle, slot) in enumerate(parts):
        co, si = math.cos(angle), math.sin(angle)
        # Unequal surface ripples break mirror symmetry between domains.
        phase = rng.uniform(0, math.tau)
        n = round(78 * math.sqrt(u * v) / 12)
        for j in range(n):
            q = (j + 0.5) / n
            a = j * 2.399963 + phase
            dz = 2 * q - 1
            k = math.sqrt(max(0, 1 - dz * dz))
            x, y = k * math.sin(a), k * math.cos(a)
            b = (
                0.89
                + 0.08 * math.sin(a * 4 + dz * 3)
                + 0.055 * math.cos(a * 3 + dz * 4 + phase)
            )
            x = (x + 0.13 * math.sin(y * 3.1 + phase)) * u * b
            y *= v * b
            radius = rng.uniform(0.17, 0.29) * math.sqrt(u * v)
            beads.append(
                (
                    cx + x * co - y * si,
                    cy + x * si + y * co,
                    cz + dz * t * b + 0.07 * t * math.sin(y * 0.34),
                    radius,
                    slot,
                )
            )
        # A few small, rough satellites along the ridges.
        for j in range(max(8, n // 5)):
            x, y, z, r, k = beads[-rng.randint(1, n)]
            beads.append(
                (
                    x + r * rng.uniform(-0.84, 0.84),
                    y + r * rng.uniform(-0.84, 0.84),
                    z + r * 0.7,
                    r * 0.54,
                    k,
                )
            )
        beads.append((cx, cy, cz, min(u, v, t) * 0.84, slot))
    return beads


def igg(seed):
    """Twelve schematic domains with two hinged arms and a paired stem."""
    parts = []
    rng = random.Random(seed + 92)
    for sign in (-1, 1):
        a = sign * (0.827 if sign == -1 else 0.67)
        for index in range(2):
            for edge in (-1, 1):
                axis = 30 + index * 32
                perp = edge * (9.7 + 2 * index)
                x = 99 + axis * math.sin(a) + perp * math.cos(a)
                y = 102 - axis * math.cos(a) + perp * math.sin(a)
                z = sign * (index * 4 + 2) + 6 * edge + rng.uniform(-3, 3)
                slot = 1 if edge * sign > 0 else 0
                parts.append((x, y, z, 10.8, 18.2, 10.9, a + edge * 0.056, slot))
        for j in range(2):
            a = -0.11 * sign if not j else 0.14 * sign
            parts.append(
                (
                    100 + sign * (11 if j else 13.5),
                    130 + j * 32,
                    sign * 4,
                    12.7,
                    18.9,
                    14,
                    a,
                    0,
                )
            )
    beads = cloud(seed, parts)
    for sign in (-1, 1):
        for j in range(47):
            q = j / 46
            beads.append(
                (
                    100
                    + sign * (4.5 + q * q * 8 + 2 * math.sin(q * 5))
                    + rng.uniform(-2.9, 2.9),
                    85 + q * 36,
                    3 * math.cos(q * 8 + sign) + rng.uniform(-3, 3),
                    rng.uniform(1.5, 3.7),
                    0,
                )
            )
    return beads


def globule(seed):
    rng = random.Random(seed)
    parts = [(102, 106, 0, 34, 42, 23, 0.2, 0)]
    for i in range(12):
        a = i * 2.4
        r = math.sqrt(i) * 15
        x = 100 + r * math.cos(a)
        y = 100 + r * math.sin(a)
        parts.append(
            (
                x,
                y,
                rng.uniform(-9, 21),
                rng.uniform(12, 19),
                rng.uniform(17, 23),
                rng.uniform(10, 21),
                rng.uniform(-1, 1),
                int(i in (1, 5, 6, 9)),
            )
        )
    return cloud(seed, parts)


def surface(beads, width):
    """Z buffer and a Lambertian key, cavity shadow, rim and specular light."""
    scale = width / 200
    depth = np.full((width, width), -95.0, np.float32)
    slot = np.zeros((width, width), np.uint8)
    for x, y, z, r, color in beads:
        ix, iy = int(round(x * scale)), int(round(y * scale))
        radius = math.ceil(r * scale)
        left, t = max(0, ix - radius), max(0, iy - radius)
        right, bottom = min(width, ix + radius + 1), min(width, iy + radius + 1)
        if right <= left or bottom <= t:
            continue
        rows, cols = np.ogrid[t:bottom, left:right]
        d = r * r - (cols / scale - x) ** 2 - (rows / scale - y) ** 2
        h = z + np.sqrt(np.maximum(0, d))
        local = depth[t:bottom, left:right]
        pick = (d > 0) & (h > local)
        local[pick] = h[pick]
        slot[t:bottom, left:right][pick] = color
    mask = depth > -94.0
    if not mask.any():
        raise ValueError("The sculpture is outside its local space.")

    def smooth(v, d):
        return cv2.GaussianBlur(v, (0, 0), max(0.7, d * scale))

    weights = mask.astype(np.float32)

    def nearby(d):
        return smooth(depth * weights, d) / np.maximum(0.0001, smooth(weights, d))

    z = nearby(0.39)
    du, dv = np.gradient(z, 1 / scale)
    length = np.sqrt(1 + du * du + dv * dv)
    lit = (0.47 * dv + 0.65 * du + 0.604) / length
    specular = np.clip((0.27 * dv + 0.39 * du + 0.88) / length, 0, 1) ** 9
    occlusion = np.clip(0.14 * (nearby(3) - z) + 0.043 * (nearby(9) - z), -0.2, 1)
    yy, xx = np.indices(depth.shape, dtype=np.float32) / width
    strength = (
        0.20
        + 0.37 * np.clip(lit, -0.35, 1)
        + 0.16 * specular
        - 0.25 * occlusion
        + 0.20 * (1 - yy)
        + 0.055 * (1 - xx)
    )
    border = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 3) / scale
    strength += np.clip(1 - border / 2.5, 0, 1) * (0.12 + 0.15 * xx)
    strength += np.clip(depth * 0.004, -0.12, 0.12)
    return mask, slot, smooth(strength, 0.19)


def bands(mask, sz):
    shapes = []
    contours, _ = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )
    for flat in contours:
        if cv2.contourArea(flat) < max(2, (sz / 445) ** 2):
            continue
        pts = cv2.approxPolyDP(flat, max(0.65, sz / 1070), True).reshape(-1, 2)
        if len(pts) < 3:
            continue
        v = [(float(x * 200 / sz), float(y * 200 / sz)) for x, y in pts]
        # Rounded corners preserve closed winding, including holes.
        shapes.append(("M", ((v[0][0] + v[-1][0]) * 0.5, (v[0][1] + v[-1][1]) * 0.5)))
        for j, t in enumerate(v):
            b = v[(j + 1) % len(v)]
            shapes.append(("C", t, t, ((t[0] + b[0]) * 0.5, (t[1] + b[1]) * 0.5)))
        shapes.append(("Z",))
    return shapes


def paint(artist, key):
    large = key == "immunoglobulin"
    seed = artist.r.randrange(100000)
    samples = igg(seed) if large else globule(seed)
    size = 800 if large else max(190, min(480, int(artist.scale * 215)))
    n = 11 if large else 8
    on, groups, light = surface(samples, size)
    p = artist.p
    base = p["paper"]
    dark = "0A1B2B" if artist.dark else p["ink"]
    colors = [p["warm"], p["accent"]] if large else [p["blue"], p["violet"]]
    border = bands(on, size)
    if not border:
        raise ValueError("Unable to resolve this surface.")
    artist.draw(
        border,
        mix(dark, colors[0], 0.24),
        mix(dark, base, 0.36),
        0.65,
        name="Surface outline",
    )
    for i, c in enumerate(colors):
        cold = mix(dark, c, 0.18)
        highlight = mix(c, "FFFBDD", 0.86)
        for k in range(n):
            f = k / (n - 1)
            tone = (
                mix(cold, c, (f / 0.6) ** 1.23)
                if f <= 0.6
                else mix(c, highlight, (f - 0.6) / 0.4)
            )
            paths = bands(on & (groups == i) & (light >= 0.07 + f * 0.88), size)
            if paths:
                artist.draw(paths, tone, name=f"Surface {i + 1} · shade {k + 1}")


def atmosphere(layer, w, h, p):
    """A quiet fluid field in the ground group, drawn entirely with curves."""
    from .scene import ellipse_ops

    r = random.Random(23123)
    paper = p["paper"]
    # A diffuse pool of light behind the main subject.
    for i in range(70):
        f = (i + 1) / 70
        c = mix(paper, p["blue"], 0.21 * f**1.3)
        layer.oval(
            w * 0.5,
            h * 0.522,
            w * (0.48 - f * 0.465),
            h * (0.393 - f * 0.375),
            c,
            name="Depth",
        )
    # A faint curved current and a few out-of-focus motes give scale.
    for j in range(24):
        xy = []
        offset = r.uniform(-0.19, 0.17)
        for k in range(43):
            u = (k + 1) / 44
            q = 0.6 + offset - 0.19 * math.sin(u * math.pi * 1.35 + 0.74 + 0.8 * offset)
            xy.append((u * w, h * (q + 0.007 * math.sin(10 * u + j * 0.2))))
        layer.line(
            xy, p["blue"], r.uniform(0.5, 2), r.uniform(0.02, 0.075), 0.65, "Current"
        )
    for j in range(64):
        x = r.uniform(0.06, 0.94) * w
        y = r.uniform(0.16, 0.87) * h
        radius = r.uniform(4, 35)
        color = r.choice((p["accent"], p["blue"], p["ink"]))
        layer.oval(
            x, y, radius, radius, color, opacity=r.uniform(0.02, 0.08), name="Defocus"
        )
        layer.oval(x, y, radius, radius, None, color, 1.4, 0.094, name="Defocus ring")
    for j in range(12):
        ops = []
        color = r.choice((p["warm"], p["blue"], p["ink"], p["ink"]))
        for k in range(140):
            x = r.uniform(0.02, 0.98) * w
            y = r.uniform(0.132, 0.927) * h
            radius = 1 + r.random() ** 4 * 3
            ops.extend(ellipse_ops(x, y, radius, radius * 0.85))
        layer.path("Suspension", ops, color, opacity=r.uniform(0.07, 0.38))
