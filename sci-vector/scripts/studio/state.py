"""A sheet is an immutable snapshot. Durable graph data is kept separate from UI state."""

from __future__ import annotations

from typing import Literal, Self

from harness.graph import Color, Content, Graph, Identifier, ObjectLayer, Record
from harness.scene import Scene
from pydantic import Field, model_validator


class EditError(ValueError):
    """A refused operation. No partial result should be retained."""


class Native(Record):
    """Only the named slide part is ever replaced in a native revision."""

    part: str = Field(pattern=r"^ppt/slides/slide[0-9]+\.xml$")
    slide: int = Field(ge=1, le=10000)
    page_emu: tuple[int, int]
    shape_ids: dict[Identifier, int]
    connectors: frozenset[Identifier] = frozenset()


class Options(Record):
    reference: str = Field(default="", pattern=r"^(?:[0-9a-f]{16})?$")
    locked: frozenset[Identifier] = frozenset()
    hidden: frozenset[Identifier] = frozenset()
    native: Native | None = None
    warnings: tuple[Content, ...] = ()
    review: frozenset[Identifier] = frozenset()
    revised: frozenset[Identifier] = frozenset()


class Sheet(Options):
    graph: Graph

    @property
    def connectors(self) -> frozenset[str]:
        return self.native.connectors if self.native else frozenset()

    @model_validator(mode="after")
    def targets_exist(self) -> Self:
        missing = (self.hidden | self.locked) - self.objects.keys()
        if missing:
            raise EditError(
                f"Unknown hidden or locked object: {', '.join(sorted(missing))}"
            )
        return self

    @property
    def objects(self) -> dict[str, ObjectLayer]:
        return {o.id: o for o in self.graph.layers}

    @property
    def invisible(self) -> frozenset[str]:
        """Hiding a node also hides its edges, without changing explicit edge visibility."""
        return self.hidden.union(
            o.id
            for o in self.graph.layers
            if o.source in self.hidden or o.target in self.hidden
        )

    def visible(self) -> Scene:
        g, hidden = self.graph, self.invisible
        return Scene(
            g.w,
            g.h,
            g.title,
            g.poster,
            [o.layer() for o in g.layers if o.id not in hidden],
        )


Operation = Literal[
    "move",
    "scale",
    "rotate",
    "recolor",
    "hide",
    "show",
    "lock",
    "unlock",
    "delete",
    "rename",
    "text",
    "duplicate",
    "front",
    "back",
    "opacity",
    "connect",
    "group",
]
Link = Literal["arrow", "inhibition", "line"]


class Step(Record):
    """A resolved edit, independent of the language used to request it."""

    op: Operation
    ids: tuple[Identifier, ...] = Field(min_length=1, max_length=20000)
    dx: float = Field(default=0, ge=-32768, le=32768)
    dy: float = Field(default=0, ge=-32768, le=32768)
    factor: float = Field(default=1, ge=0.02, le=25)
    degrees: float = Field(default=0, ge=-3600, le=3600)
    color: Color | None = None
    text: Content = Field(default="", max_length=1024)
    alpha: float = Field(default=1, ge=0, le=1)
    mark: int | None = Field(default=None, ge=0)
    link: Link = "arrow"

    @model_validator(mode="after")
    def fields(self) -> Self:
        if len(self.ids) != len(set(self.ids)):
            raise EditError("Duplicate target in one step.")
        if self.op == "recolor" and not self.color:
            raise EditError("Choose a six-digit HTML color.")
        if self.op in {"text", "rename"} and not self.text.strip():
            raise EditError("Provide the replacement text.")
        if self.op == "group" and (len(self.ids) < 2 or not self.text.strip()):
            raise EditError("Group two or more objects under one name.")
        if self.op == "connect" and len(self.ids) != 2:
            raise EditError("Connect one object to one other object.")
        allowed = {
            "move": {"dx", "dy"},
            "duplicate": {"dx", "dy"},
            "scale": {"factor"},
            "rotate": {"degrees"},
            "opacity": {"alpha"},
            "recolor": {"color"},
            "rename": {"text"},
            "text": {"text", "mark"},
            "connect": {"link", "text"},
            "group": {"text"},
        }
        for key, field in type(self).model_fields.items():
            if (
                key not in {"op", "ids"} | allowed.get(self.op, set())
                and getattr(self, key) != field.default
            ):
                raise EditError(f"{key} is not an option for {self.op}.")
        return self
