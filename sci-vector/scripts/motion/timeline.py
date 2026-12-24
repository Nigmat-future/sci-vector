"""Absolute, seekable layer poses. Coordinates are in the source Scene's units."""

from __future__ import annotations

import math
import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import Literal

from harness.scene import CJK, Scene
from pydantic import BaseModel, ConfigDict, Field, model_validator

Ease = Literal["linear", "ease-in", "ease-out", "ease-in-out", "hold"]
_INVALID = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Keyframe(_Model):
    """Omitted channels carry forward. Ease describes the approach to this pose."""

    t: float = Field(ge=0)
    x: float | None = Field(default=None, ge=-1e6, le=1e6)
    y: float | None = Field(default=None, ge=-1e6, le=1e6)
    scale: float | None = Field(default=None, gt=0, le=100)
    rotation: float | None = Field(default=None, ge=-36000, le=36000)
    opacity: float | None = Field(default=None, ge=0, le=1)
    ease: Ease = "linear"


class Caption(_Model):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def check(self):
        if self.end <= self.start:
            raise ValueError("A caption must end after it starts.")
        if not self.text.strip() or _INVALID.search(self.text):
            raise ValueError("Use visible, XML-compatible caption text.")
        return self


class Timeline(_Model):
    duration: float = Field(gt=0, le=3600, description="Playback duration in seconds")
    tracks: dict[str, list[Keyframe]] = Field(min_length=1)
    pivots: dict[str, tuple[float, float]] = Field(default_factory=dict)
    captions: list[Caption] = Field(default_factory=list)

    @model_validator(mode="after")
    def check(self):
        for key, frames in self.tracks.items():
            if not key.strip() or _INVALID.search(key) or not frames:
                raise ValueError("Every track needs a layer ID and at least one pose.")
            last = -1
            for frame in frames:
                if not last < frame.t <= self.duration:
                    raise ValueError(
                        f"{key!r} needs strictly increasing times within duration."
                    )
                last = frame.t
        for key, pivot in self.pivots.items():
            if key not in self.tracks or max(map(abs, pivot)) > 1e6:
                raise ValueError(f"Invalid pivot or missing track for {key!r}.")
        last = 0
        for caption in self.captions:
            if not last <= caption.start < caption.end <= self.duration:
                raise ValueError("Order captions within duration without overlaps.")
            last = caption.end
        return self

    def caption_at(self, t: float) -> str:
        for cue in self.captions:
            if cue.start <= t < cue.end or t == cue.end == self.duration:
                return cue.text
        return ""

    def times(self) -> list[float]:
        """Landmarks for frame stepping and native slides."""
        times = {0.0, self.duration}
        for frames in self.tracks.values():
            times.update(frame.t for frame in frames)
        for caption in self.captions:
            times.update((caption.start, caption.end))
        return sorted(times)


def _ease(u: float, ease: Ease) -> float:
    if ease == "ease-in":
        return u * u
    if ease == "ease-out":
        return u * (2 - u)
    if ease == "ease-in-out":
        return u * u * (3 - 2 * u)
    if ease == "hold":
        return 0.0
    return u


@dataclass(frozen=True)
class Pose:
    x: float = 0
    y: float = 0
    scale: float = 1
    rotation: float = 0
    opacity: float = 1

    def svg_transform(self, pivot: tuple[float, float]) -> str:
        cx, cy = pivot
        return (
            f"translate({cx + self.x} {cy + self.y}) "
            f"rotate({self.rotation}) scale({self.scale}) translate({-cx} {-cy})"
        )

    def point(self, x: float, y: float, pivot: tuple[float, float]):
        cx, cy = pivot
        r = math.radians(self.rotation)
        dx, dy = (x - cx) * self.scale, (y - cy) * self.scale
        return (
            cx + self.x + dx * math.cos(r) - dy * math.sin(r),
            cy + self.y + dx * math.sin(r) + dy * math.cos(r),
        )


