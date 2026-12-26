"""Exploded axonometric of a clathrin-coated vesicle, in matte gouache.

The coat, adaptors and receptor complex are drawn from deposited coordinates at one
common scale. The size of the membrane, the number and places of the adaptors and
receptors, the single span that anchors the receptor, and all colours are illustrative.
"""

import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "sci-vector" / "scripts"))
from harness import gate
from harness.exports import render_png, svg_text, write_set
from harness.graph import save_scene
from harness.scene import Box, Scene, mix, union
from harness.spec import FigureSpec
from structures import cif
from structures.shapes import band, curves, resample

W, H = 1200, 1800
S = 0.90  # Page units for one angstrom, shared by every part.
CX = 560
ELEVATION, AZIMUTH = math.radians(31), math.radians(12)
# At this radius the adaptors clear the coat once the stack is closed.
MEMBRANE, THICK = 158.0, 42.0
HEAD = 5.0

RIGHT = np.array([math.cos(AZIMUTH), math.sin(AZIMUTH), 0.0])
UP0 = np.array([0.0, 0.0, 1.0])
FRONT = np.cross(RIGHT, UP0)
UP = UP0 * math.cos(ELEVATION) - FRONT * math.sin(ELEVATION)
NEAR = FRONT * math.cos(ELEVATION) + UP0 * math.sin(ELEVATION)
VIEW = np.stack([RIGHT, UP, NEAR])  # Rows of a proper rotation.
SUN = np.array([-0.52, 0.62, 0.59])
SUN /= np.linalg.norm(SUN)
SUN_WORLD = SUN @ VIEW

# Page height of the centre of each part, top to bottom.
LEVEL = {"coat": 430, "cap": 806, "cargo": 962, "bowl": 1068, "cradle": 1352}
RISE = {k: (LEVEL["cradle"] - v) / (S * math.cos(ELEVATION)) for k, v in LEVEL.items()}

PAPER = "F5EFE0"
SHADE = "5B5560"
ACCENT = ("coat", 16)
INKS = {
    "coat": "2F4A60 45627A 5F7D92 7F9AA9 A3B8BF CBD7D6",
    "far": "B4C0C1 BEC8C7 C9D0CC D3D8D2 DDE0D7 E7E7DC",
    "accent": "7A2A1B 9C3A24 BD5030 D56D47 E58F6B F2B898",
    "skin": "557F79 6D958C 87AB9F A2C0B2 BED2C4 D8E1D1 EAEBDC",
    "lumen": "94643F AF7C52 C89564 DBAE7E E8C79A F1DAB5 F6E8CD",
    "tail": "B98F4C CFAA66 E2C486 F0DBA9 F8EAC6",
    "head": "5B857F 86AAA1 B0CABD D5E1D2 F4F4E6",
    "adaptor": "A88748 BC9C5C CFB277 E0C895 EDDBB2 F6EACD",
    "beta": "98694A AF8160 C69B78 D8B594 E7CDB1 F4E4CF",
    "small": "A89E84 BDB499 D0C8AE E0DAC4 ECE8D7 F7F5EA",
    "receptor": "5B7063 748A79 90A591 ACBDA8 C6D2BC DFE5D0",
    "ligand": "6B4359 845871 A0748A BA94A2 D1B4BA E6D3D1",
}


def ramp(ink, t):
    colours = (INKS[ink] if isinstance(ink, str) else ink[0]).split()
    s = min(max(t, 0), 1) * (len(colours) - 1)
    i = min(int(s), len(colours) - 2)
    colour = mix(colours[i], colours[i + 1], s - i)
    if not isinstance(ink, str):
        colour = mix(colour, ramp(ink[1], t), ink[2])
    return colour


class Plate:
    """A depth buffer for one part. Nothing outside the part can cut into it."""

    def __init__(self, k, bounds):
        self.k = k
        x, y, r, b = bounds
        self.u, self.v = math.floor((x - 6) * k), math.floor((y - 6) * k)
        self.w = math.ceil((r + 6) * k) - self.u
        self.h = math.ceil((b + 6) * k) - self.v
        self.z = np.full((self.h, self.w), -1e4, np.float32)
        self.id = np.zeros((self.h, self.w), np.uint8)

    def splat(self, page, depth, radius, tag=1):
        k = self.k
        radius = np.broadcast_to(radius, len(page))
        place = page * k - (self.u, self.v)
        for (x, y), z, r in zip(place, depth * k, radius * k):
            a, b = max(0, int(x - r)), max(0, int(y - r))
            c, d = min(self.w, int(x + r) + 2), min(self.h, int(y + r) + 2)
            if a >= c or b >= d:
                continue
            yy, xx = np.ogrid[b:d, a:c]
            t = r * r - (xx - x) ** 2 - (yy - y) ** 2
            height = z + np.sqrt(np.maximum(t, 0))
            patch = self.z[b:d, a:c]
            hit = (t > 0) & (height > patch)
            patch[hit] = height[hit]
            self.id[b:d, a:c][hit] = tag

    @property
    def mask(self):
        return self.id > 0

    def grid(self):
        """Page coordinates of the pixel centres."""
        x = (np.arange(self.w, dtype=np.float32) + self.u + 0.5) / self.k
        y = (np.arange(self.h, dtype=np.float32) + self.v + 0.5) / self.k
        return x[None, :], y[:, None]

    def grain(self, seed):
        y = (np.arange(self.h) + self.v) / self.k * 0.5 + seed * 137
        x = (np.arange(self.w) + self.u) / self.k * 0.5 + seed * 71
        field = pigment()
        n = len(field)
        # Bilinear lookup keeps the wash edges the same at every working size.
        xx, yy = np.meshgrid(
            (x % (n - 2)).astype(np.float32), (y % (n - 2)).astype(np.float32)
        )
        return cv2.remap(field, xx, yy, cv2.INTER_LINEAR)


