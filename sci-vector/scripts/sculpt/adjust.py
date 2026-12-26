"""Bounded, inert controls for the two cutaway subjects with stable part IDs."""

from __future__ import annotations

from typing import Literal

from harness.graph import Color, Identifier, Record
from pydantic import Field


class Recipe(Record):
    format: Literal["sci-vector.study/1"] = "sci-vector.study/1"
    subject: Literal["vesicle", "cell"]
    azimuth: float = Field(ge=-180, le=180)
    elevation: float = Field(ge=5, le=80)
    section: float = Field(ge=-0.55, le=0.55)
    light: Literal["left", "right"]
    accent: Color | None
    exclude: tuple[Identifier, ...] = Field(max_length=200)


def starter(name: str) -> Recipe:
    return Recipe(
        subject=name,
        azimuth=0,
        elevation=27 if name == "vesicle" else 41,
        section=0,
        light="left",
        accent=None,
        exclude=(),
    )


def plan(recipe: Recipe) -> dict:
    from exploded.paint import mix

    from .subjects import cell, vesicle

    subject = cell if recipe.subject == "cell" else vesicle
    scene = subject.build(section=recipe.section)
    scene.update(
        azimuth=recipe.azimuth, elevation=recipe.elevation, light_side=recipe.light
    )
    keep = {p.id: p for p in scene["parts"]}
    for key in recipe.exclude:
        if not keep.pop(key, None):
            raise ValueError(f"Unknown or repeated part in this study: {key}")
    if not keep:
        raise ValueError("Leave at least one solid in the study.")
    if recipe.accent and "membrane" in keep:
        c = recipe.accent.upper()
        keep["membrane"].ink = " ".join(
            (mix(c, "182435", 0.55), c, mix(c, "FFFAF0", 0.78))
        )
    scene["parts"] = list(keep.values())
    return scene
