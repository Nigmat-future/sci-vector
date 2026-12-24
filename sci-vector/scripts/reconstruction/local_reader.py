"""Use one page and bounded visual boxes for small local vision models."""

from __future__ import annotations

import re
from io import BytesIO
from typing import Annotated

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field
from semantics.task import Picture, Task, ask_local

from .reading import Reading

Unit = Annotated[int, Field(strict=True, ge=0, le=1000)]


class Region(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    bbox_2d: list[Unit] = Field(min_length=4, max_length=4)


class Regions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objects: list[Region] = Field(max_length=16)


def _overlap(a: list[int], b: list[int]) -> float:
    left, top = max(a[0], b[0]), max(a[1], b[1])
    right, bottom = min(a[2], b[2]), min(a[3], b[3])
    common = max(0, right - left) * max(0, bottom - top)
    total = sum((r - x) * (d - y) for x, y, r, d in (a, b))
    return common / (total - common)


def read_local(page: Image.Image, canvas: list[int]) -> Reading:
    buffer = BytesIO()
    page.save(buffer, format="PNG")
    task = Task(
        "reading.boxes",
        """Find up to 16 whole visible objects in this diagram, once each.
Output name and bbox_2d [left, top, right, bottom] in 0 to 1000 coordinates.
Use the entire shape including interior details. Follow printed callouts when
possible. Do not box text, arrows, leader lines or background. Do not infer a
biological identity from colour. If uncertain omit the object.""",
        {},
        Regions,
        (Picture("", buffer.getvalue()),),
    )
    boxes = ask_local(task, Reading)
    if isinstance(boxes, Reading):
        return boxes
    width, height = canvas
    parts = []
    seen = []
    skipped = []
    for region in boxes.objects:
        x, y, right, bottom = region.bbox_2d
        if re.search(
            r"\.(?:png|jpe?g|webp|tiff?|gif|svg|pdf)$",
            region.name.strip(),
            re.IGNORECASE,
        ):
            skipped.append({"name": region.name, "reason": "Image filename."})
            continue
        if (right - x) * (bottom - y) >= 950_000:
            skipped.append({"name": region.name, "reason": "Box covers the page."})
            continue
        if (
            x >= right
            or y >= bottom
            or any(_overlap(region.bbox_2d, box) >= 0.95 for box in seen)
        ):
            skipped.append(
                {"name": region.name, "reason": "Empty, reversed or repeated box."}
            )
            continue
        seen.append(region.bbox_2d)
        parts.append(
            {
                "name": region.name,
                "outline": [
                    [u * width / 1000, v * height / 1000]
                    for u, v in ((x, y), (right, y), (right, bottom), (x, bottom))
                ],
            }
        )
    reply = Reading.model_validate({"parts": parts})
    reply._skipped.extend(skipped)
    return reply
