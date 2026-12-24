"""Local, evidence-linked previews for Sci Vector."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .plan import Plan, apply_plan, plan_task

if TYPE_CHECKING:
    from harness.graph import ObjectLayer
    from harness.motifs import Style
    from harness.scene import Layer, Scene
    from harness.spec import FigureSpec

LAYOUTS = ("flow", "focus", "panels", "landscape")

__all__ = [
    "LAYOUTS",
    "Plan",
    "apply_plan",
    "audit",
    "compose",
    "outline",
    "parse_mix",
    "plan_task",
    "restore_terminal",
    "variations",
]


def parse_mix(text: str) -> dict[str, Any]:
    """Read composition options in English or Chinese."""
    from .mix import parse_mix as parse

    return parse(text)


def outline(source: dict[str, Any], *, workflow: bool = False) -> FigureSpec:
    """Draft a small cited plan for a human to check."""
    from .draft import outline as draft

    spec = draft(source)
    if workflow:
        from .paper import workflow_items
        from .plan import methods, passages

        spec.components.extend(methods(workflow_items(passages(source))))
    return spec


def audit(spec: FigureSpec, source: dict[str, Any] | None) -> dict[str, Any]:
    """Index the original passages and review questions by object ID."""
    from .review import audit as review

    return review(spec, source)


def compose(
    spec: FigureSpec,
    layout_name: str,
    *,
    theme: str | None = None,
    style: Style | None = None,
    workflow: bool = False,
) -> Scene:
    """Render one composition, independently of the palette."""
    from .layouts import compose as draw

    return draw(spec, layout_name, theme=theme, style=style, workflow=workflow)


def variations(
    spec: FigureSpec,
    *,
    theme: str | None = None,
    style: Style | None = None,
    workflow: bool = False,
) -> dict[str, Scene]:
    """Return four independently editable candidate scenes with the same subject IDs."""
    return {
        key: compose(spec, key, theme=theme, style=style, workflow=workflow)
        for key in LAYOUTS
    }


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
