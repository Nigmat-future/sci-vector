"""Inspect the original picture and turn reviewable names into bounded corrections."""

from __future__ import annotations

from collections import Counter
from io import BytesIO
from math import ceil
from typing import Annotated

import cv2
import numpy as np
from harness.scene import font_for, typeface
from PIL import Image, ImageDraw
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    PrivateAttr,
    ValidationError,
    model_validator,
)
from semantics.task import Picture, Task

from .edits import correct
from .model import MAX_EDITS, Correction, LayerID, Point, Reconstruction, clean_line

_RULES = """
Read this scientific schematic. Identify recognizable whole objects, including their
internal detail. Use the printed wording when a label points to an object. Number
repeats in reading order, e.g. T cell 1, T cell 2. Omit uncertain objects, background,
text, leaders and pointers. Never infer an identity solely from colour. Do not infer
measurements or objects hidden from view. Use a rough polygon of 4 to 24 vertices
around each visible object. Nested parts may have their own outlines.
All coordinates are absolute [x,y] pixels on the oriented source canvas. Use the
rulers on each view. The origin is upper left, x right and y down. Never return
tile-local or normalized coordinates. Views overlap. Report each object once.
Use corrections only for clear transcription errors, preserving printed spelling,
case and symbols. Refer only to the listed label ids. Return parts and corrections.
"""
_LIMIT = 160


class ReadingPart(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, Field(max_length=100), AfterValidator(clean_line)]
    outline: list[Point] = Field(min_length=3, max_length=96)


class Transcription(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: LayerID
    text: Annotated[str, Field(max_length=180), AfterValidator(clean_line)]


class Reading(BaseModel):
    """Keep the envelope strict and explain each discarded row separately."""

    model_config = ConfigDict(extra="forbid")
    parts: list[ReadingPart] = Field(max_length=_LIMIT)
    corrections: list[Transcription] = Field(default_factory=list, max_length=_LIMIT)
    _skipped: list[dict] = PrivateAttr(default_factory=list)

    @model_validator(mode="wrap")
    @classmethod
    def validate_rows(cls, data, handler):
        if not isinstance(data, dict):
            return handler(data)
        payload = dict(data)
        skipped = []
        for field, model in (("parts", ReadingPart), ("corrections", Transcription)):
            rows = data.get(field)
            if not isinstance(rows, list):
                continue
            payload[field] = []
            for i, row in enumerate(rows):
                if i >= _LIMIT:
                    skipped.append(
                        {
                            "item": f"{field}[{i}]",
                            "reason": f"Only the first {_LIMIT} {field} are applied.",
                        }
                    )
                    continue
                try:
                    payload[field].append(model.model_validate(row))
                except ValidationError as exc:
                    err = exc.errors(include_input=False)[0]
                    skipped.append({"item": f"{field}[{i}]", "reason": err["msg"]})
        result = handler(payload)
        result._skipped = skipped
        return result


def _view(image, box, name, source_box):
    """Keep each picture within both the long-edge and patch budgets, rulers included."""
    page = image.crop(box)
    ratio = min(2 if name != "page.png" else 1, 1528 / max(page.size))
    while True:
        w, h = (max(1, round(k * ratio)) for k in page.size)
        if ceil((w + 40) / 28) * ceil((h + 24) / 28) <= 1568:
            break
        ratio *= 0.985
    canvas = Image.new("RGB", (w + 40, h + 24), "#F4F7F9")
    canvas.paste(page.resize((w, h), Image.Resampling.LANCZOS), (40, 24))
    draw = ImageDraw.Draw(canvas)
    font = typeface("sans")[2].font_variant(size=13)
    for axis, length in enumerate((w, h)):
        low, high = source_box[axis::2]
        step = next(
            k
            for k in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 2000, 5000, 10000)
            if k * length >= 62 * (high - low)
        )
        for v in range(ceil(low / step) * step, high, step):
            pos = round((v - low) * length / (high - low))
            if axis == 0 and pos > w - 18:
                break
            point = (34, 24 + pos) if axis else (40 + pos, 12)
            tick = (
                (35, 24 + pos, 39, 24 + pos) if axis else (40 + pos, 19, 40 + pos, 23)
            )
            draw.text(
                point, str(v), font=font, anchor="rm" if axis else "mm", fill="#354D63"
            )
            draw.line(tick, "#6E8192")
    buf = BytesIO()
    canvas.save(buf, format="PNG")
    return Picture(
        name, buf.getvalue(), f"Source box {source_box}, excluding the ruler."
    )


