"""Original schematic assemblies for the axial command."""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from math import cos, pi, sin, tau
from pathlib import Path

HERE = Path(__file__).resolve().parent
if __name__ == "__main__":
    sys.path.insert(0, str(HERE.parents[1]))

from harness import gate
from harness.delivery import new_output
from harness.exports import write_set
from harness.graph import save_scene
from harness.scene import Box, Scene, ellipse_ops, line_ops, measure, mix, wrap

from exploded import deliver
from exploded.paint import PAPER

W, H, X, Q = 1280, 1630, 640, 0.355
INK, SOFT = "193745", "475963"
STEEL = ("182F43", "58778B", "ADC1C6", "E9F1EC")
BRASS = ("78391F", "C97829", "ECB257", "FFE7A0")
BLUE = ("0E2230", "214757", "41697A", "8CA7B6")
GLASS = ("074454", "11858F", "64C5C5", "D2F6EA")
PITCH = 208
ANGLES = tuple(tau * i / 12 for i in range(12))


def point(y, r, a):
    return (X + r * cos(a), y + Q * r * sin(a))


def hole(x, y, r):
    return ellipse_ops(x, y, r, -Q * r)


def annulus(g, y, r, b, c, name="Machined face"):
    g.path(name, ellipse_ops(X, y, r, Q * r) + hole(X, y, b), c)


def facet(g, pts, c, name):
    g.path(name, line_ops(pts, True), c)


def wall(g, y, r, h, pal, inside=False):
    # A continuous base under the bands prevents gaps at PDF zoom levels.
    a = pi if inside else 0

    def band(u, v):
        top = [point(y, r, u + i * (v - u) / 12) for i in range(13)]
        return top + [(x, b + h) for x, b in reversed(top)]

    facet(g, band(a, a + pi), pal[0], "Bore" if inside else "Rim")
    for i in range(48):
        start = a + i * pi / 48
        t = (i + 0.5) / 48
        glow = 0.5 - 0.38 * cos(tau * t * 1.8 + 0.4)
        glow += 0.23 * max(0, cos(tau * t * 3 + 0.65)) ** 6
        if inside:
            glow = (1 - glow) * 0.65
        facet(
            g,
            band(start, min(a + pi, start + pi / 47)),
            mix(pal[0], pal[2], glow),
            "Metal reflection",
        )


def ring(g, y, r, b, h, pal):
    wall(g, y, r, h, pal)
    wall(g, y, b, h, pal, inside=True)
    annulus(g, y, r, b, pal[2])
    annulus(g, y, r, r - 3, pal[3], "Outer chamfer")
    annulus(g, y, b + 6, b, pal[1], "Inside bevel")
    annulus(g, y, b + 2, b, pal[3], "Polished edge")


def washer(g, y, lower=False):
    ring(g, y, 291, 125, 42, STEEL)
    for r in [135, 142, 272, 282]:
        annulus(g, y, r, r - 1.8, STEEL[1], "Turning mark")
    if lower:
        for r, b, c in [
            (246, 170, "314C60"),
            (240, 175, "4C6A7B"),
            (232, 182, "77919F"),
            (220, 189, "A9C2C7"),
            (201, 194, "DFECE5"),
        ]:
            annulus(g, y, r, b, c, "Raceway")
    else:
        annulus(g, y, 250, 163, "BDCFCF")
        for a in [0.35, 2.3, 3.5, 5.7]:
            pts = [
                point(y, r, a + w)
                for r, w in [(270, 0), (270, 0.22), (144, 0.35), (144, 0.13)]
            ]
            facet(g, pts, "D3DFDC", "Reflected light")


