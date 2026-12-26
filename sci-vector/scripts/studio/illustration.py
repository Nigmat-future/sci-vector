"""Finished 2.5D illustrations. Each one is drawn on this computer and opens as a project."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter
from harness.graph import Identifier, Record, load_graph
from sculpt.subjects import SUBJECTS

from .jobs import checkpoint
from .library import install, snapshot
from .state import EditError, Sheet
from .structure_worker import run_sculpt


class Draw(Record):
    name: Identifier
    draft: bool = False


def register(router: APIRouter, root: Path) -> None:
    @router.get("/illustrations")
    def illustrations():
        return [
            {"name": name, "title": title, "note": note}
            for name, (title, note, _) in SUBJECTS.items()
        ]

    @router.post("/illustrations/draw")
    def draw(body: Draw):
        if body.name not in SUBJECTS:
            raise EditError("Choose an illustration from the gallery.")
        checkpoint("Drawing the solids…")
        with TemporaryDirectory(dir=root, prefix=".sculpt-") as tmp:
            graph = load_graph(run_sculpt(body.name, Path(tmp), body.draft))
        checkpoint("Opening the editable layers…")
        sheet = Sheet(
            graph=graph,
            locked=frozenset({"paper", "shadow"} & {o.id for o in graph.layers}),
            warnings=(
                "Schematic illustration. Shapes, colours, sizes and counts are not data.",
            ),
        )
        with install(root, sheet) as (stage, dest):
            if body.name in {"vesicle", "cell"}:
                from .study import Study, starter

                params = Study(recipe=starter(body.name), draft=body.draft)
                (stage / "study.json").write_text(
                    params.model_dump_json(), encoding="utf8"
                )
            checkpoint()
        return snapshot(dest)
