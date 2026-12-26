"""Matte colour: a few uneven washes per part, each one a native shape."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
from exploded.paint import INKS, outline, pigment, ramp
from harness.scene import Box, Scene

from .march import (
    EMPTY,
    SUN,
    Eye,
    Lamp,
    bands,
    blur,
    blur_surface,
    frame,
    march,
    recess,
    surface_batches,
)

PAPER = "F5EFE0"
INKS.update(
    cyto="86A79B A1BDAF BACFBF CFDDCD DFE8DA EBF0E5",
    plasma="C9A56A DCBF88 EBD5A6 F5E6C4 FBF2DC",
    shell="3F6E70 588885 76A19B 96B8AF B5CEC2 D2E0D3 E8EDE0",
    coral="7E2E20 A04A34 C06347 D8805E E8A484 F4C7AC FAE0CC",
    peach="C98A63 DDA57C ECC09A F6D8B8 FCEAD4",
    violet="423757 5B4C74 776791 9685AB B4A6C2 D0C5D5 E6DEE4",
    lilac="7C6C93 9A8AAD B6A8C4 CFC4D6 E3DBE4 F1EBEF",
    plum="4A2A4A 663F63 85587F A47A9C C3A0BA DEC6D3",
    honey="8E6430 AD7F40 C99B57 DDB678 ECD09E F7E6C6",
    moss="55694F 6F8565 8EA181 ABBB9C C8D3B8 E1E7D3",
    steel="2F4A60 45627A 5F7D92 7F9AA9 A3B8BF C6D4D4 E0E7E2",
    rose="8A4A4C A86462 C58380 DBA49D EBC5BC F6E0D8",
    blood="6E1F22 8F3230 B04A42 CB6A5C DF9180 EFBBAB",
    cortex="9C4A40 B66353 CB7F6C DB9C87 E8B9A5 F2D2C2",
    pyramid="5E1A20 742529 8C3735 A34C46 B9655C",
    artery="8A2219 A83325 C24B36 D66C50 E69377 F3BFA8",
    fat="C9A763 DBBE80 E9D3A0 F3E4C0 FAF1DB",
    stroma="B07F6E C69A86 D7B4A0 E5CCB9 F0DFCF F8EEE2",
    pearl="A9C2B4 C0D3C5 D4E1D3 E5ECDF F2F3E8",
    brush="4E7F7C 6E9C96 92B7AD B7D0C4 D8E5D8 F0F3E6",
    goblet="A67B3E C09655 D5B073 E5C993 F1DEB6 F9EED6",
    muscle="7F4540 9A5A52 B47468 CB9384 DFB5A5 F0D6C9",
    cells="7E1F1A 9E3428 BC4F3C D37258 E69B7F F4C6AE",
    vein="27405C 3B5A79 557795 7A98AF A3B9C6 CBD7DB",
    chromatin="4A3E60 5F5179 776891 9081A8 AB9DBE C6BAD2",
    cream="B9A27C D0BB95 E2D2B0 F0E5CB FAF4E4",
)


def light(sheet, depth, eye, lamp, reach, direction=SUN):
    part = sheet.part
    m = sheet.z > EMPTY / 2
    x0, y0, x1, y1 = sheet.box
    yy, xx = np.ogrid[y0:y1, x0:x1]
    n = sheet.n
    sun = direction @ eye.basis
    shade = np.zeros(m.shape, np.float32)
    for band, at, spin in surface_batches(m, 5):
        z = np.where(m[band], sheet.z[band], 0)
        p = eye.rays(xx, yy[band]) + z[..., None] * eye.basis[2]
        shade[band][at] = lamp.on(p + n[band] * 0.03, at=at, spin=spin)
    blur_surface(shade, m, 1.3 * eye.w / 1440)
    near = recess(sheet, depth, eye, reach * 0.22, 14)
    wide = recess(sheet, depth, eye, reach, 16, 3)
    # Keep the double-precision lighting terms for only a strip of rows.
    # Each strip can replace its own shadow samples once both recesses are known.
    for band in bands(len(m)):
        value = _light_values(
            n[band], sun, eye, part.base, shade[band], near[band], wide[band]
        )
        shade[band] = np.where(m[band], value, 0)
    sheet.value = shade


def _light_values(n, sun, eye, base, shade, near, wide):
    lit = np.clip((n @ sun + 0.22) / 1.22, 0, 1) ** 1.15
    up = n @ eye.basis[1]
    facing = n @ eye.basis[2]
    sky = 0.5 + 0.30 * up + 0.20 * facing
    open_ = np.clip(1 - 0.75 * near - 0.95 * wide, 0, 1)
    floor, a, b = base
    value = floor * (0.4 + 0.6 * open_) + a * lit * (1 - 0.86 * shade) * (
        0.55 + 0.45 * open_
    )
    value += b * sky * open_
    value += (
        0.13 * np.maximum(0, -n[..., 2]) * (0.4 + 0.6 * open_)
    )  # Light back from the page.
    return value


class Page:
    """Pixels of one sheet in page units, in the form `outline` expects."""

    def __init__(self, k, box):
        self.k, self.u, self.v = k, box[0], box[1]
        self.shape = box[3] - box[1], box[2] - box[0]

    def grain(self, seed):
        h, w = self.shape
        y = (np.arange(h) + self.v) / self.k * 0.5 + seed * 137
        x = (np.arange(w) + self.u) / self.k * 0.5 + seed * 71
        g = pigment()
        n = len(g) - 2
        x, y = (x % n).astype(np.float32), (y % n).astype(np.float32)
        field = np.empty(self.shape, g.dtype)
        for band in bands(h):
            xx, yy = np.meshgrid(x, y[band])
            cv2.remap(g, xx, yy, cv2.INTER_LINEAR, dst=field[band])
        return field


def washes(page, name, value, mask, ink, count, part):
    """An opaque ground and lighter tones inside it. The steps close up in the light."""
    marks = []
    lo, hi = 0.10, 0.92
    for i in range(count):
        area = mask & (value >= lo + (hi - lo) * (i / count) ** 0.92) if i else mask
        ops = outline(page, area, part.soften, part.least if i else 2, part.detail)
        if ops:
            marks.append(
                (f"{name} · tone {i + 1}", ops, ramp(ink, i / (count - 1)), None, 1, 1)
            )
    return marks


def paint(sheet, visible, k, seed):
    part = sheet.part
    page = Page(k, sheet.box)
    value = sheet.value + part.grain * page.grain(seed)
    if part.lift:
        value += np.asarray(part.lift, np.float32)[sheet.ink]
    if part.soften > 0.5:
        value *= visible
        blur_surface(value, visible, 0.8 * k)
    marks = []
    inks = [(part.label, part.ink), *part.inks]
    used = [i for i in range(len(inks)) if (visible & (sheet.ink == i)).any()]
    if not used:
        return []
    if len(used) > 1:
        ground = outline(page, visible, part.soften, 2, part.detail)
        if ground:
            most = max(used, key=lambda i: (visible & (sheet.ink == i)).sum())
            mid = float(np.median(value[visible & (sheet.ink == most)]))
            marks.append(
                ("Ground", ground, ramp(inks[most][1], mid * 0.85), None, 1, 1)
            )
    for i in used:
        name, ink = inks[i]
        mask = visible & (sheet.ink == i)
        area = mask.sum() / k**2
        # A bead needs three tones, a broad wall all of them.
        count = int(
            np.clip(round(2.2 + 1.9 * np.log10(max(area, 10) / 30)), 3, part.tones)
        )
        marks += washes(page, name, value, mask, ink, count, part)
    return marks


def ground_shadow(scene, lamp, eye, k, floor, opacity=0.019, steps=16):
    # Only the shadow mask needs a full page. Project the floor in strips.
    hard = np.empty((eye.h, eye.w), np.float32)
    xx = np.arange(eye.w, dtype=float)[None, :]
    for band in bands(eye.h):
        yy = np.arange(band.start, band.stop, dtype=float)[:, None]
        o = eye.rays(xx, yy)
        p = o + ((floor - o[..., 2]) / eye.basis[2, 2])[..., None] * eye.basis[2]
        x, y, z = lamp.eye.project(p)
        hard[band] = lamp.look(x, y) > z + 0.02
    f = 0.5 * blur(hard, 13 * k) + 0.5 * blur(hard, 40 * k)
    del hard
    page = Page(k, (0, 0, eye.w, eye.h))
    layer = scene.layer("shadow", "extra", "Cast shadow", plane=-1)
    for i in range(1, steps + 1):
        ops = outline(page, f > 0.96 * (i / (steps + 1)) ** 1.15, 1.5, 60, 14)
        if ops:
            layer.path(f"Shade {i}", ops, "5B4A4C", opacity=opacity)
    if layer.marks:
        layer.frame = layer.bounds
    else:
        scene.layers.pop()


def overlaps(sheets):
    """`over[i, j]`: the pixels where part i covers part j."""
    n = len(sheets)
    over = np.zeros((n, n))
    for i in range(n):
        for j in range(i):
            a, b = sheets[i], sheets[j]
            x, y = max(a.box[0], b.box[0]), max(a.box[1], b.box[1])
            r, q = min(a.box[2], b.box[2]), min(a.box[3], b.box[3])
            if x >= r or y >= q:
                continue
            u = a.z[y - a.box[1] : q - a.box[1], x - a.box[0] : r - a.box[0]]
            v = b.z[y - b.box[1] : q - b.box[1], x - b.box[0] : r - b.box[0]]
            both = (u > EMPTY / 2) & (v > EMPTY / 2)
            over[i, j], over[j, i] = (both & (u >= v)).sum(), (both & (u < v)).sum()
    return over


def back_to_front(sheets):
    """Paint an object after everything it covers, as far as the overlaps allow.

    A part painted early leaves a hole in the later ones it covers, which shows when somebody
    moves it. Start from a plain sort, then put each part where the fewest such pixels remain.
    """
    over = overlaps(sheets)
    n = len(sheets)
    size = np.array([(s.z > EMPTY / 2).sum() for s in sheets])
    for i, j in zip(*np.nonzero(over)):
        # Masks keep any order right. Of an interwoven pair, paint the finer part last.
        pair = over[i, j] + over[j, i]
        if size[i] < 0.5 * size[j] and min(over[i, j], over[j, i]) > 0.08 * pair:
            over[i, j], over[j, i] = pair, 0
    covers = over > over.T
    left, order = set(range(n)), []
    while left:
        rest = list(left)
        i = min(left, key=lambda i: (covers[i, rest].sum(), sheets[i].z.max()))
        order.append(i)
        left.remove(i)
    for _ in range(8):
        before = list(order)
        for i in before:
            at = order.index(i)
            others = order[:at] + order[at + 1 :]
            # The cost at each place: what i cuts from later parts, and earlier ones from i.
            later = np.append(np.cumsum(over[i, others][::-1])[::-1], 0)
            earlier = np.append(0, np.cumsum(over[others, i]))
            cost = later + earlier
            if cost.min() < cost[at]:
                order = others
                order.insert(int(cost.argmin()), i)
        if order == before:
            break
    return order


def fit(parts, basis, w, h, span=None, target=None, fill=0.84):
    """The span and target that let the whole subject fill the page, from a tiny first look."""
    ends = np.concatenate([p.corners for p in parts])
    flat = ends @ basis.T
    middle = (flat.min(0) + flat.max(0)) / 2
    wide, high = np.ptp(flat, axis=0)[:2]
    small = max(high, wide * h / w) * 1.04
    eye = Eye(basis, middle @ basis, small / 200, round(200 * w / h), 200)
    seen = np.zeros((eye.h, eye.w), bool)
    for p in parts:
        s = march(p, eye)
        if s is not None:
            seen[s.at] |= s.z > EMPTY / 2
    ys, xs = np.nonzero(seen)
    if not len(xs):
        raise ValueError("Nothing is left to draw. Check carve and box.")
    if target is None:
        x, y = (xs.min() + xs.max()) / 2, (ys.min() + ys.max()) / 2
        target = eye.rays(np.array([x]), np.array([y]))[0]
    if span is None:
        # The target may be off centre, so the farthest edge decides.
        cx, cy, _ = eye.project(np.asarray(target, float))
        across = 2 * max(cx - xs.min(), xs.max() + 1 - cx) * eye.step
        up = 2 * max(cy - ys.min(), ys.max() + 1 - cy) * eye.step
        span = max(up, across * h / w) / fill
    return float(span), tuple(float(v) for v in target)


def draw(
    title,
    parts,
    *,
    w=1440,
    h=1080,
    azimuth=0,
    elevation=36,
    span=None,
    target=None,
    floor=None,
    paper=PAPER,
    scale=1.0,
    reach=None,
    log=print,
    light_side="left",
):
    """Returns the scene and what each part showed.

    `span` is the height of the page in scene units and `target` the scene point in its middle.
    Leave either out and the subject is measured and framed. `floor` is the height of the table
    that catches the shadow. `scale` is the working size: 0.6 for a draft, 1.6 for a delivery.
    """
    ids = [p.id for p in parts]
    if len(set(ids)) != len(ids) or {"paper", "shadow"} & set(ids):
        raise ValueError(
            "Give every part its own id. The names paper and shadow are taken."
        )
    start = time.perf_counter()
    basis = frame(azimuth, elevation)
    if span is None or target is None:
        span, target = fit(parts, basis, w, h, span, target)
        log(
            f"framed: span={span:.2f}, target=({', '.join(f'{v:.2f}' for v in target)})"
        )
    reach = reach or span * 0.085
    eye = Eye(
        basis,
        np.asarray(target, float),
        span / (h * scale),
        round(w * scale),
        round(h * scale),
    )
    sheets = []
    log(f"Drawing {len(parts)} solids")
    for p in parts:
        tick = time.perf_counter()
        s = march(p, eye)
        if s is not None and (s.z > EMPTY / 2).any():
            sheets.append(s)
        if time.perf_counter() - tick > 1:
            log(f"  {p.id} {time.perf_counter() - tick:.1f}s")
    log(f"Drawing the light · {time.perf_counter() - start:.0f} s")
    direction = SUN if light_side == "left" else SUN * (-1, 1, 1)
    lamp = Lamp(parts, direction @ basis, round(1100 * min(1.6, scale)))
    # The floor needs only the lamp. Finish its page-sized blurs before lighting the sheets.
    scene = Scene(w, h, title)
    if paper:
        scene.layer("paper", "ground", "Paper", plane=-2).rect(Box(0, 0, w, h), paper)
    if floor is not None:
        ground_shadow(scene, lamp, eye, scale, floor)
    depth = np.full((eye.h, eye.w), EMPTY, np.float32)
    for s in sheets:
        np.maximum(depth[s.at], s.z, out=depth[s.at])
    # Budget about four million pixels of per-worker scratch space across
    # sheets. Keep a second worker free for the small parts beside a large one.
    big = sorted(sheets, key=lambda s: -s.z.size)
    workers = max(2, 4_000_000 // big[0].z.size) if big else 1
    with ThreadPoolExecutor(min(6, workers)) as pool:
        list(pool.map(lambda s: light(s, depth, eye, lamp, reach, direction), big))
    lamp = None
    log(f"Drawing the washes · {time.perf_counter() - start:.0f} s")
    done = np.full_like(depth, EMPTY)
    jobs = []
    tuck = np.ones((2 * round(scale) + 1,) * 2, np.uint8)
    for i in back_to_front(sheets):
        s = sheets[i]
        solid = s.z > EMPTY / 2
        shown = (s.z > done[s.at] - 1e-4) & solid
        s.seen = (s.z > depth[s.at] - 1e-4) & solid
        np.maximum(done[s.at], s.z, out=done[s.at])
        if shown.sum() < 6 * scale**2:
            continue
        # Tuck the edge a little under a nearer part that was painted earlier.
        jobs.append(
            (s, (cv2.dilate(shown.astype(np.uint8), tuck) > 0) & solid, scale, i + 1)
        )
    depth = done = None  # Both depth maps can go before the contour masks are made.
    if len(jobs) > 1:
        pigment()  # Build the shared grain once before workers can race to fill its cache.
    with ThreadPoolExecutor(min(8, workers)) as pool:
        painted = list(pool.map(lambda job: paint(*job), jobs))
    for (s, *_), marks in zip(jobs, painted):
        if not marks:
            continue
        layer = scene.layer(s.part.id, "node", s.part.label, plane=len(scene.layers))
        for name, ops, fill, stroke, width, alpha in marks:
            layer.path(name, ops, fill, stroke, width, alpha)
        layer.frame = layer.bounds
    log(f"Drawing finished · {time.perf_counter() - start:.0f} s")
    return scene, sheets, eye