def balls(g, y):
    for n, a in sorted(enumerate(ANGLES), key=lambda pair: sin(pair[1])):
        x, b = point(y, PITCH, a)
        for j in range(14):
            t = j / 14
            c = (
                mix("102537", "6C91A1", 2 * t)
                if t < 0.5
                else mix("6C91A1", "EFF5EC", 2 * t - 1)
            )
            g.oval(
                x - 13 * t,
                b - 19 * t,
                42 - 36 * t,
                42 - 36 * t,
                c,
                name=f"Ball {n + 1}",
            )
        g.oval(x - 13, b - 19, 7, 5, "FFFFFF", name="Specular highlight")
        g.oval(x + 19, b + 20, 8, 3, "BDD6D4", a=-0.66, name="Reflected rim")


def cage(g, y):
    # Real negative contours in the top face keep every pocket transparent.
    wall(g, y, 273, 22, BRASS)
    wall(g, y, 145, 22, BRASS, True)
    face = ellipse_ops(X, y, 273, 273 * Q) + hole(X, y, 145)
    for a in ANGLES:
        x, b = point(y, PITCH, a)
        face += hole(x, b, 45)
        g.path(
            "Pocket bevel",
            ellipse_ops(x, b, 45, Q * 45) + hole(x, b + 2.1, 38),
            "934723",
        )
    g.path("Pierced brass cage", face, "E8A740")
    for r in [150, 262, 270]:
        annulus(g, y, r, r - 3, "FFE2A0", "Stamped rim")
    for a in ANGLES:
        x, b = point(y, PITCH, a + pi / 12)
        g.oval(x, b, 5, 2, "AC602C", name="Dimple")


def bezel(g, y):
    ring(g, y, 285, 219, 36, BLUE)
    for i in range(58):
        a = (i + 0.3) * pi / 58
        x, b = point(y, 285, a)
        g.rect(Box(x, b + 3, 1.6, 30), "0D2131", name="Grip")
    for i in range(60):
        a = i * tau / 60
        r = 242 if i % 5 == 0 else 252
        facet(
            g,
            [
                point(y, s, a + w)
                for s, w in [(r, 0), (269, 0), (269, 0.009), (r, 0.009)]
            ],
            "F6C473" if i % 5 == 0 else "BBCED3",
            "Index mark",
        )
    annulus(g, y, 231, 226, "EDA752", "Amber inlay")


def lens(g, y, r):
    wall(g, y, r, 25, GLASS)
    for i in range(20):
        t = i / 20
        a = r * (1 - 0.89 * t)
        c = (
            mix("196879", "74D6CC", min(1, t * 1.8))
            if t < 0.57
            else mix("74D6CC", "D5FBF0", (t - 0.57) / 0.43)
        )
        g.oval(X - r * 0.21 * t, y - 49 * t, a, Q * a, c, name="Lens surface")
    for k in range(3):
        pts = [
            point(y, r * 0.94 - k * 6, a) for a in [3.34 + j * 0.044 for j in range(23)]
        ]
        pts += [
            point(y, r * 0.94 - k * 6 - 3, a)
            for a in [3.34 + j * 0.044 for j in range(22, -1, -1)]
        ]
        facet(g, pts, "D2F7EC", "Glint")
    g.oval(X + r * 0.63, y + 18, 34, 6, "A3E7DE", a=-0.25, name="Reflection")
    annulus(g, y, r, r - 3, "8DE2D7", "Glass rim")


def iris(g, y):
    ring(g, y, 273, 226, 36, BLUE)
    annulus(g, y, 227, 85, "132A37", "Aperture surround")
    for i in range(8):
        t = i * tau / 8
        v = t + tau / 8
        pts = [point(y, 225, t + j * tau / 128) for j in range(17)]
        pts += [
            point(y, 155, v + 0.22),
            point(y, 85, v + 0.65),
            point(y, 85, t + 0.65),
            point(y, 155, t + 0.22),
        ]
        facet(g, pts, ["3B5968", "2A4657", "527282", "324E5D"][i % 4], "Iris blade")
        x, b = point(y, 249, t)
        g.oval(x, b, 9, 9 * Q, "D69343", name="Pivot")
        g.oval(x, b, 4, 4 * Q, "FFE1A3", name="Pivot centre")


