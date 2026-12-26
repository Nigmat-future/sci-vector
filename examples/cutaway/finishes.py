"""Six print and surface studies of the same oblique vesicle section."""

import argparse
import sys
from collections import defaultdict
from copy import deepcopy
from math import cos, radians, sin
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "sci-vector" / "scripts"))

from harness.exports import render_png, svg_text
from harness.scene import Box, Scene, ellipse_ops
from structures.engraving import ribbon
from vesicle import (
    BOWL,
    CORE,
    HEAD,
    LIPID,
    SHELL,
    R,
    Section,
    W,
    contours,
    export,
    light,
    ramp,
)

# Paper, envelope, lumen, cut edge, luminal/embedded proteins, contrasting
# cargo and external branches. Palettes progress from recess to highlight.
STOCKS = {
    "05-etching": (
        "FAF8F1",
        "8496A7 C0CED6 E6EBE8 FBF9F1",
        "A4AFBB DCE2DF FBF9F1",
        "2A405B 748394 CED4CE FCF9EE",
        "762320 B04531 D7653C FBBC87 FFEBD1",
        "1A2A45 415674 93A3B0 E1E7E4 FCF9F0",
        "70231B B7482B EE9765 FBD9AB",
    ),
    "06-paper": (
        "FAF1E4",
        "9D353C C24B44 E4664D F88560 FFAC7D FFCE9E FFE6C9",
        "123B52 11556A 227F89 3AA4A4 82CBB7 CFE5C5",
        "97342E D36A41 F2AC50 FFD181 FFF1C1",
        "7A2E29 B55430 FD983E FFC060 FFE4A2",
        "633040 A54147 DF5B51 FF8E6B FFC190",
        "0F4351 12737F 3BA69F B1E2C5",
    ),
    "07-nacre": (
        "FCFBF9",
        "393969 60578C 918AC0 A1B4D5 B9DAD7 F3DBCC FFFFFE",
        "4E426F 76609A A486AC CAA7B8 F0CFCA FFF4E6",
        "81535A B18680 E0C0A1 FFE8CF FFFEFB",
        "713356 AF546A DA7D7E EDA494 FDD3B0 FFFAEF",
        "283B63 4F6686 8CADB8 CBE4DF FFFFF9",
        "69363B A55E48 D59167 F5BD80 FFF3C5",
    ),
    "08-cyanotype": (
        "0A2552",
        "092350 103675 1B5C9C 448AC0 8BBFCF E1F7E6",
        "051639 0B265C 123F81 2B76AA 5BA5C5",
        "0B2F69 2668A3 70B2D6 BBE4EB F1FFF8",
        "245697 479DCC AAE3E2 EFFFF3",
        "164886 3F89B5 96CADA F3FFF0",
        "22669F 5EB3DC C1F7ED F8FFF2",
    ),
    "09-stipple": (
        "FFFCF4",
        "466042 7E9168 BAC69A DAE0B8 EEF0D4 FAF7E8",
        "BA8145 DDA961 F6CD8B FFF0BE FFF7E3",
        "61511E A58F4F DCC98D FFF4D2 FFFCEA",
        "601B42 962E4E C24D5B EC8C79 FBC5A7",
        "293D3A 4A6657 819771 B9C398 E5E3BB",
        "702338 A43941 D05C57 F19772 FDD4A0",
    ),
    "10-gilt": (
        "0F2025",
        "071F2D 10353B 155052 1E716D 549389 A2BDA5 C3D2B2",
        "1B212F 322F3C 68414A 9E564E D37B53 E4AB70",
        "7D4923 D4994F FBD581 FFF4C0",
        "864323 C77D36 ECAF52 F9D67B FFF3BD",
        "174048 4C8D88 9CC4A4 E1E0A0",
        "92532B CB863E F8C061 FFE999 FFFFF0",
    ),
}


def palette(stock, k):
    if k == HEAD and stock == "06-paper":
        return ["B9773A", "F8CF96", "FFF4CD", "FFFBEF"]
    if k in (HEAD, SHELL):
        index = 1
    elif k == BOWL:
        index = 2
    elif k in (LIPID, CORE):
        index = 3
    elif k >= 30:
        index = 6
    else:
        index = 5 if k in (11, 13, 15) else 4
    return STOCKS[stock][index].split()


