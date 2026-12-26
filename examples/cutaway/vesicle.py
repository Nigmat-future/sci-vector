"""Oblique section of a vesicle, drawn as editable layers of watercolour.

All coordinates, counts and colours are illustrative. No measured structure, scale,
sequence or biological interaction is encoded in this study.
"""

import argparse
import json
import math
import random
import sys
from math import cos, pi, radians, sin, sqrt, tau
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sci-vector" / "scripts"))
from harness import gate, sculpt
from harness.exports import render_png, svg_text, write_set
from harness.graph import save_scene
from harness.scene import Box, Scene, mix
from harness.spec import FigureSpec

W, R, INNER = 1000, 354, 299
SHELL, BOWL, CORE, LIPID, HEAD = 1, 2, 3, 4, 5


def ramp(colors, t):
    s = min(max(t, 0), 1) * (len(colors) - 1)
    i = min(int(s), len(colors) - 2)
    return mix(colors[i], colors[i + 1], s - i)


class Section:
    """A sphere, opened along two planes meeting on a tilted diameter."""

    def __init__(self, size=1500, roll=27, tilt=53, seed=33):
        self.size = size
        self.s = size / W
        self.rng = random.Random(seed)
        self.label = np.zeros((size, size), np.uint8)
        self.z = np.full((size, size), -1000.0, np.float32)
        self.parts = {}
        a, b = radians(roll), radians(tilt)
        self.axis = np.array([cos(a) * cos(b), sin(a) * cos(b), sin(b)])
        self.across = np.array([-sin(a), cos(a), 0.0])
        self.toward = np.cross(self.axis, self.across)
        self.start, self.end = radians(43), radians(143)
        coords = (np.arange(size, dtype=np.float32) - size / 2) / self.s
        self.y, self.x = coords[:, None], coords[None, :]
        self.shell()
        self.sections = self.label.copy(), self.z.copy()
        self.lipids()
        self.base = self.label.copy(), self.z.copy()
        self.cargo()
        self.proteins()
        self.objects = self.label, self.z

    def radial(self, a):
        return cos(a) * self.across + sin(a) * self.toward

    def paint(self, part, valid, z):
        take = valid & (z > self.z)
        self.z[take] = z[take]
        self.label[take] = part

    def cut(self, z):
        a = self.x * self.across[0] + self.y * self.across[1]
        b = self.x * self.toward[0] + self.y * self.toward[1] + z * self.toward[2]
        return (b * cos(self.start) > a * sin(self.start)) & (
            b * cos(self.end) < a * sin(self.end)
        )

    def shell(self):
        self.parts.update(
            {
                SHELL: "Envelope",
                BOWL: "Lumen",
                CORE: "Membrane core",
                LIPID: "Acyl tails",
                HEAD: "Lipid heads",
            }
        )
        r2 = self.x**2 + self.y**2
        for r, part, side in [(R, SHELL, 1), (INNER, BOWL, -1)]:
            z = side * np.sqrt(np.maximum(0, r * r - r2))
            self.paint(part, (r2 < r * r) & ~self.cut(z), z)
        for a in (self.start, self.end):
            v = self.radial(a)
            n = np.cross(self.axis, v)
            z = -(self.x * n[0] + self.y * n[1]) / n[2]
            rr = r2 + z * z
            side = self.x * v[0] + self.y * v[1] + z * v[2]
            self.paint(CORE, (rr >= INNER**2) & (rr <= R**2) & (side > 0), z)

    def sphere(self, p, r, k):
        m = self.s
        x, y, z = p
        u, v = x * m + self.size / 2, y * m + self.size / 2
        a, b = max(0, int(u - r * m)), max(0, int(v - r * m))
        c, d = min(self.size, int(u + r * m) + 2), min(self.size, int(v + r * m) + 2)
        if a >= c or b >= d:
            return
        yy, xx = np.ogrid[b:d, a:c]
        t = r * r - ((xx - u) ** 2 + (yy - v) ** 2) / (m * m)
        height = z + np.sqrt(np.maximum(0, t))
        patch = self.z[b:d, a:c]
        hit = (t > 0) & (height > patch)
        patch[hit] = height[hit]
        self.label[b:d, a:c][hit] = k

    def tube(self, p, q, r, k):
        for v in np.linspace(
            p, q, max(2, math.ceil(math.dist(p, q) / min(1.55, r * 0.55)))
        ):
            self.sphere(v, r, k)

    def lipids(self):
        rand = self.rng
        radius = 7.8
        for a, f in ((self.start, -1), (self.end, 1)):
            u = self.radial(a)
            n = f * np.cross(self.axis, u)
            # The exposed chains lie above the section, facing the opening.
            for r, direction in ((R, -1), (INNER, 1)):
                count = round(pi * r / (radius * 2.11))
                for i in range(count):
                    t = pi * (i + 0.5) / count
                    v = cos(t) * self.axis + sin(t) * u
                    cross = cos(t) * u - sin(t) * self.axis
                    p = r * v - n * radius * 0.35
                    rs = radius * rand.uniform(0.9, 1.07)
                    self.sphere(p, rs, HEAD)
                    for side in (-1, 1):
                        w = side * radius * 0.39
                        end = p + direction * v * rand.uniform(25, 27) + cross * w
                        mid = (
                            p
                            + direction * v * 15
                            + cross * (w + rand.uniform(-1.35, 1.35))
                        )
                        self.tube(p + cross * w, mid, radius * 0.29, LIPID)
                        self.tube(mid, end, radius * 0.29, LIPID)

    def lobe(self, p, u, v, w, k, scale, seed):
        """An irregular folded volume built in a local orthonormal frame."""
        rng = random.Random(seed)
        for i in range(55):
            a = i * 2.4
            zz = 2 * (i + 0.5) / 55 - 1
            x, y = sqrt(1 - zz * zz) * cos(a), sqrt(1 - zz * zz) * sin(a)
            point = p + scale * (0.70 * x * u + 0.6 * y * v + 0.97 * zz * w)
            self.sphere(point, scale * rng.uniform(0.33, 0.5), k)
        self.sphere(p, scale * 0.76, k)

    def cargo(self):
        rng = random.Random(766)
        for i, (x, y, z, r) in enumerate(
            [
                (-45, -74, -70, 32),
                (54, -146, -48, 23),
                (10, 8, -64, 23),
                (86, -42, -173, 15),
            ]
        ):
            k = 10 + i
            self.parts[k] = f"Luminal protein {i + 1}"
            p = np.array([x, y, z])
            self.lobe(p, self.axis, self.across, self.toward, k, r, i + 42)
            self.lobe(
                p + self.axis * r * 1.03,
                self.toward,
                self.across,
                self.axis,
                k,
                0.74 * r,
                i + 48,
            )
        self.parts[15] = "Suspended particles"
        for _ in range(48):
            x, y, z = (
                rng.uniform(-110, 117),
                rng.uniform(-170, 55),
                rng.uniform(-180, -50),
            )
            if (
                math.hypot(x, y, z) < 210
                and self.z[
                    round(self.size / 2 + y * self.s), round(self.size / 2 + x * self.s)
                ]
                > -450
            ):
                self.sphere(np.array([x, y, z]), rng.uniform(1.5, 5.4), 15)

    def proteins(self):
        # Integral proteins exposed along the two lips of the section.
        self.rng = random.Random(112)
        for j, (angle, t, scale) in enumerate(
            [(self.start, 1.36, 1), (self.end, 1.46, 0.82)]
        ):
            k = 20 + j
            self.parts[k] = f"Membrane protein {j + 1}"
            u = self.radial(angle)
            axis = cos(t) * self.axis + sin(t) * u
            side = cos(t) * u - sin(t) * self.axis
            back = np.cross(axis, side)
            for strand in range(4):
                phi = strand * pi / 2 + 0.4
                w = side * cos(phi) + back * sin(phi)
                root = axis * (INNER - 9) + w * 11 * scale
                tip = axis * (R + 11) + w * 14 * scale
                self.tube(root, tip, 9 * scale, k)
            self.lobe((R + 21) * axis, side, back, axis, k, 24 * scale, j + 7)
            self.lobe(
                (R + 45) * axis + 12 * side, side, back, axis, k, 20 * scale, j + 8
            )
            self.lobe((INNER - 15) * axis, side, back, axis, k, 17 * scale, j + 9)
        visible = 0
        for i, (a, z, scale) in enumerate(
            [
                (169, 0.26, 0.89),
                (237, 0.25, 0.96),
                (127, 0.52, 0.9),
                (80, 0.2, 1),
                (18, 0.21, 0.79),
            ]
        ):
            a = radians(a)
            up = np.array([cos(a) * sqrt(1 - z * z), sin(a) * sqrt(1 - z * z), z])
            theta = math.atan2(up @ self.toward, up @ self.across) % tau
            if self.start < theta < self.end:
                continue
            k = 30 + visible
            visible += 1
            self.parts[k] = f"Surface glycoprotein {visible}"
            side = np.array([-sin(a), cos(a), 0.0])
            back = np.cross(side, up)
            self.lobe((R + 8) * up, side, back, up, k, 19 * scale, i)
            p = up * (R + 22 * scale)
            self.branch(p, up, side, back, scale, k, 2 if i % 2 else 3)

    def branch(self, p, up, side, back, s, k, depth):
        rng = self.rng
        q = p + s * (up * rng.uniform(15, 24) + side * rng.uniform(-6, 6))
        self.tube(p, q, 2.65 * s, k)
        self.sphere(q, 6.4 * s, k)
        if depth:
            for f in (-1, 1):
                angle = f * rng.uniform(0.53, 0.95)
                axis = up * cos(angle) + side * sin(angle)
                across = side * cos(angle) - up * sin(angle)
                self.branch(
                    q,
                    axis,
                    0.88 * across + 0.47 * back,
                    0.88 * back - 0.47 * across,
                    s * 0.91,
                    k,
                    depth - 1,
                )


