"""One private camera draft per starting scene. Never rewrite a figure revision."""

from __future__ import annotations

from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal, get_args
from uuid import uuid4

from fastapi import APIRouter, Body
from harness.graph import Color, Record
from harness.pack import transaction
from pydantic import Field
from spatial.examples import EXAMPLES
from spatial.model import Recipe

from .history import index
from .library import Key, inside, project
from .state import EditError

Base = Literal["original", "new", *EXAMPLES]


class Draft(Record):
    revision: int = Field(ge=1)
    token: str = Field(default="", pattern="^([0-9a-f]{32})?$")
    recipe: Recipe


class Palette(Record):
    colors: tuple[Color, ...] = Field(max_length=12)


def _replace(path: Path, data: str):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        staging = Path(stream.name)
        stream.write(data.encode("utf8"))
    try:
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)


def register(router: APIRouter, root: Path):
    @router.get("/projects/{key}/recovery")
    def drafts(key: Key):
        folder = project(root, key)
        available = {}
        for base in get_args(Base):
            path = inside(folder, f"camera-{base}.json")
            if path.is_file():
                draft = Draft.model_validate_json(path.read_bytes())
                available[base] = {
                    "token": draft.token,
                    "revision": draft.revision,
                    "title": draft.recipe.title,
                    "saved": path.stat().st_mtime,
                }
        return available

    @router.get("/projects/{key}/recovery/{base}")
    def recover(key: Key, base: Base) -> Draft:
        path = inside(project(root, key), f"camera-{base}.json")
        return Draft.model_validate_json(path.read_bytes())

    @router.post("/projects/{key}/recovery/{base}")
    def keep(
        key: Key,
        base: Base,
        content: bytes = Body(media_type="application/octet-stream"),
    ):
        if len(content) > 1_050_000:
            raise EditError("Keep the scene recipe under 1 MiB.")
        draft = Draft.model_validate_json(content)
        folder = project(root, key)
        path = inside(folder, f"camera-{base}.json")
        with transaction(folder):
            if index(folder).head != draft.revision:
                raise EditError(
                    "Project changed. Save the recipe and reopen the figure."
                )
            token = (
                Draft.model_validate_json(path.read_bytes()).token
                if path.is_file()
                else ""
            )
            if token != draft.token:
                raise EditError(
                    "Another window saved a newer draft. Save your recipe separately."
                )
            if len(draft.recipe.model_dump_json().encode("utf8")) > 1_048_576:
                raise EditError("Keep the scene recipe under 1 MiB.")
            saved = draft.model_copy(update={"token": uuid4().hex})
            _replace(path, saved.model_dump_json())
        return {"token": saved.token}

    @router.get("/palette")
    def palette() -> Palette:
        path = inside(root, "palette.json")
        return (
            Palette.model_validate_json(path.read_bytes())
            if path.is_file()
            else Palette(colors=())
        )

    @router.post("/palette")
    def save_palette(body: Palette) -> Palette:
        _replace(inside(root, "palette.json"), body.model_dump_json())
        return body
