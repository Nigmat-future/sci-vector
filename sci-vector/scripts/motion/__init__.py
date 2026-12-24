"""Replayable scientific animations from the same named layers as a static figure."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from harness.scene import Scene

    from .timeline import Caption, Keyframe, Timeline, bind, reveal


def __getattr__(name: str):
    if name in {"Caption", "Keyframe", "Timeline", "bind", "reveal"}:
        from . import timeline

        return getattr(timeline, name)
    raise AttributeError(name)


__all__ = ["Caption", "Keyframe", "Timeline", "animate", "bind", "reveal"]

FORMATS = ("html", "gif", "mp4", "pptx")


def _bind(scene: Scene, sequence: Timeline):
    from .timeline import bind

    return bind(scene, sequence)


def animate(
    scene: Scene,
    folder: Path,
    timeline: Timeline,
    *,
    formats: Iterable[str] = ("html",),
    width: int = 960,
    fps: int = 24,
) -> dict[str, object]:
    """Write to a fresh directory. Failed encodes never publish a partial bundle."""
    from harness.exports import svg_text
    from harness.graph import Graph, save_graph

    folder = Path(folder).absolute()
    if folder.exists() or folder.is_symlink():
        raise FileExistsError(str(folder))
    if isinstance(formats, str):
        formats = (formats,)
    formats = tuple(dict.fromkeys(formats))
    if not formats or any(fmt not in FORMATS for fmt in formats):
        raise ValueError("Choose at least one of html, gif, mp4, pptx.")
    if type(width) is not int or not 16 <= width <= 8192:
        raise ValueError("Use an integer width from 16 to 8192 pixels.")
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("Use an integer fps from 1 to 120.")
    # Validate again in case the caller edited a nested track in place.
    timeline = type(timeline).model_validate(timeline.model_dump())
    graph = Graph.model_validate(scene)
    tracks = _bind(scene, timeline)
    svg = svg_text(scene)
    folder.parent.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "duration": timeline.duration,
        "layers": len(scene.layers),
        "tracks": len(tracks),
        "timeline": str(folder / "timeline.json"),
        "graph": str(folder / "graph.json"),
        "source": str(folder / "source.svg"),
        "files": {fmt: str(folder / f"animation.{fmt}") for fmt in formats},
    }
    with TemporaryDirectory(dir=folder.parent, prefix=".motion-") as temp:
        stage = Path(temp) / "bundle"
        stage.mkdir()
        paths = {fmt: stage / f"animation.{fmt}" for fmt in formats}
        save_graph(graph, stage / "graph.json")
        (stage / "source.svg").write_text(svg, encoding="utf8", newline="\n")
        (stage / "timeline.json").write_text(
            timeline.model_dump_json(indent=2, exclude_none=True) + "\n",
            encoding="utf8",
        )
        if "html" in paths:
            from .html import player

            paths["html"].write_text(
                player(svg, timeline, tracks), encoding="utf8", newline="\n"
            )
        if paths.keys() - {"html"}:
            from .render import captioned, write_video

            framed, cues = captioned(scene, timeline)
            if "pptx" in paths:
                from .powerpoint import write_deck

                report["slides"] = write_deck(
                    framed, timeline, tracks, cues, paths["pptx"]
                )
            if "mp4" in paths or "gif" in paths:
                count = write_video(framed, timeline, tracks, cues, paths, width, fps)
                report.update(width=width, fps=fps, frames=count)
        if folder.exists() or folder.is_symlink():
            raise FileExistsError(str(folder))
        stage.rename(folder)
    return report
