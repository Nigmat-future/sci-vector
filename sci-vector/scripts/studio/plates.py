"""Local publication and structure tools. Inputs identify saved revisions, never paths."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter
from harness.graph import Color, Content, Identifier, Record
from pydantic import Field

from .library import Key, inside, project
from .outbox import PaperSettings


class Source(Record):
    key: Key
    revision: int = Field(ge=1)


class Revision(Record):
    expected: int = Field(ge=1)


class Matrix(Revision):
    sources: tuple[Source, ...] = Field(min_length=1, max_length=12)
    profiles: tuple[Annotated[str, Field(max_length=48)], ...] = Field(
        default=(), max_length=4
    )
    widths: tuple[float, ...] = Field(default=(), max_length=4)


class Fix(Record):
    code: Literal["font_too_small", "line_too_thin", "cvd_pair"]
    layer: Identifier
    original: Color | None = None
    replacement: Color | None = None


class Repair(Revision):
    paper: PaperSettings = PaperSettings()
    fixes: tuple[Fix, ...] = Field(default=(), max_length=256)
    apply: bool = False


class Review(Record):
    labels: bool = False
    credits: bool = False
    guidelines: bool = False
    color: bool = False
    notes: Content = Field(default="", max_length=2048)


class Handoff(Revision):
    paper: PaperSettings = PaperSettings()
    background: Color = "FFFFFF"
    review: Review = Review()
    icc_base64: str | None = Field(default=None, max_length=22_369_624)


class Style(Record):
    width_mm: float = Field(default=180, ge=65, le=320)
    margin_mm: float = Field(default=3, ge=1, le=10)
    font_pt: float = Field(default=8, ge=5, le=18)
    label_pt: float | None = Field(default=None, ge=4, le=18)
    columns: int = Field(default=2, ge=1, le=3)
    legend: Content = Field(default="", max_length=160)
    colors: dict[Annotated[Content, Field(max_length=200)], Color] = Field(
        default_factory=dict, max_length=32
    )


class Panels(Revision):
    sources: tuple[Source, ...] = Field(min_length=2, max_length=6)
    style: Style = Style()
    preview: bool = False


class ReplacePanel(Revision):
    letter: Literal["A", "B", "C", "D", "E", "F"]
    source: Source
    preview: bool = Field(strict=True)


class Atlas(Revision):
    looks: tuple[Annotated[str, Field(max_length=30)], ...] = Field(
        min_length=2, max_length=4
    )
    angles: tuple[float, ...] = Field(min_length=1, max_length=4)
    axis: Literal["x", "y", "z"] = "y"
    selector: str = Field(default="", max_length=128)
    assembly: str | None = Field(default=None, min_length=1, max_length=32)
    linked: bool = False


class Axial(Record):
    kind: Literal["bearing", "optics"]
    names: tuple[Annotated[Content, Field(min_length=1, max_length=40)], ...] = Field(
        default=(), max_length=5
    )
    accent: Color | None = None


class Cached(Record):
    pdb: str = Field(min_length=4, max_length=12)


def register(router: APIRouter, root: Path) -> None:
    @router.post("/projects/{key}/proof/matrix/deliver")
    def matrix(key: Key, body: Matrix):
        from .plates_proof import matrix as build

        return build(root, project(root, key), body)

    @router.post("/projects/{key}/proof/repair")
    def repair(key: Key, body: Repair):
        from .plates_proof import repair as revise

        return revise(project(root, key), body)

    @router.post("/projects/{key}/proof/deliver")
    def handoff(key: Key, body: Handoff):
        from .plates_press import deliver

        return deliver(project(root, key), body)

    @router.post("/projects/{key}/proof/pixels/deliver")
    def pixels(key: Key, body: Handoff):
        from .plates_press import deliver

        return deliver(project(root, key), body, pixels_only=True)

    @router.post("/projects/{key}/panels/draw")
    def panels(key: Key, body: Panels):
        from .plates_panels import draw

        return draw(root, project(root, key), body)

    @router.post("/projects/{key}/panels/replace")
    def replace_panel(key: Key, body: ReplacePanel):
        from .plates_panels import replace

        return replace(root, project(root, key), body)

    @router.get("/projects/{key}/panels")
    def panel_recipe(key: Key):
        from .plates_panels import saved_recipe

        path = inside(project(root, key), "panels.json")
        return saved_recipe(path)[0] if path.is_file() else None

    @router.get("/preferences/panels")
    def panel_style():
        path = inside(root, "panel-style.json")
        return (
            Style.model_validate_json(path.read_bytes()) if path.is_file() else Style()
        )

    @router.post("/plates/cache/draw")
    def cached(body: Cached):
        from structures.deliver import fetch_pdb

        from .molecule import Projection, draw

        path = fetch_pdb(body.pdb, offline=True)
        return draw(root, path, Projection(), name=path.stem, pdb=path.stem)

    @router.get("/projects/{key}/atlas")
    def assemblies(key: Key, expected: int, assembly: str | None = None):
        from .plates_atlas import inventory

        return inventory(project(root, key), expected, assembly)

    @router.post("/projects/{key}/atlas/draw")
    def atlas(key: Key, body: Atlas):
        from .plates_atlas import build

        return build(root, project(root, key), body)

    @router.get("/plates/axial")
    def engineering():
        from .plates_axial import recipe

        return {name: recipe(Axial(kind=name)) for name in ("bearing", "optics")}

    @router.get("/projects/{key}/axial")
    def previous(key: Key):
        path = inside(project(root, key), "axial.json")
        return Axial.model_validate_json(path.read_bytes()) if path.is_file() else None

    @router.post("/plates/axial/preview")
    def assembly_preview(body: Axial):
        from .plates_axial import preview

        return preview(body)

    @router.post("/plates/axial/draw")
    def assembly(body: Axial):
        from .plates_axial import build

        return build(root, body)
