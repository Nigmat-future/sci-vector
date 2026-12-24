"""Read one editable scene from a file, an existing figure pack or a project."""

from __future__ import annotations

from pathlib import Path

from harness.graph import load_graph, save_scene
from harness.scene import Scene

__all__ = ["load_scene", "save_scene"]


def load_scene(path: Path) -> Scene:
    """Read a graph without running scripts or writing to its source directory."""
    if path.is_dir():
        if (path / "project.json").is_file():
            from .history import active

            return active(path).visible()
        if (path / "pack.json").is_file():
            from harness.design import Design
            from harness.layout import draw
            from harness.pack import open_version, state_of
            from harness.spec import load_spec

            state = state_of(path)
            key = state.get("selection") or state.get("recommended")
            if not key:
                raise ValueError(
                    "Select a passing version in the original figure pack."
                )
            directory, _ = open_version(path, state, key)
            if not (directory / "graph.json").exists():
                spec = load_spec(path / "figure_spec.json")
                design = Design.model_validate_json(
                    (directory / "design.json").read_bytes()
                )
                return draw(spec, design)
            path = directory
        path = path / "graph.json"
    if path.suffix.lower() == ".pptx":
        from office_reader import read_slide

        return read_slide(path).scene
    return load_graph(path).scene()
