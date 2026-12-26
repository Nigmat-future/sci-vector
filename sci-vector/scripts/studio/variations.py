"""Studio routes for independent editions, orbital motion and teaching pages."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from figure_tools.layer_explorer import render
from harness.graph import Graph

from . import variations_editions as editions
from . import variations_orbit as orbit
from .history import index, read
from .jobs import checkpoint
from .library import Key, project
from .variations_io import Revision, catalog, publish


class Explorer(Revision):
    language: Literal["en", "zh"] = "en"


def register(router: APIRouter, root: Path) -> None:
    @router.get("/projects/{key}/variations")
    def settings(key: Key):
        return catalog(project(root, key))

    @router.post("/projects/{key}/editions/draw")
    def compare(key: Key, body: editions.Study):
        return editions.proof(project(root, key), body)

    @router.post("/projects/{key}/editions/choose")
    def open_choice(key: Key, body: editions.Pick):
        return editions.choose(root, project(root, key), body)

    @router.post("/projects/{key}/editions/deliver")
    def study(key: Key, body: editions.Study):
        return editions.export(project(root, key), body)

    @router.post("/projects/{key}/orbit/draw")
    def preview(key: Key, body: orbit.Orbit):
        return orbit.proof(project(root, key), body)

    @router.post("/projects/{key}/orbit/deliver")
    def animate(key: Key, body: orbit.Orbit):
        return orbit.export(project(root, key), body)

    @router.post("/projects/{key}/explorer/deliver")
    def explore(key: Key, body: Explorer):
        folder = project(root, key)

        def create(bundle: Path) -> dict:
            checkpoint("Exporting visible, projected layers…")
            sheet = read(folder, index(folder), body.expected)
            graph = Graph.model_validate(sheet.visible())
            html = render(graph, language=body.language)
            bundle.mkdir()
            (bundle / "explorer.html").write_text(html, encoding="utf8")
            return {"layers": len(graph.layers), "language": body.language}

        return publish(folder, body.expected, "explorer", create)
