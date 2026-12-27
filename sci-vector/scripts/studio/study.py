"""Preview a solid re-render, carrying safe edits to a new, independent project."""

from __future__ import annotations

import base64
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from typing import Literal

from fastapi import APIRouter
from harness.exports import render_png, svg_text
from harness.graph import Record, load_graph
from harness.pack import transaction
from harness.sources import save_json
from pydantic import Field
from sculpt.adjust import Recipe, plan, starter

from .edit import apply
from .history import Journal, index
from .jobs import checkpoint
from .library import Key, inside, install, project, snapshot
from .state import EditError, Sheet, Step
from .structure_worker import _command, _run


class Study(Record):
    recipe: Recipe
    carried: tuple[Step, ...] = ()
    draft: bool = False


class Preview(Record):
    recipe: Recipe
    expected: int = Field(ge=1)
    draft: bool = False
    transfer: bool = True


class Accept(Record):
    expected: int
    token: Key
    confirm_conflicts: bool = False


def previous(folder: Path) -> Study | None:
    path = inside(folder, "study.json")
    return Study.model_validate_json(path.read_bytes()) if path.is_file() else None


def migrate(folder: Path, journal: Journal, sheet: Sheet) -> dict:
    """Replay the chosen ancestry, never silently guessing a replacement target."""
    old = previous(folder)
    steps = list(old.carried) if old else []
    conflicts, records = [], []
    n = journal.head
    while n > 1:
        item = journal.items[n - 1]
        records.append((n, item))
        n = item.parent
    for n, item in reversed(records):
        if not item.steps:
            conflicts.append(
                f"v{n} · structural change or PowerPoint edit · "
                + ", ".join(item.changed[:20])
            )
        steps.extend(item.steps)
    carried, applied = [], {}
    for step in steps:
        if (
            step.op
            not in {
                "move",
                "rename",
                "text",
                "recolor",
                "lock",
                "unlock",
                "show",
                "hide",
                "opacity",
            }
            or step.mark is not None
        ):
            conflicts.append(step.op + " · " + ", ".join(step.ids))
            continue
        # A lost member of a batch does not prevent carrying the rest.
        for key in step.ids:
            change = step.model_copy(update={"ids": (key,)})
            if key not in sheet.objects:
                conflicts.append(f"{step.op} · {key} is absent or occluded")
                continue
            try:
                sheet = apply(sheet, [change]).sheet
            except ValueError as error:
                conflicts.append(f"{key} · {error}")
                continue
            carried.append(change)
            applied.setdefault(key, []).append(step.op)
    return dict(
        sheet=sheet, carried=tuple(carried), applied=applied, conflicts=conflicts
    )


def _render(folder: Path, request: Preview, journal: Journal, stage: Path) -> dict:
    recipe = request.recipe
    (stage / "recipe.json").write_text(recipe.model_dump_json(), encoding="utf8")
    args = [
        *_command(),
        "sculpt",
        "--recipe",
        "recipe.json",
        "--graph",
        "-o",
        "drawing",
    ]
    if request.draft:
        args.append("--draft")
    _run(
        args,
        stage,
        "Unable to draw this section. Check the part names or change the view.",
    )
    graph = load_graph(stage / "drawing/graph.json")
    if not any(layer.role == "node" for layer in graph.layers):
        raise EditError("No visible solids. Change the angle or restore a hidden part.")
    sheet = Sheet(
        graph=graph,
        locked={"paper", "shadow"} & {o.id for o in graph.layers},
        warnings=(
            "Schematic. Moving projected shapes leaves the original shadows "
            "and occlusion fixed. Render the study again to recompute light.",
        ),
    )
    old = previous(folder)
    if request.transfer and old and old.recipe.subject == recipe.subject:
        return migrate(folder, journal, sheet)
    return dict(sheet=sheet, carried=(), applied={}, conflicts=[])


def register(router: APIRouter, root: Path) -> None:
    from . import section_series

    section_series.register(router, root)

    @router.post("/study/validate")
    def validate(body: Recipe):
        plan(body)
        return body

    @router.get("/projects/{key}/study")
    def current(key: Key):
        return previous(project(root, key))

    @router.get("/studies/{name}")
    def options(name: Literal["cell", "vesicle"]):
        recipe = starter(name)
        return dict(
            recipe=recipe,
            parts=[dict(id=p.id, label=p.label) for p in plan(recipe)["parts"]],
        )

    @router.post("/projects/{key}/study/draw")
    def preview(key: Key, body: Preview):
        folder = project(root, key)
        journal = index(folder)
        if journal.head != body.expected:
            raise EditError("The source changed. Refresh before drawing.")
        checkpoint("Recomputing section, contours and shadows…")
        with TemporaryDirectory(dir=folder, prefix=".study-") as tmp:
            result = _render(folder, body, journal, Path(tmp))
        sheet = result.pop("sheet")
        png = render_png(svg_text(sheet.visible()), 760)
        study = Study(
            recipe=body.recipe, draft=body.draft, carried=result.pop("carried")
        )
        token = token_hex(8)
        checkpoint("Preparing the copy…")
        with transaction(folder):
            if index(folder).head != body.expected:
                raise EditError("The source changed. Render a new preview.")
            # Only one pending preview per source, stored outside its history.
            with TemporaryDirectory(dir=folder) as tmp:
                data = Path(tmp) / "pending"
                save_json(
                    data,
                    dict(
                        token=token,
                        expected=body.expected,
                        sheet=sheet.model_dump(mode="json"),
                        study=study.model_dump(mode="json"),
                        conflicts=result["conflicts"],
                    ),
                )
                data.replace(inside(folder, "study-preview.json"))
        return dict(token=token, png=base64.b64encode(png).decode("ascii"), **result)

    @router.post("/projects/{key}/study/accept")
    def accept(key: Key, body: Accept):
        import json

        folder = project(root, key)
        with transaction(folder):
            path = inside(folder, "study-preview.json")
            data = json.loads(path.read_bytes())
            if (
                data["token"] != body.token
                or body.expected != data["expected"]
                or index(folder).head != body.expected
            ):
                raise EditError("The preview changed. Render again.")
            if data["conflicts"] and not body.confirm_conflicts:
                raise EditError(
                    "Review the unresolved edits before making a separate copy."
                )
            study = Study.model_validate(data["study"])
            with install(root, Sheet.model_validate(data["sheet"])) as (stage, dest):
                (stage / "study.json").write_text(
                    study.model_dump_json(), encoding="utf8"
                )
                save_json(
                    stage / "lineage.json",
                    dict(
                        parent=key,
                        revision=body.expected,
                        conflicts=data["conflicts"],
                        kind="study",
                    ),
                )
            path.unlink(missing_ok=True)
        return snapshot(dest)
