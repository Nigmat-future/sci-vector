"""Orbit proof frames and a narrated 2D timeline anchored to spatial IDs."""

from __future__ import annotations

from pathlib import Path

from harness.graph import Content, Identifier, Record, load_graph
from harness.scene import Scene, union
from harness.sources import read_json, save_json
from motion import Caption, Keyframe, Timeline, animate
from pydantic import Field, model_validator
from spatial_motion.flight import Flight, Plan

from .jobs import checkpoint
from .state import EditError
from .variations_io import Spatial, checked, preview, publish


class Cue(Record):
    key: int = Field(ge=1, le=12)
    target: Identifier
    caption: Content = Field(min_length=1, max_length=500)
    zoom: float = Field(default=1.8, ge=1, le=6)
    seconds: float = Field(default=3, ge=1, le=30)


class Orbit(Spatial):
    plan: Plan
    story: tuple[Cue, ...] = Field(default=(), max_length=12)

    @model_validator(mode="after")
    def check_targets(self):
        ids = {item.id for item in self.recipe.items if item.visible}
        for n, cue in enumerate(self.story, 1):
            if (
                cue.key > self.plan.keys
                or cue.target not in ids
                or not cue.caption.strip()
            ):
                raise EditError(
                    f"Chapter {n}, key {cue.key}: check target {cue.target} and caption."
                )
        return self


def proof(folder: Path, request: Orbit) -> dict:
    from spatial_motion import output

    checked(folder, request.expected)
    flight = Flight(request.recipe, request.plan)
    images = []
    frames = []
    for i in range(request.plan.frames):
        checkpoint(f"Preview frame {i + 1} of {request.plan.frames}…")
        recipe = flight.sample(i)
        scene, source = output._render(recipe, True, i + 1)
        images.append(preview(scene))
        frames.append(output._entry(flight, i, recipe, scene, source))
    checked(folder, request.expected)
    checkpoint()
    return {
        "keys": [n + 1 for n in flight.keys],
        "order": [n + 1 for n in flight.order],
        "images": images,
        "frames": frames,
        **output.checks(frames),
    }


def _scene_at(path: Path, cue: Cue, step: int, frame: int):
    source = read_json(path / "source.json")
    ids = next(
        (item["layers"] for item in source["items"] if item["item"] == cue.target), []
    )
    scene = load_graph(path / "graph.json").scene()
    focus = [o.bounds for o in scene.layers if o.id in ids and o.marks]
    if not focus or any(
        item["id"] == cue.target and item["reason"] == "hidden"
        for item in source["visibility"]["issues"]
    ):
        raise EditError(
            f"Chapter {step}, frame {frame}: target {cue.target} is missing or hidden. "
            "Choose another keyframe or adjust the camera."
        )
    return scene, union(focus).center


def narrate(bundle: Path, request: Orbit, keys: list[int]) -> None:
    """Use a held cut between projections. Within a shot all layers share a camera."""
    recipe = request.recipe
    story = Scene(recipe.w, recipe.h, recipe.title)
    captions, chapters = [], []
    tracks, pivots = {}, {}
    start = 0.0
    for step, cue in enumerate(request.story, 1):
        checkpoint(f"Building chapter {step} of {len(request.story)}…")
        frame = keys[cue.key - 1]
        scene, (cx, cy) = _scene_at(bundle / "keys" / f"{frame:03}", cue, step, frame)
        end = start + cue.seconds
        captions.append(Caption(start=start, end=end, text=cue.caption))
        # Clamp translation so no blank margins appear near an edge.
        x = max(scene.w * (1 - cue.zoom), min(0, scene.w / 2 - cue.zoom * cx))
        y = max(scene.h * (1 - cue.zoom), min(0, scene.h / 2 - cue.zoom * cy))
        mapping = {}
        for layer in scene.layers:
            if not layer.marks:
                continue
            key = f"shot{step}_part{len(mapping)}"
            mapping[layer.id] = key
            layer.id = key
            story.layers.append(layer)
            pivots[key] = (0, 0)
            tracks[key] = [
                *([Keyframe(t=0, opacity=0)] if start else []),
                Keyframe(t=start, opacity=1, ease="hold"),
                Keyframe(
                    t=start + cue.seconds * 0.65,
                    x=x,
                    y=y,
                    scale=cue.zoom,
                    ease="ease-in-out",
                ),
                *(
                    [Keyframe(t=end, opacity=0, ease="hold")]
                    if step < len(request.story)
                    else []
                ),
            ]
        chapters.append({**cue.model_dump(), "frame": frame, "layers": mapping})
        start = end
    timeline = Timeline(duration=start, tracks=tracks, captions=captions, pivots=pivots)
    animate(story, bundle / "story", timeline)
    save_json(
        bundle / "story" / "chapters.json",
        {
            "format": "sci-vector.orbit-story/1",
            "chapters": chapters,
            "time": "Illustrative playback in seconds.",
        },
    )


def export(folder: Path, request: Orbit) -> dict:
    from spatial_motion import output

    def render(bundle: Path) -> dict:
        report = output.build(
            request.recipe, request.plan, bundle, checkpoint=checkpoint
        )
        if request.story:
            narrate(bundle, request, report["keys"])
        (bundle / "playback.json").write_text(
            request.model_dump_json(exclude={"expected"}), encoding="utf8"
        )
        return report

    return publish(folder, request.expected, "orbit", render)