class Track:
    """Resolve sparse keys once. Sampling never depends on the previous frame."""

    def __init__(self, frames: list[Keyframe], pivot: tuple[float, float]):
        self.pivot = pivot
        self.frames = []
        channels = vars(Pose()).copy()
        if frames[0].t > 0:
            frames = [Keyframe(t=0), *frames]
        for frame in frames:
            channels.update(frame.model_dump(exclude={"t", "ease"}, exclude_none=True))
            self.frames.append(dict(t=frame.t, ease=frame.ease, **channels))
        self.times = [frame["t"] for frame in self.frames]

    def at(self, t: float, *, before: bool = False) -> Pose:
        i = max(0, bisect_right(self.times, t) - 1)
        a = self.frames[i]
        if before and i and a["t"] == t and a["ease"] == "hold":
            a = self.frames[i - 1]
            return Pose(**{key: a[key] for key in Pose.__annotations__})
        if i + 1 == len(self.frames) or t <= a["t"]:
            return Pose(**{key: a[key] for key in Pose.__annotations__})
        b = self.frames[i + 1]
        u = _ease((t - a["t"]) / (b["t"] - a["t"]), b["ease"])
        return Pose(**{k: a[k] + (b[k] - a[k]) * u for k in Pose.__annotations__})


def bind(scene: Scene, timeline: Timeline) -> dict[str, Track]:
    layers = {layer.id: layer for layer in scene.layers}
    if len(layers) != len(scene.layers) or any(
        not key.strip() or _INVALID.search(key) for key in layers
    ):
        raise ValueError("Source layer IDs must be non-empty and unique.")
    result = {}
    for key, frames in timeline.tracks.items():
        if key not in layers or not layers[key].marks:
            raise ValueError(f"Unknown or empty layer ID {key!r}.")
        pivot = timeline.pivots.get(key) or layers[key].bounds.center
        result[key] = Track(frames, pivot)
    return result


def reveal(scene: Scene) -> Timeline:
    """Keep landmarks in view and narrate visible layers in drawing order."""
    visible = [layer for layer in scene.layers if layer.marks]
    subjects = [
        layer
        for layer in visible
        if layer.id not in {"ground", "background", "ppt-background"}
        and layer.role not in {"ground", "background", "title", "legend"}
    ] or visible
    if not subjects:
        raise ValueError("No drawable layers to reveal.")
    labels = {layer.id: layer.label.strip() or layer.id for layer in visible}
    details = {
        layer.id: " ".join(
            m.text.strip() for m in layer.marks if m.name == "Detail" and m.text
        )
        for layer in subjects
    }
    steps = []
    pending_edges = []
    for layer in subjects:
        # Older decks sometimes have only internal connector names, no endpoints.
        if layer.role == "edge" and labels[layer.id] == layer.id:
            if layer.source in labels and layer.target in labels:
                labels[layer.id] = f"{labels[layer.source]} → {labels[layer.target]}"
            else:
                labels[layer.id] = "Connections"
                if not pending_edges:
                    steps.append(pending_edges)
                pending_edges.append(layer)
                continue
        pending_edges = []
        steps.append([layer])
    # A traced drawing can have hundreds of fragments. Keep adjacent pieces together.
    batch = math.ceil(len(steps) / 12)
    tracks, captions = {}, []
    for i in range(0, len(steps), batch):
        block = steps[i : i + batch]
        group = [layer for step in block for layer in step]
        text = " · ".join(labels[step[0].id] for step in block[:2])
        if len(block) > 2:
            text += f" (+{len(block) - 2})"
        elif len(group) == 1:
            text = details[group[0].id] or text
        if len(text) > 500:
            text = text[:499] + "…"
        length = len(text) + len(CJK.findall(text))
        start = captions[-1].end if captions else 0
        end = round(start + max(1.8, min(length / 17, 6.0)), 3)
        for layer in group:
            tracks[layer.id] = [
                Keyframe(t=0, opacity=0.7 if not i else 0),
                *([Keyframe(t=start)] if i else []),
                Keyframe(t=round(start + 0.65, 3), opacity=1, ease="ease-out"),
            ]
        captions.append(Caption(start=start, end=end, text=text))
    timeline = Timeline(duration=captions[-1].end, tracks=tracks, captions=captions)
    bind(scene, timeline)
    return timeline
