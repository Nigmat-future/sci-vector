"""Appearance can be changed and versioned without modifying the figure contract."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .glyphs import GLYPHS, auto_glyph, palette
from .scene import Box, _box_for, read_path
from .spec import FigureSpec, Strict, Stroke

STYLES = ("folio", "current", "focus", "orbit", "ledger", "ink")
COLORWAYS = ("estuary", "marine", "nocturne", "umber", "herbarium", "graphite")
Pair = tuple[float, float]


class Override(Strict):
    # Coordinates and sizes are fractions of the whole canvas.
    at: Pair | None = None
    size: Pair | None = None
    scale: float = Field(default=1, ge=0.2, le=2)
    angle: float = Field(default=0, ge=-360, le=360)
    alpha: float = Field(default=1, ge=0.03, le=1)
    plane: int = Field(default=0, ge=-100, le=100)
    colors: dict[str, str] = Field(default_factory=dict)
    glyph: str | None = None
    paths: list[Stroke] | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def valid(self):
        if self.at and not all(0 <= i <= 1 for i in self.at):
            raise ValueError("at must be in [0,1].")
        if self.size and not all(0.025 <= i <= 1 for i in self.size):
            raise ValueError("size must be in [0.025,1].")
        if self.glyph and self.glyph not in (*GLYPHS, "auto"):
            raise ValueError(f"Unknown glyph {self.glyph}.")
        if self.paths and self.glyph not in ("custom", "auto", None):
            raise ValueError("Supply a glyph name or custom paths.")
        if "paper" in self.colors:
            raise ValueError("paper is a canvas-wide setting.")
        return self


class Route(Strict):
    via: list[Pair] = Field(default_factory=list, max_length=24)
    label_at: Pair | None = None
    color: str | None = None
    width: float = Field(default=1, ge=0.25, le=4)

    @model_validator(mode="after")
    def valid(self):
        if any(
            i < 0 or i > 1
            for p in (self.via + ([self.label_at] if self.label_at else []))
            for i in p
        ):
            raise ValueError("Edge coordinates must be in [0,1].")
        return self


class Design(Strict):
    style: Literal["folio", "current", "focus", "orbit", "ledger", "ink"] = "folio"
    theme: str = "estuary"
    atmosphere: Literal["plain", "fluid"] = "plain"
    colors: dict[str, str] = Field(default_factory=dict)
    nodes: dict[str, Override] = Field(default_factory=dict)
    edges: dict[str, Route] = Field(default_factory=dict)
    title_face: Literal["serif", "sans"] | None = None
    density: float = Field(default=1, ge=0.65, le=1.25)
    row_breaks: list[str] = Field(default_factory=list)
    # Free placement applies to diagrams. Poster rows follow the paper's reading order.
    group_members: dict[str, list[str]] = Field(default_factory=dict)

    def check(self, spec: FigureSpec):
        palette(self.theme, self.colors)
        ids = {c.id for c in spec.components}
        groups = {g.id for g in spec.groups}
        edges = {f"edge-{i + 1}" for i in range(len(spec.relations))}
        bad = (
            (set(self.nodes) - ids)
            | (set(self.edges) - edges)
            | (set(self.group_members) - groups)
            | (set(self.row_breaks) - ids)
        )
        if bad:
            raise ValueError(f"Unknown selection ids: {sorted(bad)}.")
        if (
            len(set(self.row_breaks)) != len(self.row_breaks)
            or spec.components[0].id in self.row_breaks
        ):
            raise ValueError(
                "Use one distinct id per row break, starting with the second node or later."
            )
        for c in spec.components:
            v = self.nodes.get(c.id, Override())
            if spec.mode == "plate" and (v.at is None or v.size is None):
                raise ValueError(
                    f"{c.id}: plates require an explicit design with at and size for every subject."
                )
            if spec.mode != "plate" and v.plane:
                raise ValueError(
                    "Explicit depth planes are available in plate mode only."
                )
            palette(self.theme, v.colors)
            key = self.subject(c)
            if c.plot and (v.glyph or v.paths or v.angle or v.alpha != 1):
                raise ValueError(
                    f"{c.id}: a design patch cannot replace or rotate plotted observations."
                )
            if not c.print_label and auto_glyph(key) == "none":
                raise ValueError(f"{c.id}: empty illustration.")
            if auto_glyph(key) not in GLYPHS:
                raise ValueError(f"{c.id}: invalid glyph {key.glyph!r}.")
            if key.glyph == "custom" and not key.paths:
                raise ValueError(f"{c.id}: missing custom paths.")
            for stroke in key.paths:
                if _box_for(read_path(stroke.d)).outside(Box(0, 0, 200, 200), 0.01):
                    raise ValueError(
                        f"{c.id}: keep all control points within the local 200 x 200 view."
                    )
        self.members(spec)

    def subject(self, c):
        v = self.nodes.get(c.id, Override())
        if v.paths:
            return c.model_copy(update={"glyph": "custom", "paths": v.paths})
        if v.glyph:
            return c.model_copy(
                update={
                    "glyph": v.glyph,
                    "paths": c.paths if v.glyph == "custom" else [],
                }
            )
        return c

    def members(self, spec):
        members = {g.id: [] for g in spec.groups}
        owner = {}
        for c in spec.components:
            if c.group:
                owner[c.id] = c.group
                members[c.group].append(c.id)
        ids = {c.id for c in spec.components}
        for key, child_ids in self.group_members.items():
            for name in child_ids:
                if name not in ids or owner.get(name, key) != key:
                    raise ValueError(f"{key}: bad or conflicting member {name}.")
                if name not in members[key]:
                    members[key].append(name)
                owner[name] = key
        for name, children in members.items():
            if not children:
                raise ValueError(
                    f"Place members of {name} with component.group or design.group_members."
                )
        return members, owner


def merge(base, diff):
    """RFC 7396 merge patch. Null clears an override and restores its default."""
    if not isinstance(diff, dict):
        return diff
    out = dict(base) if isinstance(base, dict) else {}
    for key, value in diff.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = merge(out.get(key), value)
    return out


def variant(n: int, overrides: dict | None = None) -> Design:
    if not 0 <= n < len(STYLES):
        raise ValueError("Choose between one and six designs.")
    return Design.model_validate(
        merge(dict(style=STYLES[n], theme=COLORWAYS[n]), overrides or {})
    )
