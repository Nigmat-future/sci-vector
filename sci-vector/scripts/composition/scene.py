"""Local scene composition. Artwork, callouts and source notes stay distinct."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Literal

from harness import motifs
from harness.delivery import new_output
from harness.exports import write_set
from harness.graph import (
    MAX_BYTES,
    Color,
    Content,
    Graph,
    Identifier,
    Point,
    Record,
    load_graph,
    save_graph,
    save_scene,
)
from harness.scene import Box, Scene, union
from pydantic import Field, StringConstraints
from studio.detail import Placement

from . import bilayer

Side = Annotated[float, Field(ge=1, le=8192)]
Area = tuple[float, float, Side, Side]
Fraction = Annotated[float, Field(ge=0, le=1)]
Label = Annotated[
    Content,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=256,
        pattern=r"^[^\x00-\x1f\uFFFE\uFFFF]+$",
    ),
]


class Item(Record):
    id: Identifier
    plane: int = Field(default=0, ge=-100, le=100)


class Motif(Item):
    kind: Literal["motif"]
    key: Label
    box: Area
    label: Label | None = None
    color: Color | None = None
    style: motifs.Style = "atlas"
    angle: float = Field(default=0, ge=-180, le=180)
    seed: int = 0
    detail: int = Field(default=2, ge=1, le=3)


class Bilayer(Item):
    kind: Literal["bilayer"]
    label: Label = "Lipid bilayer"
    points: tuple[Point, Point, Point, Point]
    thickness: Side
    color: Color = "48B3B4"


class Drawing(Item):
    kind: Literal["graph"]
    file: Label
    box: Area
    layers: tuple[Identifier, ...] | None = Field(default=None, min_length=1)
    credit: Label
    origin: Literal["schematic", "coordinates", "prediction", "reconstruction"]


class Text(Item):
    kind: Literal["text"]
    text: Label
    at: Point
    size: float = Field(default=24, ge=4, le=512)
    align: Literal["left", "center", "right"] = "left"
    family: Literal["sans", "serif"] = "sans"
    color: Color = "142B48"
    bold: bool = False


class Callout(Text):
    kind: Literal["callout"]
    target: Identifier
    anchor: tuple[Fraction, Fraction] = (0.5, 0.5)
    via: tuple[Point, ...] = Field(default=(), max_length=4)


Object = Annotated[
    Motif | Bilayer | Drawing | Text | Callout, Field(discriminator="kind")
]


class Recipe(Record):
    format: Literal["sci-vector.scene/1"] = "sci-vector.scene/1"
    title: Label
    w: int = Field(ge=128, le=8192)
    h: int = Field(ge=128, le=8192)
    paper: Color | None = "FFFCF5"
    items: tuple[Object, ...] = Field(min_length=1, max_length=160)


def _read_drawing(item: Drawing, root: Path, available: int) -> tuple[Graph, int]:
    rel = Path(item.file)
    if (
        rel.anchor
        or ":" in item.file
        or ".." in rel.parts
        or rel.suffix.lower() != ".json"
    ):
        raise ValueError(f"{item.id}: use a local .json file under the recipe folder.")
    path = (root / rel).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"{item.id}: graph is outside the recipe folder.")
    size = path.stat().st_size
    if size > available:
        raise ValueError("Combined graph inputs exceed 192 MiB. Split the plate.")
    graph = load_graph(path)
    if item.layers:
        selected = set(item.layers)
        if len(selected) != len(item.layers):
            raise ValueError(f"{item.id}: repeated layer ID.")
        missing = selected - {layer.id for layer in graph.layers}
        if missing:
            raise ValueError(f"{item.id}: unknown layers {sorted(missing)}.")
        graph = graph.model_copy(
            update={
                "layers": tuple(layer for layer in graph.layers if layer.id in selected)
            }
        )
    if not graph.layers or any(not obj.marks for obj in graph.layers):
        raise ValueError(f"{item.id}: choose nonempty layers.")
    return graph, size


def _import(scene: Scene, item: Drawing, graph: Graph):
    layers = graph.scene().layers
    fit = Placement.fit(union(layer.bounds for layer in layers), Box(*item.box))
    ids = {layer.id: f"{item.id}-{layer.id}" for layer in layers}
    for layer in layers:
        fit.apply(layer)
        layer.id = ids[layer.id]
        layer.plane = item.plane
        layer.owner = ids.get(layer.owner, "")
        layer.source = ids.get(layer.source, "")
        layer.target = ids.get(layer.target, "")
        for mark in layer.marks:
            mark.owner = ids.get(mark.owner, "")
        scene.layers.append(layer)


def _label(scene: Scene, item: Text, anchors: dict[str, Box]):
    layer = scene.layer(item.id, "extra", item.text, plane=item.plane)
    layer.text(
        item.text, *item.at, item.size, item.color, item.bold, item.family, item.align
    )
    if isinstance(item, Callout):
        if item.target not in anchors:
            raise ValueError(f"{item.id}: no earlier drawing called {item.target}.")
        b = anchors[item.target]
        tip = b.x + item.anchor[0] * b.w, b.y + item.anchor[1] * b.h
        padding = item.size * 0.38
        caption = layer.bounds.grow(padding)
        toward = item.via[0] if item.via else tip
        if caption.contains(toward):
            raise ValueError(
                f"{item.id}: leave space between the caption and the leader."
            )
        start = caption.on_border(toward)
        line = [start, *item.via, tip]
        layer.line(
            line, "FFFFFF", item.size * 0.155, opacity=0.83, name="Leader ground"
        )
        layer.line(line, item.color, item.size * 0.067, name="Leader")
        radius = item.size * 0.134
        layer.oval(
            *tip, radius, radius, item.color, "FFFFFF", radius * 0.35, name="Anchor"
        )
    layer.frame = layer.bounds


def assemble(recipe: Recipe, root: Path):
    if recipe.w * recipe.h > 60_000_000:
        raise ValueError("Keep the scene under 60 megapixels.")
    scene = Scene(recipe.w, recipe.h, recipe.title)
    canvas = Box(0, 0, scene.w, scene.h)
    if recipe.paper:
        scene.layer("paper", "ground", "Paper", plane=-101).rect(canvas, recipe.paper)
    ids = {"paper"}
    anchors = {}
    budget = MAX_BYTES
    assets = {}
    sources = []
    names = {m["id"]: m["label"] for m in motifs.catalog()}
    for item in sorted(recipe.items, key=lambda obj: obj.plane):
        if item.id in ids:
            raise ValueError(f"Repeated or reserved scene ID {item.id}.")
        ids.add(item.id)
        before = len(scene.layers)
        source = {"item": item.id, "kind": item.kind, "origin": "schematic"}
        if isinstance(item, Drawing):
            graph, size = _read_drawing(item, root.resolve(), budget)
            budget -= size
            assets[item.id] = graph
            _import(scene, item, graph)
            source.update(origin=item.origin, credit=item.credit, original=graph.title)
            for layer in scene.layers[before:]:
                if layer.id in ids:
                    raise ValueError(f"Duplicate imported layer {layer.id}.")
                ids.add(layer.id)
                anchors[layer.id] = layer.bounds
        elif isinstance(item, Motif):
            obj = scene.layer(
                item.id,
                "node",
                item.label or names.get(item.key, item.key),
                plane=item.plane,
            )
            motifs.draw(
                obj,
                item.key,
                Box(*item.box),
                style=item.style,
                angle=item.angle,
                color=item.color,
                seed=item.seed,
                detail=item.detail,
            )
            obj.frame = obj.bounds
            source.update(motif=item.key)
        elif isinstance(item, Bilayer):
            obj = scene.layer(item.id, "node", item.label, plane=item.plane)
            bilayer.draw(obj, item.points, item.thickness, item.color)
            obj.frame = obj.bounds
        else:
            _label(scene, item, anchors)
            source.update(origin="annotation")
            if isinstance(item, Callout):
                source.update(points_to=item.target)
        drawn = scene.layers[before:]
        for layer in drawn:
            if any(
                (m.box.grow(m.width / 2) if m.stroke else m.box).outside(canvas, 0.001)
                for m in layer.marks
            ):
                raise ValueError(f"{layer.id} crosses the page boundary.")
        if not isinstance(item, Text):
            anchors[item.id] = union(layer.bounds for layer in drawn)
        source.update(layers=[layer.id for layer in drawn])
        sources.append(source)
    record = {
        "title": recipe.title,
        "note": "Schematic composition. Positions, counts and relative sizes are illustrative. "
        "Imported credits and annotations are supplied by the author.",
        "items": sources,
    }
    return scene, assets, record


def build(
    path: Path, out: Path, *, draft=False, azimuth=None, elevation=None, finish=None
):
    from spatial.examples import EXAMPLES
    from spatial.model import Recipe as SpatialRecipe
    from spatial.render import draw

    if str(path) in EXAMPLES and not path.exists():
        data = EXAMPLES[str(path)]().model_dump(mode="json")
    else:
        if path.stat().st_size > 1_048_576:
            raise ValueError("Keep the scene recipe under 1 MiB.")
        data = json.loads(path.read_bytes())
    if isinstance(data, dict) and data.get("format") == "sci-vector.spatial/1":
        data = SpatialRecipe.model_validate(data).model_dump(mode="json")
        for key, value in (("azimuth", azimuth), ("elevation", elevation)):
            if value is not None:
                data["camera"][key] = value
        if finish is not None:
            data["finish"] = finish
        spatial = SpatialRecipe.model_validate(data)
        with new_output(out) as stage:
            scene, record = draw(spatial, draft=draft)
            record["draft"] = draft
            save_scene(scene, stage / "graph.json")
            write_set(scene, stage)
            (stage / "scene.json").write_text(
                spatial.model_dump_json(), encoding="utf-8"
            )
            (stage / "source.json").write_text(
                json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        return
    if draft or any(value is not None for value in (azimuth, elevation, finish)):
        raise ValueError("Camera, finish and draft options require a spatial recipe.")
    recipe = Recipe.model_validate(data)
    with new_output(out) as stage:
        scene, assets, record = assemble(recipe, path.parent)
        save_scene(scene, stage / "graph.json")
        write_set(scene, stage)
        # Save just the selected source layers, before placement. This lets a
        # portable recipe be rearranged offline without the original project.
        copy = recipe.model_dump(mode="json", exclude_defaults=True)
        copy["format"] = recipe.format
        for n, item in enumerate(copy["items"], start=1):
            if item["kind"] == "graph":
                item["file"] = f"asset-{n:03d}.json"
                save_graph(assets[item["id"]], stage / item["file"])
        for name, data in (("scene", copy), ("source", record)):
            (stage / f"{name}.json").write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
