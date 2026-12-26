"""Three composed scenes built from cutout drawings at several depths.

The shape of every molecule comes from deposited coordinates. Where it stands,
how it is turned and what surrounds it is an arrangement made for the page. Each
depth plane has one scale in page units per Angstrom, so two objects in a plane
can be compared. Objects in different planes cannot.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path

import numpy as np
from harness.exports import render_png, svg_text, write_set
from harness.scene import Box, Scene, ellipse_ops, line_ops, mix
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from .cif import Model, assemble
from .cutout import cutout
from .library import Recipe, Subject, prepare, project, recipe
from .surface import SIDE

NOTE = (
    "Arranged schematic. Molecular shapes follow the deposited coordinates listed "
    "here. Positions, orientations, spacing and depth were composed for the page and "
    "do not record a measured or simulated arrangement."
)
Loader = Callable[[str], tuple[Model, Recipe]]


@dataclass(frozen=True)
class Plane:
    """Everything in a plane shares one scale and one amount of air."""

    name: str
    scale: float  # page units per Angstrom
    haze: float
    gap: float  # paper between parts, in page units


@dataclass(frozen=True)
class Actor:
    """One molecule. x and y give its centre on the page."""

    recipe: str
    plane: str
    x: float
    y: float
    turn: tuple[float, float, float] = (0, 0, 0)  # degrees about y, x, z of the page


@dataclass(frozen=True)
class SceneSpec:
    id: str
    label: str
    zh: str
    w: int
    h: int
    paper: str
    tones: dict[str, str]
    planes: tuple[Plane, ...]  # far to near
    actors: tuple[Actor, ...]
    measured: str
    invented: str
    remark: str = ""  # replaces the recipe note where the scene departs from it


CHROMATIN = SceneSpec(
    "chromatin",
    "Nucleosomes at several depths",
    "不同深度的核小体",
    1600,
    2000,
    "ECE7DC",
    {
        "ink": "2C4A63",
        "steel": "456C86",
        "clay": "D9785F",
        "ochre": "E8A98C",
        "sage": "E08E74",
        "blush": "F0C4AC",
    },
    (
        Plane("distant", 1.35, 0.76, 2.2),
        Plane("far", 2.0, 0.62, 2.6),
        Plane("middle", 3.3, 0.42, 3.4),
        Plane("close", 5.2, 0.2, 4.6),
        Plane("hero", 12.6, 0.0, 9.0),
    ),
    (
        Actor("nucleosome", "distant", 1350, 415, (-30, 60, 40)),
        Actor("nucleosome", "distant", 985, 470, (60, 30, 10)),
        Actor("nucleosome", "far", 1225, 640, (20, -50, -20)),
        Actor("nucleosome", "middle", 800, 790, (-48, 18, 60)),
        Actor("nucleosome", "middle", 215, 985, (74, 10, 25)),
        Actor("nucleosome", "close", 1306, 1120, (50, -30, -28)),
        Actor("nucleosome", "hero", 640, 1650, (-10, 8, 14)),
    ),
    "The fold of the nucleosome core particle, its handedness and its parts.",
    "Number, position, orientation and spacing of the nucleosomes. "
    "Linker DNA is left out and no fibre geometry is implied.",
)

TRANSLATION = SceneSpec(
    "translation",
    "Ribosomes at several depths",
    "不同深度的核糖体",
    1600,
    2000,
    "EDEBE1",
    {
        "steel": "2F6B66",
        "ink": "1F4F55",
        "sage": "8DB8A6",
        "ochre": "E0A95A",
        "clay": "F1D3A0",
    },
    (
        Plane("distant", 0.72, 0.76, 2.0),
        Plane("far", 1.05, 0.62, 2.4),
        Plane("middle", 1.75, 0.42, 3.0),
        Plane("close", 2.7, 0.2, 4.0),
        Plane("hero", 5.1, 0.0, 6.5),
    ),
    (
        Actor("ribosome", "distant", 250, 430, (30, -20, -35)),
        Actor("ribosome", "distant", 640, 385, (120, 10, 20)),
        Actor("ribosome", "far", 455, 640, (200, 0, -25)),
        Actor("ribosome", "middle", 960, 640, (60, 10, 30)),
        Actor("ribosome", "close", 205, 1080, (-130, -10, -18)),
        Actor("ribosome", "hero", 950, 1420, (0, 0, 8)),
    ),
    "The shape of the 70S ribosome, its handedness and the place of each chain in it.",
    "Number, position, orientation and spacing of the ribosomes. "
    "Messenger RNA, transfer RNA and nascent chains are left out.",
)

MEMBRANE = SceneSpec(
    "membrane",
    "Potassium channels in a lipid bilayer",
    "脂双层中的钾离子通道",
    2400,
    1350,
    "EFEAE0",
    {
        "clay": "D0694F",
        "blush": "E9A88C",
        "ochre": "F0C3A6",
        "ink": "2F5266",
        "steel": "7FA3AE",
        "sage": "A9C3C6",
    },
    (),
    (),
    "The shape of the channel, its fourfold axis and the potassium sites in the pore of "
    "the nearest channel. Its height in the membrane follows its two belts of aromatic "
    "residues.",
    "The bilayer, its undulation, the free ions and the position and rotation of every "
    "channel. The bilayer is drawn from fixed proportions, 30 A of hydrophobic core and "
    "about 40 A in total with lipids 8 A apart. The front subunit of the nearest channel "
    "is left out to open the pore.",
    "Extracellular side up. The deposited potassium sites are drawn in the nearest "
    "channel only and need not be occupied at the same time. Channels farther back are drawn only above the membrane surface.",
)

SCENES = {spec.id: spec for spec in (CHROMATIN, MEMBRANE, TRANSLATION)}


def _load(key: str) -> tuple[Model, Recipe]:
    from .deliver import locate, read

    chosen = recipe(key)
    return read(locate(chosen.pdb)), chosen


def _once(load: Loader) -> Loader:
    """Read each coordinate file once per scene."""
    kept: dict[str, tuple[Model, Recipe]] = {}

    def get(key):
        if key not in kept:
            kept[key] = load(key)
        return kept[key]

    return get


def page(spec: SceneSpec) -> Scene:
    scene = Scene(spec.w, spec.h, spec.label)
    scene.layer("paper", "extra", "Paper").rect(Box(0, 0, spec.w, spec.h), spec.paper)
    return scene


def _style_gap(gap: float, side: float) -> int:
    """Convert a paper gap on the page to an odd kernel on the style canvas."""
    return int(np.clip(2 * round(gap * SIDE / side / 2) + 1, 3, 17))


def place(
    scene: Scene,
    subject: Subject,
    x: float,
    y: float,
    scale: float,
    *,
    prefix: str,
    tones: dict[str, str],
    paper: str,
    haze=0.0,
    gap=4.0,
    backing=True,
) -> Box:
    """Draw a subject so that one Angstrom covers `scale` page units.

    The art is complete even where it leaves the page. The page edge crops it in
    every export, and it can still be moved back into view.
    """
    side = SIDE * scale / subject.scale
    box = Box(x - side / 2, y - side / 2, side, side)
    kernel = _style_gap(gap, side)
    subject.least = max(subject.least, round(9 * kernel**2))
    first = len(scene.layers)
    cutout(
        scene,
        subject,
        box,
        prefix=prefix,
        tones=tones,
        paper=paper,
        haze=haze,
        gap=kernel,
        backing=backing,
    )
    seen = [a.bounds for a in scene.layers[first:]]
    if not any(
        b.x < scene.w and b.right > 0 and b.y < scene.h and b.bottom > 0 for b in seen
    ):
        raise ValueError(f"{prefix.rstrip('-')} lies outside the page.")
    return box


def arrange(spec: SceneSpec, load: Loader) -> Scene:
    """Draw the actors of a spec from the farthest plane to the nearest."""
    scene, order = page(spec), {p.name: k for k, p in enumerate(spec.planes)}
    count: dict[str, int] = {}
    for actor in sorted(spec.actors, key=lambda a: order[a.plane]):
        plane = spec.planes[order[actor.plane]]
        count[plane.name] = count.get(plane.name, 0) + 1
        model, chosen = load(actor.recipe)
        place(
            scene,
            prepare(
                model, chosen, turn=Rotation.from_euler("yxz", actor.turn, degrees=True)
            ),
            actor.x,
            actor.y,
            plane.scale,
            prefix=f"{plane.name}-{count[plane.name]}-",
            tones=spec.tones,
            paper=spec.paper,
            haze=plane.haze,
            gap=plane.gap,
        )
    return scene


# Membrane. Lengths in Angstrom, height z measured from the bilayer midplane.
HEAD = 3.7  # radius of a head group
LEVEL = 16.6  # height of the head group centres, so tails span about 30 in all
PITCH = 8.0  # spacing of lipids in a row, about 60 square Angstrom each
ROW = 7.0
OUTER, INNER = (45, 62, 87), (26, 113)  # aromatic belts of KcsA


@dataclass(frozen=True)
class Camera:
    """One-point perspective with an upright picture plane."""

    front: float  # page units per Angstrom at the cut edge
    distance: float  # from the eye to the cut edge
    height: float  # of the eye above the outer surface
    horizon: float  # page y
    centre: float  # page x straight ahead

    def scale(self, depth):
        return self.front * self.distance / (self.distance + depth)

    def at(self, x, depth, z):
        s = self.scale(depth)
        return self.centre + x * s, self.horizon + (self.height + LEVEL + HEAD - z) * s

    def tilt(self, depth):
        """Angle at which the eye looks down on the surface, in degrees."""
        return math.degrees(math.atan2(self.height, self.distance + depth))


CAMERA = Camera(front=12.0, distance=88.0, height=31.0, horizon=330.0, centre=1200.0)
# Lateral position, distance behind the cut edge and rotation of each channel.
CHANNELS = (
    (74, 190, 20),
    (-150, 330, 60),
    (-14, 118, 29),
    (330, 520, 10),
    (-420, 640, 45),
)
HERO = 33.0
# Free ions as lateral position, depth and height above the midplane.
IONS = (
    (36, 0, 40),
    (52, 14, 53),
    (18, 40, 52),
    (-52, 24, 38),
    (150, 150, 52),
    (-118, 170, 50),
)


def upright(model: Model) -> tuple[Rotation, np.ndarray]:
    """Turn a fourfold channel so that its axis is vertical, extracellular side up.

    Returns the rotation and the point on the axis midway between the two belts of
    aromatic residues that mark the edges of the hydrophobic core.
    """
    alpha = model.polymer & (model.atom == "CA")
    chains = list(dict.fromkeys(model.chain[alpha]))
    first, second = (
        dict(
            zip(
                model.seq[alpha & (model.chain == c)],
                model.xyz[alpha & (model.chain == c)],
            )
        )
        for c in chains[:2]
    )
    common = sorted(set(first) & set(second))
    a, b = (np.array([side[k] for k in common]) for side in (first, second))
    turn, _ = Rotation.align_vectors(b - b.mean(0), a - a.mean(0))
    axis = turn.as_rotvec()
    axis = axis / np.linalg.norm(axis)
    centre = model.xyz[alpha].mean(0)
    along = (model.xyz - centre) @ axis
    belts = [along[alpha & np.isin(model.seq, ids)].mean() for ids in (OUTER, INNER)]
    if belts[0] < belts[1]:
        axis, belts = -axis, [-v for v in belts]
    side = model.xyz[alpha & (model.chain == chains[0])].mean(0) - centre
    side = side - (side @ axis) * axis
    side = side / np.linalg.norm(side)
    # Rows are the page axes: right, up and toward the viewer. Chain one faces out.
    view = Rotation.from_matrix(np.stack([np.cross(axis, side), axis, side]))
    return view, centre + axis * sum(belts) / 2


def _channel(model, chosen, view, middle, tones, *, keep=None, above=None):
    """Project a channel about its membrane midpoint, optionally cropped."""
    whole = assemble(model, chosen.assembly)
    if above is not None:
        whole = whole.take(view.apply(whole.xyz - middle)[:, 1] > above[0])
        view = above[1] * view
    groups = tuple(
        replace(g, tone=tone)
        for g, tone in zip(chosen.groups, tones)
        if keep is None or keep(g)
    )
    turned = view.apply(middle) * [1, -1, 1]
    probe = view.apply(whole.xyz - middle)
    scale = 560 / (2 * np.abs(probe[:, :2]).max() + 8)
    return project(whole, groups, view, centre=turned, scale=scale)


def _footprint(whole, view, middle, spin):
    """Where the channel crosses the outer head groups, as lateral and depth points."""
    turn = Rotation.from_euler("y", spin, degrees=True) * view
    points = turn.apply(whole.xyz - middle)
    level = points[np.abs(points[:, 1] - LEVEL) < HEAD]
    return cKDTree(level[:, [0, 2]] * [1, -1])


def _wave(x, depth):
    """A slow undulation of the sheet, at most 3.2 Angstrom either way."""
    return 2.0 * math.sin(x / 47 + depth / 90 + 0.6) + 1.2 * math.sin(
        x / 21 - depth / 60
    )


def _arc(x, y, r):
    """The visible cap of a distant head group."""
    return [
        ("M", (x - 0.86 * r, y + 0.35 * r)),
        (
            "C",
            (x - 0.86 * r, y - 1.15 * r),
            (x + 0.86 * r, y - 1.15 * r),
            (x + 0.86 * r, y + 0.35 * r),
        ),
        ("Z",),
    ]


def _row(layer, name, items, shape, color):
    """Draw a row of shapes as two paths of every second one.

    Neighbours may touch. PowerPoint fills by the even-odd rule, so an overlap
    inside one path would become a hole there.
    """
    for some in (items[::2], items[1::2]):
        if some:
            layer.path(name, [op for item in some for op in shape(*item)], color)


def _disc(x, y, r):
    return ellipse_ops(x, y, r, r * 0.94)


def _head(layer, items, tones, name="Head"):
    dark, body, light = tones
    _row(layer, name + " shade", items, _disc, dark)
    inner = [(x - r * 0.10, y - r * 0.13, r * 0.84) for x, y, r in items]
    _row(layer, name + " body", inner, _disc, body)
    spots = [(x - r * 0.30, y - r * 0.36, r * 0.36) for x, y, r in items]
    _row(layer, name + " light", spots, _disc, light)


def membrane(spec: SceneSpec, load: Loader) -> Scene:
    """A cut sheet of lipids that recedes, with channels in it and ions above."""
    scene, eye, paper = page(spec), CAMERA, spec.paper
    rng = np.random.default_rng(11)
    model, chosen = load("potassium-channel")
    view, middle = upright(model)
    slate, pale, light = spec.tones["steel"], spec.tones["sage"], "CFDEDC"
    deep = spec.tones["ink"]

    def air(depth):
        """Haze of a plane at this depth."""
        return 1 - math.exp(-depth / 340)

    def head_tones(depth):
        k = air(depth)
        return tuple(
            mix(c, paper, k)
            for c in (mix(slate, deep, 0.35), mix(slate, pale, 0.45), light)
        )

    # Lipid rows from the far end to the cut edge, with channels at their depth.
    depths = [0.0]
    while PITCH * eye.scale(depths[-1]) > 11:
        depths.append(depths[-1] + ROW)
    last = depths[-1]
    far = scene.layer("sheet-far", "extra", "Distant membrane")
    for a, b in pairwise(last * np.geomspace(40, 1, 22)):
        (_, top), (_, low) = eye.at(0, a, LEVEL), eye.at(0, b, LEVEL)
        color = mix(mix(slate, pale, 0.45), paper, air(b))
        far.rect(Box(0, top, spec.w, low - top + 2), color, name="Distant lipids")
    # Highlights fade out with depth. Beyond that, two arcs describe a lipid.
    simple = 260.0
    whole = assemble(model, chosen.assembly)
    feet = [
        (x, at, _footprint(whole, view, middle, spin))
        for x, at, spin in (*CHANNELS, (HERO, 0, 0))
    ]

    def taken(x, depth):
        """True where a channel already stands."""
        return any(
            math.hypot(x - cx, depth - at) < 12
            or foot.query((x - cx, depth - at))[0] < HEAD + 0.3
            for cx, at, foot in feet
            if math.hypot(x - cx, depth - at) < 45
        )

    # A channel is drawn once every row that it stands in front of is down.
    waiting = sorted(enumerate(CHANNELS), key=lambda c: -c[1][1])
    front = 20.0
    for k in range(len(depths) - 1, 0, -1):
        depth = depths[k]
        while waiting and waiting[0][1][1] - front >= depth:
            index, (x, at, spin) = waiting.pop(0)
            s, tilt = eye.scale(at), eye.tilt(at)
            turn = Rotation.from_euler("yx", (spin, tilt), degrees=True)
            subject = _channel(
                model,
                chosen,
                view,
                middle,
                ("clay", "blush", "clay", "blush"),
                above=(LEVEL - 9, turn),
            )
            px, py = eye.at(x, at, _wave(x, at))
            place(
                scene,
                subject,
                px,
                py,
                s,
                prefix=f"channel-{index + 2}-",
                tones=spec.tones,
                paper=mix(pale, paper, air(at)),
                haze=air(at),
                gap=max(2.0, 0.42 * s),
            )
        s = eye.scale(depth)
        half = math.ceil((spec.w / s / 2 + PITCH) / PITCH)
        # A random phase per row avoids furrows that would run to the horizon.
        shift = rng.uniform(0, PITCH)
        items = []
        for n in range(-half - 1, half + 1):
            x = n * PITCH + shift + rng.uniform(-0.9, 0.9)
            if taken(x, depth):
                continue
            z = _wave(x, depth) + LEVEL + rng.uniform(-0.5, 0.5)
            items.append((*eye.at(x, depth, z), HEAD * s * 1.02))
        row = scene.layer(f"lipids-{k:02}", "node", f"Lipid row {k}, outer leaflet")
        dark, body, bright = head_tones(depth)
        xs = np.linspace(-1, 1, 41) * (spec.w / s / 2 + 2)
        rim = [eye.at(x, depth, _wave(x, depth) + LEVEL) for x in xs]
        nearer = depths[k - 1]
        reach = [eye.at(x, nearer, _wave(x, nearer) + LEVEL - HEAD) for x in xs[::-1]]
        row.path("Surface", line_ops(rim + reach, closed=True), dark)
        if depth > simple:
            for name, size, color in (("Rims", 1.0, dark), ("Heads", 0.78, body)):
                arcs = [(u, v, r * size) for u, v, r in items]
                _row(row, name, arcs, _arc, color)
        else:
            bright = mix(bright, body, depth / simple)
            _head(row, items, (dark, body, bright))
    _edge(scene, spec, eye, rng, head_tones(0), deep, slate)
    _hero(scene, spec, eye, model, chosen, view, middle)
    _ions(scene, spec, eye, air)
    return scene


def _tail(x, top, bottom, lean, phase):
    """A lipid tail as a gently bent line."""
    n = 6
    return [
        (
            x + lean * k / n + 0.55 * math.sin(phase + 2.6 * k),
            top + (bottom - top) * k / n,
        )
        for k in range(n + 1)
    ]


def _edge(scene, spec, eye, rng, heads, deep, slate):
    """The cut face: two leaflets of single lipids in front of a shaded core."""
    s, half = eye.front, spec.w / eye.front / 2 + PITCH
    core = scene.layer("core", "node", "Hydrophobic core")
    xs = np.arange(-half, half + 2, 2.0)
    upper = [eye.at(x, 0, _wave(x, 0) + LEVEL + 1.5) for x in xs]
    lower = [eye.at(x, 0, _wave(x, 0) - LEVEL - 1.0) for x in xs[::-1]]
    core.path("Core", line_ops(upper + lower, closed=True), mix(deep, slate, 0.12))

    def lipid(layer, x, side, color, width, tones):
        z = _wave(x, 0)
        for j, offset in enumerate((-1.75, 1.75)):
            points = _tail(
                x + offset,
                side * (LEVEL - 1),
                side * 0.9,
                rng.uniform(-0.7, 0.7),
                rng.uniform(0, 6),
            )
            layer.line(
                [eye.at(u, 0, v + z) for u, v in points],
                color,
                width * s,
                smooth=1,
                name=f"Tail {j + 1}",
            )
        px, py = eye.at(x, 0, z + side * LEVEL)
        _head(layer, [(px, py, HEAD * s)], tones)

    count = math.ceil(half / PITCH)
    for depth in (1, 0):
        color = mix(slate, deep, 0.55) if depth else mix(slate, "F3EFE4", 0.30)
        tones = tuple(mix(c, deep, 0.45) for c in heads) if depth else heads
        for side, leaflet in ((1, "outer"), (-1, "inner")):
            for n in range(-count, count + 1):
                x = n * PITCH + (PITCH / 2 if depth else 0) + rng.uniform(-0.4, 0.4)
                if abs(x - HERO) < (15 if side > 0 else 8):
                    continue
                if depth:
                    name, label = (
                        f"back-{leaflet}-{n + count:02}",
                        "Lipid behind the cut edge",
                    )
                else:
                    name, label = (
                        f"lipid-{leaflet}-{n + count:02}",
                        f"Lipid, {leaflet} leaflet",
                    )
                layer = scene.layer(name, "node", label)
                lipid(layer, x, side, color, 1.9 if depth else 2.1, tones)


def _hero(scene, spec, eye, model, chosen, view, middle):
    """The nearest channel, opened by leaving out the subunit that faces the viewer."""
    turn = Rotation.from_euler("x", eye.tilt(0), degrees=True)
    subject = _channel(
        model,
        chosen,
        turn * view,
        middle,
        ("ochre", "clay", "ochre", "clay"),
        keep=lambda g: g is not chosen.groups[0],
    )
    x, y = eye.at(HERO, 0, _wave(HERO, 0))
    place(
        scene,
        subject,
        x,
        y,
        eye.front,
        prefix="channel-1-",
        tones=spec.tones,
        paper=spec.paper,
        gap=7.0,
    )
    ions = (model.comp == "K") & ~model.polymer
    spots = (
        (turn * view).apply(model.xyz[ions] - middle)
        if ions.any()
        else np.zeros((0, 3))
    )
    for k, (u, v, _) in enumerate(sorted(spots.tolist(), key=lambda p: -p[1])):
        layer = scene.layer(
            f"pore-ion-{k + 1}", "node", "Potassium ion, deposited site"
        )
        _ion(layer, x + u * eye.front, y - v * eye.front, 1.51 * eye.front, spec, 0)


def _ion(layer, x, y, r, spec, haze):
    tones = [mix(c, spec.paper, haze) for c in ("B8862F", "EDBE5C", "FBE9BE")]
    _head(layer, [(x, y, r)], tones, "Ion")


def _ions(scene, spec, eye, air):
    for k, (x, depth, z) in enumerate(sorted(IONS, key=lambda i: -i[1])):
        px, py = eye.at(x, depth, z)
        layer = scene.layer(f"ion-{k + 1}", "node", "Potassium ion, placed freely")
        _ion(layer, px, py, 1.51 * eye.scale(depth), spec, air(depth))


def build(name: str, load: Loader | None = None) -> Scene:
    """Compose a scene. `load` maps a recipe name to its model and recipe."""
    if name not in SCENES:
        raise ValueError(f"Unknown scene {name!r}. Choose from {', '.join(SCENES)}.")
    spec, load = SCENES[name], _once(load or _load)
    return membrane(spec, load) if spec is MEMBRANE else arrange(spec, load)


def record(name: str) -> dict:
    """Say what was deposited and what was invented."""
    spec = SCENES[name]
    keys = dict.fromkeys(a.recipe for a in spec.actors) or ("potassium-channel",)
    used = [recipe(k) for k in keys]
    return {
        "scene": spec.id,
        "title": spec.label,
        "schematic": True,
        "note": NOTE,
        "pdb": [r.pdb for r in used],
        "structures": [
            {
                "pdb": r.pdb,
                "label": r.label,
                "source": f"https://files.rcsb.org/download/{r.pdb}.cif",
                "note": spec.remark or r.note,
            }
            for r in used
        ],
        "measured": spec.measured,
        "invented": spec.invented,
        "scale": "One scale in page units per Angstrom within each depth plane.",
        "look": "cutout",
        "surface": "Gaussian envelope of deposited heavy atoms with smoothed outlines. "
        "Schematic, not to be measured.",
    }


def write(name: str, folder: Path, load: Loader | None = None, *, side=2400) -> Scene:
    """Write the editable set, the source record and a large preview."""
    from studio.document import save_scene

    scene = build(name, load)
    svg = svg_text(scene)
    write_set(scene, folder, svg=svg)
    save_scene(scene, folder / "graph.json")
    width = round(side * scene.w / max(scene.w, scene.h))
    (folder / "preview.png").write_bytes(bytes(render_png(svg, width)))
    (folder / "source.json").write_text(
        json.dumps(record(name), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return scene
