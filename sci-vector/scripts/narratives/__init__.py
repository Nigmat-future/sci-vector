"""Local, evidence-linked previews for Sci Vector."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from harness.graph import ObjectLayer
    from harness.scene import Layer, Scene
    from harness.spec import FigureSpec

LAYOUTS = ("flow", "focus", "panels", "landscape")

__all__ = ["LAYOUTS", "audit", "compose", "outline", "restore_terminal", "variations"]


def outline(source: dict[str, Any]) -> FigureSpec:
    """Draft a small cited plan for a human to check."""
    from .draft import outline as draft

    return draft(source)


def audit(spec: FigureSpec, source: dict[str, Any] | None) -> dict[str, Any]:
    """Index the original passages and review questions by object ID."""
    from .review import audit as review

    return review(spec, source)


def compose(spec: FigureSpec, layout_name: str, *, theme: str | None = None) -> Scene:
    """Render one composition, independently of the palette."""
    from .layouts import compose as draw

    return draw(spec, layout_name, theme=theme)


def variations(spec: FigureSpec, *, theme: str | None = None) -> dict[str, Scene]:
    """Return four independently editable candidate scenes with the same subject IDs."""
    return {key: compose(spec, key, theme=theme) for key in LAYOUTS}


def restore_terminal(layer: Layer, original: ObjectLayer | Layer) -> None:
    """Restore a rerouted connector's scientific endpoint from its saved shapes."""
    from .layouts import set_terminal

    marks = {m.name: m for m in original.marks}
    if "Terminal stem" not in marks:
        return
    neutral = "Source terminal" in marks
    end = marks["Arrowhead"]
    unit = end.box.w / 7.6 if neutral else end.width / 4.6
    set_terminal(layer, neutral, unit)