# Shadow, diffuse, midtone, highlight and grazing light for each material.
PAINT = [
    "153E4F 356871 7AA4A2 B4CCC2 E2E4CF FEFAEF",
    "89745D B0977B D6B58E EAD5AC F5E6C8 FFF9E6",
    "785628 9F7D44 C49E67 E4CD93 F2E3B6 FFF8D8",
    "7D3B25 A55E39 C88754 D8A166 E5C785 FAE1B9",
    "253B48 3F6471 618B8D 8FB1A3 ACC8BF F0EFE0",
    "4C3833 895239 A66440 CE7543 E89D5D F3C586",
]


def tones(k):
    materials = {
        SHELL: 0,
        HEAD: 0,
        BOWL: 1,
        CORE: 2,
        LIPID: 2,
        10: 3,
        11: 4,
        12: 3,
        13: 4,
        15: 4,
        20: 3,
        21: 3,
    }
    return PAINT[materials[k] if k < 30 else 5].split()


def light(model, labels, z):
    """Shade from the view-space normal, local recesses and pigment variation."""
    region = labels > 0
    s = model.s

    def blur(field, r):
        return cv2.GaussianBlur(field, (0, 0), max(0.45, r * s))

    def average(r):
        return blur(z * region, r) / np.maximum(
            0.00001, blur(region.astype(np.float32), r)
        )

    depth = average(0.78)
    y, x = np.gradient(depth, 1 / s)
    length = np.sqrt(1 + x * x + y * y)
    key = (0.56 * x + 0.72 * y + 0.412) / length
    fill = (-0.67 * x + 0.05 * y + 0.62) / length
    spec = (0.34 * x + 0.42 * y + 0.84) / length
    macro = (model.x * (-0.48) + model.y * (-0.78) + z * 0.42) / R
    cavity = np.clip(
        0.034 * (average(5) - depth) + 0.012 * (average(11) - depth), -0.22, 1
    )
    inside = labels == BOWL
    rng = np.random.default_rng(3424)
    value = (
        0.42
        + 0.38 * key
        + 0.05 * fill
        + 0.115 * macro
        - 0.45 * cavity
        + 0.06 * np.clip(spec, 0, 1) ** 7
    )
    value[inside] = (
        0.41 - 0.28 * macro[inside] + 0.17 * key[inside] - 0.17 * cavity[inside]
    )
    skin = labels == SHELL
    value[skin] = 0.48 + 0.34 * macro[skin] + 0.14 * fill[skin] - 0.105 * cavity[skin]
    value[labels >= 10] += 0.078
    # Keep the wash boundaries independent of export sampling and resolution.
    noise = rng.normal(0, 1, (790, 790)).astype(np.float32)
    pigment = 0.068 * cv2.GaussianBlur(noise, (0, 0), 1.74) + 0.15 * cv2.GaussianBlur(
        noise, (0, 0), 4.74
    )
    value += cv2.resize(
        pigment, (model.size, model.size), interpolation=cv2.INTER_CUBIC
    )
    value[labels == CORE] *= 0.68
    value[labels == HEAD] += 0.065
    return np.clip(value, 0, 1)