def shift(path, dx, dy):
    return [(op, *[(x + dx, y + dy) for x, y in pts]) for op, *pts in path]


def cast(layer, path, amount, ink, alpha):
    # Tinted silhouettes lie under the object that casts them, in the same group.
    for offset in np.linspace(amount, 1, 7):
        layer.path(
            "Cast shadow", shift(path, offset * 0.57, offset), ink, opacity=alpha / 7
        )


def dots(layer, mask, strength, density, radius, ink, opacity, seed):
    """Seeded irregular dots. Group by tint in bounded compound paths."""
    n = len(mask)
    rs = np.random.default_rng(seed)
    uv = rs.integers(0, n, (density, 2))
    y, x = uv.T
    take = mask[y, x] & (rs.random(density) < strength[y, x])
    xy = uv[take, ::-1] * (W / n)
    paths = defaultdict(list)
    for i, ((a, b), u) in enumerate(zip(xy, rs.random(len(xy)))):
        r = radius * (0.35 + 0.82 * u)
        paths[i % 3].extend(ellipse_ops(a, b, r, r * 0.94))
    for i, ops in paths.items():
        for pos in range(0, len(ops), 1800):
            layer.path(
                "Pigment", ops[pos : pos + 1800], ink, opacity=opacity * (0.6 + 0.2 * i)
            )


def hatch(layer, mask, tone, angle, bend, pitch, width, ink):
    """Bend a family of parallel lines over the sphere, tapering in the light."""
    a = radians(angle)
    x = np.arange(-R, R, 2.0)
    local = np.sqrt(np.maximum(0, 1 - (x / R) ** 2))
    interior = cv2.erode(mask.astype(np.uint8), np.ones((7, 7), np.uint8))
    pieces = []
    for y0 in np.arange(-R, R, pitch):
        y = y0 + bend * local**1.6 * (1 - abs(y0 / R) ** 1.6)
        points = (
            np.column_stack([x * cos(a) - y * sin(a), x * sin(a) + y * cos(a)]) + W / 2
        )
        u, v = np.round(points * len(mask) / W).astype(int).T
        u = np.clip(u, 0, len(mask) - 1)
        v = np.clip(v, 0, len(mask) - 1)
        weight = tone[v, u] * interior[v, u]
        runs = np.flatnonzero(np.diff(np.r_[False, weight > 0.075, False])).reshape(
            -1, 2
        )
        for left, right in runs:
            if right - left < 6:
                continue
            line = points[left:right]
            taper = np.minimum(np.arange(len(line)), np.arange(len(line))[::-1])
            w = width * weight[left:right] * np.minimum(1, (taper + 0.18) / 3)
            pieces.extend(ribbon(line, w, tolerance=0.28))
    if pieces:
        layer.path("Engraved strokes", pieces, ink)


def washes(layer, mask, lum, pigments, steps):
    for i in range(steps):
        region = mask & (lum >= i / steps)
        if not region.any():
            break
        outline = contours(region)
        if outline:
            layer.path("Tone " + str(i + 1), outline, ramp(pigments, i / (steps - 1)))


def paper(layer, mask, value, pigments):
    # Each successive sheet covers the cast edge of the preceding sheet.
    for j, colour in enumerate(pigments):
        form = contours(mask & (value >= j / len(pigments)))
        if form:
            if j:
                cast(layer, form, 11, "472130", 0.34)
            layer.path("Paper " + str(j + 1), form, colour)
            layer.path("Cut edge", form, stroke="FFF5CC", width=1.65, opacity=0.62)


def tones_for_shell(m):
    x, y = m.x / R, m.y / R
    z = np.sqrt(np.maximum(0, 1 - x * x - y * y))
    diffuse = -0.49 * x - 0.72 * y + 0.49 * z
    return x, y, z, diffuse


