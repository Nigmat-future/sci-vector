"""Non-molecular assemblies. Only the built-in drawings expose editable name slots."""

from __future__ import annotations

from pathlib import Path

from harness.exports import svg_text
from harness.graph import Graph
from harness.sources import read_json

from .jobs import checkpoint
from .library import install, snapshot
from .plates import Axial
from .plates_io import new_export, pack
from .state import EditError, Sheet


def recipe(body: Axial) -> dict:
    from exploded.recipes.axial import HERE

    data = read_json(HERE / "assemblies" / (body.kind + ".json"))
    if body.names:
        names = [item.strip() for item in body.names]
        if len(names) != len(data["layers"]):
            raise EditError(
                f"Supply a name for all {len(data['layers'])} parts in order."
            )
        if len(set(names)) != len(names) or any(
            not n or not n.isprintable() for n in names
        ):
            raise EditError("Give each assembly part a distinct, printable name.")
        for layer, name in zip(data["layers"], names, strict=True):
            layer["name"] = name
    if body.accent is not None:
        data["accent"] = body.accent
    return data


def preview(body: Axial) -> dict:
    from exploded.recipes.axial import compose

    data = recipe(body)
    scene = compose(data)
    return {
        "opened": svg_text(scene),
        "closed": svg_text(compose(data, True)),
        "names": scene.names,
    }


def build(root: Path, body: Axial) -> dict:
    from exploded.recipes import axial

    data = recipe(body)
    checkpoint("Drawing assembly parts in their original order…")
    scene = axial.compose(data)
    sheet = Sheet(
        graph=Graph.model_validate(scene),
        locked=frozenset(["ground"]),
        warnings=(
            "Illustrative spacing and proportions. No engineering measurements.",
        ),
    )
    with install(root, sheet, name=scene.title) as (stage, dest):
        (stage / "axial.json").write_text(body.model_dump_json(), encoding="utf8")
        export = new_export(stage)
        output = export / "output"
        output.mkdir(parents=True)
        checkpoint(
            "Preparing open and closed PowerPoint slides and the offline slider…"
        )
        axial.export(data, output)
        result = pack(export, dest, export.name)
        checkpoint()
    return {**result, "project": snapshot(dest)}
