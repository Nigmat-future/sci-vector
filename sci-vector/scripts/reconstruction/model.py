"""Public edit schema and in-memory ownership data. All public positions use input pixels."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import ceil, floor
from typing import TYPE_CHECKING, Annotated, Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

if TYPE_CHECKING:
    from harness.scene import Mark, Scene

MAX_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 18_000_000
MAX_SIDE = 8192
MAX_OBJECTS = 600
MAX_LABELS = 160
MAX_MARKS = 3500
MAX_OPS = 360_000
MAX_SHAPE_OPS = 48_000
MAX_EDITS = 512

Number = Annotated[float, Field(ge=0, le=MAX_SIDE, allow_inf_nan=False, strict=True)]
Point = tuple[Number, Number]
Rect = tuple[Number, Number, Number, Number]
LayerID = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,79}$")]
Color = Annotated[str, Field(pattern=r"^#[0-9a-fA-F]{6}$")]


def clean_line(value: str) -> str:
    if (
        not value.strip()
        or not value.isprintable()
        or "\ufffe" in value
        or "\uffff" in value
    ):
        raise ValueError("Expected one non-empty, printable line.")
    return value.strip()


class Correction(BaseModel):
    """A replayable operation on a reconstruction, in EXIF-oriented source pixels."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    op: Literal[
        "split",
        "merge",
        "rename",
        "color",
        "text",
        "attach",
        "detach",
        "gather",
        "retrace",
    ]
    ids: list[LayerID] = Field(default_factory=list, max_length=MAX_OBJECTS)
    points: list[Point] = Field(default_factory=list, max_length=32)
    outline: list[Point] = Field(default_factory=list, max_length=96)
    box: Rect | None = None
    name: str | None = Field(default=None, max_length=100)
    text: str | None = Field(default=None, max_length=180)
    color: Color | None = None
    tolerance: int = Field(default=24, ge=0, le=100, strict=True)

    @field_validator("name", "text")
    @classmethod
    def printable(cls, value):
        return clean_line(value) if value is not None else None

    @model_validator(mode="after")
    def validate_operation(self):
        if len(set(self.ids)) != len(self.ids):
            raise ValueError("Duplicate layer IDs.")
        if self.box and (self.box[0] >= self.box[2] or self.box[1] >= self.box[3]):
            raise ValueError("Use [left, top, right, bottom] with positive area.")
        if self.op == "split":
            if len(self.ids) > 1 or bool(self.points) == bool(self.box):
                raise ValueError("Split one object with points or a box.")
        elif self.op == "retrace" and (len(self.ids) != 1 or self.name is not None):
            raise ValueError("Retrace requires exactly one simplified layer ID.")
        elif self.op == "merge" and len(self.ids) < 2:
            raise ValueError("Merge requires at least two IDs.")
        elif self.op == "gather" and (
            self.ids or not self.name or len(set(self.outline)) < 3
        ):
            raise ValueError(
                "Gather requires a name and a polygon with at least three vertices."
            )
        elif self.op == "rename" and (not self.name or not self.ids):
            raise ValueError("Rename requires IDs and a name.")
        elif self.op == "color" and not self.color:
            raise ValueError("Color extraction requires #RRGGBB.")
        elif self.op == "attach" and len(self.ids) != 2:
            raise ValueError(
                "Attach requires a label ID followed by a graphical layer ID."
            )
        elif self.op == "detach" and len(self.ids) != 1:
            raise ValueError("Detach requires one label ID.")
        elif self.op == "text" and (
            not self.text or len(self.ids) > 1 or bool(self.box) == bool(self.ids)
        ):
            raise ValueError("Supply new text and one label ID or a missed text box.")
        if (
            (self.points and self.op != "split")
            or (self.outline and self.op != "gather")
            or (self.box and self.op not in ("split", "color", "text"))
            or (self.text and self.op != "text")
            or (self.name and self.op in ("text", "attach", "detach"))
            or (self.color and self.op != "color")
            or (self.tolerance != 24 and self.op not in ("color", "split"))
        ):
            raise ValueError(f"Unexpected arguments for {self.op}.")
        return self