def around(page, pad):
    lo, hi = page.min(0) - pad, page.max(0) + pad
    return max(0, lo[0]), max(0, lo[1]), min(W, hi[0]), min(H, hi[1])


def see(world, level):
    """World angstroms to page position and depth, in page units."""
    v = np.asarray(world) @ VIEW.T
    return np.stack([CX + S * v[:, 0], level - S * v[:, 1]], 1), S * v[:, 2]


def smooth(field, sigma):
    return cv2.GaussianBlur(field, (0, 0), max(0.35, sigma))


@lru_cache(maxsize=1)
def pigment():
    grain = np.random.default_rng(3424).normal(0, 1, (900, 900)).astype(np.float32)
    return 0.9 * 1.5 * smooth(grain, 1.5) + 0.75 * 5 * smooth(grain, 5)


def relief(plate, soften, reach):
    """Matte light on a depth buffer: facing, open sky and soft recesses."""
    m, k = plate.mask, plate.k
    f = m.astype(np.float32)

    def average(r):
        return smooth(plate.z * f, r * k) / np.maximum(1e-4, smooth(f, r * k))

    depth = np.where(m, average(soften), 0) / k
    gy, gx = np.gradient(depth, 1 / k)
    length = np.sqrt(1 + gx * gx + gy * gy)
    lit = (-gx * SUN[0] + gy * SUN[1] + SUN[2]) / length
    sky = (0.75 * gy + 0.66) / length
    hollow = np.clip((average(reach) / k - depth) / reach, -0.4, 1.2)
    return lit, sky, hollow


def outline(plate, mask, sigma=0.7, least=10.0, step=6.5):
    """Smooth closed curves around a mask, in page units.

    Points crowd where a curve turns and thin out along its straight runs.
    """
    k = plate.k
    field = np.pad(smooth(mask.astype(np.float32), sigma * k), 3)
    found, _ = cv2.findContours(
        (field > 0.5).astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE
    )
    loops = []
    for c in found:
        if cv2.contourArea(c) < least * k * k:
            continue
        line = (c[:, 0, :].astype(float) - 3 + 0.5 + (plate.u, plate.v)) / k
        line = gaussian_filter1d(resample(line, 0.6), 1.5, axis=0, mode="wrap")
        heading = np.unwrap(np.arctan2(*np.gradient(line, axis=0).T[::-1]))
        bend = np.abs(np.gradient(gaussian_filter1d(heading, 3))) / 0.6
        weight = gaussian_filter1d(1 + 6 * np.minimum(bend, 0.3), 4, mode="wrap")
        along = np.r_[0, np.cumsum(weight) * 0.6]
        count = max(8, round(along[-1] / step))
        at = np.linspace(0, along[-1], count, endpoint=False)
        ring = np.vstack([line, line[:1]])
        loops.append(np.stack([np.interp(at, along, ring[:, i]) for i in (0, 1)], 1))
    return curves(loops)


def washes(
    plate, name, value, mask, ink, count, sigma=0.7, least=10.0, base=None, step=6.5
):
    """One opaque ground, then lighter tones laid inside it."""
    marks = []
    for i in range(count):
        area = mask & (value >= i / count) if i else (mask if base is None else base)
        ops = outline(plate, area, sigma, least if i else 2, step)
        if ops:
            marks.append((f"{name} · tone {i + 1}", ops, ramp(ink, i / (count - 1)), 1))
    return marks


# ---------------------------------------------------------------- light

SIDE = np.cross(SUN_WORLD, UP0)
SIDE /= np.linalg.norm(SIDE)
LAMP = np.stack([SIDE, np.cross(SUN_WORLD, SIDE), SUN_WORLD])


