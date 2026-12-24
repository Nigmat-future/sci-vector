"""Frozen figure contract for native Codex drawing.

Copyright 2026 Figo Contributors
SPDX-License-Identifier: Apache-2.0
Adapted from jzx05/PaperHarness figo/figure/spec.py, revision 0c33b79bea906a1efc2831415a84cf56a58c0167.
Modified by Sci Vector contributors in 2026 for Python 3.11, source-bound text,
optional image prompts, poster content and native glyphs. No TeX or pi runtime.
See ../../references/upstream/ for the upstream license and notice.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .motifs import Style as MotifStyle

#: Accepted aspect ratios (width / height): from 1:3 to 3:1.
MIN_ASPECT, MAX_ASPECT = 1 / 3, 3.0


class Strict(BaseModel):
    # Unknown keys are errors, so a misspelled field cannot vanish silently.
    model_config = ConfigDict(
        extra="forbid", str_strip_whitespace=True, allow_inf_nan=False
    )


class Stroke(Strict):
    """A cubic SVG path in a 200 by 200 local drawing. Coordinates stay in this frame."""

    d: str = Field(min_length=1, max_length=24000)
    fill: str = "none"
    line: str = "ink"
    width: float = Field(default=2, gt=0, le=80)
    opacity: float = Field(default=1, gt=0, le=1)


class Observation(Strict):
    """A single numeric value with its source wording and optional interval."""

    label: str = Field(min_length=1, max_length=80)
    value: str = Field(pattern=r"^[+-]?(?:\d{1,12})(?:\.\d{1,10})?$")
    low: str | None = Field(default=None, pattern=r"^[+-]?\d{1,12}(?:\.\d{1,10})?$")
    high: str | None = Field(default=None, pattern=r"^[+-]?\d{1,12}(?:\.\d{1,10})?$")
    ref: str = Field(min_length=1)
    quote: str = Field(min_length=1, max_length=800)

    @model_validator(mode="after")
    def interval(self):
        if (self.low is None) != (self.high is None):
            raise ValueError("Supply both interval endpoints.")
        if self.low is not None and not float(self.low) <= float(self.value) <= float(
            self.high
        ):
            raise ValueError("Interval must enclose the estimate.")
        if re.search(r"[\x00-\x1f]", self.label):
            raise ValueError("Use a single line for each observation.")
        return self


class Plot(Strict):
    """Source-bound dot plot. Axis limits and guide are scale choices."""

    domain: tuple[float, float]
    guide: float | None = None
    points: list[Observation] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def limits(self):
        a, b = self.domain
        if not a < b:
            raise ValueError("Domain must increase.")
        if self.guide is not None and not a < self.guide < b:
            raise ValueError("The reference line must be inside the axis.")
        if len({r.label for r in self.points}) != len(self.points):
            raise ValueError("Use unique observation names.")
        for r in self.points:
            if any(
                not a <= float(v) <= b
                for v in (r.value, r.low, r.high)
                if v is not None
            ):
                raise ValueError(f"Plot domain clips {r.label}.")
        return self

    def ticks(self):
        return [
            f"{x:g}"
            for x in (self.domain[0], self.guide, self.domain[1])
            if x is not None
        ]

    def labels(self):
        return [t for r in self.points for t in (r.label, r.value)] + self.ticks()


class Component(Strict):
    """One box of the figure: a module, an input, an output, or an operation."""

    id: str = Field(
        pattern=r"^node-[a-z0-9][a-z0-9-]*$",
        description="SVG id of the node, e.g. 'node-encoder'.",
    )
    label: str = Field(
        min_length=1, description="Canonical label; the node's ph-label."
    )
    kind: Literal["input", "output", "module", "operation", "data", "loss", "other"] = (
        "module"
    )
    ref: str = Field(
        min_length=1,
        description="Where it comes from: a section id, 'sketch', or the idea's words.",
    )
    note: str = Field(
        "", description="Visual hints: icon, shape, emphasis, math symbols."
    )

    detail: str = ""
    glyph: str = "auto"
    glyph_style: MotifStyle = "atlas"
    glyph_color: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{6}$")
    glyph_detail: int = Field(default=2, strict=True, ge=1, le=3)
    glyph_seed: int = Field(default=0, strict=True)
    glyph_angle: float = Field(default=0, ge=-180, le=180)
    glyph_count: int = Field(default=1, strict=True, ge=1, le=12)
    paths: list[Stroke] = Field(default_factory=list, max_length=500)
    group: str | None = None
    emphasis: bool = False
    verbatim: list[str] = Field(default_factory=list)
    print_label: bool = True
    plot: Plot | None = None


class Relation(Strict):
    """One arrow between two components or groups."""

    source: str = Field(description="Id of the component or group the arrow leaves.")
    target: str = Field(description="Id of the component or group the arrow enters.")
    label: str = ""
    kind: Literal["flow", "feedback", "optional"] = "flow"
    ref: str = Field(min_length=1)
    quote: str = Field(
        "",
        max_length=600,
        description="The exact words of the source that state this relation.",
    )


class Group(Strict):
    """A named stage or module; the layout decides its frame and members."""

    id: str = Field(pattern=r"^group-[a-z0-9][a-z0-9-]*$")
    label: str = Field(min_length=1)
    ref: str = Field(min_length=1)


class FigureSpec(Strict):
    """Everything the figure must show, and the prompts its candidates are drawn from."""

    title: str = Field(min_length=1, description="What the figure shows, in one line.")
    reading_direction: Literal[
        "left-to-right", "top-to-bottom", "right-to-left", "bottom-to-top", "radial"
    ]
    aspect_ratio: float = Field(
        ge=MIN_ASPECT, le=MAX_ASPECT, description="Canvas width / height."
    )
    components: list[Component] = Field(min_length=1)
    relations: list[Relation] = Field(default_factory=list)
    groups: list[Group] = Field(default_factory=list)
    sketch: str = Field(
        "", description="Where the sketch came from, empty without one."
    )
    sketch_differences: list[str] = Field(
        default_factory=list,
        description="Where the sketch and the paper disagree; the figure follows the sketch.",
    )
    image_prompts: list[Annotated[str, Field(min_length=40)]] = Field(
        default_factory=list,
        description="Prompts for the image model, one per layout direction; the "
        "candidates drawn from them are what the user picks the blueprint from.",
    )

    mode: Literal["figure", "poster", "plate"] = "figure"
    print_title: bool = True
    kicker: str = ""
    subtitle: str = ""
    footer: str = ""
    title_ref: str = ""

    @model_validator(mode="after")
    def _references_resolve(self) -> FigureSpec:
        ids = [c.id for c in self.components] + [g.id for g in self.groups]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise ValueError(f"ids must be unique: {duplicates}")
        known = set(ids)
        if self.mode != "plate" and (
            not self.print_title or any(not c.print_label for c in self.components)
        ):
            raise ValueError(
                "Only illustrations in plate mode may use metadata-only names."
            )
        if not self.print_title and (self.subtitle or self.kicker or self.footer):
            raise ValueError("A text-free title frame cannot contain visible captions.")
        if self.mode == "plate" and self.groups:
            raise ValueError(
                "Use one component per object in plate mode. Named section rules are for diagrams and posters."
            )
        for relation in self.relations:
            for end in (relation.source, relation.target):
                if end not in known:
                    raise ValueError(
                        f"relation {relation.source} -> {relation.target}: {end!r} is not a spec id"
                    )
        for component in self.components:
            if component.plot and (
                component.glyph != "auto"
                or component.paths
                or not component.print_label
            ):
                raise ValueError(
                    "Use plot with a visible label in place of a glyph or path."
                )
            if not component.print_label and (
                component.detail or component.verbatim or component.glyph == "none"
            ):
                raise ValueError(
                    f"{component.id}: use a visible label for text, quotes or details."
                )
            if component.group and component.group not in {g.id for g in self.groups}:
                raise ValueError(f"{component.id}: unknown group {component.group}")
            for value in component.verbatim:
                if not value or value not in component.label + " " + component.detail:
                    raise ValueError(
                        f"{component.id}: missing verbatim phrase {value!r}"
                    )
            if component.glyph == "custom" and not component.paths:
                raise ValueError(f"{component.id}: supply paths for a custom glyph")
            if component.paths and component.glyph not in ("custom", "auto"):
                raise ValueError(f"{component.id}: pick a named glyph or custom paths")
        for index, relation in enumerate(self.relations, 1):
            if relation.source == relation.target:
                raise ValueError(
                    f"edge-{index}: self loops require a separate feedback node"
                )
        for value in (
            self.texts()
            + [self.kicker, self.subtitle, self.footer]
            + [c.detail for c in self.components]
        ):
            if re.search(r"[\x00-\x08\x0b-\x1f]", value):
                raise ValueError("Control characters are not allowed in figure text")
            if re.search(r"\$[^$]+\$", value):
                raise ValueError(
                    "Use editable Unicode math labels instead of TeX delimiters."
                )
        return self

    def texts(self) -> list[str]:
        """Every text the spec names for the figure: its title, the component and
        group labels, and the relation labels that are set."""
        return [
            self.title,
            *(c.label for c in self.components),
            *(g.label for g in self.groups),
            *(r.label for r in self.relations if r.label),
        ]

    def canvas(self, width: int) -> tuple[int, int]:
        """Canvas size in SVG units for a given width, with the spec's aspect ratio."""
        return width, max(1, round(width / self.aspect_ratio))