def reading_task(result: Reconstruction) -> Task[Reading]:
    """Show only visible source pixels, with a global frame of reference on each crop."""
    from .local_reader import read_local

    state, report = result._state, result.report
    original = Image.fromarray(state.original)
    page = Image.new("RGB", original.size, "white")
    page.paste(original, mask=original.getchannel("A"))
    w, h = page.size
    boxes = [(0, 0, w, h)]
    if max(w, h) >= 720 and (len(state.parts) >= 80 or len(state.labels) >= 20):
        nx, ny = (2 if w >= h * 0.55 else 1), (2 if h >= w * 0.55 else 1)
        dx, dy = min(w, ceil(w * 1.12 / nx)), min(h, ceil(h * 1.12 / ny))
        boxes.extend(
            (i * (w - dx), j * (h - dy), i * (w - dx) + dx, j * (h - dy) + dy)
            for j in range(ny)
            for i in range(nx)
        )
    views = {
        "page.png" if not i else f"tile-{i}.png": state.input_box(box)
        for i, box in enumerate(boxes)
    }
    pictures = tuple(
        _view(page, box, name, views[name]) for box, name in zip(boxes, views)
    )
    data = {
        "canvas": report["canvas"],
        "source_sha256": report["source_sha256"],
        "initial_partition_sha256": report["initial_partition_sha256"],
        "views": views,
        "labels": [
            {k: row[k] for k in ("id", "text", "box")} for row in report["labels"]
        ],
        "leaders": report["leaders"],
    }
    return Task(
        "reading",
        _RULES,
        data,
        Reading,
        pictures,
        local_reader=lambda: read_local(page, report["canvas"]),
    )


def apply_reading(result: Reconstruction, reading: Reading | dict) -> Reconstruction:
    """Apply supported rows together. Only successful edits enter replay history."""
    if not isinstance(reading, Reading):
        reading = Reading.model_validate(reading)
    skipped = list(reading._skipped)
    edits = []
    labels = {w["id"]: w for w in result._state.labels}
    for fix in reading.corrections:
        if fix.id not in labels:
            skipped.append({"id": fix.id, "reason": "Unknown or repeated label ID."})
            continue
        try:
            font_for(fix.text, "sans", labels[fix.id]["bold"])
            edits.append(Correction(op="text", ids=[fix.id], text=fix.text))
            del labels[fix.id]
        except (ValueError, OSError) as exc:
            skipped.append({"id": fix.id, "reason": str(exc)})
    count = Counter(row.name for row in reading.parts)
    seen = Counter()
    parts = []
    for row in reading.parts:
        seen[row.name] += 1
        name = row.name if count[row.name] == 1 else f"{row.name} {seen[row.name]}"
        try:
            edit = Correction(op="gather", name=name, outline=row.outline)
            parts.append(edit)
        except ValidationError as exc:
            skipped.append({"name": name, "reason": exc.errors()[0]["msg"]})
    # Cut inner parts from the original fine regions after grouping the enclosing ones.
    edits.extend(sorted(parts, key=lambda e: -cv2.contourArea(np.float32(e.outline))))
    remaining = MAX_EDITS - len(result._state.history)
    for edit in edits[remaining:]:
        skipped.append(
            {"item": edit.name or edit.ids[0], "reason": "Correction limit reached."}
        )
    new = correct(result, edits[:remaining], skipped=skipped)
    new.report["reading"] = {
        "applied": len(new._state.history) - len(result._state.history),
        "skipped": skipped,
    }
    new.report["warnings"].append(
        "Verify suggested object names, outlines and transcriptions against the source."
    )
    return new