class Shadow:
    """Depth of a part seen from the light. World coordinates, in angstroms."""

    def __init__(self, world, radius, step=1.5):
        p = np.asarray(world) @ LAMP.T
        r = np.broadcast_to(radius, len(p))
        self.step, self.lo = step, p[:, :2].min(0) - 40
        size = np.ceil((p[:, :2].max(0) + 40 - self.lo) / step).astype(int)
        self.top = np.full((size[1], size[0]), -1e5, np.float32)
        for (x, y, z), q in zip(p, r):
            u, v, n = (x - self.lo[0]) / step, (y - self.lo[1]) / step, q / step
            a, b, c, d = int(u - n), int(v - n), int(u + n) + 2, int(v + n) + 2
            yy, xx = np.ogrid[b:d, a:c]
            hit = (xx - u) ** 2 + (yy - v) ** 2 < n * n
            patch = self.top[b:d, a:c]
            patch[hit] = np.maximum(patch[hit], z)

    def on(self, world, soft=3.0, bias=6.0):
        """How much of the light this part keeps from each point, 0 to 1."""
        p = np.asarray(world, np.float32) @ LAMP.T.astype(np.float32)
        u = (p[..., 0] - self.lo[0]) / self.step
        v = (p[..., 1] - self.lo[1]) / self.step
        covered = smooth((self.top > -9e4).astype(np.float32), soft / self.step)
        z = cv2.remap(
            cv2.dilate(self.top, np.ones((5, 5))),
            u.astype(np.float32),
            v.astype(np.float32),
            cv2.INTER_NEAREST,
            borderValue=-1e5,
        )
        c = cv2.remap(
            covered, u.astype(np.float32), v.astype(np.float32), cv2.INTER_LINEAR
        )
        return np.where(z > p[..., 2] + bias, c, 0)


# ---------------------------------------------------------------- parts


def lift(name):
    return np.array([0, 0, RISE[name]])


def ball(plate, level, radius, far=False):
    """World position on a sphere for each pixel, and where the sphere is."""
    x, y = plate.grid()
    x, y = (x - CX) / S, (level - y) / S
    x, y = np.broadcast_arrays(x, y)
    r2 = x * x + y * y
    z = np.sqrt(np.maximum(0, radius**2 - r2)) * (-1 if far else 1)
    world = x[..., None] * RIGHT + y[..., None] * UP + z[..., None] * NEAR
    return world.astype(np.float32), r2 < radius**2


def lambert(world, radius, inward=False):
    n = world / radius * (-1 if inward else 1)
    return (
        n @ SUN_WORLD.astype(np.float32),
        n @ UP0.astype(np.float32),
        n @ NEAR.astype(np.float32),
    )


def cap(job):
    level = LEVEL["cap"]
    r = MEMBRANE * S
    plate = Plate(job["k"], (CX - r, level - r, CX + r, level + r))
    world, inside = ball(plate, level, MEMBRANE)
    mask = inside & (world[..., 2] >= 0)
    lit, sky, face = lambert(world, MEMBRANE)
    value = 0.30 + 0.52 * lit + 0.12 * sky - 0.10 * (1 - face) ** 3
    value += 0.075 * plate.grain(1)
    marks = washes(plate, "Membrane", value, mask, "skin", 11, 0.7, 7)
    rng = np.random.default_rng(11)
    p, _t, size = rim_beads(rng, MEMBRANE - HEAD * 0.9)
    q = p @ FRONT > -8
    page, z = see(p[q] - [0, 0, 2.2], level)
    lip = Plate(job["k"], around(page, 9))
    lip.splat(page, z, size[q] * S)
    lit, sky, hollow = relief(lip, 0.6, 4)
    edge = washes(
        lip,
        "Heads",
        0.16 + 0.60 * lit + 0.10 * sky - 0.3 * hollow,
        lip.mask,
        "head",
        5,
        0.32,
        1.6,
        step=5.0,
    )
    lattice = Shadow(job["coat"] + lift("coat"), 12.0).on(world + lift("cap"), 5)
    dark = []
    for i, cut in enumerate((0.38, 0.72)):
        ops = outline(plate, mask & (lattice > cut), 1.0, 20)
        if ops:
            dark.append((f"Shade {i + 1}", ops, "27525A", 0.17))
    return {"lip": edge, "cap": marks, "shade": dark}


def rim_beads(rng, radius, turn=0.0):
    count = round(math.tau * radius / (2.02 * HEAD))
    t = (np.arange(count) + turn) / count * math.tau
    t += rng.normal(0, 0.1, count) / count
    p = radius * (np.cos(t)[:, None] * RIGHT + np.sin(t)[:, None] * FRONT)
    return p, t, HEAD * rng.uniform(0.9, 1.08, count)


