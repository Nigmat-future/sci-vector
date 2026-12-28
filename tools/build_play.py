"""Freeze the Studio specimen and its per-path layout for the static edition."""

from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "sci-vector" / "scripts"
sys.path.insert(0, str(SCRIPTS))

from harness.graph import Graph
from harness.motifs import catalog
from harness.scene import Box
from studio.author import Insert, blank, insert
from studio.detail import DetailSettings, Placement, _bounds
from studio.edit import apply
from studio.pigment import primary
from studio.plate import specimen
from studio.state import Sheet, Step
from studio.unfold import FIELD, compose_parts


def frame(box):
    return [round(n, 4) for n in (box.x, box.y, box.w, box.h)]


def artwork() -> bytes:
    sheet = Sheet(graph=Graph.model_validate(specimen()))
    blue = apply(sheet, [Step(op="recolor", ids=("receptor-2",), color="2459B6")]).sheet
    layers = []
    for item in sheet.graph.layers:
        paths = []
        spread = []
        if len(item.marks) > 1:
            # Use exactly the same assignment as the downloadable three-slide plate.
            page, timeline = compose_parts(blue, (item.id,), DetailSettings())
            fit = Placement.fit(_bounds([item.layer()]), Box(113, 170, 1214, 1420))
            for layer in page.layers:
                if layer.role != "node":
                    continue
                pose = timeline.tracks[layer.id][2]
                assert (
                    pose.x is not None and pose.y is not None and pose.scale is not None
                )
                mark = layer.marks[0]
                spread.append(
                    [
                        round(mark.box.cx + pose.x - FIELD.cx, 3),
                        round(mark.box.cy + pose.y - FIELD.cy, 3),
                        round(pose.scale * fit.scale, 6),
                    ]
                )
        for m in item.marks:
            # Store successive point deltas. One integer unit is 1/100 of a drawing unit.
            commands = []
            points = []
            x = y = 0
            for op in m.ops:
                commands.append(op[0])
                for a, b in op[1:]:
                    nx, ny = round(a * 100), round(b * 100)
                    points.extend((nx - x, ny - y))
                    x, y = nx, ny
            paths.append(
                [
                    m.name,
                    m.fill,
                    m.stroke,
                    m.width,
                    m.opacity,
                    frame(m.box),
                    "".join(commands),
                    points,
                ]
            )
        layers.append(
            {
                "id": item.id,
                "role": item.role,
                "label": item.label,
                "frame": frame(item.frame),
                "base": primary(item),
                "paths": paths,
                "spread": spread,
            }
        )
    data = {
        "title": sheet.graph.title,
        "w": sheet.graph.w,
        "h": sheet.graph.h,
        "layers": layers,
    }
    return gzip.compress(
        json.dumps(data, separators=(",", ":")).encode(), compresslevel=9, mtime=0
    )


def swarm_tools() -> bytes:
    """The same native vector tools used by Studio, at one reference size."""
    sheet = blank(width=400, height=400)
    layers = {}
    for item in catalog():
        key = item["id"]
        result = insert(sheet, Insert(key=key, size=400))
        layer = result.sheet.graph.layers[-1]
        layers[key] = layer.model_dump(mode="json", exclude_defaults=True)
    return gzip.compress(json.dumps(layers, separators=(",", ":")).encode(), mtime=0)


def build(destination: Path) -> None:
    destination.mkdir(exist_ok=True, parents=True)
    web = SCRIPTS / "studio" / "web"
    (destination / "fonts").mkdir(exist_ok=True)
    for source in (web / "fonts").iterdir():
        if source.name.endswith((".woff2", "-LICENSE.txt")):
            copyfile(source, destination / "fonts" / source.name)
    copyfile(ROOT / "LICENSE", destination / "LICENSE.txt")
    for name in (
        "sign.svg",
        "icon.svg",
        "wordmark.svg",
        "swarm.js",
        "swarm.css",
        "swarm-agents.js",
        "live-board.js",
        "live-swarm.css",
    ):
        copyfile(web / name, destination / name)
    # The public viewer only needs the recorded canvas and playback controls.
    player = (web / "live-swarm.js").read_text(encoding="utf8")
    replay, boundary, _ = player.partition("export async function showLive(")
    if not boundary or "export function showRecording(" not in replay:
        raise ValueError("Check the shared replay player before publishing.")
    (destination / "recording.js").write_text(replay.rstrip() + "\n", encoding="utf8")
    (destination / "swarm-tools.svz").write_bytes(swarm_tools())
    data = artwork()
    (destination / "vesicle.svz").write_bytes(data)
    print(f"Built {destination} ({len(data):,} bytes of compressed artwork)")


if __name__ == "__main__":
    build(ROOT / "docs" / "play")