def contours(mask):
    # Reuse the cubic contour fitter used by the native molecular illustrations.
    ops = sculpt.bands(mask, len(mask))
    scale = W / 200
    return [(tag, *[(x * scale, y * scale) for x, y in points]) for tag, *points in ops]


def draw(scene, model, labels, depth, keys):
    shade = light(model, labels, depth)
    for k in keys:
        mask = labels == k
        if not mask.any():
            continue
        label = model.parts[k]
        key = label.lower().replace(" ", "-")
        group = scene.layer(
            "node-" + key,
            "node" if k >= 10 else "surface",
            label,
            plane=len(scene.layers),
        )
        count = 14
        hues = tones(k)
        # One opaque wash behind each part, then nested lighter tones.
        for i in range(count):
            field = mask & (shade >= i / count)
            if k == SHELL and i == 0:
                field = labels != 0
            ops = contours(field)
            if ops:
                group.path(f"{label} · Wash {i + 1}", ops, ramp(hues, i / (count - 1)))
        group.frame = group.bounds


def assemble(model):
    scene = Scene(W, W, "Vesicle in section | Conceptual illustration, not to scale")
    paper = scene.layer("ground", "ground", "Ivory paper")
    paper.rect(Box(0, 0, W, W), "F9F6E6")
    # Render the back plates without the items in front. Moving an attached
    # protein in PowerPoint must reveal a complete cut edge or surface.
    draw(scene, model, *model.sections, [SHELL, BOWL, CORE])
    draw(scene, model, *model.base, [LIPID, HEAD])
    draw(scene, model, *model.objects, [k for k in model.parts if k >= 10])
    return scene