def bowl(job):
    level = LEVEL["bowl"]
    r = MEMBRANE * S
    plate = Plate(job["k"], (CX - r, level - r, CX + r, level + r))
    outer, near = ball(plate, level, MEMBRANE)
    skin = near & (outer[..., 2] < 0)
    inner, _ = ball(plate, level, MEMBRANE - THICK, far=True)
    x, y = plate.grid()
    up = (level - y) / S / math.sin(ELEVATION)
    flat = np.hypot((x - CX) / S, up)
    face = (flat <= MEMBRANE) & (flat >= MEMBRANE - THICK)
    lumen = flat < MEMBRANE - THICK  # Only the open mouth shows the inner wall.
    lit, sky, front = lambert(outer, MEMBRANE)
    value = 0.36 + 0.50 * lit + 0.10 * sky - 0.12 * (1 - front) ** 3
    value += 0.075 * plate.grain(2)
    marks = {"bowl": washes(plate, "Membrane", value, skin | face, "skin", 11, 0.7, 7)}
    # Light enters through the mouth. A point is lit when its ray leaves by the mouth.
    lit, sky, _ = lambert(inner, MEMBRANE - THICK, True)
    open_ = np.zeros(lumen.shape, np.float32)
    rng = np.random.default_rng(8)
    for _ in range(18):
        d = SUN_WORLD + rng.normal(0, 0.055, 3)
        d /= np.linalg.norm(d)
        t = -2 * (inner @ d.astype(np.float32))
        leaves = inner[..., 2] + t * d[2]
        open_ += (leaves > 0) / 18
    value = 0.22 + 0.10 * sky + open_ * (0.20 + 0.42 * np.maximum(lit, 0))
    value += 0.17 * np.clip(-inner[..., 2] / MEMBRANE, 0, 1) * open_
    value += 0.06 * plate.grain(3)
    marks["lumen"] = washes(plate, "Lumen", value, lumen, "lumen", 11, 0.7, 7)
    # The bilayer, seen on the flat of the cut.
    rng = np.random.default_rng(5)
    tails, heads = (
        Plate(
            job["k"], (CX - r - 8, level - r / 2 - 14, CX + r + 8, level + r / 2 + 14)
        ),
        None,
    )
    heads = Plate(
        job["k"], (CX - r - 8, level - r / 2 - 14, CX + r + 8, level + r / 2 + 14)
    )
    for radius, inwards in ((MEMBRANE - HEAD, -1), (MEMBRANE - THICK + HEAD, 1)):
        p, t, size = rim_beads(rng, radius, 0.5 * (inwards > 0))
        page, z = see(p, level)
        heads.splat(page, z, size * S)
        for q, a in zip(p, t):
            out = q / radius
            side = -math.sin(a) * RIGHT + math.cos(a) * FRONT
            for s in (-1, 1):
                reach = rng.uniform(13.2, 15.6)
                along = np.linspace(2, reach, 9)
                sway = s * 2.1 + np.sin(along / 5 + rng.uniform(0, 6)) * 0.7
                pts = q + inwards * along[:, None] * out + sway[:, None] * side
                page, z = see(pts, level)
                tails.splat(page, z, 1.75 * S)
    ground = outline(plate, face, 0.5, 4, 5)
    marks["tails"] = [("Bilayer core", ground, "A97F42", 1)]
    for key, item, count, soften in (
        ("tails", tails, 4, 0.5),
        ("heads", heads, 5, 0.6),
    ):
        lit, sky, hollow = relief(item, soften, 4)
        value = 0.22 + 0.62 * lit + 0.12 * sky - 0.35 * hollow
        marks.setdefault(key, []).extend(
            washes(
                item,
                key.capitalize(),
                value,
                item.mask,
                key[:-1],
                count,
                0.32,
                1.6,
                step=5.0,
            )
        )
    return marks


def trace(x, spacing=2.5):
    """A smooth line through a chain, evenly spaced in space."""
    core = gaussian_filter1d(x, 20, axis=0, mode="nearest")
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(core, axis=0), axis=1))]
    at = np.linspace(0, along[-1], int(along[-1] / spacing))
    return np.stack([np.interp(at, along, core[:, i]) for i in range(3)], 1)


TERMINAL, ANKLE = 330, 838


def triskelion(job):
    """Terminal domains keep their shape. The solenoid becomes an even tube."""
    t, level = job["item"], job["level"]
    page, _ = see(np.vstack(t["legs"]), level)
    plate = Plate(job["k"], around(page, 16))
    for x in t["legs"]:
        page, z = see(x[:TERMINAL], level)
        plate.splat(page, z, 7.0 * S, 1)
        line = trace(x[TERMINAL - 12 :])
        split = np.linalg.norm(line - x[ANKLE], axis=1).argmin()
        # Short steps carry the pale inner stretch into the outer lattice.
        tag = 1 + np.searchsorted(split + np.array([-18, 0, 18]), np.arange(len(line)))
        n = np.linspace(0, 1, len(line))
        page, z = see(line, level)
        radius = 9.0 + 2.6 * np.sqrt(n)
        for i in range(1, 5):
            q = tag == i
            plate.splat(page[q], z[q], radius[q] * S, i)
    lit, sky, hollow = relief(plate, 2.0, 10)
    value = 0.12 + 0.56 * lit + 0.17 * sky - 0.34 * hollow
    value += 0.05 * plate.grain(job["seed"])
    marks = washes(
        plate,
        "Leg",
        value,
        plate.mask,
        (job["ink"], "far", job["haze"]),
        6,
        0.65,
        9,
        step=8.5,
    )
    # Thin veils of air lie over the stretch that turns inward.
    share = (job["inner"] - job["haze"]) / (1 - job["haze"])
    each = 1 - (1 - share) ** (1 / 3)
    for i in range(1, 4):
        ops = outline(plate, plate.mask & (plate.id <= i), 0.65, 9, 8.5)
        marks.append((f"Air {i}", ops, job["air"], each))
    return marks