def load_spec(path: Path) -> FigureSpec:
    try:
        return FigureSpec.model_validate_json(path.read_text(encoding="utf-8-sig"))
    except ValidationError as exc:
        raise ValueError(describe_errors(exc)) from exc


def describe_errors(exc: ValidationError) -> str:
    """Validation errors as ``field.path: message`` lines the agent can act on."""
    lines = []
    for error in exc.errors(include_url=False):
        location = ".".join(str(part) for part in error["loc"]) or "spec"
        lines.append(f"{location}: {error['msg']}")
    return "\n".join(lines)


def spec_markdown(spec: FigureSpec) -> str:
    """The spec as Markdown tables, for prompts and the report."""
    lines = [
        f"**{spec.title}** — reading direction {spec.reading_direction}, "
        f"aspect ratio {spec.aspect_ratio:.2f}:1",
        "",
        "| Component | Label | Kind | From | Note |",
        "|---|---|---|---|---|",
    ]
    # The label is the exact text ph-label must carry, so the note
    # gets its own column instead of sharing the label's cell.
    lines.extend(
        f"| `{c.id}` | {table_cell(c.label)} | {c.kind} | "
        f"{table_cell(c.ref)} | {table_cell(c.note)} |"
        for c in spec.components
    )
    if spec.relations:
        lines += ["", "| Relation | Label | Kind | From |", "|---|---|---|---|"]
        for r in spec.relations:
            lines.append(
                f"| `{r.source}` → `{r.target}` | {table_cell(r.label)} | {r.kind} | {table_cell(r.ref)} |"
            )
    if spec.groups:
        lines += ["", "| Group | Label | From |", "|---|---|---|"]
        for g in spec.groups:
            lines.append(f"| `{g.id}` | {table_cell(g.label)} | {table_cell(g.ref)} |")
    return "\n".join(lines)


def table_cell(text: str) -> str:
    """Keep a value inside one Markdown table cell."""
    return re.sub(r"\s+", " ", text).replace("|", "\\|")
