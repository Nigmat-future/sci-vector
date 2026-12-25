"""The Python side of the molecule page. It runs in the reader's browser.

The page downloads coordinates and calls `draw`. Everything else is the same
code as the `structures` command.
"""

from __future__ import annotations

import json
from collections import OrderedDict
from dataclasses import replace

from harness.exports import svg_text
from harness.graph import Graph
from harness.scene import Box, Scene
from scipy.spatial.transform import Rotation
from structures.cif import StructureError, read
from structures.deliver import compose, provenance
from structures.library import RECIPES, trace
from structures.looks import LOOKS
from structures.spotlight import table

MAX_ATOMS = 400_000
_models: OrderedDict[str, object] = OrderedDict()


def curated(source: str):
    return next((r for r in RECIPES if source.lower() in (r.id, r.pdb.lower())), None)


def looks() -> list[tuple[str, str]]:
    return [(key, key.capitalize()) for key in LOOKS]


def model(path: str):
    if path not in _models:
        _models[path] = read(path)
        while len(_models) > 2:
            _models.popitem(last=False)
    _models.move_to_end(path)
    return _models[path]


def compact(value):
    """A tenth of a drawing unit is below the width of any line."""
    if isinstance(value, float):
        return round(value, 1)
    if isinstance(value, dict):
        # Opacity and stroke width need their full precision.
        return {
            k: v if k in ("opacity", "width") else compact(v) for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [compact(v) for v in value]
    return value


def backbone(parts) -> list[dict]:
    """One line per drawn object, thin enough to redraw while the pointer moves."""
    step = 1 + sum(len(p["points"]) for p in parts) // 5000
    return [
        {
            "label": p["label"],
            "color": p["color"],
            "line": [[round(float(v)) for v in xyz] for xyz in p["points"][::step]],
        }
        for p in parts
    ]


def parts(scene: Scene, look: str) -> list[dict]:
    """Every object with its pigment. Darkfield sections do not tell chains apart."""
    layers = {v.label for v in scene.layers if v.role == "node"}
    return [
        {
            "label": label,
            "color": color,
            "shown": look == "darkfield" or label in layers,
        }
        for label, color in scene.parts.items()
    ]


def card(graph: dict, ground: str) -> str:
    """A thumbnail on the page colour of its look."""
    scene = Graph.model_validate(graph).scene()
    page = Scene(scene.w, scene.h * 0.72, scene.title)
    page.layer("paper", "extra", "").rect(Box(0, 0, scene.w, scene.h), ground)
    lift = scene.h * 0.14
    svg = svg_text(
        replace(
            page, layers=page.layers + [v for v in scene.layers if v.role == "node"]
        )
    )
    return svg.replace(
        f'viewBox="0 0 {page.w} {page.h}"', f'viewBox="0 {lift} {page.w} {page.h}"'
    )


def draw(path: str, source: str, look: str, turn=None) -> str:
    """Return one drawing, its source record and a backbone for the live preview."""
    data, recipe = model(path), curated(source)
    if len(data.xyz) > MAX_ATOMS:
        raise StructureError(
            f"This entry has {len(data.xyz):,} atoms, too many for a browser. "
            "Draw it with the structures command instead."
        )
    view = Rotation.from_quat(list(turn)) if turn else None
    scene = compose(data, recipe, look, turn=view)
    chosen = scene.look if hasattr(scene, "look") else look
    result = {
        "graph": compact(Graph.model_validate(scene).model_dump(mode="json")),
        "record": provenance(data, recipe, chosen, scene),
        "trace": backbone(
            trace(data, recipe, turn=view, look=chosen, tones=scene.tones)
        ),
        "parts": parts(scene, chosen),
        "page": scene.page,
        "accent": scene.accent,
        "spotlight": table(scene.layers, chosen, scene.page),
    }
    return json.dumps(result, ensure_ascii=False, separators=(",", ":"))