def sensor(g, y):
    def p(a, b):
        return X + 0.955 * a - 0.296 * b, y + Q * (0.296 * a + 0.955 * b)

    def rect(a, b, w, h, c, name):
        facet(g, [p(a, b), p(a + w, b), p(a + w, b + h), p(a, b + h)], c, name)

    # Draw solid sidewalls under the top face, with no stepped corners.
    corners = [p(-236, -184), p(236, -184), p(236, 184), p(-236, 184)]
    for left, right, col in [(1, 2, "165250"), (2, 3, "227069")]:
        a, b = corners[left], corners[right]
        facet(g, [a, b, (b[0], b[1] + 16), (a[0], a[1] + 16)], col, "Board edge")
    facet(g, corners, "388677", "Circuit board")
    for a in [-210, 210]:
        for b in [-157, 157]:
            g.oval(*p(a, b), 14, 14 * Q, "D8AE62", name="Mounting pad")
            g.oval(*p(a, b), 8, 8 * Q, "172F3C", name="Mounting hole")
    for i in range(21):
        for s in [-1, 1]:
            rect(-155 + i * 15, s * 141 - 9, 8, 18, "F2BC58", "Contact")
    for i in range(13):
        for s in [-1, 1]:
            rect(s * 182 - 10, -104 + i * 16, 20, 8, "F2BC58", "Contact")
    rect(-171, -128, 342, 256, "092833", "Sensor package")
    rect(-155, -111, 310, 222, "C3AC70", "Die edge")
    rect(-150, -106, 300, 212, "23365D", "Active field")
    for j in range(12):
        for i in range(18):
            c = mix("526496", "3EC1C3", (i + j) / 28)
            rect(
                -148 + i * 16.5, -104 + j * 17.5, 15.1, 16, c, "Illustrative pixel grid"
            )


DRAW = {
    "upper": washer,
    "balls": balls,
    "cage": cage,
    "lower": lambda g, y: washer(g, y, True),
    "bezel": bezel,
    "front": lambda g, y: lens(g, y, 243),
    "iris": iris,
    "rear": lambda g, y: lens(g, y, 199),
    "sensor": sensor,
}


def compose(recipe, closed=False):
    s = Scene(W, H, recipe["title"])
    s.layer("ground", "ground", "Paper").rect(Box(0, 0, W, H), PAPER)
    layers = recipe["layers"]
    s.names = [part["name"] for part in layers]
    s.levels = [part["open"] - part["closed"] for part in layers]
    s.tier = {}
    if not closed:
        guides = s.layer("node-guides", "surface", "Alignment guides")
        for x in (X - 205, X + 205):
            for y in range(layers[0]["open"], layers[-1]["open"], 17):
                guides.rect(Box(x, y, 1.5, 8), "A3A998", name="Guide")
        guides.frame = guides.bounds
    for i in reversed(range(len(layers))):
        d = layers[i]
        g = s.layer("node-part-" + d["kind"], "node", d["name"], plane=i + 1)
        DRAW[d["kind"]](g, H / 2 + d["closed"] if closed else d["open"])
        g.frame = g.bounds
        s.tier[g.id] = i
    if closed:
        return s
    color = recipe["accent"]
    head = s.layer("node-heading", "note", recipe["title"])
    head.text(recipe["title"], 53, 86, 59, INK, family="serif", align="left")
    head.text(recipe["series"], 1227, 92, 20, color, True, align="right")
    head.rect(Box(53, 151, 1174, 2), INK)
    head.frame = head.bounds
    for i, d in enumerate(layers):
        y = d["open"]
        sign = 1 if i % 2 else -1
        x = 966 if sign > 0 else 53
        reach = {"balls": 242, "sensor": 218, "rear": 191, "front": 234}.get(
            d["kind"], 260
        )
        end = X + sign * reach
        g = s.layer("node-caption-" + d["kind"], "note", d["name"])
        size = min(27, 249 / max(0.01, measure(d["name"], 1, bold=True)))
        if size < 16:
            raise ValueError(f"Shorten the name of part {i + 1} to fit its caption.")
        g.text(d["name"], x, y - 28, size, INK, True, align="left")
        g.rect(
            Box(min(end, x), y - 1, abs(end - (x if sign < 0 else 1227)), 2),
            color,
            name="Leader",
        )
        g.oval(end, y, 6.5, 6.5, PAPER, name="Keyline")
        g.oval(end, y, 4.4, 4.4, color, name="Leader endpoint")
        g.paragraph(
            wrap(d["detail"], 248, 20), x, y + 16, 20, SOFT, align="left", leading=1.32
        )
        g.frame = g.bounds
    foot = s.layer("node-footer", "note", "SCI VECTOR")
    foot.text("SCI VECTOR", 53, H - 57, 18, INK, True, align="left")
    foot.text(
        "Axial assembly     /     Schematic spacing and proportions",
        1227,
        H - 57,
        18,
        SOFT,
        align="right",
    )
    foot.rect(Box(53, H - 100, 1174, 1.5), SOFT)
    foot.frame = foot.bounds
    return s


