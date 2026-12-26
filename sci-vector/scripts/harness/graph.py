"""Versioned, inert interchange for curved paths and live text.

The mutable drawing API stays internal. These records freeze a scene at a file
or API boundary and reject unsupported data before any exporter opens a file.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Final, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    SerializeAsAny,
    StringConstraints,
    Tag,
    model_validator,
)

from .scene import Box, Layer, Mark, Scene

MAX_BYTES: Final = 192 * 1024 * 1024
ID_PATTERN: Final = r"^[a-zA-Z][a-zA-Z0-9_-]{0,159}$"
Identifier = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
Content = Annotated[
    str,
    StringConstraints(
        max_length=65536, pattern=r"^[^\x00-\x08\x0b\x0c\x0e-\x1f\uFFFE\uFFFF]*$"
    ),
]
Color = Annotated[str, StringConstraints(pattern=r"^[a-fA-F0-9]{6}$")]
Coordinate = Annotated[float, Field(ge=-1e6, le=1e6, allow_inf_nan=False)]
Length = Annotated[float, Field(ge=0, le=2e6, allow_inf_nan=False)]
Point = tuple[Coordinate, Coordinate]


def _opcode(value):
    # Select one schema before validating coordinates. Both the Python tuple
    # and its JSON array representation still pass through the same checks.
    if isinstance(value, (tuple, list)) and value and isinstance(value[0], str):
        return "L" if value[0] == "M" else value[0]
    return None


Command = Annotated[
    Annotated[tuple[Literal["M", "L"], Point], Tag("L")]
    | Annotated[tuple[Literal["C"], Point, Point, Point], Tag("C")]
    | Annotated[tuple[Literal["Z"]], Tag("Z")],
    Discriminator(_opcode),
]


class Record(BaseModel):
    """All interchange records are immutable, including paths and mark lists."""

    model_config = ConfigDict(
        extra="forbid", frozen=True, from_attributes=True, allow_inf_nan=False
    )


class Frame(Record):
    x: Coordinate
    y: Coordinate
    w: Length
    h: Length

    def box(self) -> Box:
        return Box(self.x, self.y, self.w, self.h)


class Paint(Record):
    name: Content
    box: Frame
    fill: Color | None
    stroke: Color | None = None
    width: Length = 1
    opacity: float = Field(default=1, ge=0, le=1)
    # Validate the command union on input. Frozen tuples of scalars need no
    # repeated union dispatch when saving an unchanged path in a new revision.
    ops: SerializeAsAny[tuple[Command, ...]] = ()
    text: Content = ""
    size: Length = 0
    family: Literal["cjk", "serif", "sans"] = "sans"
    bold: bool = False
    owner: Content = ""

    @model_validator(mode="after")
    def validate_mark(self) -> Self:
        if self.text:
            if self.ops or not self.fill or not 0 < self.size <= 10000:
                raise ValueError(
                    f"{self.name}: text needs a fill, font size and no path."
                )
        elif not self.ops or self.ops[0][0] != "M" or not (self.fill or self.stroke):
            raise ValueError(f"{self.name}: supply a visible path starting with M.")
        return self

    def mark(self) -> Mark:
        return Mark(
            self.name,
            self.box.box(),
            self.fill,
            self.stroke,
            self.width,
            self.opacity,
            list(self.ops),
            self.text,
            self.size,
            self.family,
            self.bold,
            self.owner,
        )


class ObjectLayer(Record):
    id: Identifier
    role: Content
    label: Content
    frame: Frame
    owner: Content = ""
    source: Content = ""
    target: Content = ""
    marks: tuple[Paint, ...]
    plane: int = 0

    def layer(self) -> Layer:
        return Layer(
            self.id,
            self.role,
            self.label,
            self.frame.box(),
            self.owner,
            self.source,
            self.target,
            [m.mark() for m in self.marks],
            self.plane,
        )


class Graph(Record):
    """Units are those of the SVG viewBox. Array order is back to front."""

    format: Literal["sci-vector.graph/1"] = "sci-vector.graph/1"
    w: int = Field(ge=1, le=32768)
    h: int = Field(ge=1, le=32768)
    title: Content
    poster: bool = False
    layers: tuple[ObjectLayer, ...] = Field(max_length=20000)

    @model_validator(mode="after")
    def check_identity(self) -> Self:
        if len({layer.id for layer in self.layers}) != len(self.layers):
            raise ValueError("Every layer needs its own stable identifier.")
        if sum(len(layer.marks) for layer in self.layers) > 150000:
            raise ValueError(
                "Split the panel before exporting over 150,000 vector marks."
            )
        if self.w * self.h > 60_000_000:
            raise ValueError("Use a canvas under 60 megapixels.")
        return self

    def scene(self) -> Scene:
        return Scene(
            self.w,
            self.h,
            self.title,
            self.poster,
            [layer.layer() for layer in self.layers],
        )


def load_graph(path: Path) -> Graph:
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"Scene is too large: {path.name}.")
    return Graph.model_validate_json(path.read_bytes())


def save_graph(graph: Graph, path: Path) -> None:
    data = graph.model_dump_json(exclude_defaults=False).encode("utf-8")
    if len(data) > MAX_BYTES:
        raise ValueError(f"Split this figure before writing {path.name}.")
    with path.open("xb") as file:
        file.write(data)


def save_scene(scene: Scene, path: Path) -> None:
    """Freeze a scene once. A previously delivered file is never overwritten."""
    save_graph(Graph.model_validate(scene), path)