@dataclass
class Stroke:
    """A measured line from a label to artwork, in working pixels."""

    paths: list[list[tuple[float, float]]]
    width: float
    color: str
    rings: list[tuple[float, float, float]] = field(default_factory=list)
    casing: float = 0  # blank margin printed on each side of the line
    label: tuple[int, int, int, int] = (0, 0, 0, 0)
    tips: list[tuple[float, float]] = field(default_factory=list)
    dots: list[tuple[float, float, float]] = field(default_factory=list)


@dataclass
class Part:
    method: str
    name: str = ""
    art: tuple[Mark, ...] = ()
    color: str = ""
    box: tuple[int, int, int, int] = (0, 0, 0, 0)
    basis: str = "manual"  # where a name came from, once there is one
    stroke: Stroke | None = None
    lifted: bool = False  # drawn from the source above healed paint
    extent: int = 0  # filled area of a gathered object, so inner ones draw later
    note: str = ""
    refine: bool = False  # allow bounded tiles for an explicitly requested retrace


def part_id(key: int) -> str:
    return f"obj_{key:03d}"


@dataclass
class State:
    """The small working raster stays local. Zero is paper or transparency."""

    size: tuple[int, int]
    source: str
    sha256: str
    partition_sha256: str
    original: np.ndarray
    raw: np.ndarray  # source paint without lettering
    rgb: np.ndarray  # raw, with estimated paint beneath lifted strokes
    index: np.ndarray  # the layer a click selects
    atoms: np.ndarray  # fine paint regions. Grouping changes only the index.
    under: np.ndarray  # the layer beneath a lifted stroke, zero elsewhere
    paper: str | None
    parts: dict[int, Part]
    labels: list[dict[str, Any]]
    rejected: list[dict[str, Any]]
    warnings: list[str]
    ocr: str
    detail: bool
    next_key: int
    dropped: int = 0
    history: list[dict[str, Any]] = field(default_factory=list)

    @property
    def scale(self):
        return self.size[0] / self.index.shape[1], self.size[1] / self.index.shape[0]

    def input_box(self, box):
        sx, sy = self.scale
        return [round(float(v) * k) for v, k in zip(box, (sx, sy, sx, sy))]

    def work_point(self, point):
        x, y = point
        if not (0 <= x < self.size[0] and 0 <= y < self.size[1]):
            raise ValueError("Point outside the source image.")
        sx, sy = self.scale
        h, w = self.index.shape
        return min(w - 1, floor(x / sx)), min(h - 1, floor(y / sy))

    def work_box(self, box):
        x, y, r, b = box
        if not (0 <= x < r <= self.size[0] and 0 <= y < b <= self.size[1]):
            raise ValueError("Box outside the source image or empty.")
        sx, sy = self.scale
        h, w = self.index.shape
        return floor(x / sx), floor(y / sy), min(w, ceil(r / sx)), min(h, ceil(b / sy))

    @property
    def paint(self):
        """The layer whose paint lies at each pixel, looking beneath lifted strokes."""
        return np.where(self.under > 0, self.under, self.index)

    def relabel(self, key, zones, mapping):
        """Send each numbered zone of one layer to its new owner in both planes."""
        for plane in (self.index, self.under):
            own = plane == key
            plane[own] = mapping[zones[own]]

    def settle(self):
        """A stroke that joins the layer beneath it uncovers the source paint again."""
        same = (self.under > 0) & (self.under == self.index)
        self.rgb[same] = self.raw[same]
        self.under[same] = 0

    def prune(self):
        size = max(self.parts, default=0) + 1
        used = np.bincount(self.index.ravel(), minlength=size)
        used += np.bincount(self.under.ravel(), minlength=size)
        for key in [k for k in self.parts if not used[k]]:
            del self.parts[key]

    def add(self, part: Part) -> int:
        if len(self.parts) >= MAX_OBJECTS:
            raise ValueError("Too many objects. Select a smaller panel or merge parts.")
        key = self.next_key
        self.next_key += 1
        self.parts[key] = part
        return key


@dataclass
class Reconstruction:
    scene: Scene
    report: dict[str, Any]
    _state: State = field(repr=False)

    @property
    def index(self) -> np.ndarray:
        """A copy of the working-resolution ownership map, keyed by index_value."""
        return self._state.index.copy()
