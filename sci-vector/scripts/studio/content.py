"""A small catalogue of typed JSON presets. No executable entrypoints or file paths."""

from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal, Self

from fastapi import APIRouter
from harness.graph import Color, Identifier, Record
from harness.pack import transaction
from publication import Profile
from pydantic import Field, model_validator

from .library import inside
from .state import EditError

Label = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[^\x00-\x1f]+$")]


class Topic(Record):
    subject: Literal["muscle", "nephron", "retina"]
    language: Literal["en", "zh", "blank"]


class Material(Record):
    finish: Literal[
        "gouache",
        "porcelain",
        "nacre",
        "paper",
        "etching",
        "cyanotype",
        "stipple",
        "gilt",
        "halo",
        "lacquer",
        "woodcut",
        "contour",
    ]
    palette: Literal["original", "marine", "ember", "fern", "dusk", "mono"]


class Assembly(Record):
    kind: Literal["bearing", "optics"]
    names: tuple[Label, ...] | None = None
    accent: Color | None = None

    @model_validator(mode="after")
    def counts(self) -> Self:
        count = 4 if self.kind == "bearing" else 5
        if self.names is not None and (
            len(self.names) != count or len(set(self.names)) != count
        ):
            raise ValueError(f"Give each of the {count} parts a distinct name.")
        return self


class Print(Record):
    width_mm: float
    dpi: int = Field(default=300, strict=True)
    min_font_pt: float = 7
    min_line_pt: float = 0.25
    color_mode: Literal["RGB", "CMYK"] = "RGB"

    @model_validator(mode="after")
    def profile(self) -> Self:
        Profile.model_validate(self.model_dump())
        return self


class Pack(Record):
    format: Literal["sci-vector.content/1"]
    compatibility: Literal["1.4"]
    id: Identifier
    revision: int = Field(ge=1, le=999999, strict=True)
    name: Label
    source: str = Field(min_length=1, max_length=400)
    kind: Literal["topic", "material", "assembly", "profile"]
    data: Topic | Material | Assembly | Print

    @model_validator(mode="after")
    def check(self) -> Self:
        model = dict(topic=Topic, material=Material, assembly=Assembly, profile=Print)
        if not isinstance(self.data, model[self.kind]) or not self.source.strip():
            raise ValueError(
                "Match the preset type, include a source and use only declared fields."
            )
        return self


class Entry(Record):
    enabled: bool = True
    versions: tuple[Pack, ...] = Field(min_length=1, max_length=30)


class Registry(Record):
    entries: dict[Identifier, Entry] = Field(default_factory=dict, max_length=100)


class Expected(Record):
    expected: int = Field(ge=1)


def register(router: APIRouter, root: Path) -> None:
    def catalogue():
        file = inside(root, "content-packs.json")
        return (
            Registry.model_validate_json(file.read_bytes())
            if file.is_file()
            else Registry()
        )

    def save(entries):
        data = Registry(entries=entries)
        with TemporaryDirectory(dir=root) as tmp:
            stage = Path(tmp) / "content.json"
            stage.write_text(data.model_dump_json(), encoding="utf8")
            stage.replace(inside(root, "content-packs.json"))

    @router.get("/content")
    def listing():
        return [
            dict(
                **row.versions[-1].model_dump(exclude_none=True),
                enabled=row.enabled,
                rollback=len(row.versions) > 1,
            )
            for row in catalogue().entries.values()
        ]

    @router.post("/content/install")
    def install(body: Pack):
        with transaction(root):
            items = catalogue().entries
            before = items.get(body.id)
            versions = before.versions if before else ()
            if versions and (
                versions[-1].revision >= body.revision or versions[-1].kind != body.kind
            ):
                raise EditError("Use a higher revision of the same preset type.")
            save(items | {body.id: Entry(versions=(*versions, body))})
        return listing()

    @router.post("/content/{name}/{action}")
    def change(
        name: Identifier,
        action: Literal["enable", "disable", "rollback"],
        body: Expected,
    ):
        with transaction(root):
            items = catalogue().entries
            row = items.get(name)
            if not row or row.versions[-1].revision != body.expected:
                raise EditError("Reload the current preset.")
            if action == "rollback" and len(row.versions) < 2:
                raise EditError("No earlier version is available.")
            entry = (
                Entry(enabled=row.enabled, versions=row.versions[:-1])
                if action == "rollback"
                else Entry(enabled=action == "enable", versions=row.versions)
            )
            save(items | {name: entry})
        return listing()