def export(scene, dest, verify):
    write_set(scene, dest)
    save_scene(scene, dest / "graph.json")
    spec = FigureSpec.model_validate(
        {
            "title": scene.title,
            "print_title": False,
            "mode": "plate",
            "reading_direction": "radial",
            "aspect_ratio": 1,
            "title_ref": "idea",
            "components": [
                {"id": obj.id, "label": obj.label, "ref": "idea", "print_label": False}
                for obj in scene.layers
                if obj.id != "ground"
            ],
        }
    )
    report = gate.inspect(scene, spec, dest)
    print(report["metrics"], report["warnings"], flush=True)
    if report["errors"]:
        raise ValueError(report["errors"])
    if verify:
        report["office"] = gate.verify_office(scene, dest)
        print(report["office"], flush=True)
    art = [obj for obj in scene.layers if obj.id != "ground"]
    membrane = [obj for obj in art if obj.role == "surface"]
    for name, layers in [("vesicle", art), ("membrane", membrane)]:
        svg = svg_text(Scene(W, W, scene.title, layers=layers))
        (dest / f"{name}.svg").write_text(svg, encoding="utf8")
        (dest / f"{name}.png").write_bytes(render_png(svg, 3200))
    (dest / "report.json").write_text(json.dumps(report, indent=2), encoding="utf8")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("-o", "--out", type=Path, required=True)
    cli.add_argument(
        "--verify", action="store_true", help="Check a copy in Windows PowerPoint"
    )
    args = cli.parse_args()
    args.out.mkdir(exist_ok=False, parents=True)
    scene = assemble(Section())
    export(scene, args.out, args.verify)


if __name__ == "__main__":
    main()