def lump(job):
    """A protein from its atoms, as one soft form per chain group."""
    marks = []
    page, _ = see(np.vstack([g[0] for g in job["groups"]]), job["level"])
    plate = Plate(job["k"], around(page, 9))
    for i, (xyz, ink, radius) in enumerate(job["groups"]):
        page, z = see(xyz, job["level"])
        plate.splat(page, z, radius * S, i + 1)
    lit, sky, hollow = relief(plate, job.get("soften", 2.0), 9)
    value = 0.16 + 0.54 * lit + 0.18 * sky - 0.36 * hollow
    value += 0.04 * plate.grain(job["seed"])
    if "receiver" in job:
        marks += job["receiver"](job, plate)
    # A ground under every chain closes the seams between them.
    ground = outline(plate, plate.mask, 0.6, 4)
    marks.append(("Ground", ground, ramp(job["groups"][0][1], 0), 1))
    for i, (_, ink, _) in enumerate(job["groups"]):
        mask = plate.id == i + 1
        if mask.any():
            marks += washes(plate, job["names"][i], value, mask, ink, 6, 0.6, 5)
    return marks


def on_cap(job, _):
    """The adaptor's own shadow on the membrane. It travels with the adaptor."""
    level, r = LEVEL["cap"], MEMBRANE * S
    plate = Plate(job["k"], (CX - r, level - r, CX + r, level + r))
    world, inside = ball(plate, level, MEMBRANE)
    dark = Shadow(np.vstack([g[0] for g in job["groups"]]), 5.0).on(world, 4)
    ops = outline(plate, inside & (world[..., 2] >= 0) & (dark > 0.45), 0.9, 12)
    return [("Cast shadow", ops, "27525A", 0.30)] if ops else []


def on_lumen(job, _):
    level, r = LEVEL["bowl"], MEMBRANE * S
    plate = Plate(job["k"], (CX - r, level - r, CX + r, level + r))
    world, _ = ball(plate, level, MEMBRANE - THICK, far=True)
    x, y = plate.grid()
    mouth = np.hypot((x - CX) / S, (level - y) / S / math.sin(ELEVATION))
    mouth = mouth < MEMBRANE - THICK - 2 * HEAD
    pts = np.vstack([g[0] for g in job["groups"]]) + job["above"]
    dark = Shadow(pts, 5.0).on(world, 5)
    ops = outline(plate, mouth & (dark > 0.45), 0.9, 12)
    return [("Cast shadow", ops, "6B3F26", 0.30)] if ops else []


def floor_shadow(job):
    """One shadow of the lower parts on the sheet they stand on."""
    level, total = LEVEL["cradle"], None
    for world, radius, soft in job["casters"]:
        far = (world[:, 2] - job["ground"]) / SUN_WORLD[2]
        page, _ = see(world - far[:, None] * SUN_WORLD, level)
        field = Plate(job["k"], (0, 1000, W, H))
        field.splat(page, np.zeros(len(page)), radius * S)
        part = smooth(field.mask.astype(np.float32), soft * job["k"])
        total = part if total is None else np.maximum(total, part)
    marks = []
    for i, cut in enumerate((0.34, 0.5, 0.66)):
        ops = outline(field, total > cut, 0.8, 24, 5)
        marks.append((f"Shadow {i + 1}", ops, SHADE, 0.075))
    return marks


# ---------------------------------------------------------------- data


def load(folder, key):
    """Read the named source on every run, including after a file is replaced."""
    model = cif.read(Path(folder) / f"{key}-assembly1.cif")
    return {
        name: getattr(model, name)
        for name in ("xyz", "chain", "entity", "seq", "polymer", "comp")
    }


def splice(chains):
    """Rejoin each physical leg.

    Entry 1XI4 names three stretches of a leg after three different chains, so one
    chain jumps by about 150 angstroms after residues 838 and 1279. The neighbouring
    residue across each break lies 3 to 10 angstroms away, under another name.
    """
    names = list(chains)
    ends = {r: np.array([chains[n][r - 1] for n in names]) for r in (838, 1279)}

    def before(point, residue):
        gap = np.linalg.norm(ends[residue] - point, axis=1)
        assert gap.min() < 10
        return names[int(gap.argmin())]

    legs, used = {}, []
    for name in names:
        middle = before(chains[name][1279], 1279)
        outer = before(chains[middle][838], 838)
        used.append((outer, middle))
        legs[name] = np.vstack(
            [chains[outer][:838], chains[middle][838:1279], chains[name][1279:]]
        )
    # Every stretch is used once.
    assert all(len(set(column)) == len(names) == 108 for column in zip(*used))
    return legs


def triskelia(m):
    """Legs of the coat, collected in threes around their shared hub."""
    xyz, names, heavy, seq = m["xyz"], m["chain"], m["entity"] == "1", m["seq"]
    legs = {}
    for name in sorted(set(names[heavy])):
        take = heavy & (names == name)
        legs[name] = xyz[take][np.argsort(seq[take])]
    legs = splice(legs)
    hubs = {n: x[-40:].mean(0) for n, x in legs.items()}
    left, groups = sorted(legs), []
    while left:
        near = sorted(left, key=lambda n: np.linalg.norm(hubs[n] - hubs[left[0]]))[:3]
        assert max(np.linalg.norm(hubs[a] - hubs[near[0]]) for a in near) < 20
        groups.append(near)
        left = [n for n in left if n not in near]
    assert len(groups) == 36
    return [
        {"legs": [legs[n] for n in g], "hub": np.mean([hubs[n] for n in g], 0)}
        for g in groups
    ]


