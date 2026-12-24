"""A bounded layer inventory for explicit, text-only model requests."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from harness.graph import ObjectLayer

from ._kinds import kind, lettering
from ._space import outline
from .pigment import primary
from .state import EditError, Sheet


def scope(sheet: Sheet, selection: Sequence[str]) -> dict[str, ObjectLayer]:
    selected = set(selection)
    if isinstance(selection, str) or len(selected) != len(selection):
        raise EditError("Select distinct object IDs.")
    blocked = sheet.invisible | sheet.locked | {"ground", "paper", "ppt-background"}
    layers = {
        o.id: o
        for o in sheet.graph.layers
        if o.id not in blocked
        and o.role not in {"ground", "background"}
        and any(mark.opacity > 0 for mark in o.marks)
        and (not selected or o.id in selected)
    }
    if not 1 <= len(layers) <= 256 or selected - layers.keys():
        raise EditError("Choose 1 to 256 visible, unlocked foreground layers.")
    return layers


def inventory(
    sheet: Sheet, prompt: str, selection: Sequence[str] = ()
) -> dict[str, Any]:
    if not prompt.strip() or len(prompt) > 1600:
        raise EditError("Enter a request of 1 to 1,600 characters.")
    layers = scope(sheet, selection)
    rows = []
    for obj in layers.values():
        # OCR often copies a text mark into the layer name.
        name = obj.label[:96]
        if lettering(obj) or any(mark.text.startswith(name) for mark in obj.marks):
            name = ""
        row = {
            "id": obj.id,
            "name": name,
            "role": obj.role[:32],
            "kind": "text" if lettering(obj) else kind(obj),
            "box": outline(obj).coords(),
            "color": primary(obj),
        }
        for relation in ("source", "target", "owner"):
            other = getattr(obj, relation)
            if other in layers:
                row[relation] = other
        rows.append(row)
    return {
        "request": prompt,
        "canvas": [sheet.graph.w, sheet.graph.h],
        "selection": list(selection),
        "layers": rows,
    }
