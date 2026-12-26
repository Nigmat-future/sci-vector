"""Validated, self-contained spatial recipes. No file paths or executable expressions."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from harness.graph import Color, Identifier, Record
from pydantic import Field, StringConstraints, model_validator

Coord = Annotated[float, Field(ge=-10000, le=10000)]
Positive = Annotated[float, Field(ge=0.0001, le=10000)]
XYZ = tuple[Coord, Coord, Coord]
Label = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=128,
        pattern=r"^[^\x00-\x1f\uFFFE\uFFFF]+$",
    ),
]
Finish = Literal[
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


class Direction(Record):
    azimuth: float = Field(default=22, ge=-360, le=360)
    elevation: float = Field(default=26, ge=-90, le=90)


class Camera(Direction):
    target: XYZ = (0, 0, 0)
    span: Positive = 12


class Light(Direction):
    azimuth: float = Field(default=-38, ge=-360, le=360)
    elevation: float = Field(default=54, ge=5, le=90)
    ambient: float = Field(default=0.28, ge=0, le=1)
    shadows: bool = True
    ground: Coord | None = None


class Cut(Direction):
    offset: Coord = 0


class Solid(Record):
    id: Identifier
    label: Label
    parent: Identifier | None = None
    center: XYZ = (0, 0, 0)
    rotation: XYZ = (0, 0, 0)
    scale: Positive = 1
    color: Color = "398C92"
    section: Color | None = None
    opacity: float = Field(default=1, gt=0, le=1)
    finish: Finish | None = None
    cut: bool = True
    visible: bool = True


class Ellipsoid(Solid):
    kind: Literal["ellipsoid"]
    radii: tuple[Positive, Positive, Positive]
    wall: Coord = Field(default=0, ge=0)
    heads: int = Field(default=0, ge=0, le=64)

    @model_validator(mode="after")
    def inside(self) -> Self:
        if self.wall >= min(self.radii):
            raise ValueError("Wall must be thinner than the smallest radius.")
        return self


class Extrusion(Solid):
    kind: Literal["extrusion"]
    profile: tuple[tuple[Coord, Coord], ...] = Field(min_length=3, max_length=128)
    thickness: Positive


class Tube(Solid):
    kind: Literal["tube"]
    points: tuple[XYZ, ...] = Field(min_length=2, max_length=64)
    radius: Positive

    @model_validator(mode="after")
    def bends(self) -> Self:
        if any(a == b for a, b in zip(self.points, self.points[1:])):
            raise ValueError("Adjacent tube points must be distinct.")
        return self


class Mesh(Solid):
    kind: Literal["mesh"]
    vertices: tuple[XYZ, ...] = Field(min_length=4, max_length=4096)
    faces: tuple[tuple[int, int, int], ...] = Field(min_length=4, max_length=8192)
    smooth: bool = True

    @model_validator(mode="after")
    def closed(self) -> Self:
        edges = set()
        for face in self.faces:
            if min(face) < 0 or max(face) >= len(self.vertices) or len(set(face)) != 3:
                raise ValueError("Bad triangle indices.")
            for edge in zip(face, (*face[1:], face[0])):
                if edge in edges:
                    raise ValueError("Repeated directed edge. Check mesh winding.")
                edges.add(edge)
        if any((b, a) not in edges for a, b in edges):
            raise ValueError("Sections need a closed mesh.")
        return self


Object = Annotated[Ellipsoid | Extrusion | Tube | Mesh, Field(discriminator="kind")]


class Recipe(Record):
    format: Literal["sci-vector.spatial/1"] = "sci-vector.spatial/1"
    title: Label
    w: int = Field(default=1440, ge=240, le=4096)
    h: int = Field(default=1080, ge=240, le=4096)
    paper: Color | None = "FCF8EF"
    camera: Camera = Camera()
    light: Light = Light()
    cuts: tuple[Cut, ...] = Field(default=(), max_length=3)
    finish: Finish = "gouache"
    items: tuple[Object, ...] = Field(min_length=1, max_length=128)

    @model_validator(mode="after")
    def budget(self) -> Self:
        ids = {item.id for item in self.items}
        if ids & {"paper", "shadow"} or len(ids) != len(self.items):
            raise ValueError(
                "Use distinct IDs. The names paper and shadow are reserved."
            )
        if not any(item.visible for item in self.items):
            raise ValueError("Show at least one object.")
        parents = {}
        rims = 0
        for obj in self.items:
            if obj.parent and obj.parent not in parents:
                raise ValueError(f"{obj.id}: parent must be an earlier solid.")
            parents[obj.id] = obj.scale * parents.get(obj.parent, 1)
            if not 0.0001 <= parents[obj.id] <= 10000:
                raise ValueError(f"{obj.id}: combined scale out of range.")
            if isinstance(obj, Ellipsoid) and obj.cut:
                rims += obj.heads * len(self.cuts) * (2 if obj.wall else 1)
        if rims > 420:
            raise ValueError("Use fewer heads or section planes.")
        count = sum(
            len(o.faces)
            if isinstance(o, Mesh)
            else 40 * len(o.points)
            if isinstance(o, Tube)
            else 4 * len(o.profile)
            if isinstance(o, Extrusion)
            else 0
            for o in self.items
        )
        if count > 24000:
            raise ValueError("Simplify the surface or split this scene.")
        return self