def frame(up, spin=0.0):
    up = np.asarray(up, float) / np.linalg.norm(up)
    side = np.cross(up, [0.31, 0.95, 0.05])
    side /= np.linalg.norm(side)
    back = np.cross(up, side)
    c, s = math.cos(spin), math.sin(spin)
    return np.stack([c * side + s * back, -s * side + c * back, up])


def adaptor(m):
    """AP2 core by subunit, turned so its bound inositol phosphate faces down."""
    q, chain = m["polymer"].astype(bool), m["chain"]
    middle = m["xyz"][q].mean(0)
    _, _, v = np.linalg.svd(m["xyz"][q] - middle, full_matrices=False)
    site = v @ (m["xyz"][(~q) & (m["comp"] == "IHP")].mean(0) - middle)
    if site[2] > 0:
        v[2] = -v[2]
    v[0] *= np.sign(np.linalg.det(v))
    print("inositol phosphate, angstroms from the centre", np.round(site, 0))
    return [
        (m["xyz"][q & np.isin(chain, list(c))] - middle) @ v.T for c in ("A", "B", "MS")
    ]


def complex_(m):
    """Receptor dimer upright on its twofold axis, membrane side down."""
    q, chain = m["polymer"].astype(bool), m["chain"]
    xyz = m["xyz"]
    a, b = (xyz[q & (chain == c)] for c in ("A", "A-2"))
    middle = (a.mean(0) + b.mean(0)) / 2
    pa, pb = a - a.mean(0), b - b.mean(0)
    u, _, vt = np.linalg.svd(pa.T @ pb)
    turn = vt.T @ np.diag([1, 1, np.sign(np.linalg.det(vt.T @ u.T))]) @ u.T
    axis = np.linalg.eigh((turn + turn.T) / 2)[1][:, -1]
    first = m["seq"][q & (chain == "A")]
    if (a[first <= first.min() + 4].mean(0) - middle) @ axis > 0:
        axis = -axis
    f = frame(axis)
    out = {c: (xyz[q & (chain == c)] - middle) @ f.T for c in ("A", "A-2", "C", "C-2")}
    feet = [out[c][first <= first.min() + 4].mean(0) for c in ("A", "A-2")]
    print(
        "twofold", round(float(np.trace(turn)), 3), "feet", np.round(feet, 0).tolist()
    )
    return out, feet


# ---------------------------------------------------------------- sheet