def globe(layer, m, mask, shade, k, stock, pigments):
    outside = k == SHELL
    x, y, z, diffuse = tones_for_shell(m)
    # Use the concavity of the near wall to shade the interior in reverse.
    base = np.clip(
        0.49 + 0.48 * diffuse if outside else 0.49 + 0.5 * x + 0.71 * y - 0.1 * z,
        0.0,
        0.999,
    )
    if stock == "05-etching":
        ink = "172F49"
        washes(layer, mask, 0.32 + 0.66 * base, pigments, 6)
        hatch(
            layer,
            mask,
            (1 - base) ** 1.2,
            -23 if outside else 31,
            98 if outside else -46,
            7.3,
            4.35 if outside else 2.25,
            ink,
        )
        hatch(
            layer,
            mask,
            np.maximum(0, 0.53 - base) * 1.7,
            49 if outside else -67,
            72,
            8.9,
            2.9 if outside else 1.18,
            ink,
        )
    elif stock == "06-paper":
        if outside:
            height = (
                0.49 - 0.31 * x - 0.38 * y + 0.26 * z + 0.09 * np.sin(5 * x + y * 3)
            )
        else:
            height = 0.38 + 0.71 * y + 0.37 * x + 0.10 * np.cos(x * 6 - y * 2)
        paper(layer, mask, np.clip(height, 0, 0.999), pigments)
    elif stock == "07-nacre":
        if outside:
            spec = np.maximum(0, -0.10 * x - 0.60 * y + 0.79 * z)
            glint = np.maximum(0, 0.93 * x + 0.31 * y + 0.178 * z)
            nacre = (
                0.14
                + 0.50 * base
                + 0.24 * z
                + 0.35 * spec**17
                + 0.36 * glint**15
                + 0.48 * (1 - z) ** 3
            )
            nacre += 0.084 * np.sin(16 * z + 3 * y - 4 * x) * np.exp(-1.9 * z)
        else:
            nacre = 0.20 + 0.66 * base + 0.09 * np.sin(3 * x + y)
        washes(layer, mask, np.clip(nacre, 0, 1), pigments, 56)
    elif stock == "08-cyanotype":
        haze = (
            0.11 + 0.36 * base + 0.42 * (1 - z) ** 2 if outside else 0.23 + 0.69 * base
        )
        washes(layer, mask, haze, pigments, 19)
        # Interrupted section lines describe the change of depth near the rim.
        if outside:
            for r in np.linspace(0.13, 0.97, 37):
                line = contours(mask & (z >= r))
                if line:
                    layer.path(
                        "Section", line, stroke="B5E6EC", width=1.28, opacity=0.29
                    )
        dots(layer, mask, 0.19 + base * 0.46, 27000, 1.37, "D0FDF4", 0.51, 410 + k)
    elif stock == "09-stipple":
        washes(layer, mask, 0.36 + 0.62 * base, pigments, 9)
        dots(
            layer,
            mask,
            (1 - base) ** 1.45,
            86000,
            1.55 if outside else 1.24,
            "1C423C" if outside else "9C481E",
            0.91 if outside else 0.78,
            k,
        )
        dots(layer, mask, base**2, 24000, 1.25, "FFFFF0", 0.86, k + 11)
    elif stock == "10-gilt":
        # Wide pigment pools and narrow broken seams following the colour field.
        rng = np.random.default_rng(91)
        rock = np.zeros_like(z)
        for spacing, f in [(6, 0.16), (13, 0.068), (35, 0.033), (78, 0.013)]:
            grain = rng.standard_normal((spacing, spacing)).astype(np.float32)
            rock += f * cv2.resize(
                grain, (m.size, m.size), interpolation=cv2.INTER_CUBIC
            )
        ruled = 0.25 + 0.49 * base + rock + 0.61 * (shade - 0.5)
        washes(layer, mask, np.clip(ruled, 0, 1), pigments, 14)
        seam = (
            0.59 + 0.53 * diffuse + 0.53 * rock if outside else 0.9 * base + 0.39 * rock
        )
        for level in [0.07, 0.11, 0.48, 0.84, 0.86]:
            paths = contours(mask & (seam > level))
            if paths:
                layer.path("Gold vein", paths, stroke="F5D68A", width=1.12, opacity=0.6)
        dust = np.clip(0.15 + 0.73 * np.exp(-np.abs(seam - 0.48) * 14), 0, 1)
        dots(layer, mask, dust, 27000, 1.62, "FFE294", 0.93, 66 + k)


OUTLINES = {
    "05-etching": ("1C3550", 1.55),
    "06-paper": ("FFF6D6", 1.7),
    "07-nacre": ("8A82AC", 0.72),
    "08-cyanotype": ("E2FFFA", 1.64),
    "09-stipple": ("3D4A32", 0.91),
    "10-gilt": ("F3D28C", 1.53),
}


