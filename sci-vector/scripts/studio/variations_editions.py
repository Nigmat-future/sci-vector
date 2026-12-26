"""Material studies from a single unmodified spatial input."""

from __future__ import annotations

from pathlib import Path

from editions.build import PALETTES, audit, build, variant
from harness.graph import Graph, Identifier
from harness.sources import save_json
from pydantic import Field, model_validator
from spatial.model import Finish

from .jobs import checkpoint
from .library import install, snapshot
from .state import EditError, Sheet
from .variations_io import Spatial, checked, preview, publish, records


class Study(Spatial):
    finishes: tuple[Finish, ...] = Field(min_length=1, max_length=12)
    palettes: tuple[str, ...] = Field(min_length=1, max_length=6)
    keep: tuple[Identifier, ...] = Field(default=(), max_length=128)
    draft: bool = False

    @model_validator(mode="after")
    def validate_study(self):
        if len(self.finishes) * len(self.palettes) > 24:
            raise EditError("Choose at most 24 editions.")
        if set(self.palettes) - {"original", *PALETTES}:
            raise EditError("Choose an available colour palette.")
        if set(self.keep) - {o.id for o in self.recipe.items}:
            raise EditError("Choose protected IDs from this recipe.")
        if any(
            len(items) != len(set(items))
            for items in (self.finishes, self.palettes, self.keep)
        ):
            raise EditError("Choose distinct finishes, palettes and protected IDs.")
        return self

    @property
    def order(self) -> list[tuple[Finish, str]]:
        return [(f, p) for p in self.palettes for f in self.finishes]


class Pick(Study):
    index: int = Field(ge=0, le=23)
    confirmed: bool = False


def proof(folder: Path, request: Study) -> dict:
    from spatial.render import Projection, paint_view

    checked(folder, request.expected)
    rows = []
    order = request.order
    checkpoint("Projecting the scene and shadows…")
    projection = Projection(request.recipe, draft=True, reuse=len(order) > 1)
    for i, (finish, palette) in enumerate(order, 1):
        checkpoint(f"Comparing edition {i} of {len(order)}…")
        recipe, mapping = variant(request.recipe, finish, palette, request.keep)
        scene, source = paint_view(projection, recipe)
        rows.append(
            {
                "label": palette.title() + " / " + finish.title(),
                "finish": finish,
                "palette": palette,
                "image": preview(scene, 680),
                "issues": [item["id"] for item in source["visibility"]["issues"]],
                "colour_review": audit(request.recipe, recipe, mapping),
            }
        )
    checked(folder, request.expected)
    checkpoint()
    return {"variants": rows}


def choose(root: Path, parent: Path, request: Pick) -> dict:
    from spatial.render import draw

    checked(parent, request.expected)
    if request.index >= len(request.order):
        raise EditError("Select a variant in this study.")
    finish, palette = request.order[request.index]
    recipe, mapping = variant(request.recipe, finish, palette, request.keep)
    review = audit(request.recipe, recipe, mapping)
    if review["affected"] and not request.confirmed:
        raise EditError(
            "Confirm the merged base colours for " + ", ".join(review["affected"])
        )
    checkpoint("Rebuilding editable curves at final quality…")
    scene, source = draw(recipe)
    checkpoint("Linking protected objects to projected layers…")
    layers = [
        key
        for record in source["items"]
        if record["item"] in request.keep
        for key in record["layers"]
    ]
    edition = {
        "format": "sci-vector.edition/1",
        "index": request.index,
        "finish": finish,
        "palette": palette,
        "keep": list(request.keep),
        "protected_layers": layers,
        "colour_review": review,
    }
    lineage = {"parent": parent.name, "revision": request.expected, "edition": edition}
    source["edition"] = {
        **lineage["edition"],
        "original": request.recipe.model_dump(mode="json"),
        "study": request.model_dump(mode="json", exclude={"recipe"}),
        "projection_ids": [o.id for o in scene.layers],
        "parent_revision": request.expected,
        "parent_exports": [
            e for e in records(parent) if e["revision"] == request.expected
        ],
        "colour_map": mapping,
    }
    sheet = Sheet(
        graph=Graph.model_validate(scene),
        locked=frozenset({"paper"}) if recipe.paper else frozenset(),
        warnings=tuple(
            filter(
                None,
                (
                    "Schematic edition. Flat edits do not change the light, section or camera recipe.",
                    source["visibility"]["message"],
                ),
            )
        ),
    )
    name = f"{recipe.title} · {palette.title()} / {finish.title()}"
    with install(root, sheet, name=name) as (stage, destination):
        (stage / "scene.json").write_text(recipe.model_dump_json(), encoding="utf8")
        save_json(stage / "scene-source.json", source)
        save_json(stage / "lineage.json", lineage)
        checked(parent, request.expected)
        checkpoint()
    return snapshot(destination)


def export(folder: Path, request: Study) -> dict:
    def render(bundle: Path) -> dict:
        return build(
            request.recipe,
            bundle,
            request.finishes,
            request.palettes,
            draft=request.draft,
            keep=request.keep,
            checkpoint=checkpoint,
        )

    return publish(folder, request.expected, "editions", render)