def build(folder, k=1.5, workers=4, labels=True):
    scene = Scene(W, H, "Clathrin-coated vesicle | Exploded axonometric")
    scene.layer("ground", "ground", "Paper").rect(Box(0, 0, W, H), PAPER)
    items = triskelia(load(folder, "1XI4"))
    ap2 = adaptor(load(folder, "2VGL"))
    parts, feet = complex_(load(folder, "3S9L"))
    halves = {
        name: sorted(
            (t for t in items if t["hub"][2] * s > 0), key=lambda t: t["hub"] @ NEAR
        )
        for name, s in (("coat", 1), ("cradle", -1))
    }
    lines = {
        n: np.vstack([trace(x, 5) for t in h for x in t["legs"]])
        for n, h in halves.items()
    }
    ground = min(x[:, 2].min() for x in lines.values()) - 14
    jobs = {}

    def add(key, work, **job):
        jobs[key] = work, dict(job, k=k)

    add("floor", floor_shadow, ground=ground, casters=[(lines["cradle"], 8.5, 2.2)])
    add("cap", cap, coat=lines["coat"])
    add("bowl", bowl)
    for name, half in halves.items():
        for i, t in enumerate(half):
            d = t["hub"] @ FRONT / 370
            haze = float(np.clip(0.42 - 0.72 * d, 0, 0.92))
            one = (name, i + 1) == ACCENT
            tone = INKS["accent" if one else "coat"]
            add(
                f"{name}-{i + 1:02}",
                triskelion,
                item=t,
                level=LEVEL[name],
                seed=i + 3,
                ink=tone,
                haze=0.0 if one else haze,
                air="F3DCCB" if one else "D9DFD8",
                inner=0.42 if one else min(0.95, 0.68 + 0.38 * haze),
            )
    # Direction from the centre along RIGHT, FRONT and UP0, then the spin about it.
    spots = [
        (0.752, 0.314, 0.580, 4.94),
        (-0.829, 0.215, 0.516, 0.26),
        (-0.140, 0.442, 0.886, 0.84),
    ]
    for i, (a, b, c, turn) in enumerate(spots):
        up = a * RIGHT + b * FRONT + c * UP0
        f = frame(up, turn)
        low = np.percentile(np.vstack(ap2)[:, 2], 1)
        chains = [(c - [0, 0, low]) @ f + (MEMBRANE - 1) * f[2] for c in ap2]
        add(
            f"adaptor-{i + 1}",
            lump,
            names=["Alpha", "Beta", "Mu and sigma"],
            groups=[
                (c, ink, 3.6) for c, ink in zip(chains, ("adaptor", "beta", "small"))
            ],
            level=LEVEL["cap"],
            seed=i + 40,
            receiver=on_cap,
            soften=4.2,
        )
    # Turn the pair until both ligands show.
    spread = parts["C"].mean(0) - parts["C-2"].mean(0)
    turn = AZIMUTH - math.atan2(spread[1], spread[0]) - 0.10
    c, s = math.cos(turn), math.sin(turn)
    spin = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])
    groups = []
    for foot in feet:
        # One span per chain. Closed, it crosses both leaflets to the outer face.
        z = np.arange(-MEMBRANE, foot[2] + 2, 1.5)
        n = (z - z[0]) / (z[-1] - z[0])
        wave = np.stack(
            [foot[0] * (0.45 + 0.55 * n), foot[1] * (0.45 + 0.55 * n), z], 1
        )
        groups.append((wave @ spin, "receptor", 6.0))
    groups += [
        ((parts[c]) @ spin, ink, 3.6)
        for c, ink in (
            ("A", "receptor"),
            ("A-2", "receptor"),
            ("C", "ligand"),
            ("C-2", "ligand"),
        )
    ]
    add(
        "cargo",
        lump,
        groups=groups,
        level=LEVEL["cargo"],
        seed=60,
        names=["Stalk", "Stalk", "Receptor", "Receptor", "Transferrin", "Transferrin"],
        receiver=on_lumen,
        soften=2.6,
        above=lift("cargo") - lift("bowl"),
    )
    with ProcessPoolExecutor(workers) as pool:
        todo = {key: pool.submit(work, job) for key, (work, job) in jobs.items()}
        done = {key: f.result() for key, f in todo.items()}

    def put(key, role, label, marks):
        if marks:
            layer = scene.layer("node-" + key, role, label, plane=len(scene.layers))
            for name, ops, fill, alpha in marks:
                layer.path(name, ops, fill, opacity=alpha)
            layer.frame = layer.bounds

    def ring(name, front):
        for i, t in enumerate(halves[name]):
            if (t["hub"] @ FRONT > -40) == front:
                key = f"{name}-{i + 1:02}"
                put(key, "node", f"Clathrin triskelion, {name} {i + 1}", done[key])

    put("floor", "surface", "Shadow on the sheet", done["floor"])
    if labels:
        guides(scene)
    # This order holds whether the stack is open or closed.
    ring("cradle", False)
    ring("coat", False)
    b = done["bowl"]
    put("bowl", "surface", "Lower membrane", b["bowl"])
    put("lumen", "surface", "Lumen", b["lumen"])
    put("tails", "surface", "Acyl chains", b["tails"])
    put("heads", "surface", "Lipid heads", b["heads"])
    put("cargo", "node", "Transferrin on its receptor", done["cargo"])
    put("lip", "surface", "Lipid heads, upper edge", done["cap"]["lip"])
    put("cap", "surface", "Upper membrane", done["cap"]["cap"])
    put("shade", "surface", "Shadow of the coat", done["cap"]["shade"])
    # Work away from the sun, so no shadow falls over an adaptor drawn before it.
    for i in sorted(
        range(len(spots)),
        key=lambda i: (
            -np.dot(spots[i][:3], SUN_WORLD @ np.stack([RIGHT, FRONT, UP0]).T)
        ),
    ):
        put(
            f"adaptor-{i + 1}", "node", f"AP2 adaptor {i + 1}", done[f"adaptor-{i + 1}"]
        )
    ring("cradle", True)
    ring("coat", True)
    if labels:
        notes(scene)
    return scene


INK, FAINT = "2B3A42", "66706F"


def rule(layer, a, b, width=0.9, colour="8A8F88", name="Leader"):
    """A hairline as a filled shape, so it keeps its weight when a group is resized."""
    layer.path(name, curves([band(np.array([a, b], float), width)], 0), colour)


def guides(scene):
    left, right = CX - MEMBRANE * S, CX + MEMBRANE * S
    guide = scene.layer(
        "node-guides", "surface", "Assembly guides", plane=len(scene.layers)
    )
    for x in (left, right):
        y, end = LEVEL["cap"] + 12, LEVEL["bowl"] - 12
        while y < end:
            rule(guide, (x, y), (x, min(y + 9, end)), 1.0, "A9A696", "Guide")
            y += 15
    guide.frame = guide.bounds