def export(recipe, folder, verify=False):
    scene, closed = compose(recipe), compose(recipe, True)
    write_set(scene, folder)
    save_scene(scene, folder / "graph.json")
    report = gate.inspect(scene, deliver.specification(scene), folder)
    if report["errors"]:
        raise ValueError(report["errors"])
    deliver.deck(scene, H / 2, folder / "figure.pptx", folder / deliver.DECK)
    with ThreadPoolExecutor(2) as pool:
        deliver.slider(scene, closed, H / 2, folder / "open-close.html", pool)
    (folder / "parts").mkdir()
    for g in scene.layers:
        if g.id in scene.tier:
            deliver.save_page(
                deliver.drawing(scene, [g], fit=True), folder / "parts" / g.id
            )
    deliver.save_page(
        deliver.drawing(
            closed, [g for g in closed.layers if g.id in closed.tier], fit=True
        ),
        folder / "closed",
    )
    if verify:
        report["office"] = gate.verify_office(scene, folder)
    record = {
        "origin": "Original engineering schematic",
        "units": "page coordinates only",
        "limitations": "No measured dimensions, tolerances or optical prescription. The spacing is illustrative.",
        "recipe": recipe,
    }
    for stem, content in [
        ("source", record),
        ("recipe", recipe),
        ("verification", report),
    ]:
        (folder / (stem + ".json")).write_text(
            json.dumps(content, indent=2), encoding="utf8"
        )
    print(json.dumps(report["metrics"]))


def register(sub):
    configure(
        sub.add_parser(
            "axial", help="Explode a bearing or optical assembly into editable parts"
        )
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    configure(parser)
    return run(parser.parse_args(argv))


def configure(parser):
    parser.set_defaults(error=parser.error)
    parser.add_argument("source", help="bearing, optics or a saved recipe.json")
    parser.add_argument("-o", "--out", required=True, type=Path)
    parser.add_argument(
        "--verify", action="store_true", help="Test in desktop PowerPoint for Windows"
    )


def run(args):
    path = (
        HERE / "assemblies" / (args.source + ".json")
        if args.source in ("bearing", "optics")
        else Path(args.source)
    )
    if path.stat().st_size > 65536:
        args.error("Recipe exceeds 64 KiB.")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data["format"] != "sci-vector.axial/1" or [
        d["kind"] for d in data["layers"]
    ] not in [list(DRAW)[:4], list(DRAW)[4:]]:
        args.error("Use an axial recipe with its original part order.")
    with new_output(args.out) as stage:
        export(data, stage, args.verify)
    return 0


if __name__ == "__main__":
    main()