def paint(scene, model, planes, keys, stock):
    labels, z = planes
    shade = light(model, labels, z)
    for k in keys:
        mask = labels == k
        if not mask.any():
            continue
        name = model.parts[k]
        group = scene.layer(
            "node-" + name.lower().replace(" ", "-"),
            "surface" if k < 10 else "node",
            name,
            plane=len(scene.layers),
        )
        pigments = palette(stock, k)
        line, width = OUTLINES[stock]
        shape = contours(mask)
        if k == SHELL:
            group.path("Silhouette", contours(labels != 0), pigments[0])
        elif k >= 10 and stock == "05-etching":
            group.path("Paper reserve", shape, stroke=STOCKS[stock][0], width=5.5)
        elif k >= 10 and stock in ("06-paper", "07-nacre"):
            cast(group, shape, 10 if stock == "06-paper" else 6, "270C28", 0.39)
        if k in (SHELL, BOWL):
            globe(group, model, mask, shade, k, stock, pigments)
        else:
            value = shade
            steps = 10
            if stock == "05-etching":
                value = np.clip(shade * 1.20 - 0.13, 0, 1)
                steps = 5
                if k in (10, 12, 20, 21) or k >= 30:
                    line = "8C271C"
            elif stock == "07-nacre":
                steps = 19
                value = np.clip(0.074 + shade**1.21, 0, 1)
            elif stock == "06-paper":
                steps = 3
                if k in (20, 21):
                    value = np.clip(shade * 0.86, 0, 1)
                    line = "C26532"
            elif stock == "08-cyanotype":
                value = 1 - shade * 0.74 if k >= 10 or k == HEAD else 0.59 * shade
                steps = 5
            elif stock == "09-stipple":
                steps = 7
            elif stock == "10-gilt":
                value = np.clip(0.09 + 0.93 * shade**1.22, 0, 1)
            washes(group, mask, value, pigments, steps)
        if k != LIPID and k != CORE:
            thin = 0.42 if k == HEAD or k == 15 else 1.0
            group.path("Contour", shape, stroke=line, width=width * thin, opacity=0.95)
        group.frame = group.bounds


def render(model, stock):
    scene = Scene(
        W, W, "Vesicle in section | " + stock[3:] + " | Conceptual illustration"
    )
    scene.layer("ground", "ground", "Paper").rect(Box(0, 0, W, W), STOCKS[stock][0])
    paint(scene, model, model.sections, [SHELL, BOWL, CORE], stock)
    paint(scene, model, model.base, [LIPID, HEAD], stock)
    paint(scene, model, model.objects, [k for k in model.parts if k >= 10], stock)
    return scene


def collection(folder, looks):
    """Combine this renderer's self-contained native slide shapes in reading order."""
    from pptx import Presentation

    deck = Presentation()
    deck.core_properties.title = "Vesicle in section · Six material studies"
    deck.core_properties.author = "Sci Vector"
    for name in looks:
        source = Presentation(folder / name / "figure.pptx")
        deck.slide_width, deck.slide_height = source.slide_width, source.slide_height
        page = deck.slides.add_slide(deck.slide_layouts[6])
        page.name = name.replace("-", "  ").title()
        for obj in source.slides[0].shapes:
            page.shapes._spTree.insert_element_before(deepcopy(obj.element), "p:extLst")
        page.notes_slide.notes_text_frame.text = (
            page.name + "\nVesicle in oblique section. Conceptual, not to scale. "
            "The colours, protein shapes and positions are illustrative. "
            "Hide the Paper layer in the Selection Pane to remove the background."
        )
    with (folder / "Vesicle-studies.pptx").open("xb") as file:
        deck.save(file)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("-o", "--out", type=Path, required=True)
    cli.add_argument("--look", choices=list(STOCKS), nargs="+")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--proof", action="store_true")
    mode.add_argument("--verify", action="store_true")
    args = cli.parse_args()
    args.out.mkdir(exist_ok=False, parents=True)
    model = Section()
    looks = args.look or list(STOCKS)
    for name in looks:
        print(name, flush=True)
        scene = render(model, name)
        if args.proof:
            (args.out / (name + ".png")).write_bytes(render_png(svg_text(scene), 1000))
        else:
            dest = args.out / name
            dest.mkdir()
            export(scene, dest, args.verify)
    if not args.proof and len(looks) > 1:
        collection(args.out, looks)


if __name__ == "__main__":
    main()
