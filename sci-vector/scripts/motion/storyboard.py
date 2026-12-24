"""Direct short sequences on existing layers. Never infer or draw a missing state."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Literal, Self

from harness.graph import Identifier, Record
from harness.scene import CJK, Box, Layer, Scene
from pydantic import Field, model_validator

from .timeline import Caption, Keyframe, Pose, Timeline, bind

Action = Literal[
    "appear",
    "fade",
    "approach",
    "enter",
    "leave",
    "move-along",
    "bind",
    "release",
    "highlight",
    "grow",
    "pulse",
    "swap",
    "focus",
]
Pace = Literal["slow", "normal", "fast"]
_TRAVEL = {"approach", "enter", "leave", "move-along", "bind", "release"}


class Beat(Record):
    action: Action
    subject: Identifier
    target: Identifier | None = None
    pace: Pace = "normal"
    caption: str = Field(default="", max_length=240)

    @model_validator(mode="after")
    def check(self) -> Self:
        needs_target = self.action in _TRAVEL or self.action == "swap"
        if needs_target != bool(self.target) or self.target == self.subject:
            raise ValueError(f"Check the subject and target of {self.action}.")
        return self


class Storyboard(Record):
    beats: tuple[Beat, ...] = Field(min_length=1, max_length=24)


def _route(layer: Layer) -> list[tuple[float, float]]:
    """Only a single open stroke, or a named arrow shaft, defines a direction."""
    paths = [m for m in layer.marks if m.ops and m.stroke and not m.fill]
    stems = [m for m in paths if m.name == "Route"] or paths
    if len(stems) != 1 or len(stems[0].ops) > 128:
        raise ValueError("Use one open guide stroke with at most 128 commands.")
    ops = stems[0].ops
    points = [ops[0][1]]
    for op in ops[1:]:
        if op[0] == "L":
            points.append(op[1])
        elif op[0] == "C":
            a, b, c, d = points[-1], *op[1:]
            for i in range(1, 13):
                t = i / 12
                s = 1 - t
                points.append(
                    tuple(
                        s**3 * w + 3 * s * s * t * x + 3 * s * t * t * y + t**3 * z
                        for w, x, y, z in zip(a, b, c, d)
                    )
                )
        else:
            raise ValueError("Use one continuous open guide stroke.")
    if len(points) < 2:
        raise ValueError("The guide has no length.")
    return points


def _destination(
    a: Box, b: Box, action: str, gap: float, strip: bool
) -> tuple[float, float]:
    """Approach the near edge. Cross a membrane strip or enter a closed body."""
    dx, dy = b.cx - a.cx, b.cy - a.cy
    if strip:
        if b.w > b.h and b.x <= a.cx <= b.right:
            dx = 0
        elif b.h > b.w and b.y <= a.cy <= b.bottom:
            dy = 0
        else:
            raise ValueError("Place the subject opposite the membrane strip first.")
    if action == "enter" and not strip:
        if a.w > b.w or a.h > b.h:
            raise ValueError("The subject is larger than its destination.")
        return dx, dy
    if not dx and not dy:
        raise ValueError("The layer centres coincide. Set a direction with a guide.")
    margin = {"approach": gap, "bind": 0, "enter": 2 * gap}.get(action, 3 * gap)
    reach = min(
        ((av + bv) / 2 + margin) / abs(delta)
        for av, bv, delta in [(a.w, b.w, dx), (a.h, b.h, dy)]
        if delta
    )
    if action in {"approach", "bind"} and reach >= 1:
        raise ValueError("The layers are already touching or too close to approach.")
    if action in {"leave", "release"} and reach <= 1:
        raise ValueError("The layers are already apart.")
    factor = 1 + reach if action == "enter" else 1 - reach
    return dx * factor, dy * factor


class _Director:
    def __init__(self, scene: Scene):
        self.scene = scene
        self.layers = {o.id: o for o in scene.layers if o.marks}
        self.poses = {key: Pose() for key in self.layers}
        self.tracks: dict[str, list[Keyframe]] = {}
        self.gap = min(scene.w, scene.h) * 0.025

    def key(self, key: str, t: float, **values: float) -> None:
        pose = replace(self.poses[key], **values)
        frames = self.tracks.setdefault(key, [])
        frame = Keyframe(t=round(t, 4), **vars(pose), ease="ease-in-out")
        if frames and frames[-1].t == frame.t:
            frames[-1] = frame
        else:
            frames.append(frame)
        self.poses[key] = pose

    def box(self, key: str) -> Box:
        b, p = self.layers[key].bounds, self.poses[key]
        w, h = b.w * p.scale, b.h * p.scale
        return Box(b.cx + p.x - w / 2, b.cy + p.y - h / 2, w, h)

    def fade_in(self, key: str, start: float, end: float) -> None:
        if key not in self.tracks:
            self.key(key, 0, opacity=0)
        if self.poses[key].opacity:
            raise ValueError(f"Fade out {key} before asking it to appear again.")
        self.key(key, start)
        self.key(key, end, opacity=1)

    def travel(self, beat: Beat, start: float, end: float) -> None:
        key, target = beat.subject, beat.target
        assert target
        a, b = self.box(key), self.box(target)
        cargo = [
            obj.id
            for obj in self.layers.values()
            if obj.role == "cargo" and obj.owner == key
        ]
        if target in cargo:
            raise ValueError("A carried layer cannot be its own destination.")
        if beat.action == "move-along":
            guide = self.layers[target]
            route = [
                self.poses[target].point(*p, guide.bounds.center) for p in _route(guide)
            ]
            points = [(x - a.cx, y - a.cy) for x, y in route]
        else:
            from studio._kinds import is_a

            strip = max(b.w, b.h) > 3 * min(b.w, b.h) and is_a(
                self.layers[target], "membrane"
            )
            points = [_destination(a, b, beat.action, self.gap, strip)]
        if beat.action == "enter":
            states = [
                o.id
                for o in self.layers.values()
                if o.role == "uptake" and o.owner == target
            ]
            if len(states) > 1:
                raise ValueError("Use only one uptake state per membrane.")
            if states:
                self.wrap(target, states[0], start, end)
                closed = [
                    o.id
                    for o in self.layers.values()
                    if o.role == "enclosure" and o.owner == target
                ]
                if len(closed) > 1:
                    raise ValueError("Use only one closed state per membrane.")
                if closed:
                    pocket = self.box(closed[0])
                    if a.w >= pocket.w or a.h >= pocket.h:
                        raise ValueError(
                            "The closed state is too small for the subject."
                        )
                    points = [(pocket.cx - a.cx, pocket.cy - a.cy)]
                    self.fade_in(closed[0], start + 0.63 * (end - start), end)
        distances = [0.0]
        prev = (0, 0)
        for pt in points:
            distances.append(distances[-1] + math.dist(prev, pt))
            prev = pt
        if distances[-1] < 1e-6:
            raise ValueError("This move has no travel distance.")
        for obj in [key, *cargo]:
            origin = self.poses[obj]
            self.key(obj, start)
            for d, (x, y) in zip(distances[1:], points):
                if not d:
                    continue
                t = start + (end - start) * d / distances[-1]
                self.key(obj, t, x=origin.x + x, y=origin.y + y)
                if len(points) > 1:
                    self.tracks[obj][-1].ease = "linear"

    def wrap(self, normal: str, bent: str, start: float, end: float) -> None:
        """Crossfade a supplied second drawing during entry, then restore the first."""
        t1, t2 = start + 0.35 * (end - start), start + 0.63 * (end - start)
        self.fade_in(bent, start, t1)
        for layer, low, high in [(normal, 1, 0), (bent, 0, 1)]:
            if layer == normal:
                self.key(layer, start, opacity=low)
                self.key(layer, t1, opacity=high)
            self.key(layer, t2, opacity=high)
            self.key(layer, end, opacity=low)

    def act(self, beat: Beat, start: float, end: float) -> None:
        key, target, action = beat.subject, beat.target, beat.action
        for obj in (key, target):
            if obj and obj not in self.layers:
                raise ValueError(f"Unknown or empty layer ID {obj!r}.")
        if action == "appear":
            self.fade_in(key, start, end)
            return
        if not self.poses[key].opacity:
            raise ValueError(f"Show {key} before animating it.")
        if action in _TRAVEL:
            self.travel(beat, start, end)
            return
        self.key(key, start)
        if action in {"fade", "swap"}:
            self.key(key, end, opacity=0)
            if target:
                self.fade_in(target, start, end)
        elif action in {"pulse", "highlight"}:
            scale = self.poses[key].scale
            detail = self.layers[key]
            if (
                action == "highlight"
                and detail.role == "cargo"
                and detail.owner in self.poses
            ):
                owner = detail.owner
                self.key(owner, start)
                self.key(owner, start + 0.45 * (end - start), opacity=0.38)
                self.key(owner, end, opacity=0.55)
            self.key(key, start + 0.45 * (end - start), scale=scale * 1.16)
            self.key(key, end, scale=scale * (1.08 if action == "highlight" else 1))
        else:
            zoom = 1.5 if action == "focus" else 1.25
            self.key(key, end, scale=self.poses[key].scale * zoom)


def direct(scene: Scene, storyboard: Storyboard) -> Timeline:
    """Convert directed beats into absolute keys. Keep captions readable and disjoint."""
    director = _Director(scene)
    captions = []
    cursor = 0.0
    for beat in storyboard.beats:
        seconds = {"enter": 2.1, "approach": 1.5, "move-along": 2.2}.get(
            beat.action, 1.05
        )
        seconds *= {"fast": 0.65, "normal": 1, "slow": 1.65}[beat.pace]
        start = cursor + 0.18
        director.act(beat, start, start + seconds)
        text = beat.caption.strip()
        reading = max(1.8, (len(text) + len(CJK.findall(text))) / 15) if text else 0
        end = round(cursor + max(seconds + 0.5, reading), 4)
        if text:
            captions.append(Caption(start=cursor, end=end, text=text))
        cursor = end
    for obj in director.layers.values():
        if obj.role in {"uptake", "enclosure"} and obj.id not in director.tracks:
            director.key(obj.id, 0, opacity=0)
    timeline = Timeline(duration=cursor, tracks=director.tracks, captions=captions)
    bind(scene, timeline)
    return timeline
