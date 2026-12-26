"""Sample a world-space move without changing any solid or its local axes."""

from __future__ import annotations

import json
from pathlib import Path

from harness.graph import Record
from pydantic import Field
from spatial.model import Coord, Finish, Recipe


def load(path: Path) -> Recipe:
    from spatial.examples import EXAMPLES

    if str(path) in EXAMPLES and not path.exists():
        return EXAMPLES[str(path)]()
    if path.is_dir():
        path = path / "scene.json"
    if path.stat().st_size > 1_048_576:
        raise ValueError("Keep the spatial recipe under 1 MiB.")
    data = json.loads(path.read_bytes())
    if not isinstance(data, dict) or data.get("format") != "sci-vector.spatial/1":
        raise ValueError(
            "Orbit needs a spatial scene.json with format sci-vector.spatial/1."
        )
    return Recipe.model_validate(data)


class Plan(Record):
    turn: float | None = Field(default=None, ge=-360, le=360)
    elevation_to: float | None = Field(default=None, ge=-90, le=90)
    light_turn: float = Field(default=0, ge=-360, le=360)
    cut_plane: int = Field(default=1, ge=1, le=3)
    cut_from: Coord | None = None
    cut_to: Coord | None = None
    finish: Finish | None = None
    frames: int = Field(default=24, ge=3, le=96)
    keys: int = Field(default=3, ge=2, le=12)
    fps: int = Field(default=12, ge=1, le=30)
    size: int = Field(default=720, ge=240, le=1200)
    linear: bool = False
    mp4: bool = False
    draft: bool = False
    full: bool = False


def _angle(start, travel, t):
    result = start + travel * t
    return (result + 180) % 360 - 180 if abs(result) > 360 else result


class Flight:
    def __init__(self, recipe: Recipe, plan: Plan):
        if plan.keys > plan.frames:
            raise ValueError("The number of editable keys must not exceed --frames.")
        if plan.draft and plan.full:
            raise ValueError("Choose either --draft or --full.")
        self.recipe = recipe
        self.plan = plan
        self.cut = plan.cut_plane - 1
        self.sweep = plan.cut_from is not None or plan.cut_to is not None
        if (self.sweep or self.cut) and self.cut >= len(recipe.cuts):
            raise ValueError(
                "Choose an existing section plane with --cut-plane (numbered from 1)."
            )
        self.start = self.end = None
        if self.sweep:
            initial = recipe.cuts[self.cut].offset
            self.start = initial if plan.cut_from is None else plan.cut_from
            self.end = initial if plan.cut_to is None else plan.cut_to
        self.turn = plan.turn
        if self.turn is None:
            self.turn = (
                0
                if self.sweep or plan.light_turn or plan.elevation_to is not None
                else 90
            )
        tilt = (
            plan.elevation_to is not None
            and plan.elevation_to != recipe.camera.elevation
        )
        if not (self.turn or plan.light_turn or tilt or self.start != self.end):
            raise ValueError("Choose a non-zero camera, light or section move.")
        # A periodic turn omits its repeated endpoint. A partial arc returns
        # through its interior samples without a jump or extra endpoint hold.
        self.periodic = (
            self.turn % 360 == 0
            and plan.light_turn % 360 == 0
            and not tilt
            and self.start == self.end
        )
        self.order = list(range(plan.frames))
        if not self.periodic:
            self.order.extend(range(plan.frames - 2, 0, -1))
        self.keys = self.indices(plan.keys)

    def indices(self, count):
        n = self.plan.frames
        if self.periodic:
            return [round(i * n / count) for i in range(count)]
        return [round(i * (n - 1) / (count - 1)) for i in range(count)]

    def sample(self, i: int) -> Recipe:
        p = self.plan
        if not 0 <= i < p.frames:
            raise IndexError("Frame outside this orbit.")
        t = i / (p.frames if self.periodic else p.frames - 1)
        if not (p.linear or self.periodic):
            t = t * t * (3 - 2 * t)
        cam = self.recipe.camera
        lamp = self.recipe.light
        changes = {}
        if p.finish:
            changes["finish"] = p.finish
        if self.turn or p.elevation_to is not None:
            elevation = cam.elevation if p.elevation_to is None else p.elevation_to
            changes["camera"] = cam.model_copy(
                update={
                    "azimuth": _angle(cam.azimuth, self.turn, t),
                    "elevation": cam.elevation * (1 - t) + elevation * t,
                }
            )
        if p.light_turn:
            changes["light"] = lamp.model_copy(
                update={"azimuth": _angle(lamp.azimuth, p.light_turn, t)}
            )
        if self.sweep:
            planes = list(self.recipe.cuts)
            offset = self.start * (1 - t) + self.end * t
            planes[self.cut] = planes[self.cut].model_copy(update={"offset": offset})
            changes["cuts"] = tuple(planes)
        # All values are bounded by the validated endpoints. Share immutable
        # geometry, including meshes, instead of cloning it for every view.
        return self.recipe.model_copy(update=changes)