def notes(scene):
    x = 872
    lattice, side = LEVEL["coat"], scene.get("node-adaptor-1").bounds
    cargo = max(
        (
            m.box
            for m in scene.get("node-cargo").marks
            if m.name.startswith("Transferrin")
        ),
        key=lambda box: box.right,
    )
    for key, start, head, text in (
        ("coat", (CX + 170, lattice - 254), "Clathrin coat", "36 triskelia, PDB 1XI4"),
        (
            "triskelion",
            (CX + 212, lattice - 163),
            "One triskelion",
            "three legs from one hub",
        ),
        ("adaptor", (side.right - 10, side.cy), "AP2 adaptor", "PDB 2VGL"),
        (
            "cargo",
            (cargo.right - 8, cargo.cy),
            "Transferrin on its receptor",
            "PDB 3S9L",
        ),
        (
            "membrane",
            (CX + (MEMBRANE - 9) * S, LEVEL["bowl"]),
            "Lipid bilayer",
            "size is illustrative",
        ),
    ):
        y = start[1]
        layer = scene.layer("node-note-" + key, "note", head, plane=len(scene.layers))
        tone = "9C3A24" if key == "triskelion" else INK
        rule(layer, start, (x - 12, y), 1.0, tone)
        layer.oval(*start, 2.6, 2.6, tone, name="Leader end")
        layer.text(head, x, y, 20, tone, family="serif", align="left")
        layer.text(text, x, y + 23, 13.5, FAINT, align="left")
        layer.frame = layer.bounds
    bar = scene.layer("node-scale", "note", "10 nm", plane=len(scene.layers))
    rule(bar, (84, 1716), (84 + 100 * S, 1716), 2.2, INK, "Scale")
    bar.text("10 nm", 84, 1736, 13.5, FAINT, align="left")
    bar.frame = bar.bounds


PARTS = {
    "coat": ("coat-",),
    "triskelion": (f"{ACCENT[0]}-{ACCENT[1]:02}",),
    "upper": ("lip", "cap", "shade", "adaptor-"),
    "receptor": ("cargo",),
    "lower": ("bowl", "lumen", "tails", "heads"),
    "cradle": ("cradle-",),
}


def crop(scene, prefixes):
    """The named groups alone, on a transparent sheet that fits them."""
    chosen = [
        g for g in scene.layers if g.id.removeprefix("node-").startswith(prefixes)
    ]
    box = union(g.bounds for g in chosen).grow(12)

    def move(ops):
        return [(op, *((x - box.x, y - box.y) for x, y in pts)) for op, *pts in ops]

    out = Scene(math.ceil(box.w), math.ceil(box.h), scene.title)
    for g in chosen:
        layer = out.layer(g.id, g.role, g.label, plane=g.plane)
        for m in g.marks:
            if m.name != "Cast shadow" or "cargo" not in prefixes:
                layer.path(m.name, move(m.ops), m.fill, opacity=m.opacity)
        layer.frame = layer.bounds
    return out


def save_page(page, stem):
    svg = svg_text(page)
    stem.with_suffix(".svg").write_text(svg, encoding="utf8")
    stem.with_suffix(".png").write_bytes(render_png(svg, min(2400, page.w * 3)))


def export(scene, dest, verify):
    write_set(scene, dest)
    save_scene(scene, dest / "graph.json")
    spec = FigureSpec.model_validate(
        {
            "title": scene.title,
            "print_title": False,
            "mode": "plate",
            "reading_direction": "radial",
            "aspect_ratio": W / H,
            "title_ref": "idea",
            "components": [
                {
                    "id": g.id,
                    "label": g.label,
                    "ref": "idea",
                    "print_label": g.role == "note",
                    "detail": "".join([m.text for m in g.marks if m.text][1:])
                    if g.role == "note"
                    else "",
                }
                for g in scene.layers
                if g.id != "ground"
            ],
        }
    )
    report = gate.inspect(scene, spec, dest)
    print(report["metrics"], report["warnings"][:4], flush=True)
    if report["errors"]:
        raise ValueError(report["errors"][:12])
    if verify:
        report["office"] = gate.verify_office(scene, dest)
        print(report["office"], flush=True)
    art = Scene(
        W,
        H,
        scene.title,
        layers=[
            g
            for g in scene.layers
            if g.role != "note" and g.id not in ("ground", "node-guides")
        ],
    )
    pages = {"art": art} | {f"parts/{k}": crop(scene, v) for k, v in PARTS.items()}
    (dest / "parts").mkdir()
    with ProcessPoolExecutor(3) as pool:
        list(pool.map(save_page, pages.values(), [dest / name for name in pages]))
    (dest / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")


def main():
    cv2.setNumThreads(1)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "folder",
        type=Path,
        help="Local directory containing the three assembly mmCIF files",
    )
    cli.add_argument("-o", "--out", type=Path, required=True)
    cli.add_argument(
        "--scale", type=float, default=2.0, help="Working pixels per page unit"
    )
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--proof", action="store_true", help="Write one PNG and stop")
    mode.add_argument(
        "--verify", action="store_true", help="Check a copy in PowerPoint"
    )
    a = cli.parse_args()
    missing = [
        name
        for name in ("1XI4-assembly1.cif", "2VGL-assembly1.cif", "3S9L-assembly1.cif")
        if not (a.folder / name).is_file()
    ]
    if missing:
        cli.error(
            "Missing local coordinates · "
            + ", ".join(missing)
            + ". No download was attempted."
        )
    if a.out.exists():
        cli.error("Choose a fresh output path.")
    if not 0.5 <= a.scale <= 3:
        cli.error("Choose a working scale between 0.5 and 3.")
    scene = build(a.folder, a.scale)
    print(
        len(scene.layers), "groups", sum(len(g.marks) for g in scene.layers), "shapes"
    )
    if a.proof:
        a.out.write_bytes(render_png(svg_text(scene), W * 2))
    else:
        a.out.mkdir(parents=True, exist_ok=False)
        export(scene, a.out, a.verify)


if __name__ == "__main__":
    main()
