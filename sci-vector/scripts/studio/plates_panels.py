"""Editable A–F plates with stable per-slot IDs and reusable print settings."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

from harness.exports import svg_text
from harness.graph import Graph, ObjectLayer
from harness.pack import transaction
from harness.scene import Box, Layer, Scene, measure, union
from publication import Profile, preflight
from pydantic import Field

from .detail import Placement
from .history import index, read
from .jobs import checkpoint
from .library import inside, install, project, snapshot
from .plates import Panels, ReplacePanel, Source, Style
from .plates_io import load, require
from .plates_replace import (
    CARRIED,
    UNKNOWN,
    Membership,
    check_links,
    inspect_panel,
    splice,
)
from .state import EditError, Sheet

INK = "172C42"
WIDTH = 2160
LETTERS = "ABCDEF"


class Inventory(Membership):
    """Local provenance travels with panels.json in a private Studio archive."""

    parent: Source | None
    digest: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")

    def checksum(self, recipe: Panels, graph_hash: str) -> str:
        """Detect mismatched recipes, layer maps or carried edits before splicing."""
        contents = (
            graph_hash,
            recipe.model_dump(mode="json"),
            self.model_dump(mode="json", exclude={"digest"}),
        )
        return sha256(json.dumps(contents, sort_keys=True).encode()).hexdigest()


class SavedPanels(Panels):
    # Earlier plates have only a layout recipe.
    inventory: Inventory | None = None


def saved_recipe(path: Path) -> tuple[Panels, Inventory | None]:
    saved = SavedPanels.model_validate_json(path.read_bytes())
    # Source selection clients only receive fields accepted by /panels/draw.
    return Panels.model_validate(
        saved.model_dump(exclude={"inventory"})
    ), saved.inventory


def save_recipe(
    stage: Path,
    recipe: Panels,
    owners: dict[str, str],
    edited: tuple[str, ...] = (),
    parent: Source | None = None,
) -> None:
    inventory = Inventory(members=owners, edited=edited, parent=parent)
    digest = inventory.checksum(recipe, index(stage).items[0].graph_hash)
    inventory = inventory.model_copy(update={"digest": digest})
    saved = SavedPanels(**recipe.model_dump(), inventory=inventory)
    (stage / "panels.json").write_text(saved.model_dump_json(), encoding="utf8")


def _prefix(letter: str, name: str) -> str:
    if len(name) > 158:
        name = name[:136] + "-" + sha256(name.encode()).hexdigest()[:16]
    return f"{letter}-{name}"


def _ink(layer: Layer, style: Style) -> None:
    """Match a named category and change only its dominant paint, preserving shading."""
    selected = style.colors.get(layer.label)
    if not selected or layer.role in {"ground", "background"}:
        return
    marks = [mark for mark in layer.marks if not mark.text and mark.opacity]
    colors = Counter((mark.fill or mark.stroke or "").upper() for mark in marks)
    if not colors:
        return
    original = colors.most_common(1)[0][0]
    for mark in marks:
        if (mark.fill or "").upper() == original:
            mark.fill = selected
        if (mark.stroke or "").upper() == original:
            mark.stroke = selected


def place(
    source: Scene, area: Box, letter: str, style: Style, scale: float
) -> list[Layer]:
    placed = []
    ids = {layer.id: _prefix(letter, layer.id) for layer in source.layers}
    bounds = union(
        [
            Box(0, 0, source.w, source.h),
            *(
                mark.box.grow(mark.width / 2) if mark.stroke else mark.box
                for layer in source.layers
                for mark in layer.marks
            ),
        ]
    )
    transform = Placement.fit(bounds, area)
    text_area = area.grow(0.01)
    for layer in source.layers:
        if not layer.marks:
            continue
        _ink(layer, style)
        layer.id = ids[layer.id]
        layer.source, layer.target = (
            ids.get(layer.source, ""),
            ids.get(layer.target, ""),
        )
        layer.owner = ids.get(layer.owner, layer.owner)
        transform.apply(layer)
        for mark in layer.marks:
            mark.owner = ids.get(mark.owner, mark.owner)
            if not mark.text:
                continue
            if style.label_pt is not None:
                mark.size = style.label_pt * scale
                w = measure(mark.text, mark.size, mark.family, mark.bold)
                mark.box = Box(
                    mark.box.cx - w / 2,
                    mark.box.cy - 0.54 * mark.size,
                    w,
                    1.08 * mark.size,
                )
            if mark.box.outside(text_area):
                raise EditError(
                    f"Panel {letter} needs more room for “{mark.text[:36]}”. Reduce label type or columns."
                )
        layer.frame = layer.bounds
        placed.append(layer)
    return placed


@dataclass(frozen=True)
class Grid:
    height: int
    margin: float
    point: float
    size: float
    areas: tuple[Box, ...]


def grid(body: Panels) -> Grid:
    """Use the same physical grid for whole-page layout and one-slot replacement."""
    style = body.style
    columns = min(style.columns, len(body.sources))
    rows = ceil(len(body.sources) / columns)
    mm = WIDTH / style.width_mm
    point = 25.4 / 72 * mm
    margin, size = style.margin_mm * mm, style.font_pt * point
    cell = (WIDTH - (columns + 1) * margin) / columns
    if cell < 3 * size:
        raise EditError("Reduce margins, number of columns or panel type.")
    top, height = 1.55 * size, 0.82 * cell
    footer = 1.7 * size if style.legend else 0
    return Grid(
        ceil(margin + rows * (height + top + margin) + footer),
        margin,
        point,
        size,
        tuple(
            Box(
                margin + n % columns * (cell + margin),
                margin + n // columns * (top + height + margin) + top,
                cell,
                height,
            )
            for n in range(len(body.sources))
        ),
    )


def compose(root: Path, body: Panels, owners: dict[str, str] | None = None) -> Scene:
    layout = grid(body)
    style, margin, size = body.style, layout.margin, layout.size
    page = Scene(WIDTH, layout.height, "Figure panels")
    for n, src in enumerate(body.sources):
        checkpoint(f"Placing panel {n + 1} of {len(body.sources)}…")
        letter, area = LETTERS[n], layout.areas[n]
        label = page.layer(f"folio-{letter}", "note", f"Panel {letter}")
        label.text(letter, area.x, area.y - 0.95 * size, size, INK, True, align="left")
        label.frame = label.bounds
        source = load(project(root, src.key), src.revision).visible()
        layers = place(source, area, letter, style, layout.point)
        page.layers.extend(layers)
        if owners is not None:
            owners.update((layer.id, letter) for layer in layers)
    if style.legend:
        if (
            not style.legend.isprintable()
            or measure(style.legend, size) > WIDTH - 2 * margin
        ):
            raise EditError("Shorten the shared key or reduce its font size.")
        legend = page.layer("shared-key", "note", "Shared key")
        legend.text(
            style.legend, margin, page.h - margin - 0.65 * size, size, INK, align="left"
        )
        legend.frame = legend.bounds
    return page


def draw(root: Path, folder: Path, body: Panels) -> Mapping[str, object]:
    require(folder, body.expected)
    owners: dict[str, str] = {}
    scene = compose(root, body, owners)
    graph = Graph.model_validate(scene)
    if body.preview:
        report = preflight(scene, Profile(width_mm=body.style.width_mm))
        return {"svg": svg_text(scene), "report": report}
    warnings = (
        "This page uses visible source layers. Recompose it to include later source changes.",
    )
    sheet = Sheet(graph=graph, warnings=warnings)
    with install(root, sheet, name=f"Panels A–{LETTERS[len(body.sources) - 1]}") as (
        stage,
        dest,
    ):
        save_recipe(stage, body, owners)
        for src in body.sources:
            require(project(root, src.key), src.revision)
        require(folder, body.expected)
        checkpoint()
        with TemporaryDirectory(dir=root) as tmp:
            preset = Path(tmp) / "style.json"
            preset.write_text(body.style.model_dump_json(), encoding="utf8")
            preset.replace(inside(root, "panel-style.json"))
    return snapshot(dest)


def replace(root: Path, folder: Path, body: ReplacePanel) -> Mapping[str, object]:
    path = inside(folder, "panels.json")
    if not path.is_file():
        raise EditError("Open a saved multi-panel figure first.")
    recipe, inventory = saved_recipe(path)
    letter, source = body.letter, body.source
    n = LETTERS.index(letter)
    if n >= len(recipe.sources):
        raise EditError(f"This plate has no panel {letter}.")
    journal = index(folder)
    if journal.head != body.expected:
        raise EditError(
            "The plate changed. Reload it and preview the replacement again."
        )
    sheet = read(folder, journal, journal.head)
    base = sheet if journal.head == 1 else read(folder, journal, 1)
    layout = grid(recipe)
    if (
        (sheet.graph.w, sheet.graph.h) != (WIDTH, layout.height)
        or sheet.drawing
        or sheet.reference
    ):
        raise EditError(UNKNOWN)
    checkpoint("Checking panel ownership and local edits…")
    if inventory and inventory.digest != inventory.checksum(
        recipe, journal.items[0].graph_hash
    ):
        raise EditError(UNKNOWN)
    target, kept, edited = inspect_panel(
        journal,
        base,
        sheet,
        inventory,
        letter=letter,
        letters=LETTERS[: len(recipe.sources)],
        legend=recipe.style.legend,
    )
    if source.key == folder.name or source == recipe.sources[n]:
        raise EditError("Choose a different source figure or a newer source revision.")
    selected = project(root, source.key)
    incoming = load(selected, source.revision)
    visible = incoming.visible()
    ids = {layer.id: letter for layer in visible.layers if layer.marks}
    if not ids:
        raise EditError("Choose a source with visible artwork.")
    check_links([obj for obj in incoming.graph.layers if obj.id in ids], ids)
    checkpoint(f"Fitting panel {letter}…")
    placed = tuple(
        ObjectLayer.model_validate(obj)
        for obj in place(visible, layout.areas[n], letter, recipe.style, layout.point)
    )
    updated = splice(sheet, letter, target, placed)
    sources = list(recipe.sources)
    sources[n] = source
    if body.preview:
        scene = updated.visible()
        report = preflight(scene, Profile(width_mm=recipe.style.width_mm))
        require(folder, body.expected)
        require(selected, source.revision)
        return {
            "svg": svg_text(scene),
            "report": report,
            "letter": letter,
            "sources": sources,
            "before": len(target),
            "after": len(placed),
            "edited": edited,
        }
    kept.update((obj.id, letter) for obj in placed)
    saved = Panels(expected=1, sources=tuple(sources), style=recipe.style)
    parent = Source(key=folder.name, revision=body.expected)
    if CARRIED not in updated.warnings:
        updated = updated.model_copy(update={"warnings": (*updated.warnings, CARRIED)})
    # Keep both heads fixed until the staged copy is atomically published.
    with (
        transaction(folder),
        transaction(selected),
        install(
            root,
            updated,
            name=f"Panels A–{LETTERS[len(sources) - 1]} · replaced {letter}",
        ) as (stage, dest),
    ):
        save_recipe(stage, saved, kept, edited, parent)
        require(folder, body.expected)
        require(selected, source.revision)
        checkpoint()
    return snapshot(dest)
